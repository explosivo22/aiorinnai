"""The Rinnai Control-R cloud client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Self, override

from aiorinnai.auth import Auth, parse_tokens
from aiorinnai.const import DEFAULT_CONNECTION_RETRIES, DEFAULT_REQUEST_TIMEOUT
from aiorinnai.errors import RinnaiValidationError
from aiorinnai.transport import Transport

if TYPE_CHECKING:
    from types import TracebackType

    import aiohttp

    from aiorinnai.auth import Tokens, TokensCallback
    from aiorinnai.srp import RandomBytes


class RinnaiClient:
    """Talk to the Rinnai Control-R cloud for one Account.

    Every request has its own timeout, even on a supplied session. Timeouts and
    connection failures are retried; HTTP error responses are not. The client
    caches nothing between calls.

    Sign in once with `sign_in`, or start from saved `tokens`; the client
    then refreshes the tokens itself and reports each change to
    ``on_tokens_updated``, so the password never needs storing.

    Use it as an async context manager, or call `close` when done. Neither
    closes a session you supplied.
    """

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        tokens: Tokens | None = None,
        on_tokens_updated: TokensCallback | None = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
        connection_retries: int = DEFAULT_CONNECTION_RETRIES,
        random_bytes: RandomBytes | None = None,
    ) -> None:
        """Create a client.

        Args:
            session: The HTTP session to use, such as Home Assistant's shared
                one. Without one, the client creates its own and closes it in
                `close`.
            tokens: Tokens saved from ``on_tokens_updated`` or `tokens`, to
                stay signed in without the password.
            on_tokens_updated: Called with the new tokens after every sign-in
                and refresh, so they can be saved. It may be async. An
                exception from it is logged, not raised.
            request_timeout: Seconds each request may take, including reading
                the response.
            connection_retries: How many times to retry a request that timed
                out or could not connect.
            random_bytes: The random source for sign-in's SRP ephemeral. For
                tests only, to make sign-in repeatable; the default is
                `secrets.token_bytes`.

        Raises:
            RinnaiValidationError: ``tokens`` are malformed or from an unknown
                app client, ``request_timeout`` is not positive, or
                ``connection_retries`` is negative.
        """
        if request_timeout <= 0:
            raise RinnaiValidationError(
                f"request_timeout must be positive, not {request_timeout}"
            )
        if connection_retries < 0:
            raise RinnaiValidationError(
                f"connection_retries must not be negative, not {connection_retries}"
            )
        self._transport = Transport(
            session,
            request_timeout=request_timeout,
            connection_retries=connection_retries,
        )
        self._auth = Auth(
            self._transport,
            tokens=None if tokens is None else parse_tokens(tokens),
            on_tokens_updated=on_tokens_updated,
            random_bytes=random_bytes,
        )

    @override
    def __repr__(self) -> str:
        return "RinnaiClient()"  # never the tokens (§10.3)

    @property
    def tokens(self) -> Tokens | None:
        """A copy of the current tokens, or None before any sign-in."""
        return self._auth.tokens

    @property
    def account_id(self) -> str:
        """The Account's stable id, its Cognito ``sub``.

        Suits a config entry's unique id, and shows whether a reauth signed in
        to the same Account.

        Raises:
            RinnaiAuthenticationError: The client holds no ID token yet: sign
                in, or make a request after restoring 0.5.1 tokens.
            RinnaiApiError: The ID token carries no ``sub``.
        """
        return self._auth.account_id

    async def sign_in(self, email: str, password: str) -> None:
        """Sign in to the Account as the official app does, and keep its tokens.

        Uses Cognito ``USER_SRP_AUTH`` through the app's current app client,
        so saved tokens from the old client move to the current one. The
        password is used for this call only and never kept.

        Raises:
            RinnaiValidationError: ``email`` or ``password`` is empty; nothing
                was sent.
            RinnaiInvalidCredentialsError: The password is wrong.
            RinnaiAccountNotFoundError: No Account has this email.
            RinnaiAccountNotConfirmedError: The Account's email is unconfirmed.
            RinnaiPasswordResetRequiredError: The Account must reset or set a
                new password first.
            RinnaiRateLimitError: Cognito is throttling sign-ins.
            RinnaiConnectionError: Cognito could not be reached.
            RinnaiApiError: Cognito sent something the library cannot use.
        """
        if not email or not password:
            raise RinnaiValidationError("Sign-in needs an email and a password")
        await self._auth.sign_in(email, password)

    async def close(self) -> None:
        """Close the session the client created, if any; never a supplied one."""
        await self._transport.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()
