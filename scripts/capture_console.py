#!/usr/bin/env python3
"""Capture a Module's real console replies as test fixtures, scrubbed.

Usage: python scripts/capture_console.py [HOST] [PORT] [--set NAME]

HOST comes from ``AIORINNAI_MODULE_HOST`` or ``.local/module-host`` when
not given (scripts/module_host.py).

Sends ``list`` and ``sysinfo`` to the Module's console on the LAN, as
`RinnaiLocalClient` does, and writes everything the console sent on each
connection, greeting included, as it came, to
``tests/fixtures/captured/console_<command>.txt`` (git-ignored). Every value
under a `SENSITIVE_KEYS` key, in the ``list`` properties or the ``sysinfo``
object, becomes a pseudonym such as ``serial_number-1`` wherever it appears in
either reply. Review the files before copying any into `tests/fixtures/`: the
scrub knows only the keys it is told.

Nothing is sent but the two reads, unless ``--set NAME`` is given: then,
after ``list``, it sends ``set NAME <value>`` with the value ``list`` just
showed, so the Water Heater keeps its setting, and writes the console's
answer to ``console_set.txt``. It sends no set for a property that is
missing, ``null`` or quoted text.
"""

from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path
from typing import Final

import module_host

from aiorinnai import console
from aiorinnai.const import LOCAL_PORT
from aiorinnai.models import SENSITIVE_KEYS

OUT: Final = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "captured"
USAGE: Final = "usage: python scripts/capture_console.py [HOST] [PORT] [--set NAME]"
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


async def _send(host: str, port: int, command: str) -> str:
    """Return everything the console sent on one connection for ``command``."""
    reader, writer = await asyncio.open_connection(host, port)
    try:
        greeting = await _until_quiet(reader, _GREETING_WAIT)
        writer.write(f"{command}\n".encode())
        await writer.drain()
        reply = await _until_quiet(reader, _TIMEOUT)
    finally:
        writer.close()
    return (greeting + reply).decode("utf-8", "backslashreplace")


def _listed(reply: str, name: str) -> str:
    """Return ``name``'s value as ``list`` wrote it, to send back unchanged."""
    for line in reply.splitlines():
        listed, colon, rest = line.partition(":")
        if colon and listed.strip() == name:
            words = rest.strip().removeprefix("+").split()
            if words and words[0] != "null" and not words[0].startswith("'"):
                return words[0]
            break
    sys.exit(f"{name} is not listed with a value that can be sent back")


async def capture(host: str, port: int, *, resend: str | None = None) -> dict[str, str]:
    """Return everything the console sent for each command, by command.

    With ``resend``, a ``set`` of that property to its listed value is sent
    after ``list``, and its answer is under ``"set"``.
    """
    replies: dict[str, str] = {}
    async with asyncio.timeout(_TIMEOUT * (len(COMMANDS) + 1)):
        for command in COMMANDS:
            replies[command] = await _send(host, port, command)
            if command == "list" and resend is not None:
                value = _listed(replies["list"], resend)
                replies["set"] = await _send(host, port, f"set {resend} {value}")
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
    args = argv[1:]
    resend = None
    if "--set" in args:
        at = args.index("--set")
        resend = args[at + 1] if at + 1 < len(args) else None
        del args[at : at + 2]
        if resend is None:
            print(USAGE, file=sys.stderr)
            return 2
    if len(args) > 2 or (len(args) == 2 and not args[1].isdigit()):  # noqa: PLR2004  # [HOST] [PORT]
        print(USAGE, file=sys.stderr)
        return 2
    host = module_host.host(args[0] if args else None)
    if host is None:
        print(f"{USAGE}\n{module_host.MISSING}", file=sys.stderr)
        return 2
    port = int(args[1]) if len(args) == 2 else LOCAL_PORT  # noqa: PLR2004  # as above
    replies = scrub(asyncio.run(capture(host, port, resend=resend)))
    OUT.mkdir(parents=True, exist_ok=True)
    for command, text in replies.items():
        path = OUT / f"console_{command}.txt"
        path.write_text(text, encoding="utf-8")
        print(path)
    print("Review every file before copying it into tests/fixtures/.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
