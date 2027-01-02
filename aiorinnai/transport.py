"""The one request path every HTTP call goes through (CODING_STANDARDS.md §5.2.2)."""

from __future__ import annotations

import json
import logging
import os
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol
from urllib.parse import urlsplit

import aiohttp

# The package itself, for __version__ at request time: aiorinnai/__init__.py
# imports this module before it sets __version__, so it cannot be read here.
import aiorinnai
from aiorinnai.const import GRAPHQL_API_KEY, GRAPHQL_URL
from aiorinnai.errors import (
    RinnaiApiError,
    RinnaiAuthenticationError,
    RinnaiConnectionError,
    RinnaiError,
    RinnaiRateLimitError,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

type JSONObject = dict[str, Any]
type _HttpMethod = Literal["GET", "POST", "PATCH"]
# Maps an error response (status 400 and above, and its body) to the library
# error it means, or None to fall back to the status alone. Cognito needs it:
# it answers every failure with HTTP 400 and its code in the body.
type _ErrorBodyMapper = Callable[[int, bytes], RinnaiError | None]

_LOGGER = logging.getLogger(__name__)

# Failures where retrying may help (TimeoutError covers aiohttp's timeouts).
_RETRYABLE: Final = (TimeoutError, aiohttp.ClientConnectionError)

_CLIENT_ERROR: Final = 400


def _failure(err: Exception) -> str:
    """Say in words what failed; the exception itself stays chained."""
    if isinstance(err, TimeoutError):
        return "it did not answer in time"
    if isinstance(err, aiohttp.ServerDisconnectedError):
        return "it closed the connection"
    if isinstance(err, aiohttp.ClientPayloadError):
        return "the response was cut short"
    if isinstance(err, OSError) and err.errno:
        return os.strerror(err.errno)
    return "the connection failed"


_UNAUTHORIZED: Final = 401
_FORBIDDEN: Final = 403
_TOO_MANY_REQUESTS: Final = 429
_SERVER_ERROR: Final = 500


def _error_for_status(status: int, target: str, *, authorized: bool) -> RinnaiError:
    """Return the library error for an HTTP error status (400 and above).

    Args:
        status: The HTTP status the Rinnai cloud returned.
        target: The method and host that failed, for the message.
        authorized: Whether the request carried the Account's token. A 401 or
            403 means "sign in again" only then; otherwise signing in cannot
            fix it, so it is an API error.
    """
    message = f"Rinnai cloud returned HTTP {status} for {target}"
    if status >= _SERVER_ERROR:
        return RinnaiConnectionError(message)
    if status == _TOO_MANY_REQUESTS:
        return RinnaiRateLimitError(message)
    if authorized and status in {_UNAUTHORIZED, _FORBIDDEN}:
        return RinnaiAuthenticationError(message)
    return RinnaiApiError(message)


class TokenSource(Protocol):
    """Where the transport gets the ID token for a request that needs one."""

    async def id_token(self) -> str:
        """Return a current ID token, refreshing first if it is about to expire."""
        ...

    async def refresh_id_token(self, rejected: str) -> str:
        """Refresh the tokens, because the cloud rejected the ``rejected`` ID token.

        When the current ID token is no longer ``rejected``, another request
        has refreshed already, so the current one is returned as it is.

        Raises:
            RinnaiAuthenticationError: The refresh token was rejected.
            RinnaiConnectionError: Cognito could not be reached.
        """
        ...


class _UnauthorizedError(Exception):
    """A 401 to an authorized request: refresh and retry. Never leaves this module."""


def _target(method: _HttpMethod, url: str) -> str:
    """Name a request in messages and logs by method and host, never by path."""
    return f"{method} {urlsplit(url).hostname}"


def _graphql_messages(errors: object) -> str:
    """Join the messages of a GraphQL ``errors`` value, whatever its shape."""
    if not isinstance(errors, list):
        return repr(errors)
    return "; ".join(
        str(error.get("message", error)) if isinstance(error, dict) else str(error)
        for error in errors
    )


class Transport:
    """Send requests with a timeout, retries and the library's error mapping."""

    def __init__(
        self,
        session: aiohttp.ClientSession | None,
        *,
        request_timeout: float,
        connection_retries: int,
    ) -> None:
        """Use ``session``, or a session of its own when it is None.

        A supplied session is never closed; a session of its own is created
        on the first request and closed by `close`.
        """
        self._session = session
        self._owns_session = session is None
        self._timeout = aiohttp.ClientTimeout(total=request_timeout)
        self._connection_retries = connection_retries

    async def request(
        self,
        method: _HttpMethod,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: JSONObject | None = None,
        tokens: TokenSource | None = None,
        error_body: _ErrorBodyMapper | None = None,
    ) -> bytes:
        """Send one request and return the response body.

        A timeout or connection failure is retried up to ``connection_retries``
        times; an HTTP error response is never retried. With ``tokens``, the ID
        token goes as Bearer, and a 401 is followed by one token refresh and
        one retry.

        Args:
            method: The HTTP method.
            url: The full URL.
            headers: Headers to send besides the user agent.
            body: A JSON object to send as the body.
            tokens: Where to get the ID token, for a request that needs one.
            error_body: Maps an error response by its body, before the status
                mapping applies.

        Raises:
            RinnaiError: Whatever ``error_body`` maps an error response to.
            RinnaiAuthenticationError: With ``tokens``: the Rinnai cloud
                answered 401 again after the refresh, or 403; or the refresh
                failed.
            RinnaiConnectionError: The request timed out, the connection
                failed, or the Rinnai cloud answered 5xx or 429.
            RinnaiApiError: The Rinnai cloud answered any other 4xx.
        """
        target = _target(method, url)
        base_headers = {"User-Agent": f"aiorinnai/{aiorinnai.__version__}"}
        base_headers.update(headers or {})
        if tokens is None:
            return await self._with_retries(
                method, url, base_headers, body, target, error_body=error_body
            )

        def with_bearer(token: str) -> dict[str, str]:
            return {**base_headers, "Authorization": f"Bearer {token}"}

        id_token = await tokens.id_token()
        try:
            return await self._with_retries(
                method,
                url,
                with_bearer(id_token),
                body,
                target,
                authorized=True,
                signal_unauthorized=True,
                error_body=error_body,
            )
        except _UnauthorizedError:
            # The app's AuthInterceptor refreshes once on 401 and retries.
            _LOGGER.debug("%s answered HTTP 401; refreshing and retrying once", target)
        return await self._with_retries(
            method,
            url,
            with_bearer(await tokens.refresh_id_token(id_token)),
            body,
            target,
            authorized=True,
            error_body=error_body,
        )

    async def request_json(
        self,
        method: _HttpMethod,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: JSONObject | None = None,
        tokens: TokenSource | None = None,
        error_body: _ErrorBodyMapper | None = None,
    ) -> JSONObject:
        """Send one request and return the JSON object it answers with.

        Raises:
            RinnaiError: As for `request`.
            RinnaiAuthenticationError: As for `request`.
            RinnaiConnectionError: As for `request`.
            RinnaiApiError: As for `request`, or the body is not a JSON object.
        """
        raw = await self.request(
            method,
            url,
            headers=headers,
            body=body,
            tokens=tokens,
            error_body=error_body,
        )
        try:
            parsed: object = json.loads(raw)
        except ValueError as err:  # JSONDecodeError and UnicodeDecodeError
            raise RinnaiApiError(
                f"Rinnai cloud sent a body that is not JSON for {_target(method, url)}"
            ) from err
        if not isinstance(parsed, dict):
            raise RinnaiApiError(
                "Rinnai cloud sent JSON that is not an object for "
                f"{_target(method, url)}"
            )
        return parsed

    async def graphql(
        self, document: str, variables: Mapping[str, object]
    ) -> JSONObject:
        """Run a GraphQL operation on AppSync and return its ``data``.

        AppSync reports failures as HTTP 200 with an ``errors`` array, so every
        response is checked for it before its data is used (§8.4.4). AppSync
        takes only the app's API key, so no HTTP status here means "sign in
        again".

        Args:
            document: The operation, as the app sends it.
            variables: The operation's variables.

        Raises:
            RinnaiConnectionError: As for `request`.
            RinnaiApiError: AppSync answered a 4xx, the response carries
                GraphQL errors or no data object, or it is not a JSON object.
        """
        payload = await self.request_json(
            "POST",
            GRAPHQL_URL,
            headers={"x-api-key": GRAPHQL_API_KEY},
            body={"query": document, "variables": dict(variables)},
        )
        errors: object = payload.get("errors")
        if errors is not None and errors != []:
            raise RinnaiApiError(
                f"Rinnai cloud returned GraphQL errors: {_graphql_messages(errors)}"
            )
        data: object = payload.get("data")
        if not isinstance(data, dict):
            raise RinnaiApiError("Rinnai cloud sent a GraphQL response with no data")
        return data

    async def close(self) -> None:
        """Close the session this transport created, if any; never a supplied one."""
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def _with_retries(
        self,
        method: _HttpMethod,
        url: str,
        headers: Mapping[str, str],
        body: JSONObject | None,
        target: str,
        *,
        authorized: bool = False,
        signal_unauthorized: bool = False,
        error_body: _ErrorBodyMapper | None = None,
    ) -> bytes:
        """Send the request, retrying only timeouts and connection failures."""
        failures = 0
        while True:
            try:
                return await self._send(
                    method,
                    url,
                    headers,
                    body,
                    target,
                    authorized=authorized,
                    signal_unauthorized=signal_unauthorized,
                    error_body=error_body,
                )
            except _RETRYABLE as err:
                failures += 1
                if failures > self._connection_retries:
                    raise RinnaiConnectionError(
                        f"Cannot reach the Rinnai cloud for {target}: {_failure(err)}"
                    ) from err
                _LOGGER.debug("Retrying %s after %s", target, type(err).__name__)
            except aiohttp.ClientError as err:
                raise RinnaiConnectionError(
                    f"Lost the connection to the Rinnai cloud for {target}: "
                    f"{_failure(err)}"
                ) from err

    async def _send(
        self,
        method: _HttpMethod,
        url: str,
        headers: Mapping[str, str],
        body: JSONObject | None,
        target: str,
        *,
        authorized: bool,
        signal_unauthorized: bool,
        error_body: _ErrorBodyMapper | None,
    ) -> bytes:
        """Send the request once and return the body of a successful response."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        async with self._session.request(
            method, url, headers=headers, json=body, timeout=self._timeout
        ) as resp:
            _LOGGER.debug("%s answered HTTP %s", target, resp.status)
            # Read the status rather than calling raise_for_status(): the
            # ClientResponseError it raises holds the request headers, so
            # chaining it would carry the Authorization header (§10.1).
            if signal_unauthorized and resp.status == _UNAUTHORIZED:
                raise _UnauthorizedError
            if resp.status >= _CLIENT_ERROR:
                if error_body is not None:
                    mapped = error_body(resp.status, await resp.read())
                    if mapped is not None:
                        raise mapped
                raise _error_for_status(resp.status, target, authorized=authorized)
            return await resp.read()
