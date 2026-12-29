"""The one request path every HTTP call goes through (CODING_STANDARDS.md §5.2.2)."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

import aiohttp

from aiorinnai.const import GRAPHQL_API_KEY, GRAPHQL_URL, USER_AGENT
from aiorinnai.errors import (
    RinnaiApiError,
    RinnaiAuthenticationError,
    RinnaiConnectionError,
    RinnaiError,
    RinnaiRateLimitError,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

type JSONObject = dict[str, Any]

_LOGGER = logging.getLogger(__name__)

# Failures where retrying may help (TimeoutError covers aiohttp's timeouts).
_RETRYABLE = (TimeoutError, aiohttp.ClientConnectionError)

_UNAUTHORIZED = 401
_TOO_MANY_REQUESTS = 429
_SERVER_ERROR = 500


def error_for_status(status: int, what: str) -> RinnaiError:
    """Return the library error for an HTTP error status (400 and above).

    Args:
        status: The HTTP status the Rinnai cloud returned.
        what: The method and host that failed, for the message.
    """
    message = f"Rinnai cloud returned HTTP {status} for {what}"
    if status >= _SERVER_ERROR:
        return RinnaiConnectionError(message)
    if status == _TOO_MANY_REQUESTS:
        return RinnaiRateLimitError(message)
    if status in {_UNAUTHORIZED, 403}:
        return RinnaiAuthenticationError(message)
    return RinnaiApiError(message)


class TokenSource(Protocol):
    """Where the transport gets the ID token for a request that needs one."""

    async def id_token(self) -> str:
        """Return a current ID token, refreshing first if it is about to expire."""
        ...

    async def refresh_id_token(self) -> str:
        """Refresh the tokens now, because the cloud rejected the ID token.

        Raises:
            RinnaiAuthenticationError: The refresh token was rejected.
            RinnaiConnectionError: Cognito could not be reached.
        """
        ...


class _UnauthorizedError(Exception):
    """A 401 to an authorized request: refresh and retry. Never leaves this module."""


def _describe(errors: object) -> str:
    """Join the messages of a GraphQL ``errors`` value, whatever its shape."""
    if not isinstance(errors, list):
        return str(errors)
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
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: JSONObject | None = None,
        tokens: TokenSource | None = None,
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

        Raises:
            RinnaiAuthenticationError: The Rinnai cloud answered 401 (again,
                with ``tokens``) or 403; or the token refresh failed.
            RinnaiConnectionError: The request timed out, the connection
                failed, or the Rinnai cloud answered 5xx or 429.
            RinnaiApiError: The Rinnai cloud answered any other 4xx.
        """
        what = f"{method} {urlsplit(url).hostname}"
        all_headers = {"User-Agent": USER_AGENT, **(headers or {})}
        if tokens is None:
            return await self._with_retries(method, url, all_headers, body, what)
        try:
            return await self._with_retries(
                method,
                url,
                {**all_headers, "Authorization": f"Bearer {await tokens.id_token()}"},
                body,
                what,
                signal_unauthorized=True,
            )
        except _UnauthorizedError:
            # The app's AuthInterceptor refreshes once on 401 and retries.
            _LOGGER.debug("%s answered HTTP 401; refreshing and retrying once", what)
        token = await tokens.refresh_id_token()
        return await self._with_retries(
            method, url, {**all_headers, "Authorization": f"Bearer {token}"}, body, what
        )

    async def _with_retries(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: JSONObject | None,
        what: str,
        *,
        signal_unauthorized: bool = False,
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
                    what,
                    signal_unauthorized=signal_unauthorized,
                )
            except _RETRYABLE as err:
                failures += 1
                if failures > self._connection_retries:
                    raise RinnaiConnectionError(
                        f"Cannot reach the Rinnai cloud for {what}: "
                        f"{type(err).__name__}"
                    ) from err
                _LOGGER.debug("Retrying %s after %s", what, type(err).__name__)
            except aiohttp.ClientError as err:
                raise RinnaiConnectionError(
                    f"Lost the connection to the Rinnai cloud for {what}: "
                    f"{type(err).__name__}"
                ) from err

    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: JSONObject | None = None,
        tokens: TokenSource | None = None,
    ) -> JSONObject:
        """Send one request and return the JSON object it answers with.

        Raises:
            RinnaiAuthenticationError: The Rinnai cloud answered 401 or 403.
            RinnaiConnectionError: As for `request`.
            RinnaiApiError: The Rinnai cloud answered another 4xx, or its body
                is not a JSON object.
        """
        raw = await self.request(method, url, headers=headers, body=body, tokens=tokens)
        what = f"{method} {urlsplit(url).hostname}"
        try:
            parsed: object = json.loads(raw)
        except ValueError as err:  # JSONDecodeError and UnicodeDecodeError
            raise RinnaiApiError(
                f"Rinnai cloud sent a body that is not JSON for {what}"
            ) from err
        if not isinstance(parsed, dict):
            raise RinnaiApiError(
                f"Rinnai cloud sent JSON that is not an object for {what}"
            )
        return parsed

    async def graphql(
        self, document: str, variables: Mapping[str, object]
    ) -> JSONObject:
        """Run a GraphQL operation on AppSync and return its ``data``.

        AppSync reports failures as HTTP 200 with an ``errors`` array, so every
        response is checked for it before its data is used (§8.4.4).

        Args:
            document: The operation, as the app sends it.
            variables: The operation's variables.

        Raises:
            RinnaiConnectionError: As for `request`.
            RinnaiApiError: The response carries GraphQL errors, has no data
                object, or is not a JSON object.
        """
        payload = await self.request_json(
            "POST",
            GRAPHQL_URL,
            headers={"x-api-key": GRAPHQL_API_KEY},
            body={"query": document, "variables": dict(variables)},
        )
        errors: object = payload.get("errors")
        if errors:
            raise RinnaiApiError(
                f"Rinnai cloud returned GraphQL errors: {_describe(errors)}"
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

    async def _send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: JSONObject | None,
        what: str,
        *,
        signal_unauthorized: bool,
    ) -> bytes:
        """Send the request once and return the body of a successful response."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        async with self._session.request(
            method, url, headers=headers, json=body, timeout=self._timeout
        ) as resp:
            _LOGGER.debug("%s answered HTTP %s", what, resp.status)
            # Read the status rather than calling raise_for_status(): the
            # ClientResponseError it raises holds the request headers, so
            # chaining it would carry the Authorization header (§10.1).
            if signal_unauthorized and resp.status == _UNAUTHORIZED:
                raise _UnauthorizedError
            if resp.status >= 400:  # noqa: PLR2004 - the HTTP error range
                raise error_for_status(resp.status, what)
            return await resp.read()
