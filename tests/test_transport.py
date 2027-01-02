"""The one request path, tested directly (spec 0001, Testing Decisions seam 2).

Only the network is faked, with aioresponses.
"""

from __future__ import annotations

import asyncio
import errno
import logging
from typing import TYPE_CHECKING

import aiohttp
import pytest
from hypothesis import given
from hypothesis import strategies as st
from yarl import URL

import aiorinnai
from aiorinnai.transport import Transport, _error_for_status

if TYPE_CHECKING:
    from aioresponses import aioresponses

    from tests.conftest import SessionSpy

SHADOW_URL = "https://prod.iotapi-rinnai.us/old/shadow/serial/ABC123"


@pytest.fixture
def transport(session: aiohttp.ClientSession) -> Transport:
    return Transport(session, request_timeout=10.0, connection_retries=1)


def sent(mock: aioresponses, method: str, url: str) -> list[dict[str, object]]:
    """Return the keyword arguments of each request sent to ``url``."""
    return [call.kwargs for call in mock.requests[(method, URL(url))]]


async def test_request_json_returns_the_object(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, payload={"connected": True})

    assert await transport.request_json("GET", SHADOW_URL) == {"connected": True}


async def test_every_request_carries_its_own_timeout(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, payload={})

    await transport.request_json("GET", SHADOW_URL)

    (kwargs,) = sent(mock, "GET", SHADOW_URL)
    assert kwargs["timeout"] == aiohttp.ClientTimeout(total=10.0)


async def test_every_request_names_the_library(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, payload={})

    await transport.request_json("GET", SHADOW_URL)

    (kwargs,) = sent(mock, "GET", SHADOW_URL)
    assert kwargs["headers"] == {"User-Agent": f"aiorinnai/{aiorinnai.__version__}"}


@pytest.mark.parametrize(
    ("status", "authorized", "error"),
    [
        (400, True, aiorinnai.RinnaiApiError),
        (401, True, aiorinnai.RinnaiAuthenticationError),
        (403, True, aiorinnai.RinnaiAuthenticationError),
        (401, False, aiorinnai.RinnaiApiError),
        (403, False, aiorinnai.RinnaiApiError),
        (404, True, aiorinnai.RinnaiApiError),
        (429, False, aiorinnai.RinnaiRateLimitError),
        (500, False, aiorinnai.RinnaiConnectionError),
        (503, True, aiorinnai.RinnaiConnectionError),
    ],
)
def test_error_for_status(
    *, status: int, authorized: bool, error: type[aiorinnai.RinnaiError]
) -> None:
    assert (
        type(_error_for_status(status, "GET example.com", authorized=authorized))
        is error
    )


@given(status=st.integers(min_value=400, max_value=599), authorized=st.booleans())
def test_every_error_status_maps_to_one_category(
    *, status: int, authorized: bool
) -> None:
    """Invariant: 5xx and 429 mean retry later; 401/403 mean sign in again only
    when the Account's token was sent; every other 4xx is an API error."""
    error = _error_for_status(status, "GET example.com", authorized=authorized)
    if status >= 500 or status == 429:
        assert isinstance(error, aiorinnai.RinnaiConnectionError)
    elif status in {401, 403} and authorized:
        assert isinstance(error, aiorinnai.RinnaiAuthenticationError)
    else:
        assert type(error) is aiorinnai.RinnaiApiError


def test_status_error_names_what_failed_and_no_more() -> None:
    error = _error_for_status(500, "PATCH prod.iotapi-rinnai.us", authorized=True)
    assert str(error) == (
        "Rinnai cloud returned HTTP 500 for PATCH prod.iotapi-rinnai.us"
    )


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, aiorinnai.RinnaiApiError),
        (401, aiorinnai.RinnaiApiError),
        (503, aiorinnai.RinnaiConnectionError),
    ],
)
async def test_an_error_status_raises_and_is_never_retried(
    mock: aioresponses,
    transport: Transport,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.get(SHADOW_URL, status=status, repeat=True)

    with pytest.raises(error):
        await transport.request_json("GET", SHADOW_URL)

    assert len(sent(mock, "GET", SHADOW_URL)) == 1


async def test_a_status_error_message_hides_the_path(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, status=500)

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await transport.request_json("GET", SHADOW_URL)

    assert "ABC123" not in str(caught.value)


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError(),
        aiohttp.ServerTimeoutError(),
        aiohttp.ClientConnectionError(),
        aiohttp.ServerDisconnectedError(),
    ],
    ids=["timeout", "server-timeout", "connection", "disconnected"],
)
async def test_a_connection_failure_is_retried_once(
    mock: aioresponses, transport: Transport, failure: Exception
) -> None:
    mock.get(SHADOW_URL, exception=failure)
    mock.get(SHADOW_URL, payload={"connected": True})

    assert await transport.request_json("GET", SHADOW_URL) == {"connected": True}
    assert len(sent(mock, "GET", SHADOW_URL)) == 2


