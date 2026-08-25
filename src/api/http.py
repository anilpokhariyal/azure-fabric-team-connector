"""HTTP helpers: CORS, JSON responses, error mapping."""

from __future__ import annotations

import json
from typing import Any

import azure.functions as func

from src.config.settings import Settings
from src.models.errors import AppError


def cors_headers(settings: Settings, origin: str | None = None) -> dict[str, str]:
    allowed = settings.cors_origins
    if "*" in allowed:
        allow_origin = "*"
    elif origin and origin in allowed:
        allow_origin = origin
    else:
        allow_origin = allowed[0] if allowed else ""

    headers = {
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization, x-functions-key, x-ms-correlation-id",
        "Access-Control-Max-Age": "86400",
        "Content-Type": "application/json",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }
    return headers


def json_response(
    body: dict[str, Any],
    *,
    status: int,
    settings: Settings,
    origin: str | None = None,
) -> func.HttpResponse:
    return func.HttpResponse(
        body=json.dumps(body),
        status_code=status,
        mimetype="application/json",
        headers=cors_headers(settings, origin),
    )


def error_response(
    err: AppError | Exception,
    *,
    settings: Settings,
    request_id: str,
    correlation_id: str,
    origin: str | None = None,
) -> func.HttpResponse:
    if isinstance(err, AppError):
        status = err.status_code
        message = err.message
        code = err.code
    else:
        status = 500
        message = "An unexpected error occurred"
        code = "internal_error"

    return json_response(
        {
            "success": False,
            "error": message,
            "code": code,
            "request_id": request_id,
            "correlation_id": correlation_id,
        },
        status=status,
        settings=settings,
        origin=origin,
    )
