"""Cloud responses shaped exactly like the app's selection sets (§12.6).

Hand-made from docs/reference/graphql/ until live runs capture real ones.
Start a new one from ``python -m tests.selection <Operation>``;
tests/test_fixture_shapes.py checks each against its document. Capture real
ones with scripts/capture_fixtures.py, and review them before copying here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject

_HERE = Path(__file__).resolve().parent


def fixture(name: str) -> JSONObject:
    """Return ``tests/fixtures/<name>.json``, parsed afresh, to change freely."""
    loaded: JSONObject = json.loads((_HERE / f"{name}.json").read_text("utf-8"))
    return loaded
