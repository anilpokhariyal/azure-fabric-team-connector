"""Rate limiter + logging helpers."""

from __future__ import annotations

import logging

from src.utils.logging import bind_ids, new_request_id, timed_operation
from src.utils.rate_limit import RateLimiter


def test_rate_limiter_blocks_after_max() -> None:
    limiter = RateLimiter(max_requests=2, window_seconds=60)
    assert limiter.allow("a")
    assert limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")
    limiter.reset()
    assert limiter.allow("a")


def test_bind_ids_and_timing() -> None:
    rid, cid = bind_ids("r1", "c1")
    assert rid == "r1" and cid == "c1"
    assert new_request_id()
    logger = logging.getLogger("test.timing")
    with timed_operation(logger, "op") as timing:
        pass
    assert timing["execution_ms"] >= 0
