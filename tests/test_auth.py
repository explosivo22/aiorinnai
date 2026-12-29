"""The auth module, tested directly (spec 0001, Testing Decisions seam 2).

Sign-in is tested through `RinnaiClient` in tests/test_client_auth.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING

import pytest
from aioresponses import CallbackResult
from hypothesis import given
from hypothesis import strategies as st
from yarl import URL

import aiorinnai
from aiorinnai.auth import Auth, _cognito_error, _jwt_claims, parse_tokens
from aiorinnai.transport import Transport
from tests.tokens import (
    ACCOUNT_ID,
    CURRENT_CLIENT_ID,
    LEGACY_CLIENT_ID,
    id_token,
    jwt,
    saved_tokens,
)

if TYPE_CHECKING:
    import aiohttp
    from aioresponses import aioresponses

    from aiorinnai import Tokens
    from aiorinnai.transport import JSONObject


def test_jwt_claims_reads_the_payload() -> None:
    assert _jwt_claims(jwt(exp=1_800_000_000, sub="abc")) == {
        "exp": 1_800_000_000,
        "sub": "abc",
    }


@pytest.mark.parametrize(
    "token",
    [
        "",
        "only-one-part",
        "a.b",
        "a.!!!.c",
        "a.bm90IGpzb24.c",  # "not json"
        "a.WzFd.c",  # "[1]": JSON, but not an object
    ],
)
def test_a_malformed_jwt_is_an_api_error(token: str) -> None:
    with pytest.raises(aiorinnai.RinnaiApiError):
        _jwt_claims(token)


def cognito_body(code: str, message: str = "Some message") -> bytes:
    return json.dumps({"__type": code, "message": message}).encode()


@pytest.mark.parametrize(
    ("code", "error"),
    [
        ("NotAuthorizedException", aiorinnai.RinnaiInvalidCredentialsError),
        ("UserNotFoundException", aiorinnai.RinnaiAccountNotFoundError),
        ("UserNotConfirmedException", aiorinnai.RinnaiAccountNotConfirmedError),
        ("PasswordResetRequiredException", aiorinnai.RinnaiPasswordResetRequiredError),
        ("TooManyRequestsException", aiorinnai.RinnaiRateLimitError),
        ("LimitExceededException", aiorinnai.RinnaiRateLimitError),
        ("TooManyFailedAttemptsException", aiorinnai.RinnaiRateLimitError),
        ("InvalidParameterException", aiorinnai.RinnaiApiError),
        ("ResourceNotFoundException", aiorinnai.RinnaiApiError),
    ],
)
def test_each_cognito_code_maps_to_its_error(
    code: str, error: type[aiorinnai.RinnaiError]
) -> None:
    mapped = _cognito_error(400, cognito_body(code))

    assert type(mapped) is error
    assert code in str(mapped)


def test_too_many_password_attempts_is_throttling_not_a_wrong_password() -> None:
    """Cognito reports it as NotAuthorizedException; the app tells it by its text."""
    mapped = _cognito_error(
        400, cognito_body("NotAuthorizedException", "Password attempts exceeded")
    )

    assert type(mapped) is aiorinnai.RinnaiRateLimitError


def test_a_namespaced_code_maps_like_the_bare_code() -> None:
    mapped = _cognito_error(
        400, cognito_body("com.amazonaws.cognito#UserNotFoundException")
    )

    assert type(mapped) is aiorinnai.RinnaiAccountNotFoundError


def test_cognitos_message_stays_out_of_the_error() -> None:
    mapped = _cognito_error(
        400, cognito_body("InvalidParameterException", "someone@example.com is bad")
    )

    assert "someone@example.com" not in str(mapped)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (500, cognito_body("InternalErrorException")),
        (400, b"not json"),
        (400, b"[]"),
        (400, b"{}"),
        (400, b'{"__type": 7}'),
    ],
)
def test_other_error_responses_fall_back_to_the_status(
    status: int, body: bytes
) -> None:
    assert _cognito_error(status, body) is None


@given(st.text())
def test_every_cognito_code_maps_to_a_library_error(code: str) -> None:
    """Invariant: any code in a 400 body maps to a RinnaiError; none is dropped."""
    assert isinstance(_cognito_error(400, cognito_body(code)), aiorinnai.RinnaiError)


def test_parse_tokens_returns_valid_saved_tokens() -> None:
    tokens = saved_tokens()

    assert parse_tokens(dict(tokens)) == tokens


def test_parse_tokens_reads_the_expiry_from_the_id_token() -> None:
    tokens = saved_tokens()

    parsed = parse_tokens({**tokens, "expires_at": 0})

    assert parsed["expires_at"] == _jwt_claims(tokens["id_token"])["exp"]


@pytest.mark.parametrize("token", ["not-a-jwt", jwt(sub="no-exp"), jwt(exp="soon")])
def test_parse_tokens_refuses_an_id_token_that_is_not_a_cognito_jwt(
    token: str,
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        parse_tokens({**saved_tokens(), "id_token": token})


def test_parse_tokens_accepts_the_old_app_client() -> None:
    tokens = saved_tokens(client_id=LEGACY_CLIENT_ID)

    assert parse_tokens(dict(tokens)) == tokens


@pytest.mark.parametrize(
    "change",
    [
        {"client_id": "someotherclient"},
        {"id_token": 1},
        {"expires_at": "soon"},
        {"expires_at": True},
        {"refresh_token": ""},
        {"username": ""},
    ],
)
def test_parse_tokens_refuses_bad_values(change: dict[str, object]) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        parse_tokens({**saved_tokens(), **change})


@pytest.mark.parametrize("missing", sorted(saved_tokens()))
def test_parse_tokens_refuses_a_missing_key(missing: str) -> None:
    value: dict[str, object] = dict(saved_tokens())
    del value[missing]

    with pytest.raises(aiorinnai.RinnaiValidationError):
        parse_tokens(value)


def test_parse_tokens_never_shows_a_token_in_its_error() -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError) as caught:
        parse_tokens({**saved_tokens(), "client_id": "x"})

    assert saved_tokens()["refresh_token"] not in str(caught.value)


# Refresh, driven through Auth and the real Transport with only HTTP faked.
# The public client has no authorized request until the reads land (slice 4),
# so these are the refresh tests until then.

COGNITO = "https://cognito-idp.us-east-1.amazonaws.com/"
SHADOW = "https://prod.iotapi-rinnai.us/old/shadow/serial/ABC123"
SECRET_HASH_ACCOUNT_ID = "6MF99IS9H0sagtzfcVDKJFNGK8KrkjkVA+v/XG4yuNs="  # noqa: S105  # a known answer


def make_auth(
    session: aiohttp.ClientSession,
    tokens: Tokens | None,
    reported: list[Tokens] | None = None,
) -> tuple[Auth, Transport]:
    transport = Transport(session, request_timeout=10.0, connection_retries=1)
    auth = Auth(
        transport,
        tokens=tokens,
        on_tokens_updated=None if reported is None else reported.append,
        random_bytes=None,
    )
    return auth, transport


def refreshed(*, name: str = "refreshed", refresh_token: bool = False) -> JSONObject:
    result: JSONObject = {
        "IdToken": id_token(name=name),
        "AccessToken": f"access-{name}",
    }
    if refresh_token:
        result["RefreshToken"] = f"refresh-{name}"
    return {"AuthenticationResult": result}


def refresh_bodies(mock: aioresponses) -> list[object]:
    calls = mock.requests.get(("POST", URL(COGNITO)), [])
    for call in calls:
        assert call.kwargs["headers"]["X-Amz-Target"] == (
            "AWSCognitoIdentityProviderService.InitiateAuth"
        )
    return [call.kwargs["json"] for call in calls]


async def test_a_fresh_id_token_is_used_as_it_is(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    tokens = saved_tokens(expires_in=3600)
    auth, _ = make_auth(session, tokens)

    assert await auth.id_token() == tokens["id_token"]
    assert refresh_bodies(mock) == []


@pytest.mark.parametrize("expires_in", [299, 0, -3600])
async def test_an_id_token_within_five_minutes_of_expiry_is_refreshed_first(
    mock: aioresponses, session: aiohttp.ClientSession, expires_in: int
) -> None:
    mock.post(COGNITO, payload=refreshed())
    auth, _ = make_auth(session, saved_tokens(expires_in=expires_in))

    token = await auth.id_token()

    assert _jwt_claims(token)["name"] == "refreshed"
    assert refresh_bodies(mock) == [
        {
            "AuthFlow": "REFRESH_TOKEN_AUTH",
            "ClientId": CURRENT_CLIENT_ID,
            "AuthParameters": {
                "REFRESH_TOKEN": "refresh-saved",
                "SECRET_HASH": SECRET_HASH_ACCOUNT_ID,
            },
        }
    ]


async def test_old_client_tokens_refresh_through_the_old_client(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    auth, _ = make_auth(session, saved_tokens(expires_in=0, client_id=LEGACY_CLIENT_ID))

    await auth.id_token()

    assert refresh_bodies(mock) == [
        {
            "AuthFlow": "REFRESH_TOKEN_AUTH",
            "ClientId": LEGACY_CLIENT_ID,
            "AuthParameters": {"REFRESH_TOKEN": "refresh-saved"},
        }
    ]
    assert auth.tokens is not None
    assert auth.tokens["client_id"] == LEGACY_CLIENT_ID


async def test_tokens_saved_by_0_5_1_refresh_on_first_use(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    restored = parse_tokens(
        {
            "id_token": "",
            "access_token": "old-access",
            "refresh_token": "old-refresh",
            "expires_at": 0,
            "username": "someone@example.com",
            "client_id": LEGACY_CLIENT_ID,
        }
    )
    auth, _ = make_auth(session, restored)

    assert _jwt_claims(await auth.id_token())["name"] == "refreshed"
    assert auth.account_id == ACCOUNT_ID


async def test_a_refresh_keeps_the_refresh_token_when_none_comes_back(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    auth, _ = make_auth(session, saved_tokens(expires_in=0))

    await auth.id_token()

    assert auth.tokens is not None
    assert auth.tokens["refresh_token"] == "refresh-saved"  # noqa: S105  # a test value
    assert auth.tokens["access_token"] == "access-refreshed"  # noqa: S105


async def test_a_refresh_takes_a_new_refresh_token(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed(refresh_token=True))
    auth, _ = make_auth(session, saved_tokens(expires_in=0))

    await auth.id_token()

    assert auth.tokens is not None
    assert auth.tokens["refresh_token"] == "refresh-refreshed"  # noqa: S105  # a test value


async def test_a_refresh_reports_the_new_tokens_once(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    reported: list[Tokens] = []
    auth, _ = make_auth(session, saved_tokens(expires_in=0), reported)

    await auth.id_token()
    await auth.id_token()

    assert reported == [auth.tokens]


@pytest.mark.usefixtures("mock")
async def test_restored_tokens_are_not_reported(
    session: aiohttp.ClientSession,
) -> None:
    reported: list[Tokens] = []
    auth, _ = make_auth(session, saved_tokens(), reported)

    await auth.id_token()

    assert reported == []


async def test_concurrent_requests_share_one_refresh(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    async def slow_cognito(_url: URL, **_kwargs: object) -> CallbackResult:
        await asyncio.sleep(0.01)  # every task reaches the lock meanwhile
        return CallbackResult(payload=refreshed())

    mock.post(COGNITO, callback=slow_cognito, repeat=True)
    reported: list[Tokens] = []
    auth, _ = make_auth(session, saved_tokens(expires_in=0), reported)

    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(auth.id_token()) for _ in range(5)]

    assert len({task.result() for task in tasks}) == 1
    assert len(refresh_bodies(mock)) == 1
    assert len(reported) == 1


async def test_a_revoked_refresh_token_raises_the_invalid_credentials_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )
    tokens = saved_tokens(expires_in=0)
    auth, _ = make_auth(session, tokens)

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await auth.id_token()

    assert auth.tokens == tokens


async def test_a_refresh_outage_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, status=503, repeat=True)
    auth, _ = make_auth(session, saved_tokens(expires_in=0))

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await auth.id_token()


async def test_a_refresh_without_tokens_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload={"AuthenticationResult": {"AccessToken": "a"}})
    auth, _ = make_auth(session, saved_tokens(expires_in=0))

    with pytest.raises(aiorinnai.RinnaiApiError):
        await auth.id_token()


async def test_without_tokens_a_request_needs_sign_in(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    auth, transport = make_auth(session, None)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await transport.request_json("GET", SHADOW, tokens=auth)

    assert mock.requests == {}


async def test_a_401_refreshes_and_retries_with_the_new_token(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    tokens = saved_tokens()
    mock.get(SHADOW, status=401)
    mock.post(COGNITO, payload=refreshed())
    mock.get(SHADOW, payload={"connected": True})
    reported: list[Tokens] = []
    auth, transport = make_auth(session, tokens, reported)

    assert await transport.request_json("GET", SHADOW, tokens=auth) == {
        "connected": True
    }

    first, second = (
        call.kwargs["headers"] for call in mock.requests[("GET", URL(SHADOW))]
    )
    assert first["Authorization"] == f"Bearer {tokens['id_token']}"
    assert _jwt_claims(second["Authorization"].removeprefix("Bearer "))["name"] == (
        "refreshed"
    )
    assert len(reported) == 1


async def test_a_token_refreshed_by_another_request_is_not_refreshed_again(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed())
    auth, _ = make_auth(session, saved_tokens())
    stale = await auth.id_token()

    current = await auth.refresh_id_token(stale)
    again = await auth.refresh_id_token(stale)

    assert current == again != stale
    assert len(refresh_bodies(mock)) == 1


async def test_tokens_are_reported_in_the_order_they_were_issued(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=refreshed(name="first"))
    mock.post(COGNITO, payload=refreshed(name="second"))
    saved: list[object] = []

    async def slow_save(tokens: Tokens) -> None:
        name = _jwt_claims(tokens["id_token"])["name"]
        if name == "first":
            await asyncio.sleep(0.02)  # the second refresh happens meanwhile
        saved.append(name)

    auth = Auth(
        Transport(session, request_timeout=10.0, connection_retries=1),
        tokens=saved_tokens(expires_in=0),
        on_tokens_updated=slow_save,
        random_bytes=None,
    )

    async def rejected_after_first_refresh() -> None:
        await asyncio.sleep(0.01)
        current = auth.tokens
        assert current is not None
        await auth.refresh_id_token(current["id_token"])

    async with asyncio.TaskGroup() as group:
        group.create_task(auth.id_token())
        group.create_task(rejected_after_first_refresh())

    assert saved == ["first", "second"]


async def test_no_secret_reaches_the_log_or_an_error_on_refresh(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    tokens = saved_tokens()
    mock.get(SHADOW, status=401)
    mock.post(COGNITO, payload=refreshed())
    mock.get(SHADOW, status=401)
    auth, transport = make_auth(session, tokens)
    with pytest.raises(aiorinnai.RinnaiAuthenticationError) as rejected:
        await transport.request_json("GET", SHADOW, tokens=auth)
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )
    current = auth.tokens
    assert current is not None
    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError) as revoked:
        await auth.refresh_id_token(current["id_token"])

    secrets = (
        tokens["id_token"],
        tokens["refresh_token"],
        current["id_token"],
        current["access_token"],
        SECRET_HASH_ACCOUNT_ID,
    )
    texts = [caplog.text]
    for error in (rejected.value, revoked.value):
        chain: BaseException | None = error
        while chain is not None:
            texts += [str(chain), repr(chain)]
            chain = chain.__cause__ or chain.__context__
    for text in texts:
        for secret in secrets:
            assert secret not in text
