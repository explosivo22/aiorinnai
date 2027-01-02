"""The LAN client: control a Water Heater through its Module's console.

The Module runs a text console on TCP port 9798, which needs no Account and
no cloud (spec 0001, Local client). The official app never uses it
(docs/reference/apk-5.1.1.md §2.5); this follows the Home Assistant
integration's ``local.py``, which it replaces.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Final, NoReturn

from aiorinnai import console
from aiorinnai.const import DEFAULT_REQUEST_TIMEOUT, LOCAL_PORT
from aiorinnai.errors import RinnaiApiError, RinnaiConnectionError
from aiorinnai.models import LocalSystemInfo, LocalWaterHeater, parse
from aiorinnai.values import TemperatureUnit, checked_duration, checked_temperature

if TYPE_CHECKING:
    from collections.abc import Callable

_LOGGER = logging.getLogger(__name__)

# Once a reply has begun, this long without a line ends it: the console
# marks no end, and the integration waits as long.
_QUIET: Final = 2.0  # seconds
# The command waits at most this long for the console's greeting, as the
# integration waits: not every console sends one promptly, or at all.
_GREETING_WAIT: Final = 2.0  # seconds
# Closing waits at most this long for the console to let go.
_CLOSE_TIMEOUT: Final = 1.0  # seconds
# The console greets each connection with these lines.
_GREETING: Final = frozenset({"monitor", "help for help"})

type _Done = Callable[[list[str]], bool]


def _never(_: list[str]) -> bool:
    return False


def _flag(enabled: bool) -> str:  # noqa: FBT001  # a value, not an option
    return "true" if enabled else "false"


def _any(lines: list[str]) -> bool:
    return bool(lines)


def _holds_json(lines: list[str]) -> bool:
    return console.json_object("\n".join(lines)) is not None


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
            request_timeout: Seconds one command may take, from connecting
                to the end of its reply.
        """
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
        lines = await self._exchange("list", done=_never)
        properties = console.properties(lines)
        if not properties:
            raise RinnaiApiError(
                f"The Water Heater at {self._host} listed no properties"
            )
        return parse(LocalWaterHeater, properties, "a status", sender=self._sender)

    async def get_system_info(self) -> LocalSystemInfo:
        """Read what the Module's console answers to ``sysinfo``.

        Raises:
            RinnaiConnectionError: The console could not be reached, or did
                not answer in time.
            RinnaiApiError: The console's answer holds no JSON object.
        """
        lines = await self._exchange("sysinfo", done=_holds_json)
        found = console.json_object("\n".join(lines))
        if found is None:
            raise RinnaiApiError(f"{self._sender} sent no system info")
        return parse(LocalSystemInfo, found, "its system info", sender=self._sender)

    async def check_connection(self) -> None:
        """Check that a Water Heater's console answers at the host, quickly.

        Reads its system info, as a config flow's test of the host needs.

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

    async def _set(self, name: str, sent: str) -> None:
        """Set one property, and check that the console confirms it."""
        reply = (await self._exchange(f"set {name} {sent}", done=_any))[0]
        if not console.acknowledges(reply, name, sent):
            raise RinnaiApiError(
                f"{self._sender} did not confirm setting {name} to {sent}: "
                f"{reply[:80]!r}"
            )

    @property
    def _sender(self) -> str:
        return f"The Water Heater at {self._host}"

    async def _exchange(self, command: str, *, done: _Done) -> list[str]:
        """Send ``command`` on a connection of its own; return its reply's lines.

        The reply leaves out the greeting and any echo of the command. It
        ends when ``done`` says so, when the console closes the connection,
        or once it has been quiet for a while.
        """
        verb = command.split(" ", 1)[0]
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await asyncio.open_connection(self._host, self._port)
                try:
                    if not await _greeted(reader):
                        _hung_up(self._sender, verb)
                    writer.write(f"{command}\n".encode())
                    await writer.drain()
                    lines = await _reply(reader, command, done)
                finally:
                    await _close(writer)
        except TimeoutError as err:
            raise RinnaiConnectionError(
                f"{self._sender} did not answer {verb!r} in time"
            ) from err
        except (OSError, asyncio.LimitOverrunError) as err:
            raise RinnaiConnectionError(
                f"Cannot talk to the Water Heater at {self._host}: {err}"
            ) from err
        except UnicodeDecodeError as err:
            raise RinnaiApiError(
                f"{self._sender} answered {verb!r} with text that is not UTF-8"
            ) from err
        if not lines:
            _hung_up(self._sender, verb)
        return lines


def _hung_up(sender: str, verb: str) -> NoReturn:
    raise RinnaiConnectionError(
        f"{sender} closed the connection without answering {verb!r}"
    )


async def _greeted(reader: asyncio.StreamReader) -> bool:
    """Wait for the greeting to end, or a little while; False if the console hung up."""
    try:
        async with asyncio.timeout(_GREETING_WAIT):
            while (await reader.readuntil(b"\n")).strip() != b"help for help":
                continue  # the greeting's first line
    except TimeoutError:
        _LOGGER.debug("The console sent no greeting; sending the command anyway")
    except asyncio.IncompleteReadError:
        return False
    return True


async def _reply(reader: asyncio.StreamReader, command: str, done: _Done) -> list[str]:
    """Read the reply to ``command``, a line at a time."""
    lines: list[str] = []
    while not (lines and done(lines)):
        try:
            async with asyncio.timeout(_QUIET if lines else None):
                raw = await reader.readuntil(b"\n")
        except TimeoutError:
            break  # quiet after a reply: the reply is whole
        except asyncio.IncompleteReadError as err:
            raw = err.partial  # the console closed the connection
            _take(lines, raw, command)
            break
        except ConnectionResetError:
            # Some consoles reset the connection instead of closing it after
            # replying (the integration's fix for slow consoles); what came
            # before is the whole reply.
            if lines:
                break
            raise
        _take(lines, raw, command)
    return lines


def _take(lines: list[str], raw: bytes, command: str) -> None:
    """Add a line to the reply, unless it is the greeting, an echo or blank."""
    line = raw.decode().strip()
    if line and line != command and line not in _GREETING:
        lines.append(line)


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
