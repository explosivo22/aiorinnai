"""Checks on the shared fixtures themselves."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from aioresponses import aioresponses

if TYPE_CHECKING:
    import aiohttp

URL = "https://prod.iotapi-rinnai.us/old/shadow/serial/ABC123"


@pytest.mark.xfail(
    raises=TypeError,
    strict=True,
    reason="aioresponses 0.7.9 cannot build a response on aiohttp >= 3.14",
)
async def test_aioresponses_still_needs_the_mocked_response_shim(
    session: aiohttp.ClientSession,
) -> None:
    """When this passes, aioresponses is fixed: delete `_MockedResponse` and
    `_StreamWriterStub` from tests/conftest.py, the monkeypatch in the `mock`
    fixture, and this test."""
    with aioresponses() as mocked:
        mocked.get(URL, payload={})
        async with session.get(URL) as resp:
            assert resp.status == 200
