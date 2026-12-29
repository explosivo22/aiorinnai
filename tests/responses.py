"""Fake responses for tests where requests must overlap.

aioresponses answers a request without yielding to the event loop, so a task
that sends one finishes before any other task runs. A concurrency test built
on such a response passes with the guard it checks removed. ``slow`` makes the
response wait, so every task reaches the guard while the first is in flight.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from aioresponses import CallbackResult

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from yarl import URL

    from aiorinnai.transport import JSONObject

type Callback = Callable[..., Awaitable[CallbackResult]]


def slow(payload: JSONObject, delay: float = 0.01) -> Callback:
    """Return an aioresponses ``callback`` that answers ``payload`` after ``delay``."""

    async def respond(_url: URL, **_kwargs: object) -> CallbackResult:
        await asyncio.sleep(delay)
        return CallbackResult(payload=payload)

    return respond
