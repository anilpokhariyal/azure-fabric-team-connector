"""Shared validation helpers."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from src.config.settings import Settings
from src.models.chat import ChatRequest
from src.models.errors import ValidationError


def parse_chat_body(raw: bytes | str | None, settings: Settings) -> ChatRequest:
    if raw is None or (isinstance(raw, (bytes, str)) and not raw):
        raise ValidationError("Request body is required")

    try:
        if isinstance(raw, bytes):
            payload: Any = json.loads(raw.decode("utf-8"))
        elif isinstance(raw, str):
            payload = json.loads(raw)
        else:
            payload = raw
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError("Invalid JSON body") from exc

    if not isinstance(payload, dict):
        raise ValidationError("JSON body must be an object")

    try:
        request = ChatRequest.model_validate(payload)
    except PydanticValidationError as exc:
        raise ValidationError(_first_pydantic_message(exc)) from exc

    if len(request.question) > settings.chat_max_question_length:
        raise ValidationError(
            f"question exceeds max length of {settings.chat_max_question_length} characters"
        )
    return request


def _first_pydantic_message(exc: PydanticValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "Invalid request"
    err = errors[0]
    loc = ".".join(str(p) for p in err.get("loc", ())) or "body"
    return f"{loc}: {err.get('msg', 'invalid')}"
