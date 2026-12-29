"""Shared fixtures."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

import aiohttp
import pytest
from aioresponses import aioresponses
from aioresponses import core as aioresponses_core

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


class _StreamWriterStub:
    """Stands in for the request writer of a request that was never sent."""

    output_size = 0


class _MockedResponse(aiohttp.ClientResponse):
    """A `ClientResponse` that aioresponses 0.7.9 can build on aiohttp >= 3.14.

    aiohttp 3.14 made ``stream_writer`` a required argument and reads it when
    there is no request writer; aioresponses 0.7.9 (the latest) does not pass
    it. tests/test_conftest.py fails once aioresponses passes it itself.
    """

    @override
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("stream_writer", _StreamWriterStub())
        super().__init__(*args, **kwargs)


@pytest.fixture
def mock(monkeypatch: pytest.MonkeyPatch) -> Iterator[aioresponses]:
    """Fake every HTTP request; an unmatched request raises a connection error."""
    monkeypatch.setattr(aioresponses_core, "ClientResponse", _MockedResponse)
    with aioresponses() as mocked:
        yield mocked


_RealClientSession = aiohttp.ClientSession


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    """A session the test supplies, as Home Assistant would."""
    async with _RealClientSession() as client_session:
        yield client_session


class SessionSpy:
    """Record each session the library creates for itself."""

    def __init__(self) -> None:
        self.created: list[aiohttp.ClientSession] = []

    def __call__(self) -> aiohttp.ClientSession:
        session = _RealClientSession()
        self.created.append(session)
        return session


@pytest.fixture
def session_spy(monkeypatch: pytest.MonkeyPatch) -> SessionSpy:
    """Spy on the sessions the library creates; a supplied one is not counted."""
    spy = SessionSpy()
    monkeypatch.setattr(aiohttp, "ClientSession", spy)
    return spy
