"""Token refresh and the request path, through RinnaiClient's reads (seam 1).

Slices 2 and 3 tested these on the transport and on Auth, as no public method
sent a request yet (spec 0001, slice 4: stories 6, 8, 9, 12, 17, 91-95, 97
and 99). Only the network is faked.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING

import aiohttp
import pytest
from yarl import URL

import aiorinnai
from tests.fixtures import fixture
from tests.responses import slow
from tests.tokens import (
    CURRENT_CLIENT_ID,
    LEGACY_CLIENT_ID,
    SECRET_HASH_ACCOUNT_ID,
    claims,
    jwt,
    refreshed,
    saved_tokens,
)

if TYPE_CHECKING:
    from aioresponses import aioresponses

    from aiorinnai import Tokens
    from tests.conftest import SessionSpy

APPSYNC = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)
COGNITO = "https://cognito-idp.us-east-1.amazonaws.com/"
HEATER_ID = "ABC1234567"
STATUS_URL = f"https://prod.iotapi-rinnai.us/old/shadow/serial/{HEATER_ID}"


def refreshes(mock: aioresponses) -> list[object]:
    """Return the body of each Cognito refresh, in order."""
    calls = mock.requests.get(("POST", URL(COGNITO)), [])
    return [call.kwargs["json"] for call in calls]


def bearers(mock: aioresponses) -> list[str]:
    """Return the ID token each Module read carried."""
    calls = mock.requests.get(("GET", URL(STATUS_URL)), [])
    return [
        call.kwargs["headers"]["Authorization"].removeprefix("Bearer ")
        for call in calls
    ]


def name_of(token: str) -> object:
    """The test-only ``name`` claim that tells tokens apart."""
    return claims(token)["name"]


# Signing in and staying signed in.


async def test_a_read_refreshes_tokens_that_are_about_to_expire(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    reported: list[Tokens] = []
    client = aiorinnai.RinnaiClient(
        session=session,
        tokens=saved_tokens(expires_in=120),
        on_tokens_updated=reported.append,
    )

    await client.get_account()

    assert refreshes(mock) == [
        {
            "AuthFlow": "REFRESH_TOKEN_AUTH",
            "ClientId": CURRENT_CLIENT_ID,
            "AuthParameters": {
                "REFRESH_TOKEN": "refresh-saved",
                "SECRET_HASH": SECRET_HASH_ACCOUNT_ID,
            },
        }
    ]
    assert [name_of(tokens["id_token"]) for tokens in reported] == ["refreshed"]
    assert client.tokens == reported[0]


async def test_a_fresh_token_is_not_refreshed(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))

    await aiorinnai.RinnaiClient(session=session, tokens=saved_tokens()).get_account()

    assert refreshes(mock) == []


async def test_concurrent_reads_share_one_refresh(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, callback=slow(refreshed()), repeat=True)
    mock.post(APPSYNC, payload=fixture("GetDevice"), repeat=True)
    mock.get(STATUS_URL, payload=fixture("shadow_serial"), repeat=True)
    reported: list[Tokens] = []
    client = aiorinnai.RinnaiClient(
        session=session,
        tokens=saved_tokens(expires_in=0),
        on_tokens_updated=reported.append,
    )

    async with asyncio.TaskGroup() as group:
        for _ in range(5):
            group.create_task(client.get_water_heater(HEATER_ID))

    assert len(refreshes(mock)) == 1
    assert len(reported) == 1
    assert {name_of(token) for token in bearers(mock)} == {"refreshed"}


async def test_old_client_tokens_refresh_through_the_old_client(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    client = aiorinnai.RinnaiClient(
        session=session, tokens=saved_tokens(expires_in=0, client_id=LEGACY_CLIENT_ID)
    )

    await client.get_account()

    assert refreshes(mock) == [
        {
            "AuthFlow": "REFRESH_TOKEN_AUTH",
            "ClientId": LEGACY_CLIENT_ID,
            "AuthParameters": {"REFRESH_TOKEN": "refresh-saved"},
        }
    ]
    assert client.tokens is not None
    assert client.tokens["client_id"] == LEGACY_CLIENT_ID


async def test_tokens_saved_by_0_5_1_refresh_before_the_first_read(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    client = aiorinnai.RinnaiClient(
        session=session,
        tokens={
            "id_token": "",
            "access_token": "old-access",
            "refresh_token": "old-refresh",
            "expires_at": 0,
            "username": "someone@example.com",
            "client_id": LEGACY_CLIENT_ID,
        },
    )

    account = await client.get_account()

    assert account.email == "someone@example.com"
    assert len(refreshes(mock)) == 1


async def test_a_revoked_refresh_token_raises_the_invalid_credentials_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )
    client = aiorinnai.RinnaiClient(session=session, tokens=saved_tokens(expires_in=0))

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await client.get_water_heaters()

    assert mock.requests.get(("POST", URL(APPSYNC))) is None


async def test_a_read_without_tokens_needs_sign_in(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await aiorinnai.RinnaiClient(session=session).get_account()

    assert mock.requests == {}


async def test_an_id_token_without_an_email_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    tokens = saved_tokens()
    tokens["id_token"] = jwt(exp=tokens["expires_at"], sub="someone")
    client = aiorinnai.RinnaiClient(session=session, tokens=tokens)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client.get_account()

    assert mock.requests == {}


async def test_a_401_refreshes_once_and_retries_with_the_new_token(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    tokens = saved_tokens()
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, status=401)
    mock.post(COGNITO, payload=refreshed())
    mock.get(STATUS_URL, payload=fixture("shadow_serial"))
    reported: list[Tokens] = []
    client = aiorinnai.RinnaiClient(
        session=session, tokens=tokens, on_tokens_updated=reported.append
    )

    heater = await client.get_water_heater(HEATER_ID)

    assert heater.module.online
    first, second = bearers(mock)
    assert first == tokens["id_token"]
    assert name_of(second) == "refreshed"
    assert len(reported) == 1


async def test_a_second_401_means_offline_as_in_the_app(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, status=401, repeat=True)
    mock.post(COGNITO, payload=refreshed())
    client = aiorinnai.RinnaiClient(session=session, tokens=saved_tokens())

    heater = await client.get_water_heater(HEATER_ID)

    assert not heater.module.online
    assert len(bearers(mock)) == 2
    assert len(refreshes(mock)) == 1


async def test_no_secret_reaches_the_log_or_an_error_on_a_read(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    tokens = saved_tokens()
    mock.post(APPSYNC, payload=fixture("GetDevice"), repeat=True)
    mock.get(STATUS_URL, status=401, repeat=True)
    mock.post(COGNITO, payload=refreshed(refresh_token=True))
    client = aiorinnai.RinnaiClient(session=session, tokens=tokens)
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )

    await client.get_water_heater(HEATER_ID)  # 401, refresh, 401: offline
    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError) as rejected:
        await client.get_water_heater(HEATER_ID)  # 401, refresh revoked

    current = client.tokens
    assert current is not None
    secrets = {
        tokens["id_token"],
        tokens["access_token"],
        tokens["refresh_token"],
        current["id_token"],
        current["access_token"],
        current["refresh_token"],
        SECRET_HASH_ACCOUNT_ID,
    }
    texts = [caplog.text, repr(client)]
    chain: BaseException | None = rejected.value
    while chain is not None:
        texts += [str(chain), repr(chain)]
        chain = chain.__cause__ or chain.__context__
    for text in texts:
        for secret in secrets:
            assert secret not in text


# The request path.


async def test_every_read_carries_the_clients_own_timeout(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, payload=fixture("shadow_serial"))
    client = aiorinnai.RinnaiClient(
        session=session, tokens=saved_tokens(), request_timeout=4.5
    )

    await client.get_water_heater(HEATER_ID)

    sent = [call for calls in mock.requests.values() for call in calls]
    assert len(sent) == 2
    for call in sent:
        assert call.kwargs["timeout"] == aiohttp.ClientTimeout(total=4.5)


@pytest.mark.parametrize(
    "failure",
    [TimeoutError(), aiohttp.ClientConnectionError()],
    ids=["timeout", "connection refused"],
)
async def test_a_failed_connection_is_retried_once(
    mock: aioresponses, session: aiohttp.ClientSession, failure: Exception
) -> None:
    mock.post(APPSYNC, exception=failure)
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))

    account = await aiorinnai.RinnaiClient(
        session=session, tokens=saved_tokens()
    ).get_account()

    assert account.email == "someone@example.com"
    assert len(mock.requests[("POST", URL(APPSYNC))]) == 2


async def test_a_module_read_that_fails_to_connect_is_retried_once(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, exception=aiohttp.ClientConnectionError())
    mock.get(STATUS_URL, payload=fixture("shadow_serial"))

    heater = await aiorinnai.RinnaiClient(
        session=session, tokens=saved_tokens()
    ).get_water_heater(HEATER_ID)

    assert heater.module.online
    assert len(bearers(mock)) == 2


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError(),
        aiohttp.ClientConnectorDNSError(
            aiohttp.client_reqrep.ConnectionKey(
                host="example.invalid",
                port=443,
                is_ssl=True,
                ssl=True,
                proxy=None,
                proxy_auth=None,
                proxy_headers_hash=None,
            ),
            OSError("Name or service not known"),
        ),
        aiohttp.ClientConnectionError(),
    ],
    ids=["timeout", "dns", "refused"],
)
async def test_a_connection_that_keeps_failing_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, failure: Exception
) -> None:
    mock.post(APPSYNC, exception=failure, repeat=True)
    client = aiorinnai.RinnaiClient(
        session=session, tokens=saved_tokens(), connection_retries=2
    )

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client.get_account()

    assert len(mock.requests[("POST", URL(APPSYNC))]) == 3


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (502, aiorinnai.RinnaiConnectionError),
        (429, aiorinnai.RinnaiRateLimitError),
        (400, aiorinnai.RinnaiApiError),
        (401, aiorinnai.RinnaiApiError),  # AppSync takes no token: no reauth
    ],
)
async def test_an_error_status_raises_by_category_and_is_not_retried(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.post(APPSYNC, status=status, repeat=True)

    with pytest.raises(error) as raised:
        await aiorinnai.RinnaiClient(
            session=session, tokens=saved_tokens()
        ).get_account()

    assert not isinstance(raised.value, aiorinnai.RinnaiAuthenticationError)
    assert len(mock.requests[("POST", URL(APPSYNC))]) == 1


@pytest.mark.parametrize(
    "body", ["<html>Bad gateway</html>", "[]", '{"data": {"getDevice": ']
)
async def test_a_malformed_body_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, body: str
) -> None:
    mock.post(APPSYNC, body=body)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await aiorinnai.RinnaiClient(
            session=session, tokens=saved_tokens()
        ).get_water_heater(HEATER_ID)


async def test_without_a_session_the_client_makes_its_own_and_closes_it(
    mock: aioresponses, session_spy: SessionSpy
) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))

    async with aiorinnai.RinnaiClient(tokens=saved_tokens()) as client:
        await client.get_account()
        (own,) = session_spy.created
        assert not own.closed

    assert own.closed


async def test_a_supplied_session_survives_a_read(
    mock: aioresponses, session: aiohttp.ClientSession, session_spy: SessionSpy
) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))

    async with aiorinnai.RinnaiClient(session=session, tokens=saved_tokens()) as client:
        await client.get_account()

    assert not session.closed
    assert session_spy.created == []
