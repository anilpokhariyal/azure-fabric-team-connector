"""Microsoft Teams bot — signed-in user token → Fabric Data Agent → Eventhouse."""

from __future__ import annotations

import json
import logging
from functools import lru_cache

from botbuilder.core import (
    BotFrameworkAdapter,
    BotFrameworkAdapterSettings,
    CardFactory,
    InvokeResponse,
    TurnContext,
)
from botbuilder.schema import (
    ActionTypes,
    Activity,
    ActivityTypes,
    CardAction,
    HeroCard,
)

from src.auth.obo import describe_token, exchange_for_fabric_token, token_looks_like_fabric
from src.config.settings import Settings
from src.models.chat import ChatRequest
from src.models.errors import AppError, AuthError
from src.services.chat_service import ChatService
from src.utils.logging import bind_ids, new_request_id
from src.utils.rate_limit import RateLimiter

logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _adapter(app_id: str, app_password: str, tenant_id: str | None) -> BotFrameworkAdapter:
    # ponytail: no TeamsSSO middleware — OAuth connection without tokenExchangeUrl
    # uses interactive sign-in; SSO was showing "Something went wrong" in Teams.
    return BotFrameworkAdapter(
        BotFrameworkAdapterSettings(
            app_id,
            app_password,
            channel_auth_tenant=tenant_id,
        )
    )


