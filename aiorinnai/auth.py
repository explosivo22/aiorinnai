"""Signing in to Cognito and staying signed in (ADR 0001, ADR 0002).

The app signs in with ``USER_SRP_AUTH`` and refreshes with
``REFRESH_TOKEN_AUTH``, both plain JSON calls to Cognito that go through the
one request path. `Auth` is the transport's `TokenSource`.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import functools
import inspect
import json
import logging
import secrets
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, TypedDict, TypeGuard, override

from aiorinnai.const import (
    APP_CLIENT_SECRETS,
    CLIENT_ID,
    CLIENT_SECRET,
    COGNITO_URL,
    REFRESH_MARGIN,
    USER_POOL_ID,
)
from aiorinnai.errors import (
    RinnaiAccountNotConfirmedError,
    RinnaiAccountNotFoundError,
    RinnaiApiError,
    RinnaiAuthenticationError,
    RinnaiError,
    RinnaiInvalidCredentialsError,
    RinnaiPasswordResetRequiredError,
    RinnaiRateLimitError,
    RinnaiValidationError,
)
from aiorinnai.srp import SrpSession, secret_hash, timestamp
from aiorinnai.transport import TokenSource

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aiorinnai.srp import RandomBytes
    from aiorinnai.transport import JSONObject, Transport

_LOGGER = logging.getLogger(__name__)


class Tokens(TypedDict):
    """An Account's Cognito tokens, as the client saves and restores them.

    JSON-serialisable, so Home Assistant can keep it in a config entry instead
    of the password.
    """

    id_token: str
    """The ID token; the Rinnai cloud takes it as Bearer."""
    access_token: str
    """The access token; the account flows send it."""
    refresh_token: str
    """The refresh token, which keeps the Account signed in."""
    expires_at: int
    """When the ID token expires, in Unix seconds, from its ``exp`` claim."""
    username: str
    """The Cognito username, which the secret hash of a refresh needs."""
    client_id: str
    """The Cognito app client that issued the tokens and refreshes them."""


# Its result is ignored, unless it is awaitable: then it is awaited.
type TokensCallback = Callable[[Tokens], object]

_POOL_NAME: Final = USER_POOL_ID.split("_", 1)[1]
_BAD_REQUEST: Final = 400
_TARGET_PREFIX: Final = "AWSCognitoIdentityProviderService."
_CONTENT_TYPE: Final = "application/x-amz-json-1.1"
_JWT_PARTS: Final = 3

_ERRORS_BY_CODE: Final[Mapping[str, type[RinnaiError]]] = {
    "NotAuthorizedException": RinnaiInvalidCredentialsError,
    "UserNotFoundException": RinnaiAccountNotFoundError,
    "UserNotConfirmedException": RinnaiAccountNotConfirmedError,
    "PasswordResetRequiredException": RinnaiPasswordResetRequiredError,
    "TooManyRequestsException": RinnaiRateLimitError,
    "LimitExceededException": RinnaiRateLimitError,
    "TooManyFailedAttemptsException": RinnaiRateLimitError,
}
# Cognito reports too many wrong passwords as NotAuthorizedException with this
# message; the app tells it apart by the text too (docs/reference §1.2).
_ATTEMPTS_EXCEEDED: Final = "password attempts exceeded"


# ResetPasswordFragment reads Amplify's InvalidParameterException message ("One
# or more parameters are incorrect.") as account_not_verified: Cognito refuses
# ForgotPassword so for an Account whose email is not verified.
_FORGOT_PASSWORD_ERRORS: Final[Mapping[str, type[RinnaiError]]] = {
    "InvalidParameterException": RinnaiAccountNotConfirmedError,
}


def _cognito_error(
    status: int,
    body: bytes,
    *,
    flow_errors: Mapping[str, type[RinnaiError]] | None = None,
) -> RinnaiError | None:
    """Map a Cognito error response to the library error its code means.

    ``flow_errors`` maps a code as one flow's screen reads it, before the
    codes every flow shares.

    Cognito answers every failure it attributes to the caller with HTTP 400
    and its code in ``__type``, sometimes behind a ``namespace#`` prefix. An
    unknown code is an API error that names it. Cognito's message stays out
    of the error, since it can repeat what was sent.

    Returns:
        The error, or None when the response is not a Cognito 400 with a
        code, so the transport maps it by its status.
    """
    if status != _BAD_REQUEST:
        return None
    try:
        parsed: object = json.loads(body)
    except ValueError:  # not JSON: the status decides
        return None
    if not isinstance(parsed, dict):
        return None
    code: object = parsed.get("__type")
    if not isinstance(code, str):
        return None
    code = code.rsplit("#", 1)[-1]
    message: object = parsed.get("message")
    if (
        code == "NotAuthorizedException"
        and isinstance(message, str)
        and _ATTEMPTS_EXCEEDED in message.lower()
    ):
        return RinnaiRateLimitError(
            "Cognito refused the request: too many password attempts"
        )
    error = (flow_errors or {}).get(code) or _ERRORS_BY_CODE.get(code, RinnaiApiError)
    return error(f"Cognito refused the request: {code}")


def _jwt_claims(token: str) -> dict[str, object]:
    """Return the claims of a JWT, read locally without checking its signature.

    Raises:
        RinnaiApiError: The token is not a JWT with a JSON object payload.
    """
    parts = token.split(".")
    if len(parts) != _JWT_PARTS:
        raise RinnaiApiError("Cognito sent a token that is not a JWT")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        claims: object = json.loads(base64.urlsafe_b64decode(payload))
    except (ValueError, binascii.Error) as err:
        raise RinnaiApiError("Cognito sent a JWT whose claims are unreadable") from err
    if not isinstance(claims, dict):
        raise RinnaiApiError("Cognito sent a JWT whose claims are not an object")
    return claims


def parse_tokens(value: Mapping[str, object]) -> Tokens:
    """Check saved tokens and return them as `Tokens`.

    The expiry comes from the ID token's ``exp``, as the app reads it. The ID
    and access tokens may be empty, for tokens saved by 0.5.1, which kept
    neither the ID token nor its expiry: ``expires_at`` is then used, and 0
    makes the first request refresh them.

    Raises:
        RinnaiValidationError: A key is missing or has the wrong type, the ID
            token is not a JWT with an ``exp``, or the app client is not one
            the library knows.
    """

    def text(key: str, *, required: bool) -> str:
        item = value.get(key)
        if not isinstance(item, str) or (required and not item):
            raise RinnaiValidationError(f"Saved tokens need a {key} string")
        return item

    expires_at = value.get("expires_at")
    if not _is_int(expires_at):
        raise RinnaiValidationError("Saved tokens need an expires_at integer")
    id_token = text("id_token", required=False)
    if id_token:
        try:
            expires_at = _expiry(id_token)
        except RinnaiApiError:
            # from None: the parse error adds nothing the message lacks.
            raise RinnaiValidationError(
                "Saved tokens hold an ID token that is not a Cognito JWT"
            ) from None
    client_id = text("client_id", required=True)
    if client_id not in APP_CLIENT_SECRETS:
        raise RinnaiValidationError(
            f"Saved tokens name an unknown app client: {client_id}"
        )
    return {
        "id_token": id_token,
        "access_token": text("access_token", required=False),
        "refresh_token": text("refresh_token", required=True),
        "expires_at": expires_at,
        "username": text("username", required=True),
        "client_id": client_id,
    }


def _string(container: Mapping[str, object], key: str, what: str) -> str:
    item = container.get(key)
    if not isinstance(item, str) or not item:
        raise RinnaiApiError(f"Cognito sent {what} without {key}")
    return item


def _object(container: Mapping[str, object], key: str, what: str) -> JSONObject:
    item = container.get(key)
    if not isinstance(item, dict):
        raise RinnaiApiError(f"Cognito sent {what} without {key}")
    return item


def _is_int(value: object) -> TypeGuard[int]:
    """Whether ``value`` is an int, and not a bool (which JSON keeps apart)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _expiry(id_token: str) -> int:
    exp = _jwt_claims(id_token).get("exp")
    if _is_int(exp):
        return exp
    raise RinnaiApiError("Cognito sent an ID token with no exp claim")