async def test_a_connection_failure_that_persists_raises_a_connection_error(
    mock: aioresponses, transport: Transport
) -> None:
    failure = aiohttp.ClientConnectionError("refused")
    mock.get(SHADOW_URL, exception=failure, repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await transport.request_json("GET", SHADOW_URL)

    assert caught.value.__cause__ is failure
    assert len(sent(mock, "GET", SHADOW_URL)) == 2


@pytest.mark.parametrize(
    ("failure", "words"),
    [
        (TimeoutError(), "it did not answer in time"),
        (aiohttp.ServerTimeoutError(), "it did not answer in time"),
        (aiohttp.ServerDisconnectedError(), "it closed the connection"),
        (aiohttp.ClientOSError(errno.ECONNREFUSED, "refused"), "Connection refused"),
        (aiohttp.ClientConnectionError(), "the connection failed"),
        (aiohttp.ClientPayloadError("truncated"), "the response was cut short"),
        (aiohttp.InvalidURL("x"), "the connection failed"),
    ],
    ids=[
        "timeout",
        "server-timeout",
        "disconnected",
        "refused",
        "other",
        "payload",
        "client",
    ],
)
async def test_a_connection_failure_is_named_in_words(
    mock: aioresponses, transport: Transport, failure: Exception, words: str
) -> None:
    mock.get(SHADOW_URL, exception=failure, repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await transport.request_json("GET", SHADOW_URL)

    assert str(caught.value).endswith(f": {words}")
    assert type(failure).__name__ not in str(caught.value)


@pytest.mark.parametrize("retries", [0, 3])
async def test_the_retry_count_is_configurable(
    mock: aioresponses, session: aiohttp.ClientSession, retries: int
) -> None:
    transport = Transport(session, request_timeout=10.0, connection_retries=retries)
    mock.get(SHADOW_URL, exception=TimeoutError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await transport.request_json("GET", SHADOW_URL)

    assert len(sent(mock, "GET", SHADOW_URL)) == retries + 1


async def test_a_broken_body_is_a_connection_error(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, exception=aiohttp.ClientPayloadError("truncated"))

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await transport.request_json("GET", SHADOW_URL)

    assert len(sent(mock, "GET", SHADOW_URL)) == 1


@pytest.mark.parametrize(
    "body",
    [b"not json", b"", b"[1, 2]", b'"success"', b"\xff\xfe"],
    ids=["not-json", "empty", "array", "string", "not-utf8"],
)
async def test_a_body_that_is_not_a_json_object_is_an_api_error(
    mock: aioresponses, transport: Transport, body: bytes
) -> None:
    mock.get(SHADOW_URL, body=body)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await transport.request_json("GET", SHADOW_URL)


async def test_any_content_type_is_parsed(
    mock: aioresponses, transport: Transport
) -> None:
    """Cognito answers JSON as application/x-amz-json-1.1."""
    mock.post(SHADOW_URL, body=b'{"ok": 1}', content_type="application/x-amz-json-1.1")

    assert await transport.request_json("POST", SHADOW_URL) == {"ok": 1}


async def test_without_a_session_it_creates_one_and_closes_it(
    mock: aioresponses, session_spy: SessionSpy
) -> None:
    transport = Transport(None, request_timeout=10.0, connection_retries=1)
    mock.get(SHADOW_URL, payload={}, repeat=True)

    await transport.request_json("GET", SHADOW_URL)
    await transport.request_json("GET", SHADOW_URL)
    (own,) = session_spy.created
    await transport.close()

    assert own.closed


async def test_close_is_idempotent_and_needs_no_request(
    session_spy: SessionSpy,
) -> None:
    transport = Transport(None, request_timeout=10.0, connection_retries=1)

    await transport.close()
    await transport.close()

    assert session_spy.created == []


async def test_a_supplied_session_is_never_closed(
    mock: aioresponses, session: aiohttp.ClientSession, session_spy: SessionSpy
) -> None:
    transport = Transport(session, request_timeout=10.0, connection_retries=1)
    mock.get(SHADOW_URL, payload={})

    await transport.request_json("GET", SHADOW_URL)
    await transport.close()

    assert not session.closed
    assert session_spy.created == []


async def test_cancellation_propagates_and_is_not_retried(
    mock: aioresponses, transport: Transport
) -> None:
    started = asyncio.Event()

    async def hang(_url: URL, **_kwargs: object) -> None:
        started.set()
        await asyncio.Event().wait()

    mock.get(SHADOW_URL, callback=hang, repeat=True)
    task = asyncio.create_task(transport.request_json("GET", SHADOW_URL))
    await started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(sent(mock, "GET", SHADOW_URL)) == 1


APPSYNC_URL = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)
DOCUMENT = "query GetDevice($id: ID!) { getDevice(id: $id) { id } }"


async def test_graphql_posts_the_document_with_only_the_api_key(
    mock: aioresponses, transport: Transport
) -> None:
    mock.post(APPSYNC_URL, payload={"data": {"getDevice": {"id": "ABC123"}}})

    data = await transport.graphql(DOCUMENT, {"id": "ABC123"})

    assert data == {"getDevice": {"id": "ABC123"}}
    (kwargs,) = sent(mock, "POST", APPSYNC_URL)
    assert kwargs["headers"] == {
        "User-Agent": f"aiorinnai/{aiorinnai.__version__}",
        "x-api-key": "da2-dm2g4rqvjbaoxcpo4eccs3k5he",
    }
    assert kwargs["json"] == {"query": DOCUMENT, "variables": {"id": "ABC123"}}


async def test_graphql_errors_raise_an_api_error_with_the_clouds_message(
    mock: aioresponses, transport: Transport
) -> None:
    """AppSync answers HTTP 200 with an errors array, sometimes beside data."""
    mock.post(
        APPSYNC_URL,
        payload={
            "data": {"getDevice": None},
            "errors": [
                {"message": "Not Authorized to access getDevice", "errorType": "x"},
                {"message": "Second problem"},
            ],
        },
    )

    with pytest.raises(aiorinnai.RinnaiApiError) as caught:
        await transport.graphql(DOCUMENT, {"id": "ABC123"})

    assert str(caught.value) == (
        "Rinnai cloud returned GraphQL errors: "
        "Not Authorized to access getDevice; Second problem"
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"errors": "boom"},
        {"errors": [{"errorType": "Unknown"}], "data": {}},
        {"errors": ["boom"]},
        {"errors": {}, "data": {}},
        {"errors": "", "data": {}},
        {"errors": False, "data": {}},
    ],
    ids=["not-a-list", "no-message", "not-objects", "empty-object", "empty", "false"],
)
async def test_malformed_graphql_errors_still_raise(
    mock: aioresponses, transport: Transport, payload: dict[str, object]
) -> None:
    mock.post(APPSYNC_URL, payload=payload)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await transport.graphql(DOCUMENT, {})


