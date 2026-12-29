"""The Rinnai Control-R cloud client."""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

from aiorinnai.const import DEFAULT_CONNECTION_RETRIES, DEFAULT_REQUEST_TIMEOUT
from aiorinnai.errors import RinnaiValidationError
from aiorinnai.transport import Transport

if TYPE_CHECKING:
    from types import TracebackType

    import aiohttp


class RinnaiClient:
    """Talk to the Rinnai Control-R cloud for one Account.

    Every request has its own timeout, even on a supplied session. Timeouts and
    connection failures are retried; HTTP error responses are not. The client
    caches nothing between calls.

    Use it as an async context manager, or call `close` when done. Neither
    closes a session you supplied.
    """

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
        connection_retries: int = DEFAULT_CONNECTION_RETRIES,
    ) -> None:
        """Create a client.

        Args:
            session: The HTTP session to use, such as Home Assistant's shared
                one. Without one, the client creates its own and closes it in
                `close`.
            request_timeout: Seconds each request may take, including reading
                the response.
            connection_retries: How many times to retry a request that timed
                out or could not connect.

        Raises:
            RinnaiValidationError: ``request_timeout`` is not positive, or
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
