"""Retry helpers using tenacity with sensible defaults."""
from __future__ import annotations

from typing import Any, Callable, TypeVar

from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

T = TypeVar("T")


async def async_retry(
    func: Callable[..., Any],
    *args: Any,
    attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 15.0,
    exceptions: tuple = (Exception,),
    **kwargs: Any,
) -> T:
    """
    Retry an async callable with exponential-jitter backoff.

    Raises the original exception after the final attempt.
    """
    last_exc: BaseException | None = None
    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(max(1, attempts)),
            wait=wait_exponential_jitter(initial=min_wait, max=max_wait),
            retry=retry_if_exception_type(exceptions),
            reraise=True,
        ):
            with attempt:
                return await func(*args, **kwargs)  # type: ignore[return-value]
    except RetryError as exc:  # pragma: no cover
        last_exc = exc.last_attempt.exception() if exc.last_attempt else exc
        if last_exc:
            raise last_exc
        raise
    # Unreachable - tenacity either returns a value or raises.
    raise RuntimeError("async_retry exited unexpectedly")
