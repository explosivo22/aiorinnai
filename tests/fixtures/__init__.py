"""Cloud responses shaped exactly like the app's selection sets (§12.6).

Hand-made from docs/reference/graphql/ until live runs capture real ones.
``console_*.txt`` are LAN console replies captured from a real Module.
`PROVENANCE` says where each came from. Start a new one from
``python -m tests.selection <Operation>``; tests/test_fixture_shapes.py
checks each against its document. Capture real ones with
scripts/capture_fixtures.py, and review them before copying here.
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

_HAND_MADE: Final = "hand-made from docs/reference/graphql/"
PROVENANCE: Final[dict[str, str]] = {
    "CreateDeviceSchedule.json": _HAND_MADE,
    "CreateRinnaiUser.json": _HAND_MADE,
    "DeleteDeviceSchedule.json": _HAND_MADE,
    "DeviceByUser.json": _HAND_MADE,
    "ErrorByDate.json": _HAND_MADE,
    "GetDevice.json": _HAND_MADE,
    "GetUserByEmail.json": _HAND_MADE,
    "UpdateDevice.json": _HAND_MADE,
    "UpdateDeviceSchedule.json": _HAND_MADE,
    "UpdateRinnaiUser.json": _HAND_MADE,
    "shadow_serial.json": "hand-made from docs/reference/apk-5.1.1.md",
    "console_list.txt": "captured from the maintainer's Module, 2027-01-02",
    "console_sysinfo.txt": "captured from the maintainer's Module, 2027-01-02",
    "console_set.txt": "captured from the maintainer's Module, 2027-01-02",
    "console_set_flag.txt": "captured from the maintainer's Module, 2027-01-02",
}
"""Where each fixture came from: captured from a real device, or hand-made.

A hand-made fixture shows only what its author assumed (CODING_STANDARDS.md
§12.6); tests/test_fixture_privacy.py fails on a fixture missing here.
"""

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
