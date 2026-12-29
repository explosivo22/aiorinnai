"""RinnaiClient through the public API (spec 0001, Testing Decisions seam 1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

import aiorinnai

if TYPE_CHECKING:
    import aiohttp

    from tests.conftest import SessionSpy


async def test_a_supplied_session_survives_the_client(
    session: aiohttp.ClientSession, session_spy: SessionSpy
) -> None:
    async with aiorinnai.RinnaiClient(session) as client:
        await client.close()

    assert not session.closed
    assert session_spy.created == []


async def test_close_is_idempotent(session_spy: SessionSpy) -> None:
    client = aiorinnai.RinnaiClient()

    await client.close()
    await client.close()

    assert session_spy.created == []


async def test_the_context_manager_returns_the_client() -> None:
    client = aiorinnai.RinnaiClient()

    async with client as entered:
        assert entered is client


@pytest.mark.parametrize(
    "options",
    [
        {"request_timeout": 0},
        {"request_timeout": -1.0},
        {"connection_retries": -1},
    ],
)
def test_bad_options_are_refused(options: dict[str, float]) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        aiorinnai.RinnaiClient(**options)  # type: ignore[arg-type]  # values typed loosely to share one table


def test_options_are_keyword_only() -> None:
    with pytest.raises(TypeError):
        aiorinnai.RinnaiClient(None, 10.0)  # type: ignore[call-arg]  # proving the call is refused