@pytest.mark.parametrize(
    "payload",
    [{}, {"data": None}, {"data": []}, {"errors": [], "data": None}],
    ids=["missing", "null", "not-an-object", "no-errors-no-data"],
)
async def test_graphql_without_data_is_an_api_error(
    mock: aioresponses, transport: Transport, payload: dict[str, object]
) -> None:
    mock.post(APPSYNC_URL, payload=payload)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await transport.graphql(DOCUMENT, {})


async def test_a_rejected_api_key_is_not_an_authentication_error(
    mock: aioresponses, transport: Transport
) -> None:
    """Signing in again cannot fix a 401 to a request that sent no token."""
    mock.post(APPSYNC_URL, status=401)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await transport.graphql(DOCUMENT, {})


@pytest.mark.parametrize(
    "payload",
    [{"errors": [], "data": {"x": 1}}, {"errors": None, "data": {"x": 1}}],
    ids=["empty-list", "null"],
)
async def test_graphql_with_no_errors_returns_the_data(
    mock: aioresponses, transport: Transport, payload: dict[str, object]
) -> None:
    mock.post(APPSYNC_URL, payload=payload)

    assert await transport.graphql(DOCUMENT, {}) == {"x": 1}


class FakeTokens:
    """A `TokenSource` that hands out id-1, then id-2 after each refresh."""

    def __init__(self, refresh_error: Exception | None = None) -> None:
        self.refreshes = 0
        self.rejected: list[str] = []
        self._refresh_error = refresh_error

    async def id_token(self) -> str:
        return f"id-{self.refreshes + 1}"

    async def refresh_id_token(self, rejected: str) -> str:
        self.rejected.append(rejected)
        if self._refresh_error is not None:
            raise self._refresh_error
        self.refreshes += 1
        return await self.id_token()


