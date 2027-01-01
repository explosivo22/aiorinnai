"""Signing in through RinnaiClient (spec 0001, Testing Decisions seam 1).

Only the network is faked. Cognito's answers are shaped as its API documents
them; the SRP values are the known answers of tests/test_srp.py.
"""

from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING

import pytest
from yarl import URL

import aiorinnai
from aiorinnai.srp import SrpSession
from tests.test_srp import (
    A_HEX,
    B_HEX,
    RANDOM,
    SALT,
    SECRET_BLOCK,
    USER_ID,
    fixed_random,
)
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

    from aiorinnai.transport import JSONObject

COGNITO = "https://cognito-idp.us-east-1.amazonaws.com/"
# Typed as a user might; the app trims and lowercases it (LoginViewModel).
EMAIL = " Someone@Example.com "
USERNAME = "someone@example.com"
# One the app accepts: 8 to 30 of inputFilter's characters, with a digit.
PASSWORD = "Rinnai-pass1"  # noqa: S105  # a test value, not a credential
SECRET_HASH_EMAIL = "3FLhxCLwYyeFpReB2z2YvQgTF72exN14qdGwBBIwTY4="  # noqa: S105  # known answer, over USERNAME
SECRET_HASH_USER_ID = "6MF99IS9H0sagtzfcVDKJFNGK8KrkjkVA+v/XG4yuNs="  # noqa: S105  # known answer
SIGNED_IN_ID_TOKEN = id_token(name="signed-in")

CHALLENGE: JSONObject = {
    "ChallengeName": "PASSWORD_VERIFIER",
    "ChallengeParameters": {
        "USERNAME": USER_ID,
        "USER_ID_FOR_SRP": USER_ID,
        "SALT": SALT,
        "SRP_B": B_HEX,
        "SECRET_BLOCK": SECRET_BLOCK,
    },
}
SIGNED_IN: JSONObject = {
    "AuthenticationResult": {
        "IdToken": SIGNED_IN_ID_TOKEN,
        "AccessToken": "access-signed-in",
        "RefreshToken": "refresh-signed-in",
        "ExpiresIn": 3600,
        "TokenType": "Bearer",
    },
    "ChallengeParameters": {},
}


def client(session: aiohttp.ClientSession, **options: object) -> aiorinnai.RinnaiClient:
    return aiorinnai.RinnaiClient(
        session=session,
        random_bytes=fixed_random,
        **options,  # type: ignore[arg-type]  # each test passes valid options
    )


def cognito_calls(mock: aioresponses) -> list[tuple[str, dict[str, object]]]:
    """Return each Cognito call as (action, JSON body), in order."""
    calls = []
    for call in mock.requests.get(("POST", URL(COGNITO)), []):
        headers = call.kwargs["headers"]
        assert headers["Content-Type"] == "application/x-amz-json-1.1"
        target = headers["X-Amz-Target"]
        assert target.startswith("AWSCognitoIdentityProviderService.")
        calls.append((target.rsplit(".", 1)[1], call.kwargs["json"]))
    return calls


def cognito_refuses(mock: aioresponses, code: str) -> None:
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": code, "message": "Refused"}),
        content_type="application/x-amz-json-1.1",
    )


def challenge_then(mock: aioresponses, result: JSONObject) -> None:
    mock.post(COGNITO, payload=CHALLENGE)
    mock.post(COGNITO, payload=result)


