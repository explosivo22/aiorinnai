#!/usr/bin/env python3
"""Capture a Module's real console replies as test fixtures, scrubbed.

Usage: python scripts/capture_console.py HOST [PORT]

Sends ``list`` and ``sysinfo`` to the Module's console on the LAN, as
`RinnaiLocalClient` does, and writes everything the console sent on each
connection, greeting included, as it came, to
``tests/fixtures/captured/console_<command>.txt`` (git-ignored). Every value
under a `SENSITIVE_KEYS` key, in the ``list`` properties or the ``sysinfo``
object, becomes a pseudonym such as ``serial_number-1`` wherever it appears in
either reply. Review the files before copying any into `tests/fixtures/`: the
scrub knows only the keys it is told. Nothing is sent but the two reads.
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path
from typing import Final

from aiorinnai import console
from aiorinnai.const import LOCAL_PORT
from aiorinnai.models import SENSITIVE_KEYS

OUT: Final = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "captured"
USAGE: Final = "usage: python scripts/capture_console.py HOST [PORT]"
COMMANDS: Final = ("list", "sysinfo")
_GREETING_WAIT: Final = 2.0  # seconds, as RinnaiLocalClient waits
_QUIET: Final = 2.0  # seconds of quiet that end a reply, as the client reads
_TIMEOUT: Final = 15.0  # seconds a whole capture may take
_SHORTEST_SECRET: Final = 4  # shorter values are too common to replace in text


async def _until_quiet(reader: asyncio.StreamReader, first_wait: float) -> bytes:
    """Read until the console closes or goes quiet, as the client does."""
    data = b""
    wait = first_wait
    while True:
        try:
            chunk = await asyncio.wait_for(reader.read(8192), wait)
        except TimeoutError:
            return data
        if not chunk:
            return data
        data += chunk
        wait = _QUIET


async def capture(host: str, port: int) -> dict[str, str]:
    """Return everything the console sent for each command, by command."""
    replies: dict[str, str] = {}
    async with asyncio.timeout(_TIMEOUT * len(COMMANDS)):
        for command in COMMANDS:
            reader, writer = await asyncio.open_connection(host, port)
            try:
                greeting = await _until_quiet(reader, _GREETING_WAIT)
                writer.write(f"{command}\n".encode())
                await writer.drain()
                reply = await _until_quiet(reader, _TIMEOUT)
            finally:
                writer.close()
            replies[command] = (greeting + reply).decode("utf-8", "backslashreplace")
    return replies


def _sensitive(value: object, key: str | None, found: dict[str, str]) -> None:
    """Collect each sensitive text in ``value``, with the key it was under."""
    if isinstance(value, dict):
        for name, item in value.items():
            _sensitive(item, name, found)
    elif key in SENSITIVE_KEYS and isinstance(value, str) and value:
        found.setdefault(value, key)


def scrub(replies: dict[str, str]) -> dict[str, str]:
    """Replace every sensitive value in the replies with a pseudonym.

    A value is replaced wherever it stands quoted, as the console quotes
    text and JSON quotes strings, whatever its length; one of 4 characters
    or more is also replaced anywhere else it appears, such as inside
    another value.
    """
    found: dict[str, str] = {}
    for text in replies.values():
        _sensitive(console.properties(text.splitlines()), None, found)
        _sensitive(console.json_object(text), None, found)
    pseudonyms = {
        value: f"{key}-{number}"
        for number, (value, key) in enumerate(found.items(), start=1)
    }
    if not pseudonyms:
        return dict(replies)
    quoted = re.compile(
        "|".join(
            f"(?<=['\"]){re.escape(value)}(?=['\"])"
            for value in sorted(pseudonyms, key=len, reverse=True)
        )
    )
    scrubbed = {
        command: quoted.sub(lambda match: pseudonyms[match[0]], text)
        for command, text in replies.items()
    }
    secrets = [value for value in pseudonyms if len(value) >= _SHORTEST_SECRET]
    if not secrets:
        return scrubbed
    leak = re.compile(
        "|".join(re.escape(value) for value in sorted(secrets, key=len, reverse=True))
    )
    return {
        command: leak.sub(lambda match: pseudonyms[match[0]], text)
        for command, text in scrubbed.items()
    }


def main(argv: list[str]) -> int:
    """Capture, scrub and write the replies; return the exit status."""
    if len(argv) not in {2, 3} or (len(argv) == 3 and not argv[2].isdigit()):  # noqa: PLR2004  # HOST [PORT]
        print(USAGE, file=sys.stderr)
        return 2
    port = int(argv[2]) if len(argv) == 3 else LOCAL_PORT  # noqa: PLR2004  # as above
    replies = scrub(asyncio.run(capture(argv[1], port)))
    OUT.mkdir(parents=True, exist_ok=True)
    for command, text in replies.items():
        path = OUT / f"console_{command}.txt"
        path.write_text(text, encoding="utf-8")
        print(path)
    print("Review every file before copying it into tests/fixtures/.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
