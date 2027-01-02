"""A fake LAN console on 127.0.0.1, for the local client's tests (§12.5).

It behaves as the integration's tests and its 2024 code show the real one
does: an optional greeting on connect, then one reply to each command line.
Each connection is recorded, with the command it sent.
"""

from __future__ import annotations

import asyncio
import contextlib
import socket
import struct
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Sequence

GREETING: Final = b"# monitor\n#   help for help\n"  # as a real console greets


@dataclass(frozen=True, slots=True)
class Chunk:
    """Bytes the console sends, after a pause in seconds."""

    data: bytes
    pause: float = 0.0


@dataclass(frozen=True, slots=True)
class Reset:
    """The console resets the connection, after a pause in seconds."""

    pause: float = 0.0


type Step = Chunk | Reset
type Reply = Sequence[Step]


def acknowledge(command: str) -> Reply:
    """The console's confirmation of a ``set <name> <value>`` command.

    A number is followed by its hex and a flag is not, as a real Module
    wrote ``#? set 'set_domestic_temperature' to 130 (0x82)`` and
    ``#? set 'schedule_enabled' to true``.
    """
    _, name, value = command.split(" ")
    written = f"{value} ({int(value):#x})" if value.isdigit() else value
    return [Chunk(f"#? set '{name}' to {written}\n".encode())]


@dataclass
class Console:
    """Answer each command with the reply ``answer`` gives for it.

    After the reply the console closes the connection, or with
    ``stay_open`` leaves it open, as a console that waits for more does.
    """

    answer: Callable[[str], Reply] = acknowledge
    greeting: bytes = GREETING
    greeting_pause: float = 0.0
    """Seconds before the greeting; input sent before it is thrown away."""
    hang_up_after_greeting: bool = False
    echo: bool = False
    """Whether the console repeats each command line before replying."""
    client_closed: asyncio.Event = field(default_factory=asyncio.Event)
    """Set once a client that was left the connection open closes it."""
    stay_open: bool = False
    commands: list[str] = field(default_factory=list)
    thrown_away: list[bytes] = field(default_factory=list)
    """Per connection with a ``greeting_pause``, the input sent before the greeting."""
    port: int = 0

    async def serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            if self.greeting_pause:
                await asyncio.sleep(self.greeting_pause)
                try:
                    early = await asyncio.wait_for(reader.read(1024), 0.05)
                except TimeoutError:
                    early = b""
                self.thrown_away.append(early)
            writer.write(self.greeting)
            await writer.drain()
            if self.hang_up_after_greeting:
                return
            line = await reader.readline()
            if not line:
                return
            command = line.decode().removesuffix("\n")
            self.commands.append(command)
            if self.echo:
                writer.write(line)
            for step in self.answer(command):
                await asyncio.sleep(step.pause)
                if isinstance(step, Reset):
                    # Linger 0 makes closing send a reset, not a clean close.
                    sock = writer.get_extra_info("socket")
                    sock.setsockopt(
                        socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
                    )
                    writer.transport.abort()
                    return
                writer.write(step.data)
                await writer.drain()
            if self.stay_open:
                await reader.read()  # until the client closes
                self.client_closed.set()
        finally:
            writer.close()


@contextlib.asynccontextmanager
async def serving(console: Console) -> AsyncIterator[Console]:
    """Run ``console`` on a free port of 127.0.0.1 while the block runs."""
    server = await asyncio.start_server(console.serve, "127.0.0.1", 0)
    console.port = server.sockets[0].getsockname()[1]
    async with server:
        yield console