class FabricAgentBot:
    def __init__(
        self,
        chat_service: ChatService,
        rate_limiter: RateLimiter,
        settings: Settings,
        *,
        use_user_token: bool = True,
    ) -> None:
        self._chat = chat_service
        self._rate_limiter = rate_limiter
        self._settings = settings
        self._use_user_token = use_user_token

    async def on_turn(self, turn_context: TurnContext) -> None:
        activity = turn_context.activity
        if activity.type == ActivityTypes.conversation_update:
            if activity.members_added:
                for member in activity.members_added:
                    if member.id != activity.recipient.id:
                        await turn_context.send_activity(
                            "Hi — I'm FinOps Agent. Ask e.g. *What is the sum of amount across all sales?*"
                        )
            return

        if activity.type == ActivityTypes.invoke:
            await self._handle_invoke(turn_context)
            return

        if activity.type != ActivityTypes.message:
            return

        question = (activity.text or "").strip()
        if question.isdigit() and len(question) == 6 and self._use_user_token:
            token = await self._try_get_user_token(turn_context, magic_code=question)
            if token:
                await turn_context.send_activity("Signed in. Ask your sales question again.")
            else:
                await turn_context.send_activity("Sign-in code was not accepted. Try again.")
            return

        if not question:
            await turn_context.send_activity("Send a question about sales data.")
            return

        user_id = (activity.from_property.id if activity.from_property else None) or "teams-anonymous"
        if not self._rate_limiter.allow(user_id):
            await turn_context.send_activity("Too many requests — please wait a minute and try again.")
            return

        request_id, correlation_id = bind_ids(correlation_id=activity.id or new_request_id())
        try:
            bearer: str | None = None
            if self._use_user_token:
                bearer = await self._resolve_fabric_user_token(turn_context)
                if not bearer:
                    return  # OAuth / error text already sent
            await turn_context.send_activity("Looking that up in sales data…")
            result = await self._chat.answer(
                ChatRequest(question=question),
                request_id=request_id,
                correlation_id=correlation_id,
                bearer_token=bearer,
            )
            await turn_context.send_activity(result.answer)
        except AppError as exc:
            logger.error("Teams bot error code=%s msg=%s", exc.code, exc.message)
            await turn_context.send_activity(f"Sorry, I couldn't answer that ({exc.code}): {exc.message}")
        except Exception as exc:
            logger.exception("Teams bot unhandled error")
            await turn_context.send_activity(
                f"Sorry, something went wrong ({type(exc).__name__}). Please try again."
            )

    async def _handle_invoke(self, turn_context: TurnContext) -> None:
        name = (turn_context.activity.name or "").lower()
        value = turn_context.activity.value or {}
        if not isinstance(value, dict):
            value = {}

        if name == "signin/failure":
            logger.error("Teams signin/failure code=%s message=%s", value.get("errorCode") or value.get("code"), value.get("message") or value)
            await turn_context.send_activity(
                Activity(type=ActivityTypes.invoke_response, value=InvokeResponse(status=200))
            )
            await turn_context.send_activity(
                f"Sign-in failed ({value.get('errorCode') or value.get('code') or 'unknown'}). "
                "Ask your question again and complete the browser sign-in."
            )
            return

        if name in {"signin/tokenexchange", "signin/verifystate"}:
            magic = value.get("state") or value.get("magicCode")
            # Interactive OAuth: redeem with magic code. Ignore SSO tokenExchange body —
            # connection has no tokenExchangeUrl; Teams may still send a leftover invoke.
            token = await self._try_get_user_token(turn_context, magic_code=magic)
            await turn_context.send_activity(
                Activity(type=ActivityTypes.invoke_response, value=InvokeResponse(status=200))
            )
            if token:
                await turn_context.send_activity("Signed in. Please ask your sales question again.")
            else:
                logger.warning("Sign-in invoke completed but no token stored name=%s", name)
            return

        await turn_context.send_activity(
            Activity(type=ActivityTypes.invoke_response, value=InvokeResponse(status=200))
        )

    async def _resolve_fabric_user_token(self, turn_context: TurnContext) -> str | None:
        raw = await self._try_get_user_token(turn_context)
        if not raw:
            logger.info("No user token yet — sending OAuth card")
            await turn_context.send_activity(
                "Please sign in so I can query FinOps data **as you** (Fabric Eventhouse)."
            )
            await self._send_oauth_card(turn_context)
            return None

        logger.info("Stored user token claims %s", describe_token(raw))
        if token_looks_like_fabric(raw):
            logger.info("User token already Eventhouse/Kusto-scoped")
            return raw

        desc = describe_token(raw)
        # Fabric API / Power BI tokens cannot query Eventhouse (401) and cannot be OBO'd
        # (wrong audience). Clear and re-auth for cluster scope.
        if any(
            x in desc.lower()
            for x in (
                "analysis.windows.net",
                "powerbi",
                "api.fabric.microsoft.com",
            )
        ):
            logger.warning("Rejecting non-Kusto token; forcing re-login (%s)", desc)
            await self._sign_out(turn_context)
            await turn_context.send_activity(
                "Please sign in again so we can access Eventhouse (Kusto) as you."
            )
            await self._send_oauth_card(turn_context)
            return None

        if self._settings.teams_user_token_obo:
            try:
                logger.info("OBO-exchanging bot token for Eventhouse/Kusto")
                token = exchange_for_fabric_token(raw, self._settings)
                logger.info("OBO succeeded claims %s", describe_token(token))
                if not token_looks_like_fabric(token):
                    logger.error("OBO returned unexpected audience %s", describe_token(token))
                    raise AuthError(
                        f"OBO token is not Eventhouse-scoped ({describe_token(token)})"
                    )
                return token
            except AuthError as exc:
                logger.warning("OBO failed (%s) — clearing token and re-prompting sign-in", exc.message)
                await self._sign_out(turn_context)
                await turn_context.send_activity(
                    "Could not get an Eventhouse token. Please sign in again. "
                    f"Detail: {exc.message}"
                )
                await self._send_oauth_card(turn_context)
                return None
        await self._sign_out(turn_context)
        await turn_context.send_activity(
            "Signed-in token is not valid for Eventhouse. Please sign in again."
        )
        await self._send_oauth_card(turn_context)
        return None

    async def _sign_out(self, turn_context: TurnContext) -> None:
        connection = self._settings.bot_oauth_connection_name
        adapter = turn_context.adapter
        if hasattr(adapter, "sign_out_user_token"):
            try:
                await adapter.sign_out_user_token(turn_context, connection)
            except Exception:  # noqa: BLE001
                logger.exception("sign_out_user_token failed")

    async def _try_get_user_token(
        self, turn_context: TurnContext, *, magic_code: str | None = None
    ) -> str | None:
        connection = self._settings.bot_oauth_connection_name
        adapter = turn_context.adapter
        if not hasattr(adapter, "get_user_token"):
            return None
        try:
            token_response = await adapter.get_user_token(turn_context, connection, magic_code)
        except Exception:  # noqa: BLE001
            logger.exception("get_user_token failed")
            return None
        if token_response and getattr(token_response, "token", None):
            return token_response.token
        return None

    async def _send_oauth_card(self, turn_context: TurnContext) -> None:
        connection = self._settings.bot_oauth_connection_name
        adapter = turn_context.adapter
        sign_in_link = None

        if hasattr(adapter, "get_oauth_sign_in_link"):
            try:
                sign_in_link = await adapter.get_oauth_sign_in_link(turn_context, connection)
                logger.info("OAuth sign-in link acquired=%s", bool(sign_in_link))
            except Exception:  # noqa: BLE001
                logger.exception("get_oauth_sign_in_link failed")

        if not sign_in_link:
            await turn_context.send_activity(
                f"Sign-in link could not be created for connection `{connection}`. "
                "Ask an admin to check Azure Bot OAuth connection FabricUserAuth."
            )
            return

        # ponytail: Teams OAuthCard + Action.signin often shows "Something went wrong"
        # (SSO intercept) with no invoke to the bot. OpenUrl uses the same BF link in
        # a normal browser window; paste the 6-digit code here if the page shows one.
        await turn_context.send_activity(
            "Open the link below, sign in with your Microsoft account, then come back. "
            "If you see a **6-digit code**, paste it here."
        )
        card = CardFactory.hero_card(
            HeroCard(
                title="Sign in to FinOps Agent",
                text="Required so we can query Fabric Eventhouse as you.",
                buttons=[
                    CardAction(
                        type=ActionTypes.open_url,
                        title="Open sign-in page",
                        value=sign_in_link,
                    )
                ],
            )
        )
        await turn_context.send_activity(Activity(attachments=[card]))


async def process_teams_activity(
    body: dict,
    auth_header: str,
    settings: Settings,
    chat_service: ChatService,
    rate_limiter: RateLimiter,
    *,
    use_user_token: bool = True,
) -> tuple[int, str | None]:
    """Validate Bot Framework traffic and run the Teams bot handler."""
    if not settings.teams_bot_enabled:
        return 503, json.dumps({"error": "Teams bot is not configured"})

    activity = Activity().deserialize(body)
    adapter = _adapter(
        settings.microsoft_app_id or "",
        settings.microsoft_app_password or "",
        settings.azure_tenant_id,
    )
    bot = FabricAgentBot(
        chat_service,
        rate_limiter,
        settings,
        use_user_token=use_user_token,
    )
    response = await adapter.process_activity(activity, auth_header, bot.on_turn)
    if response:
        return response.status, json.dumps(response.body) if response.body is not None else None
    return 201, None
