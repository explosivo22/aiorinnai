"""Cloud responses shaped exactly like the app's selection sets (§12.6).

Hand-made from docs/reference/graphql/ until live runs capture real ones.
``console_*.txt`` are LAN console replies, hand-made from the integration's
``local.py`` and tests until one is captured; the app has none to copy.
Start a new one from ``python -m tests.selection <Operation>``;
tests/test_fixture_shapes.py checks each against its document. Capture real
ones with scripts/capture_fixtures.py, and review them before copying here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject

_HERE = Path(__file__).resolve().parent


NAMES: Final = tuple(sorted(path.stem for path in _HERE.glob("*.json")))
"""Every fixture, by name: the tests that must cover all of them read this."""

NOT_GRAPHQL: Final = frozenset({"shadow_serial"})
"""Fixtures of REST responses, which no GraphQL document shapes."""


def fixture(name: str) -> JSONObject:
    """Return ``tests/fixtures/<name>.json``, parsed afresh, to change freely."""
    loaded: JSONObject = json.loads((_HERE / f"{name}.json").read_text("utf-8"))
    return loaded


def console_reply(name: str) -> bytes:
    """Return ``tests/fixtures/console_<name>.txt``, a LAN console reply."""
    return (_HERE / f"console_{name}.txt").read_bytes()


def console_sysinfo() -> dict[str, object]:
    """The JSON object in ``tests/fixtures/console_sysinfo.txt``, parsed afresh."""
    text = console_reply("sysinfo").decode().removeprefix("#? ")
    loaded: dict[str, object] = json.loads(text)
    return loaded
