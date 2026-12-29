#!/usr/bin/env python3
"""Capture real cloud responses as test fixtures, with personal data scrubbed.

Usage: RINNAI_EMAIL=... RINNAI_PASSWORD=... python scripts/capture_fixtures.py

Signs in as the app does, makes the reads that `RinnaiClient` makes, and writes
each response, in the envelope `tests/fixtures/` uses, to
`tests/fixtures/captured/` (git-ignored). Every value under a `SENSITIVE_KEYS`
key becomes a pseudonym such as ``serial_id-3``, the same one wherever the
value appears, so ids still match across files. Review the files before
copying any into `tests/fixtures/`: the scrub knows only the keys it is told.

Only the first page of each list is captured.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import quote

import aiohttp

from aiorinnai import RinnaiError
from aiorinnai.auth import Auth
from aiorinnai.const import (
    DEFAULT_CONNECTION_RETRIES,
    DEFAULT_REQUEST_TIMEOUT,
    SHADOW_API_URL,
)
from aiorinnai.graphql import DEVICE_BY_USER, GET_DEVICE, GET_USER_BY_EMAIL
from aiorinnai.models import SENSITIVE_KEYS
from aiorinnai.transport import Transport

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "captured"
USAGE = "usage: RINNAI_EMAIL=... RINNAI_PASSWORD=... python scripts/capture_fixtures.py"
_SHORTEST_SECRET = 4  # shorter values are too common to replace inside text


def scrub(captures: dict[str, object]) -> dict[str, object]:
    """Replace every value under a sensitive key, and its copies in any text."""
    pseudonyms: dict[str, str] = {}

    def hide(value: object, key: str | None) -> object:
        if isinstance(value, dict):
            return {name: hide(item, name) for name, item in value.items()}
        if isinstance(value, list):
            return [hide(item, key) for item in value]
        if key not in SENSITIVE_KEYS or value is None or isinstance(value, bool):
            return value
        if isinstance(value, int | float):
            return 0
        text = str(value)
        return pseudonyms.setdefault(text, f"{key}-{len(pseudonyms) + 1}")

    hidden = hide(captures, None)
    secrets = [text for text in pseudonyms if len(text) >= _SHORTEST_SECRET]
    if not secrets:
        return cast("dict[str, object]", hidden)
    leak = re.compile(
        "|".join(re.escape(text) for text in sorted(secrets, key=len, reverse=True)),
        re.IGNORECASE,
    )
    lowered = {text.lower(): name for text, name in pseudonyms.items()}

    def sweep(value: object) -> object:
        if isinstance(value, dict):
            return {name: sweep(item) for name, item in value.items()}
        if isinstance(value, list):
            return [sweep(item) for item in value]
        if isinstance(value, str):
            return leak.sub(lambda match: lowered[match[0].lower()], value)
        return value

    return cast("dict[str, object]", sweep(hidden))


async def capture(email: str, password: str) -> dict[str, object]:
    """Make the client's reads and return each response by fixture name."""
    async with aiohttp.ClientSession() as session:
        transport = Transport(
            session,
            request_timeout=DEFAULT_REQUEST_TIMEOUT,
            connection_retries=DEFAULT_CONNECTION_RETRIES,
        )
        auth = Auth(transport, tokens=None, on_tokens_updated=None, random_bytes=None)
        await auth.sign_in(email, password)

        account: JSONObject = await transport.graphql(
            GET_USER_BY_EMAIL, {"email": (await auth.email()).lower(), "limit": 10}
        )
        captures: dict[str, object] = {"GetUserByEmail": {"data": account}}
        devices = await transport.graphql(
            DEVICE_BY_USER, {"user_uuid": account["getUserByEmail"]["items"][0]["id"]}
        )
        captures["DeviceByUser"] = {"data": devices}
        for number, item in enumerate(devices["deviceByUser"]["items"], start=1):
            device = await transport.graphql(GET_DEVICE, {"id": item["id"]})
            captures[f"GetDevice-{number}"] = {"data": device}
            url = f"{SHADOW_API_URL}/shadow/serial/{quote(item['id'], safe='')}"
            try:
                status = await transport.request_json("GET", url, tokens=auth)
            except RinnaiError as err:  # the client reads this as offline
                print(f"Water Heater {number}: no Module status ({type(err).__name__})")
            else:
                captures[f"shadow_serial-{number}"] = status
        return captures


def main() -> int:
    """Capture, scrub and write the fixtures; return the exit status."""
    email = os.environ.get("RINNAI_EMAIL")
    password = os.environ.get("RINNAI_PASSWORD")
    if not email or not password:
        print(USAGE, file=sys.stderr)
        return 2
    captures = scrub(asyncio.run(capture(email, password)))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, response in captures.items():
        path = OUT / f"{name}.json"
        path.write_text(json.dumps(response, indent=2) + "\n", encoding="utf-8")
        print(path)
    print("Review every file before copying it into tests/fixtures/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