async def test_sign_in_sends_the_apps_srp_exchange(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)

    # The app trims the password too (LoginFragment), and signs with that.
    await client(session).sign_in(EMAIL, f" {PASSWORD} ")

    (initiate, initiate_body), (respond, respond_body) = cognito_calls(mock)
    assert (initiate, respond) == ("InitiateAuth", "RespondToAuthChallenge")
    assert initiate_body == {
        "AuthFlow": "USER_SRP_AUTH",
        "ClientId": CURRENT_CLIENT_ID,
        "AuthParameters": {
            "USERNAME": USERNAME,
            "SRP_A": A_HEX,
            "SECRET_HASH": SECRET_HASH_EMAIL,
        },
    }
    assert isinstance(respond_body, dict)
    responses = respond_body["ChallengeResponses"]
    assert isinstance(responses, dict)
    sent_at = responses["TIMESTAMP"]
    assert re.fullmatch(r"\w{3} \w{3} \d{1,2} \d\d:\d\d:\d\d UTC \d{4}", sent_at)
    assert respond_body == {
        "ChallengeName": "PASSWORD_VERIFIER",
        "ClientId": CURRENT_CLIENT_ID,
        "ChallengeResponses": {
            "USERNAME": USER_ID,
            "PASSWORD_CLAIM_SECRET_BLOCK": SECRET_BLOCK,
            "PASSWORD_CLAIM_SIGNATURE": SrpSession(
                "OcwpRQbMM", random_bytes=lambda _: RANDOM
            ).signature(
                user_id=USER_ID,
                password=PASSWORD,
                salt_hex=SALT,
                b_hex=B_HEX,
                secret_block=SECRET_BLOCK,
                timestamp=sent_at,
            ),
            "TIMESTAMP": sent_at,
            "SECRET_HASH": SECRET_HASH_USER_ID,
        },
    }


async def test_sign_in_passes_cognitos_session_back(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload={**CHALLENGE, "Session": "opaque-session"})
    mock.post(COGNITO, payload=SIGNED_IN)

    await client(session).sign_in(EMAIL, PASSWORD)

    _, (_, respond_body) = cognito_calls(mock)
    assert isinstance(respond_body, dict)
    assert respond_body["Session"] == "opaque-session"


