"""Structured logging helpers with correlation / request IDs."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"  # type: ignore[attr-defined]
        record.correlation_id = correlation_id_var.get() or "-"  # type: ignore[attr-defined]
        return True


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=(
            "%(asctime)s %(levelname)s [%(name)s] "
            "request_id=%(request_id)s correlation_id=%(correlation_id)s %(message)s"
        ),
        force=True,
    )
    root = logging.getLogger()
    ctx = ContextFilter()
    if not any(isinstance(f, ContextFilter) for f in root.filters):
        root.addFilter(ctx)
    for handler in root.handlers:
        if not any(isinstance(f, ContextFilter) for f in handler.filters):
            handler.addFilter(ctx)


def new_request_id() -> str:
    return str(uuid.uuid4())


def bind_ids(request_id: str | None = None, correlation_id: str | None = None) -> tuple[str, str]:
    rid = request_id or new_request_id()
    cid = correlation_id or rid
    request_id_var.set(rid)
    correlation_id_var.set(cid)
    return rid, cid


@contextmanager
def timed_operation(logger: logging.Logger, operation: str) -> Iterator[dict[str, int]]:
    """Yields a mutable dict with execution_ms filled on exit."""
    started = time.perf_counter()
    payload: dict[str, int] = {"execution_ms": 0}
    try:
        yield payload
    finally:
        payload["execution_ms"] = int((time.perf_counter() - started) * 1000)
        logger.info("%s completed in %sms", operation, payload["execution_ms"])
