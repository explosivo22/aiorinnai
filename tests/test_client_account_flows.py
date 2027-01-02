"""Signing up, confirming, resetting and changing a password (seam 1).

Only the network is faked. Each flow is the app's (docs/reference/apk-5.1.1.md
§1.6): Amplify Android 1.x calls the AWS SDK's ``CognitoUserPool`` and
``CognitoUser``, which send Cognito's ``SignUp``, ``ConfirmSignUp``,
``ResendConfirmationCode``, ``ForgotPassword``, ``ConfirmForgotPassword`` and
``ChangePassword``, each with the secret hash over the email but
``ChangePassword``, which sends the access token instead. Sign-up then sends
``CreateRinnaiUser`` (``UserRegistrationSecondStepViewModel.saveProfile``),
and a reset first looks the Account up (``ResetPasswordFragment``).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import aiohttp
import pytest

import aiorinnai
from aiorinnai import graphql
from tests.fixtures import fixture
from tests.test_client_auth import (
    COGNITO,
    EMAIL,
    PASSWORD,
    SECRET_HASH_EMAIL,
    USERNAME,
    client,
    cognito_calls,
    cognito_refuses,
)
from tests.test_client_schedules import APPSYNC, mutations
from tests.tokens import id_token, saved_tokens

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioresponses import aioresponses

CLIENT_ID = "42iagb39nn9vukjmphb9tda8g8"
NEW_PASSWORD = "New-pass2"  # noqa: S105  # a test value, not a credential
WRONG_PASSWORD = "Wrong-pass1"  # noqa: S105  # likewise

# What the registration screens collect, as a user might type it.
DETAILS: dict[str, str] = {
    "firstname": " Pat ",
    "lastname": "Smith-Jones",
    "street": "22 Oak Ave",
    "city": "Peoria",
    "state": "Illinois",
    "country": "United States",
    "zip_code": "61602-1234",
    "phone_country_code": "+1",
    "phone": "3095550123",
}

# Cognito's SignUp answer for an Account that must confirm its email.
SIGNED_UP = {
    "UserConfirmed": False,
    "UserSub": "0f3c1a2b-4d5e-6f70-8192-a3b4c5d6e7f8",
    "CodeDeliveryDetails": {
        "AttributeName": "email",
        "DeliveryMedium": "EMAIL",
        "Destination": "s***@e***",
    },
}


def signed_up(mock: aioresponses) -> None:
    mock.post(COGNITO, payload=SIGNED_UP)
    mock.post(APPSYNC, payload=fixture("CreateRinnaiUser"))


async def test_sign_up_sends_cognitos_sign_up_then_creates_the_account_record(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    signed_up(mock)

    await client(session).sign_up(EMAIL, f" {PASSWORD} ", **DETAILS)

    assert cognito_calls(mock) == [
        (
            "SignUp",
            {
                "ClientId": CLIENT_ID,
                "SecretHash": SECRET_HASH_EMAIL,
                "Username": USERNAME,
                "Password": PASSWORD,
                "UserAttributes": [{"Name": "email", "Value": USERNAME}],
            },
        )
    ]
    (body,) = mutations(mock)
    assert body["query"] == graphql.CREATE_RINNAI_USER
    assert body["variables"] == {
        "input": {
            "email": USERNAME,
            "firstname": "Pat",
            "lastname": "Smith-Jones",
            "street": "22 Oak Ave",
            "city": "Peoria",
            "state": "Illinois",
            "country": "United States",
            "zip": "61602-1234",
            "phone_country_code": "+1",
            "phone": "3095550123",
            "roles": ["EndUser"],
        }
    }


@pytest.mark.parametrize(
    ("email", "password", "changes"),
    [
        ("someone", PASSWORD, {}),
        (EMAIL, "Rinnai-pass", {}),
        (EMAIL, PASSWORD, {"phone": "5550123"}),
        (EMAIL, PASSWORD, {"firstname": ""}),
        (EMAIL, PASSWORD, {"country": "Canada"}),  # a US ZIP code in Canada
    ],
)
async def test_a_sign_up_the_app_would_refuse_sends_nothing(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    email: str,
    password: str,
    changes: dict[str, str],
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).sign_up(email, password, **{**DETAILS, **changes})

    assert not mock.requests


async def test_a_sign_up_cognito_refuses_creates_no_record(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cognito_refuses(mock, "UsernameExistsException")

    with pytest.raises(aiorinnai.RinnaiApiError) as raised:
        await client(session).sign_up(EMAIL, PASSWORD, **DETAILS)

    assert type(raised.value) is aiorinnai.RinnaiApiError
    assert not mutations(mock)


@pytest.mark.parametrize(
    "answer",
    [
        {"data": {"createRinnaiUser": None}},
        {"data": None, "errors": [{"message": "Not Authorized to access"}]},
    ],
)
async def test_a_record_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, answer: object
) -> None:
    mock.post(COGNITO, payload=SIGNED_UP)
    mock.post(APPSYNC, payload=answer)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).sign_up(EMAIL, PASSWORD, **DETAILS)


async def test_confirm_sign_up_sends_the_code_as_the_apps_sdk_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload={})

    await client(session).confirm_sign_up(EMAIL, code=" 012345 ")

    assert cognito_calls(mock) == [
        (
            "ConfirmSignUp",
            {
                "ClientId": CLIENT_ID,
                "SecretHash": SECRET_HASH_EMAIL,
                "Username": USERNAME,
                "ConfirmationCode": "012345",
                # AWSMobileClient._confirmSignUp passes false.
                "ForceAliasCreation": False,
            },
        )
    ]


async def test_resend_confirmation_code_names_the_account(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        COGNITO, payload={"CodeDeliveryDetails": SIGNED_UP["CodeDeliveryDetails"]}
    )

    await client(session).resend_confirmation_code(EMAIL)

    assert cognito_calls(mock) == [
        (
            "ResendConfirmationCode",
            {
                "ClientId": CLIENT_ID,
                "SecretHash": SECRET_HASH_EMAIL,
                "Username": USERNAME,
            },
        )
    ]


def account_found(mock: aioresponses) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))


async def test_start_password_reset_looks_the_account_up_then_asks_cognito(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    account_found(mock)
    mock.post(
        COGNITO, payload={"CodeDeliveryDetails": SIGNED_UP["CodeDeliveryDetails"]}
    )

    await client(session).start_password_reset(EMAIL)

    (lookup,) = mutations(mock)
    assert lookup == {
        "query": graphql.GET_USER_BY_EMAIL,
        "variables": {"email": USERNAME, "limit": 10},
    }
    assert cognito_calls(mock) == [
        (
            "ForgotPassword",
            {
                "ClientId": CLIENT_ID,
                "SecretHash": SECRET_HASH_EMAIL,
                "Username": USERNAME,
            },
        )
    ]


async def test_a_reset_for_an_email_with_no_record_asks_cognito_nothing(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        APPSYNC, payload={"data": {"getUserByEmail": {"items": [], "nextToken": None}}}
    )

    with pytest.raises(aiorinnai.RinnaiAccountNotFoundError):
        await client(session).start_password_reset(EMAIL)

    assert not cognito_calls(mock)


async def test_finish_password_reset_sends_the_code_and_the_new_password(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload={})

    await client(session).finish_password_reset(
        EMAIL, code="012345", new_password=f" {NEW_PASSWORD} "
    )

    assert cognito_calls(mock) == [
        (
            "ConfirmForgotPassword",
            {
                "ClientId": CLIENT_ID,
                "SecretHash": SECRET_HASH_EMAIL,
                "Username": USERNAME,
                "ConfirmationCode": "012345",
                "Password": NEW_PASSWORD,
            },
        )
    ]


async def test_change_password_sends_the_access_token_and_both_passwords(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(COGNITO, payload={})

    await client(session, tokens=saved_tokens()).change_password(
        old_password=PASSWORD, new_password=f" {NEW_PASSWORD} "
    )

    # ChangePassword carries no client or secret hash: the token names both.
    assert cognito_calls(mock) == [
        (
            "ChangePassword",
            {
                "PreviousPassword": PASSWORD,
                "ProposedPassword": NEW_PASSWORD,
                "AccessToken": "access-saved",
            },
        )
    ]


async def test_change_password_refreshes_expiring_tokens_first(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        COGNITO,
        payload={
            "AuthenticationResult": {
                "IdToken": id_token(name="refreshed"),
                "AccessToken": "access-refreshed",
            }
        },
    )
    mock.post(COGNITO, payload={})

    await client(session, tokens=saved_tokens(expires_in=60)).change_password(
        old_password=PASSWORD, new_password=NEW_PASSWORD
    )

    (refresh, _), (action, body) = cognito_calls(mock)
    assert (refresh, action) == ("InitiateAuth", "ChangePassword")
    assert body["AccessToken"] == "access-refreshed"


async def test_change_password_needs_tokens(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await client(session).change_password(
            old_password=PASSWORD, new_password=NEW_PASSWORD
        )

    assert not mock.requests


@pytest.mark.parametrize(
    ("old_password", "new_password"),
    [
        (PASSWORD, PASSWORD),  # the app wants a new password that differs
        (PASSWORD, f" {PASSWORD} "),  # once both are trimmed
        (PASSWORD, "New-pass"),  # no digit
        ("", NEW_PASSWORD),
    ],
)
async def test_a_password_change_the_app_would_refuse_sends_nothing(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    old_password: str,
    new_password: str,
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session, tokens=saved_tokens()).change_password(
            old_password=old_password, new_password=new_password
        )

    assert not mock.requests


async def test_a_wrong_old_password_raises_the_invalid_credentials_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cognito_refuses(mock, "NotAuthorizedException")

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await client(session, tokens=saved_tokens()).change_password(
            old_password=WRONG_PASSWORD, new_password=NEW_PASSWORD
        )


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("confirm_sign_up", {"code": "12345"}),
        ("confirm_sign_up", {"code": "12345a"}),
        ("finish_password_reset", {"code": "12345", "new_password": NEW_PASSWORD}),
        ("finish_password_reset", {"code": "012345", "new_password": "short1"}),
        ("finish_password_reset", {"code": "012345", "new_password": "New pass2"}),
    ],
)
async def test_a_code_or_password_the_app_would_refuse_sends_nothing(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    name: str,
    arguments: dict[str, str],
) -> None:
    method = getattr(client(session), name)

    with pytest.raises(aiorinnai.RinnaiValidationError):
        await method(EMAIL, **arguments)

    assert not mock.requests


CLIENT = aiorinnai.RinnaiClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Each flow by method name, with valid arguments, for the tests that apply to
# each. tests/test_error_categories.py checks every method is here.
type Call = Callable[[aiorinnai.RinnaiClient], Awaitable[None]]
REQUESTS: dict[str, Call] = {
    "sign_up": lambda c: c.sign_up(EMAIL, PASSWORD, **DETAILS),
    "confirm_sign_up": lambda c: c.confirm_sign_up(EMAIL, code="012345"),
    "resend_confirmation_code": lambda c: c.resend_confirmation_code(EMAIL),
    "start_password_reset": lambda c: c.start_password_reset(EMAIL),
    "finish_password_reset": lambda c: c.finish_password_reset(
        EMAIL, code="012345", new_password=NEW_PASSWORD
    ),
    "change_password": lambda c: c.change_password(
        old_password=PASSWORD, new_password=NEW_PASSWORD
    ),
}
# The flows that ask the Rinnai cloud before Cognito.
LOOKS_UP = {"start_password_reset"}


@pytest.fixture(params=sorted(REQUESTS))
def flow(request: pytest.FixtureRequest, mock: aioresponses) -> Call:
    if request.param in LOOKS_UP:
        account_found(mock)
    return REQUESTS[request.param]


@pytest.mark.parametrize(
    ("code", "error"),
    [
        # Story 26: the codes sign-in maps, mapped the same way.
        ("NotAuthorizedException", aiorinnai.RinnaiInvalidCredentialsError),
        ("UserNotFoundException", aiorinnai.RinnaiAccountNotFoundError),
        ("UserNotConfirmedException", aiorinnai.RinnaiAccountNotConfirmedError),
        ("TooManyRequestsException", aiorinnai.RinnaiRateLimitError),
        ("LimitExceededException", aiorinnai.RinnaiRateLimitError),
        # The flows' own codes, which name no category, are API errors.
        ("CodeMismatchException", aiorinnai.RinnaiApiError),
        ("ExpiredCodeException", aiorinnai.RinnaiApiError),
        ("InvalidPasswordException", aiorinnai.RinnaiApiError),
    ],
)
async def test_each_flow_raises_sign_ins_error_for_cognitos_code(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    flow: Call,
    code: str,
    error: type[aiorinnai.RinnaiError],
) -> None:
    cognito_refuses(mock, code)

    with pytest.raises(error) as raised:
        await flow(client(session, tokens=saved_tokens()))

    assert type(raised.value) is error


async def test_a_cognito_outage_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, flow: Call
) -> None:
    mock.post(COGNITO, status=500, repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError) as raised:
        await flow(client(session, tokens=saved_tokens()))

    assert type(raised.value) is aiorinnai.RinnaiConnectionError
    assert len(cognito_calls(mock)) == 1  # an HTTP error is not retried


async def test_a_flow_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, flow: Call
) -> None:
    mock.post(COGNITO, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await flow(client(session, tokens=saved_tokens()))
    assert len(cognito_calls(mock)) == 2  # one retry, the default


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, aiorinnai.RinnaiApiError),
        (401, aiorinnai.RinnaiApiError),  # AppSync takes no Account token
        (429, aiorinnai.RinnaiRateLimitError),
        (500, aiorinnai.RinnaiConnectionError),
    ],
)
@pytest.mark.parametrize("name", ["sign_up", "start_password_reset"])
async def test_a_refused_appsync_call_raises_by_category(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    name: str,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.post(COGNITO, payload=SIGNED_UP)
    mock.post(APPSYNC, status=status, repeat=True)

    with pytest.raises(error) as raised:
        await REQUESTS[name](client(session))

    assert type(raised.value) is error
    assert len(mutations(mock)) == 1


async def test_no_password_reaches_the_log_or_an_error(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    signed_up(mock)
    rinnai = client(session, tokens=saved_tokens())
    await rinnai.sign_up(EMAIL, PASSWORD, **DETAILS)
    cognito_refuses(mock, "NotAuthorizedException")
    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError) as caught:
        await rinnai.change_password(old_password=PASSWORD, new_password=NEW_PASSWORD)

    texts = [caplog.text, str(caught.value), repr(caught.value)]
    for text in texts:
        for secret in (PASSWORD, NEW_PASSWORD, "access-saved", SECRET_HASH_EMAIL):
            assert secret not in text


@pytest.mark.parametrize("email", ["", "someone", "someone@"])
@pytest.mark.parametrize("name", sorted(set(REQUESTS) - {"change_password"}))
async def test_an_email_the_app_would_refuse_sends_nothing(
    mock: aioresponses, session: aiohttp.ClientSession, name: str, email: str
) -> None:
    arguments = {
        "sign_up": (PASSWORD,),
        "confirm_sign_up": (),
        "finish_password_reset": (),
    }.get(name, ())
    options: dict[str, str] = {
        "sign_up": DETAILS,
        "confirm_sign_up": {"code": "012345"},
        "finish_password_reset": {"code": "012345", "new_password": NEW_PASSWORD},
    }.get(name, {})

    with pytest.raises(aiorinnai.RinnaiValidationError):
        await getattr(client(session), name)(email, *arguments, **options)

    assert not mock.requests


async def test_a_reset_refused_for_an_unverified_email_is_the_not_confirmed_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    """ResetPasswordFragment reads Amplify's InvalidParameterException as
    account_not_verified: confirm the Account before resetting."""
    account_found(mock)
    cognito_refuses(mock, "InvalidParameterException")

    with pytest.raises(aiorinnai.RinnaiAccountNotConfirmedError):
        await client(session).start_password_reset(EMAIL)


@pytest.mark.parametrize(
    "name", ["sign_up", "confirm_sign_up", "finish_password_reset"]
)
async def test_other_flows_keep_invalid_parameters_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, name: str
) -> None:
    cognito_refuses(mock, "InvalidParameterException")

    with pytest.raises(aiorinnai.RinnaiApiError) as raised:
        await REQUESTS[name](client(session))

    assert type(raised.value) is aiorinnai.RinnaiApiError


async def test_a_reset_decides_on_the_first_page_as_the_app_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(
        APPSYNC,
        payload={"data": {"getUserByEmail": {"items": [], "nextToken": "more"}}},
    )

    with pytest.raises(aiorinnai.RinnaiAccountNotFoundError):
        await client(session).start_password_reset(EMAIL)

    assert len(mutations(mock)) == 1