async def test_sign_in_keeps_the_tokens(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    rinnai = client(session)

    await rinnai.sign_in(EMAIL, PASSWORD)

    tokens = rinnai.tokens
    assert tokens is not None
    assert tokens == {
        "id_token": SIGNED_IN_ID_TOKEN,
        "access_token": "access-signed-in",
        "refresh_token": "refresh-signed-in",
        "expires_at": tokens["expires_at"],
        "username": USER_ID,
        "client_id": CURRENT_CLIENT_ID,
    }
    assert json.loads(json.dumps(tokens)) == tokens


async def test_the_tokens_expire_when_the_id_token_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    token = jwt(exp=1_900_000_000)
    challenge_then(mock, with_id_token(token))
    rinnai = client(session)

    await rinnai.sign_in(EMAIL, PASSWORD)

    assert rinnai.tokens is not None
    assert rinnai.tokens["expires_at"] == 1_900_000_000


async def test_the_tokens_are_a_copy(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    rinnai = client(session)
    await rinnai.sign_in(EMAIL, PASSWORD)

    tokens = rinnai.tokens
    assert tokens is not None
    tokens["refresh_token"] = "changed"  # noqa: S105  # a test value

    assert rinnai.tokens is not None
    assert rinnai.tokens["refresh_token"] == "refresh-signed-in"  # noqa: S105


async def test_sign_in_reports_the_tokens(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    reported: list[aiorinnai.Tokens] = []
    rinnai = client(session, on_tokens_updated=reported.append)

    await rinnai.sign_in(EMAIL, PASSWORD)

    assert reported == [rinnai.tokens]


async def test_an_async_callback_is_awaited(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    reported: list[aiorinnai.Tokens] = []

    async def save(tokens: aiorinnai.Tokens) -> None:
        reported.append(tokens)

    await client(session, on_tokens_updated=save).sign_in(EMAIL, PASSWORD)

    assert len(reported) == 1


async def test_a_failing_callback_is_logged_and_sign_in_still_succeeds(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    challenge_then(mock, SIGNED_IN)

    def broken(tokens: aiorinnai.Tokens) -> None:
        raise OSError(tokens["client_id"])

    rinnai = client(session, on_tokens_updated=broken)
    await rinnai.sign_in(EMAIL, PASSWORD)

    assert rinnai.tokens is not None
    assert "on_tokens_updated" in caplog.text


async def test_the_account_id_is_the_id_tokens_subject(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    rinnai = client(session)

    await rinnai.sign_in(EMAIL, PASSWORD)

    assert rinnai.account_id == ACCOUNT_ID


def test_the_account_id_needs_tokens() -> None:
    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        _ = aiorinnai.RinnaiClient().account_id


def test_the_account_id_needs_an_id_token() -> None:
    restored = {**saved_tokens(), "id_token": "", "expires_at": 0}
    rinnai = aiorinnai.RinnaiClient(tokens=restored)  # type: ignore[arg-type]  # a 0.5.1 shape

    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        _ = rinnai.account_id


def test_an_id_token_without_a_subject_is_an_api_error() -> None:
    restored = {**saved_tokens(), "id_token": jwt(exp=2_000_000_000)}
    rinnai = aiorinnai.RinnaiClient(tokens=restored)  # type: ignore[arg-type]  # a test shape

    with pytest.raises(aiorinnai.RinnaiApiError):
        _ = rinnai.account_id


def test_a_client_starts_from_saved_tokens(session: aiohttp.ClientSession) -> None:
    tokens = saved_tokens()

    rinnai = aiorinnai.RinnaiClient(session=session, tokens=tokens)

    assert rinnai.tokens == tokens
    assert rinnai.account_id == ACCOUNT_ID


def test_saved_tokens_from_an_unknown_client_are_refused() -> None:
    tokens = {**saved_tokens(), "client_id": "someotherclient"}

    with pytest.raises(aiorinnai.RinnaiValidationError):
        aiorinnai.RinnaiClient(tokens=tokens)  # type: ignore[arg-type]  # proving it is refused


def test_a_client_without_tokens_has_none() -> None:
    assert aiorinnai.RinnaiClient().tokens is None


async def test_sign_in_moves_old_client_tokens_to_the_current_client(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, SIGNED_IN)
    rinnai = client(session, tokens=saved_tokens(client_id=LEGACY_CLIENT_ID))

    await rinnai.sign_in(EMAIL, PASSWORD)

    assert rinnai.tokens is not None
    assert rinnai.tokens["client_id"] == CURRENT_CLIENT_ID


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("", PASSWORD),
        ("someone", PASSWORD),
        (EMAIL, ""),
        (EMAIL, "Rinnai-pass"),  # no digit
        (EMAIL, "correct horse battery staple1"),  # inputFilter refuses a space
    ],
)
async def test_sign_in_refuses_credentials_the_app_refuses_before_sending(
    mock: aioresponses, session: aiohttp.ClientSession, email: str, password: str
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).sign_in(email, password)

    assert mock.requests == {}


@pytest.mark.parametrize(
    ("code", "error"),
    [
        ("UserNotFoundException", aiorinnai.RinnaiAccountNotFoundError),
        ("UserNotConfirmedException", aiorinnai.RinnaiAccountNotConfirmedError),
        ("PasswordResetRequiredException", aiorinnai.RinnaiPasswordResetRequiredError),
        ("TooManyRequestsException", aiorinnai.RinnaiRateLimitError),
        ("InvalidParameterException", aiorinnai.RinnaiApiError),
    ],
)
async def test_sign_in_raises_the_error_for_cognitos_code(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    code: str,
    error: type[aiorinnai.RinnaiError],
) -> None:
    cognito_refuses(mock, code)

    with pytest.raises(error) as caught:
        await client(session).sign_in(EMAIL, PASSWORD)

    assert type(caught.value) is error


async def test_a_wrong_password_raises_the_invalid_credentials_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload=CHALLENGE)
    cognito_refuses(mock, "NotAuthorizedException")
    rinnai = client(session)

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await rinnai.sign_in(EMAIL, "Wrong-pass1")

    assert rinnai.tokens is None


async def test_a_forced_new_password_raises_the_reset_required_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(
        mock, {"ChallengeName": "NEW_PASSWORD_REQUIRED", "Session": "opaque"}
    )

    with pytest.raises(aiorinnai.RinnaiPasswordResetRequiredError):
        await client(session).sign_in(EMAIL, PASSWORD)


async def test_an_unexpected_challenge_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    challenge_then(mock, {"ChallengeName": "SMS_MFA", "Session": "opaque"})

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).sign_in(EMAIL, PASSWORD)


async def test_an_outage_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, status=500, repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client(session).sign_in(EMAIL, PASSWORD)


def with_id_token(token: str) -> JSONObject:
    return {
        "AuthenticationResult": {
            "IdToken": token,
            "AccessToken": "a",
            "RefreshToken": "r",
        }
    }


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ({"ChallengeName": "SOMETHING_ELSE"}, None),
        ({"ChallengeName": "PASSWORD_VERIFIER"}, None),
        ({"ChallengeName": "PASSWORD_VERIFIER", "ChallengeParameters": {}}, None),
        (
            {
                **CHALLENGE,
                "ChallengeParameters": {
                    **CHALLENGE["ChallengeParameters"],
                    "USERNAME": 7,
                },
            },
            None,
        ),
        (
            {
                **CHALLENGE,
                "ChallengeParameters": {
                    **CHALLENGE["ChallengeParameters"],
                    "SRP_B": "0",
                },
            },
            None,
        ),
        (CHALLENGE, {}),
        (CHALLENGE, {"AuthenticationResult": {}}),
        (CHALLENGE, {"AuthenticationResult": {"IdToken": "x.e30.y"}}),
        (CHALLENGE, with_id_token("not-a-jwt")),
        (CHALLENGE, with_id_token(jwt(sub="no-exp"))),
        (CHALLENGE, with_id_token(jwt(exp=True))),
        (
            CHALLENGE,
            {
                "AuthenticationResult": {
                    "IdToken": SIGNED_IN_ID_TOKEN,
                    "AccessToken": "a",
                }
            },
        ),
    ],
)
async def test_a_response_the_library_cannot_use_raises_the_api_error(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    first: JSONObject,
    second: JSONObject | None,
) -> None:
    mock.post(COGNITO, payload=first)
    if second is not None:
        mock.post(COGNITO, payload=second)
    rinnai = client(session)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await rinnai.sign_in(EMAIL, PASSWORD)

    assert rinnai.tokens is None


