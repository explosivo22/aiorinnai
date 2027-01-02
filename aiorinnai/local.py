"""The LAN client: control a Water Heater through its Module's console.

The Module runs a text console on TCP port 9798, which needs no Account and
no cloud (spec 0001, Local client). The official app never uses it
(docs/reference/apk-5.1.1.md §2.5); this follows the Home Assistant
integration's ``local.py``, which it replaces.
"""

from __future__ import annotations

import asyncio
import codecs
import logging
import os
import socket
from typing import TYPE_CHECKING, Final

from aiorinnai import console
from aiorinnai.const import DEFAULT_REQUEST_TIMEOUT, LOCAL_PORT
from aiorinnai.errors import (
    RinnaiApiError,
    RinnaiConnectionError,
    RinnaiValidationError,
)
from aiorinnai.models import LocalSystemInfo, LocalWaterHeater, parse
from aiorinnai.values import TemperatureUnit, checked_duration, checked_temperature

if TYPE_CHECKING:
    from collections.abc import Callable

_LOGGER = logging.getLogger(__name__)

# The console marks no end to its greeting or its replies, so each is read
# until the console goes quiet, as the integration's local.py reads them.
_GREETING_WAIT: Final = 2.0  # seconds for a greeting to begin; some send none
_GREETING_QUIET: Final = 0.5  # seconds of quiet that end an unknown greeting
_QUIET: Final = 2.0  # seconds of quiet that end a reply once it has begun
_CHUNK: Final = 8192  # bytes a read takes at most
# Closing waits at most this long for the console to let go.
_CLOSE_TIMEOUT: Final = 1.0  # seconds
# The console greets each connection with these lines, read without their
# leading "#" and spaces (``#   help for help``); the greeting ends at the
# second, and one that comes late is not part of the reply.
_GREETING: Final = frozenset({"monitor", "help for help"})
_SENDER: Final = "The Module's console"

type _Whole = Callable[[list[str]], bool]
"""Whether the complete lines read so far are already the whole reply."""


def _until_quiet(_: list[str]) -> bool:
    return False


def _greeting_line(line: str) -> str:
    return line.lstrip("#").strip()


def _greeted(lines: list[str]) -> bool:
    return bool(lines) and _greeting_line(lines[-1]) == "help for help"


def _holds_json(lines: list[str]) -> bool:
    return console.json_object("\n".join(lines)) is not None


def _confirms(name: str, sent: str) -> _Whole:
    def whole(lines: list[str]) -> bool:
        return any(console.acknowledges(line, name, sent) for line in lines)

    return whole


def _flag(enabled: bool) -> str:  # noqa: FBT001  # a value, not an option
    return "true" if enabled else "false"