def bearer(kwargs: dict[str, object]) -> object:
    headers = kwargs["headers"]
    assert isinstance(headers, dict)
    return headers.get("Authorization")


async def test_an_authorized_request_sends_the_id_token_as_bearer(
    mock: aioresponses, transport: Transport
) -> None:
    mock.get(SHADOW_URL, payload={})

    await transport.request_json("GET", SHADOW_URL, tokens=FakeTokens())

    (kwargs,) = sent(mock, "GET", SHADOW_URL)
    assert bearer(kwargs) == "Bearer id-1"


async def test_a_401_refreshes_once_and_retries_with_the_new_token(
    mock: aioresponses, transport: Transport
) -> None:
    tokens = FakeTokens()
    mock.get(SHADOW_URL, status=401)
    mock.get(SHADOW_URL, payload={"connected": True})

    result = await transport.request_json("GET", SHADOW_URL, tokens=tokens)

    assert result == {"connected": True}
    assert tokens.refreshes == 1
    assert tokens.rejected == ["id-1"]
    first, second = sent(mock, "GET", SHADOW_URL)
    assert (bearer(first), bearer(second)) == ("Bearer id-1", "Bearer id-2")


async def test_a_second_401_raises_the_authentication_error(
    mock: aioresponses, transport: Transport
) -> None:
    tokens = FakeTokens()
    mock.get(SHADOW_URL, status=401, repeat=True)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await transport.request_json("GET", SHADOW_URL, tokens=tokens)

    assert tokens.refreshes == 1
    assert len(sent(mock, "GET", SHADOW_URL)) == 2


async def test_a_403_does_not_refresh(mock: aioresponses, transport: Transport) -> None:
    tokens = FakeTokens()
    mock.get(SHADOW_URL, status=403, repeat=True)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await transport.request_json("GET", SHADOW_URL, tokens=tokens)

    assert tokens.refreshes == 0
    assert len(sent(mock, "GET", SHADOW_URL)) == 1


async def test_a_failed_refresh_raises_its_own_error(
    mock: aioresponses, transport: Transport
) -> None:
    revoked = aiorinnai.RinnaiInvalidCredentialsError("Refresh token revoked")
    mock.get(SHADOW_URL, status=401)

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError) as caught:
        await transport.request_json(
            "GET", SHADOW_URL, tokens=FakeTokens(refresh_error=revoked)
        )

    assert caught.value is revoked
    assert len(sent(mock, "GET", SHADOW_URL)) == 1


async def test_no_token_appears_in_the_error_or_the_log(
    mock: aioresponses, transport: Transport, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    mock.get(SHADOW_URL, status=401, repeat=True)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError) as caught:
        await transport.request_json("GET", SHADOW_URL, tokens=FakeTokens())

    assert caplog.records
    for text in (caplog.text, str(caught.value), repr(caught.value)):
        assert "id-1" not in text
        assert "id-2" not in text
    assert caught.value.__cause__ is None


COGNITO_URL = "https://cognito-idp.us-east-1.amazonaws.com/"


def teapot_for_400(status: int, body: bytes) -> aiorinnai.RinnaiError | None:
    """An error-body hook that maps only a 400 whose body says "teapot"."""
    if status == 400 and body == b"teapot":
        return aiorinnai.RinnaiAccountNotFoundError("mapped from the body")
    return None


async def test_the_error_hook_maps_an_error_body(
    mock: aioresponses, transport: Transport
) -> None:
    mock.post(COGNITO_URL, status=400, body=b"teapot")

    with pytest.raises(aiorinnai.RinnaiAccountNotFoundError):
        await transport.request_json("POST", COGNITO_URL, error_body=teapot_for_400)


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (400, b"other", aiorinnai.RinnaiApiError),
        (500, b"teapot", aiorinnai.RinnaiConnectionError),
    ],
)
async def test_the_status_decides_when_the_error_hook_declines(
    mock: aioresponses,
    transport: Transport,
    status: int,
    body: bytes,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.post(COGNITO_URL, status=status, body=body)

    with pytest.raises(error) as caught:
        await transport.request_json("POST", COGNITO_URL, error_body=teapot_for_400)

    assert type(caught.value) is error


async def test_the_error_hook_is_not_asked_about_a_success(
    mock: aioresponses, transport: Transport
) -> None:
    mock.post(COGNITO_URL, status=200, body=b'{"ok": true}')

    def never(status: int, body: bytes) -> aiorinnai.RinnaiError | None:
        raise AssertionError((status, body))

    assert await transport.request_json("POST", COGNITO_URL, error_body=never) == {
        "ok": True
    }