@pytest.mark.parametrize(
    "missing", ["USERNAME", "USER_ID_FOR_SRP", "SALT", "SRP_B", "SECRET_BLOCK"]
)
async def test_a_challenge_without_a_parameter_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, missing: str
) -> None:
    parameters = dict(CHALLENGE["ChallengeParameters"])
    del parameters[missing]
    mock.post(COGNITO, payload={**CHALLENGE, "ChallengeParameters": parameters})

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).sign_in(EMAIL, PASSWORD)

    assert len(cognito_calls(mock)) == 1


async def test_no_secret_reaches_the_log_an_error_or_a_repr(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    challenge_then(mock, SIGNED_IN)
    rinnai = client(session)
    await rinnai.sign_in(EMAIL, PASSWORD)
    mock.post(COGNITO, payload=CHALLENGE)
    cognito_refuses(mock, "NotAuthorizedException")
    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError) as caught:
        await rinnai.sign_in(EMAIL, PASSWORD)

    secrets = (
        PASSWORD,
        SIGNED_IN_ID_TOKEN,
        "access-signed-in",
        "refresh-signed-in",
        SECRET_HASH_EMAIL,
        SECRET_HASH_USER_ID,
    )
    texts = [caplog.text, repr(rinnai)]
    chain: BaseException | None = caught.value
    while chain is not None:
        texts += [str(chain), repr(chain)]
        chain = chain.__cause__ or chain.__context__
    for text in texts:
        for secret in secrets:
            assert secret not in text