class RinnaiLocalClient:
    """Control one Water Heater over the LAN, without the cloud.

    Each call opens its own connection to the Module's console, sends one
    command a connection, and closes it; the client keeps nothing between
    calls. Failures raise the cloud client's error categories.
    """

    def __init__(
        self,
        host: str,
        *,
        port: int = LOCAL_PORT,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
    ) -> None:
        """Build a client for the Module at ``host``.

        Args:
            host: The Module's IP address or host name on the LAN.
            port: The console's TCP port.
            request_timeout: Seconds each console command may take, from
                connecting to the end of its reply. A method that sets two
                properties sends two commands, each with its own.

        Raises:
            RinnaiValidationError: ``port`` is not a TCP port.
        """
        if not 0 < port < 65536:  # noqa: PLR2004  # the TCP port range
            raise RinnaiValidationError(f"{port} is not a TCP port")
        self._host = host
        self._port = port
        self._timeout = request_timeout

    async def get_status(self) -> LocalWaterHeater:
        """Read the Water Heater's state, as its console's ``list`` gives it.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console listed no properties, or one the
                library cannot read.
        """
        lines = await self._exchange("list", whole=_until_quiet)
        properties = console.properties(lines)
        if not properties:
            raise RinnaiApiError(f"{_SENDER} listed no properties")
        return parse(LocalWaterHeater, properties, "a status", sender=_SENDER)

    async def get_system_info(self) -> LocalSystemInfo:
        """Read what the Module's console answers to ``sysinfo``.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console's answer holds no JSON object.
        """
        lines = await self._exchange("sysinfo", whole=_holds_json)
        found = console.json_object("\n".join(lines))
        if found is None:
            raise RinnaiApiError(f"{_SENDER} sent no system info")
        return parse(LocalSystemInfo, found, "its system info", sender=_SENDER)

    async def check_connection(self) -> None:
        """Check that a Module's console answers at the host.

        Reads its system info, as a config flow's test of the host needs. It
        takes up to 2 seconds more on a console that sends no greeting.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: Something answered, but not as the console does.
        """
        await self.get_system_info()

    async def set_temperature(
        self,
        water_heater: LocalWaterHeater,
        *,
        temperature: float,
        unit: TemperatureUnit = TemperatureUnit.FAHRENHEIT,
    ) -> None:
        """Set the Water Heater's target temperature, as the cloud client does.

        Sends the cloud client's two settings, each confirmed before the
        next: priority status on, then the set-point in °F. That the console
        takes ``set_priority_status`` is unverified (spec 0001, slice 11).

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.
            temperature: One of ``water_heater.temperature_options``; or, in
                Celsius, one of those as the app shows it in Celsius
                (``round((F - 32) * 5 / 9)``, so 49 °C is 120 °F).
            unit: The unit ``temperature`` is in.

        Raises:
            RinnaiValidationError: The Water Heater does not offer
                ``temperature``; nothing was sent.
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        fahrenheit = checked_temperature(
            temperature, unit, water_heater.temperature_options
        )
        await self._set("set_priority_status", "true")
        await self._set("set_domestic_temperature", str(fahrenheit))

    async def start_recirculation(
        self, water_heater: LocalWaterHeater, *, duration: int | None = None
    ) -> None:
        """Start Recirculation, as the cloud client does.

        With ``duration``, first sets the duration exactly as
        `set_recirculation_duration` does, then starts; when setting the
        duration fails, nothing is started.

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.
            duration: Minutes to run, one of
                ``water_heater.recirculation_duration_options``; or None to
                keep the duration already set.

        Raises:
            RinnaiValidationError: The Module does not offer ``duration``;
                nothing was sent.
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        if duration is not None:
            await self.set_recirculation_duration(water_heater, duration=duration)
        await self._set("set_recirculation_enabled", "true")

    async def stop_recirculation(
        self,
        water_heater: LocalWaterHeater,  # noqa: ARG002  # the cloud client's shape
    ) -> None:
        """Stop Recirculation.

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        await self._set("set_recirculation_enabled", "false")

    async def set_recirculation_duration(
        self, water_heater: LocalWaterHeater, *, duration: int
    ) -> None:
        """Set how long Recirculation runs. This also stops Recirculation.

        Sends the duration, then Recirculation off, as the cloud client's
        payload sets both; start it again with `start_recirculation`.

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.
            duration: Minutes, one of
                ``water_heater.recirculation_duration_options``.

        Raises:
            RinnaiValidationError: The Module does not offer ``duration``;
                nothing was sent.
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        minutes = checked_duration(
            duration, water_heater.recirculation_duration_options
        )
        await self._set("recirculation_duration", str(minutes))
        await self._set("set_recirculation_enabled", "false")

    async def set_vacation_mode(
        self,
        water_heater: LocalWaterHeater,  # noqa: ARG002  # the cloud client's shape
        *,
        enabled: bool,
    ) -> None:
        """Turn Vacation Mode on or off, as the cloud client does.

        On sends the holiday flag. Off clears it, then enables the
        Recirculation Schedules again, as the app's payload does. That the
        console takes ``schedule_enabled`` is unverified (spec 0001, slice 11).

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.
            enabled: True to turn Vacation Mode on, False to turn it off.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        await self._set("schedule_holiday", _flag(enabled))
        if not enabled:
            await self._set("schedule_enabled", "true")

    async def set_operation_enabled(
        self,
        water_heater: LocalWaterHeater,  # noqa: ARG002  # the cloud client's shape
        *,
        enabled: bool,
    ) -> None:
        """Turn the Water Heater on or off.

        Sends ``set_operation_enabled``, as the integration's LAN client did.

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.
            enabled: True to turn it on, False to turn it off.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        await self._set("set_operation_enabled", _flag(enabled))

    async def request_maintenance_retrieval(
        self,
        water_heater: LocalWaterHeater,  # noqa: ARG002  # the cloud client's shape
    ) -> None:
        """Ask the Module for fresh diagnostic values.

        The values appear in a later `get_status`.

        Args:
            water_heater: The Water Heater's snapshot, from `get_status`.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console did not confirm a setting.
        """
        await self._set("do_maintenance_retrieval", "true")

    async def _set(self, name: str, value: str) -> None:
        """Set one property, and check that the console confirms the value sent."""
        confirmed = _confirms(name, value)
        lines = await self._exchange(f"set {name} {value}", whole=confirmed)
        if not confirmed(lines):
            raise RinnaiApiError(
                f"{_SENDER} did not confirm setting {name} to {value}: "
                f"{' / '.join(lines)[:80]!r}"
            )

    async def _exchange(self, command: str, *, whole: _Whole) -> list[str]:
        """Send ``command`` on a connection of its own; return its reply's lines.

        The reply leaves out the greeting, any echo of the command, and blank
        lines. It ends when ``whole`` says so, when the console closes the
        connection, or once it has been quiet for a while.
        """
        verb = command.split(" ", 1)[0]
        writer: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await _connect(self._host, self._port)
                await _read(reader, _GREETING_WAIT, _GREETING_QUIET, _greeted)
                if reader.at_eof():
                    lines = []
                else:
                    writer.write(f"{command}\n".encode())
                    await writer.drain()
                    reply = await _read(reader, None, _QUIET, whole)
                    lines = [
                        line
                        for line in reply
                        if line != command and _greeting_line(line) not in _GREETING
                    ]
        except TimeoutError as err:
            raise RinnaiConnectionError(
                f"{_SENDER} did not answer {verb!r} in time"
            ) from err
        except OSError as err:
            raise RinnaiConnectionError(
                f"Cannot talk to the Module's console: {_failure(err)}"
            ) from err
        except UnicodeDecodeError as err:
            raise RinnaiApiError(
                f"{_SENDER} answered {verb!r} with text that is not UTF-8"
            ) from err
        finally:
            # Outside the command's deadline, so that a deadline reached
            # while closing cannot undo a reply already in hand.
            if writer is not None:
                await _close(writer)
        if not lines:
            raise RinnaiConnectionError(
                f"{_SENDER} closed the connection without answering {verb!r}"
            )
        return lines


