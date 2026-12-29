"""RinnaiClient through the public API (spec 0001, Testing Decisions seam 1)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

import aiorinnai
from aiorinnai.client import _one_error

if TYPE_CHECKING:
    import aiohttp

    from tests.conftest import SessionSpy


async def test_a_supplied_session_survives_the_client(
    session: aiohttp.ClientSession, session_spy: SessionSpy
) -> None:
    async with aiorinnai.RinnaiClient(session=session) as client:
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


@pytest.mark.parametrize("request_timeout", [0, -1.0])
def test_a_timeout_that_is_not_positive_is_refused(request_timeout: float) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        aiorinnai.RinnaiClient(request_timeout=request_timeout)


def test_a_negative_retry_count_is_refused() -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        aiorinnai.RinnaiClient(connection_retries=-1)


def test_every_option_is_keyword_only(session: aiohttp.ClientSession) -> None:
    with pytest.raises(TypeError):
        aiorinnai.RinnaiClient(session)  # type: ignore[call-arg]  # proving the call is refused


# _one_error, directly (seam 2): a public call cannot make a task raise a bug.


def test_one_error_stands_for_a_group_of_library_errors() -> None:
    first = aiorinnai.RinnaiConnectionError("first")
    group = ExceptionGroup("reads", [first, aiorinnai.RinnaiApiError("second")])

    assert _one_error(group) is first


def test_one_error_hides_no_bug_among_library_errors() -> None:
    group = ExceptionGroup(
        "reads", [aiorinnai.RinnaiConnectionError("outage"), KeyError("bug")]
    )

    assert _one_error(group) is group
