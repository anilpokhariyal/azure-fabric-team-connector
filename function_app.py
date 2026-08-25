"""Azure Functions v4 entrypoint — POST /api/chat, /api/token, Teams /api/messages."""

from __future__ import annotations

import json
import logging

import azure.functions as func

from src.api.dependencies import get_container
from src.api.http import cors_headers, error_response, json_response
from src.auth.user_token import exchange_assertion, poll_device_login, start_device_login
from src.models.errors import AppError, RateLimitError, ValidationError
from src.teams.bot import process_teams_activity
from src.utils.logging import bind_ids, configure_logging
from src.utils.validation import parse_chat_body

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.function_name(name="chat")
@app.route(route="chat", methods=["POST", "OPTIONS"])
async def chat(req: func.HttpRequest) -> func.HttpResponse:
    container = get_container()
    settings = container.settings
    configure_logging(settings.log_level)

    origin = req.headers.get("Origin")
    correlation_header = req.headers.get("x-ms-correlation-id") or req.headers.get("x-correlation-id")
    request_id, correlation_id = bind_ids(correlation_id=correlation_header)
    logger = logging.getLogger("api.chat")

    if req.method == "OPTIONS":
        return func.HttpResponse(status_code=204, headers=cors_headers(settings, origin))

    client_key = (
        req.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or req.headers.get("x-client-ip")
        or "anonymous"
    )
    if not container.rate_limiter.allow(client_key):
        logger.warning("Rate limit exceeded for %s", client_key)
        return error_response(
            RateLimitError(),
            settings=settings,
            request_id=request_id,
            correlation_id=correlation_id,
            origin=origin,
        )

    try:
        body = parse_chat_body(req.get_body(), settings)
        logger.info("Chat request accepted question_len=%s", len(body.question))
        auth = req.headers.get("Authorization", "")
        bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else None
        if not bearer:
            from src.models.errors import AuthError
            raise AuthError(
                "Authorization Bearer user token required. "
                "Call POST /api/token (device login), then pass access_token as "
                "Authorization: Bearer <token>. SPN cannot query Eventhouse via Data Agent."
            )
        result = await container.chat_service.answer(
            body,
            request_id=request_id,
            correlation_id=correlation_id,
            bearer_token=bearer,
        )
        return json_response(result.to_dict(), status=200, settings=settings, origin=origin)
    except AppError as exc:
        logger.error("Handled error code=%s msg=%s", exc.code, exc.message)
        return error_response(
            exc,
            settings=settings,
            request_id=request_id,
            correlation_id=correlation_id,
            origin=origin,
        )
    except Exception:
        logger.exception("Unhandled error")
        return error_response(
            Exception("internal"),
            settings=settings,
            request_id=request_id,
            correlation_id=correlation_id,
            origin=origin,
        )


@app.function_name(name="token")
@app.route(route="token", methods=["POST", "OPTIONS"])
async def token(req: func.HttpRequest) -> func.HttpResponse:
    """Get a user Fabric/Power BI token for /api/chat."""
    container = get_container()
    settings = container.settings
    configure_logging(settings.log_level)
    origin = req.headers.get("Origin")
    request_id, correlation_id = bind_ids(
        correlation_id=req.headers.get("x-ms-correlation-id") or req.headers.get("x-correlation-id")
    )
    logger = logging.getLogger("api.token")

    if req.method == "OPTIONS":
        return func.HttpResponse(status_code=204, headers=cors_headers(settings, origin))

    try:
        auth = req.headers.get("Authorization", "")
        if auth.lower().startswith("bearer ") and auth[7:].strip():
            body = exchange_assertion(settings, auth[7:].strip())
            return json_response(body, status=200, settings=settings, origin=origin)

        raw = req.get_body() or b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON body") from exc
        if not isinstance(payload, dict):
            raise ValidationError("JSON body must be an object")

        if payload.get("flow"):
            body = poll_device_login(settings, payload["flow"])
            status = 200 if body.get("status") == "ready" else 202
            return json_response(body, status=status, settings=settings, origin=origin)

        body = start_device_login(settings)
        logger.info("Device login started user_code=%s", body.get("user_code"))
        return json_response(body, status=200, settings=settings, origin=origin)
    except AppError as exc:
        logger.error("Token API error code=%s msg=%s", exc.code, exc.message)
        return error_response(
            exc,
            settings=settings,
            request_id=request_id,
            correlation_id=correlation_id,
            origin=origin,
        )
    except Exception:
        logger.exception("Token API unhandled error")
        return error_response(
            Exception("internal"),
            settings=settings,
            request_id=request_id,
            correlation_id=correlation_id,
            origin=origin,
        )


@app.function_name(name="messages")
@app.route(route="messages", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
async def messages(req: func.HttpRequest) -> func.HttpResponse:
    """Teams / Bot Framework messaging endpoint (Bot Service validates JWT)."""
    container = get_container()
    configure_logging(container.settings.log_level)

    try:
        body = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON body", status_code=400)

    auth_header = req.headers.get("Authorization", "")
    status, payload = await process_teams_activity(
        body,
        auth_header,
        container.settings,
        container.teams_chat_service,
        container.rate_limiter,
        use_user_token=container.teams_uses_user_token,
    )
    if payload:
        return func.HttpResponse(payload, status_code=status, mimetype="application/json")
    return func.HttpResponse(status_code=status)