def _failure(err: OSError) -> str:
    """Say what failed in words, without the address asyncio's message holds."""
    return os.strerror(err.errno) if err.errno else "the connection failed"


async def _connect(
    host: str, port: int
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open the connection; a host name that cannot be found is a connection error."""
    try:
        return await asyncio.open_connection(host, port)
    except socket.gaierror as err:  # the lookup failed: no such name, or no DNS
        raise RinnaiConnectionError(
            "Cannot reach the Module's console: its host name could not be found"
        ) from err
    except ValueError as err:  # a malformed host name, such as an empty label
        raise RinnaiConnectionError(
            f"Cannot reach the Module's console: {host!r} is not a host name"
        ) from err


async def _read(
    reader: asyncio.StreamReader,
    first_wait: float | None,
    quiet: float,
    whole: _Whole,
) -> list[str]:
    """Read lines until the console goes quiet, closes, or ``whole`` says so.

    Waits up to ``first_wait`` seconds (None: no limit but the command's
    deadline) for the first bytes, then ``quiet`` seconds for each more.
    ``whole`` sees only complete lines; a last line without a newline
    counts once the reading ends.
    """
    decoder = codecs.getincrementaldecoder("utf-8")()
    text = ""
    wait = first_wait
    while not whole(_stripped(text.rpartition("\n")[0])):
        window = asyncio.timeout(wait)
        try:
            async with window:
                chunk = await reader.read(_CHUNK)
        except TimeoutError:
            if not window.expired():
                raise  # the socket's own timeout, not quiet
            break
        except ConnectionResetError:
            # Some consoles reset the connection instead of closing it after
            # replying, as local.py found; what came before is the reply.
            if text:
                break
            raise
        if not chunk:
            break
        text += decoder.decode(chunk)
        wait = quiet
    return _stripped(text + decoder.decode(b"", final=True))


def _stripped(text: str) -> list[str]:
    """Split ``text`` into lines, trimmed, without blank ones."""
    return [line.strip() for line in text.splitlines() if line.strip()]


async def _close(writer: asyncio.StreamWriter) -> None:
    """Close the connection, waiting briefly for the console to let go."""
    writer.close()
    try:
        async with asyncio.timeout(_CLOSE_TIMEOUT):
            await writer.wait_closed()
    except (OSError, TimeoutError) as err:
        # The reply is already in hand, or the failure already raised; a
        # console that resets or lingers on close changes neither.
        _LOGGER.debug("The console did not close cleanly: %s", err)