class Auth(TokenSource):
    """Sign an Account in, keep its tokens fresh, and report each change."""

    def __init__(
        self,
        transport: Transport,
        *,
        tokens: Tokens | None,
        on_tokens_updated: TokensCallback | None,
        random_bytes: RandomBytes | None,
    ) -> None:
        """Start from saved ``tokens``, or from none until `sign_in`."""
        self._transport = transport
        self._tokens = tokens
        self._on_tokens_updated = on_tokens_updated
        self._random_bytes = random_bytes or secrets.token_bytes
        self._lock = asyncio.Lock()
        # The tokens the caller already has: the callback fires for others.
        self._reported = tokens

    @property
    def tokens(self) -> Tokens | None:
        """A copy of the current tokens, or None before any sign-in."""
        return None if self._tokens is None else Tokens(**self._tokens)

    @property
    def account_id(self) -> str:
        """The Account's Cognito ``sub``, which never changes.

        Raises:
            RinnaiAuthenticationError: There is no ID token yet.
            RinnaiApiError: The ID token has no ``sub``.
        """
        tokens = self._require()
        if not tokens["id_token"]:
            raise RinnaiAuthenticationError(
                "The client has no ID token yet: sign in or make a request first"
            )
        return _string(_jwt_claims(tokens["id_token"]), "sub", "an ID token")

    async def email(self) -> str:
        """Return the Account's email, from a current ID token.

        Raises:
            RinnaiAuthenticationError: As for `id_token`.
            RinnaiConnectionError: As for `id_token`.
            RinnaiApiError: As for `id_token`, or the ID token has no
                ``email``.
        """
        return _string(_jwt_claims(await self.id_token()), "email", "an ID token")

    async def sign_in(self, email: str, password: str) -> None:
        """Sign in with SRP through the current app client, as the app does.

        Raises:
            RinnaiAuthenticationError: A subclass for each refusal Cognito
                reports, such as a wrong password or an unknown email.
            RinnaiConnectionError: Cognito could not be reached, or is
                throttling (`RinnaiRateLimitError`).
            RinnaiApiError: Cognito sent something the library cannot use.
        """
        srp = SrpSession(_POOL_NAME, random_bytes=self._random_bytes)
        async with self._lock:
            challenge = await self._call(
                "InitiateAuth",
                {
                    "AuthFlow": "USER_SRP_AUTH",
                    "ClientId": CLIENT_ID,
                    "AuthParameters": {
                        "USERNAME": email,
                        "SRP_A": srp.a_hex,
                        "SECRET_HASH": secret_hash(email, CLIENT_ID, CLIENT_SECRET),
                    },
                },
            )
            if challenge.get("ChallengeName") != "PASSWORD_VERIFIER":
                raise RinnaiApiError("Cognito did not send the SRP challenge")
            parameters = _object(challenge, "ChallengeParameters", "the challenge")
            username = _string(parameters, "USERNAME", "the challenge")
            secret_block = _string(parameters, "SECRET_BLOCK", "the challenge")
            now = timestamp(datetime.now(UTC))
            responses = {
                "USERNAME": username,
                "PASSWORD_CLAIM_SECRET_BLOCK": secret_block,
                "PASSWORD_CLAIM_SIGNATURE": srp.signature(
                    user_id=_string(parameters, "USER_ID_FOR_SRP", "the challenge"),
                    password=password,
                    salt_hex=_string(parameters, "SALT", "the challenge"),
                    b_hex=_string(parameters, "SRP_B", "the challenge"),
                    secret_block=secret_block,
                    timestamp=now,
                ),
                "TIMESTAMP": now,
                "SECRET_HASH": secret_hash(username, CLIENT_ID, CLIENT_SECRET),
            }
            answer: JSONObject = {
                "ChallengeName": "PASSWORD_VERIFIER",
                "ClientId": CLIENT_ID,
                "ChallengeResponses": responses,
            }
            if isinstance(session := challenge.get("Session"), str):
                answer["Session"] = session
            result = await self._call("RespondToAuthChallenge", answer)
            next_challenge = result.get("ChallengeName")
            if next_challenge == "NEW_PASSWORD_REQUIRED":
                raise RinnaiPasswordResetRequiredError(
                    "The Account must set a new password before it can sign in"
                )
            if next_challenge is not None:
                raise RinnaiApiError(
                    f"Cognito asked for a challenge the library does not answer: "
                    f"{next_challenge}"
                )
            self._tokens = self._issued(
                result, username=username, client_id=CLIENT_ID, refresh_token=None
            )
            _LOGGER.debug("Signed in through app client %s", CLIENT_ID)
            await self._notify()

    async def sign_up(self, email: str, password: str) -> None:
        """Send Cognito's ``SignUp``, as the app's registration does.

        The email is the username and the only attribute
        (``AuthSignUpOptions.userAttribute(email, email)``). Signs nothing in.

        Raises:
            RinnaiAuthenticationError: As for `sign_in`.
            RinnaiConnectionError: As for `sign_in`.
            RinnaiApiError: Cognito refused the sign-up, for instance because
                the email already has an Account, or sent something the
                library cannot use.
        """
        await self._call(
            "SignUp",
            {
                **self._identified(email),
                "Password": password,
                "UserAttributes": [{"Name": "email", "Value": email}],
            },
        )

    async def confirm_sign_up(self, email: str, code: str) -> None:
        """Send Cognito's ``ConfirmSignUp`` with the emailed code.

        ``ForceAliasCreation`` is false, as ``AWSMobileClient`` sends it.

        Raises:
            RinnaiAuthenticationError: As for `sign_in`.
            RinnaiConnectionError: As for `sign_in`.
            RinnaiApiError: Cognito refused the code, or sent something the
                library cannot use.
        """
        await self._call(
            "ConfirmSignUp",
            {
                **self._identified(email),
                "ConfirmationCode": code,
                "ForceAliasCreation": False,
            },
        )

    async def resend_confirmation_code(self, email: str) -> None:
        """Send Cognito's ``ResendConfirmationCode``.

        Raises:
            RinnaiAuthenticationError: As for `sign_in`.
            RinnaiConnectionError: As for `sign_in`.
            RinnaiApiError: Cognito refused, or sent something the library
                cannot use.
        """
        await self._call("ResendConfirmationCode", self._identified(email))

    async def forgot_password(self, email: str) -> None:
        """Send Cognito's ``ForgotPassword``, which emails a reset code.

        Raises:
            RinnaiAuthenticationError: As for `sign_in`; and
                `RinnaiAccountNotConfirmedError` for an Account whose email
                is unverified.
            RinnaiConnectionError: As for `sign_in`.
            RinnaiApiError: Cognito refused, or sent something the library
                cannot use.
        """
        await self._call(
            "ForgotPassword",
            self._identified(email),
            flow_errors=_FORGOT_PASSWORD_ERRORS,
        )

    async def confirm_forgot_password(
        self, email: str, code: str, new_password: str
    ) -> None:
        """Send Cognito's ``ConfirmForgotPassword`` with the code and new password.

        Raises:
            RinnaiAuthenticationError: As for `sign_in`.
            RinnaiConnectionError: As for `sign_in`.
            RinnaiApiError: Cognito refused the code or the password, or sent
                something the library cannot use.
        """
        await self._call(
            "ConfirmForgotPassword",
            {
                **self._identified(email),
                "ConfirmationCode": code,
                "Password": new_password,
            },
        )

    async def change_password(self, old_password: str, new_password: str) -> None:
        """Send Cognito's ``ChangePassword`` with a current access token.

        As ``CognitoUser.changePasswordInternal``: the access token names the
        Account and its app client, so no secret hash goes with it. Tokens
        within 5 minutes of expiry are refreshed first, as for `id_token`.

        Raises:
            RinnaiAuthenticationError: There are no tokens, a refresh was
                refused, or Cognito refused the old password or the token.
            RinnaiConnectionError: As for `id_token`.
            RinnaiApiError: Cognito refused the new password, or sent
                something the library cannot use.
        """
        await self.id_token()  # refreshes tokens about to expire, as a request does
        await self._call(
            "ChangePassword",
            {
                "PreviousPassword": old_password,
                "ProposedPassword": new_password,
                "AccessToken": self._require()["access_token"],
            },
        )

    @staticmethod
    def _identified(email: str) -> JSONObject:
        """Name the Account to Cognito as the app's SDK does for every flow.

        ``CognitoUserPool`` and ``CognitoUser`` send the current app client,
        the email as the username and the secret hash over it. The library
        sends none of the SDK's optional extras, as `sign_in` sends none:
        ``UserContextData`` (advanced security), ``AnalyticsMetadata``
        (Pinpoint), ``ClientMetadata`` and ``ValidationData``.
        """
        return {
            "ClientId": CLIENT_ID,
            "SecretHash": secret_hash(email, CLIENT_ID, CLIENT_SECRET),
            "Username": email,
        }

    @override
    async def id_token(self) -> str:
        """Return the ID token, refreshing first if it expires within 5 minutes.

        Raises:
            RinnaiAuthenticationError: There are no tokens, or the refresh
                token was refused.
            RinnaiConnectionError: Cognito could not be reached.
            RinnaiApiError: Cognito sent something the library cannot use.
        """
        if not self._expiring(self._require()):
            return self._require()["id_token"]
        async with self._lock:
            # Another task may have refreshed while this one waited.
            if self._expiring(self._require()):
                await self._refresh()
            await self._notify()
            return self._require()["id_token"]

    @override
    async def refresh_id_token(self, rejected: str) -> str:
        """Refresh because the cloud refused ``rejected``, unless done already.

        Raises:
            RinnaiAuthenticationError: As for `id_token`.
            RinnaiConnectionError: As for `id_token`.
            RinnaiApiError: As for `id_token`.
        """
        async with self._lock:
            if self._require()["id_token"] == rejected:
                await self._refresh()
            await self._notify()
            return self._require()["id_token"]

    def _require(self) -> Tokens:
        if self._tokens is None:
            raise RinnaiAuthenticationError("The client has no tokens: sign in first")
        return self._tokens

    @staticmethod
    def _expiring(tokens: Tokens) -> bool:
        return tokens["expires_at"] - REFRESH_MARGIN <= time.time()

    async def _refresh(self) -> None:
        tokens = self._require()
        client_id = tokens["client_id"]
        parameters = {"REFRESH_TOKEN": tokens["refresh_token"]}
        if (client_secret := APP_CLIENT_SECRETS[client_id]) is not None:
            parameters["SECRET_HASH"] = secret_hash(
                tokens["username"], client_id, client_secret
            )
        result = await self._call(
            "InitiateAuth",
            {
                "AuthFlow": "REFRESH_TOKEN_AUTH",
                "ClientId": client_id,
                "AuthParameters": parameters,
            },
        )
        self._tokens = self._issued(
            result,
            username=tokens["username"],
            client_id=client_id,
            refresh_token=tokens["refresh_token"],
        )
        _LOGGER.debug("Refreshed the tokens through app client %s", client_id)

    @staticmethod
    def _issued(
        result: JSONObject,
        *,
        username: str,
        client_id: str,
        refresh_token: str | None,
    ) -> Tokens:
        """Build tokens from an AuthenticationResult.

        A refresh may send no refresh token; the old one then stays.
        """
        issued = _object(result, "AuthenticationResult", "the result")
        id_token = _string(issued, "IdToken", "the tokens")
        new_refresh = issued.get("RefreshToken")
        if not isinstance(new_refresh, str) or not new_refresh:
            if refresh_token is None:
                raise RinnaiApiError("Cognito sent the tokens without RefreshToken")
            new_refresh = refresh_token
        return {
            "id_token": id_token,
            "access_token": _string(issued, "AccessToken", "the tokens"),
            "refresh_token": new_refresh,
            "expires_at": _expiry(id_token),
            "username": username,
            "client_id": client_id,
        }

    async def _call(
        self,
        action: str,
        body: JSONObject,
        *,
        flow_errors: Mapping[str, type[RinnaiError]] | None = None,
    ) -> JSONObject:
        return await self._transport.request_json(
            "POST",
            COGNITO_URL,
            headers={
                "X-Amz-Target": _TARGET_PREFIX + action,
                "Content-Type": _CONTENT_TYPE,
            },
            body=body,
            error_body=functools.partial(_cognito_error, flow_errors=flow_errors),
        )

    async def _notify(self) -> None:
        """Hand new tokens to the callback, once per change.

        Called holding the lock, so callbacks run in the order the tokens
        were issued and a slow one cannot save an older set last.

        A failing callback is logged, never raised: the tokens are already in
        use, and the request that refreshed them should still succeed (§8.6).
        """
        tokens = self._tokens
        if tokens is None or tokens is self._reported:
            return
        self._reported = tokens
        if self._on_tokens_updated is None:
            return
        try:
            result = self._on_tokens_updated(Tokens(**tokens))
            if inspect.isawaitable(result):
                await result
        except Exception:  # the one allowed guard (§8.6)
            _LOGGER.exception("The on_tokens_updated callback failed")
