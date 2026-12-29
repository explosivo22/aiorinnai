"""Tests for scripts/capture_fixtures.py, which never runs against the cloud here."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "capture_fixtures.py"
_spec = importlib.util.spec_from_file_location("capture_fixtures", SCRIPT)
assert _spec is not None
assert _spec.loader is not None
capture_fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(capture_fixtures)


def test_without_credentials_it_prints_usage_and_exits_2() -> None:
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("RINNAI_")
    }

    result = subprocess.run(  # noqa: S603 - runs the repo's own script
        [sys.executable, SCRIPT], capture_output=True, text=True, check=False, env=env
    )

    assert result.returncode == 2
    assert "RINNAI_EMAIL" in result.stderr


def test_scrub_replaces_sensitive_values_with_matching_pseudonyms() -> None:
    captures = {
        "DeviceByUser": {
            "data": {
                "deviceByUser": {
                    "items": [{"id": "ABC123SERIAL", "lat": 41.5, "model": "RUR199"}]
                }
            }
        },
        "GetDevice-1": {
            "data": {"getDevice": {"id": "ABC123SERIAL", "vacation": False}}
        },
    }

    scrubbed = capture_fixtures.scrub(captures)

    assert scrubbed == {
        "DeviceByUser": {
            "data": {
                "deviceByUser": {"items": [{"id": "id-1", "lat": 0, "model": "RUR199"}]}
            }
        },
        "GetDevice-1": {"data": {"getDevice": {"id": "id-1", "vacation": False}}},
    }


def test_scrub_finds_sensitive_values_inside_other_text() -> None:
    captures = {
        "shadow_serial-1": {
            "thingName": "ABC123SERIAL",
            "connected": True,
            "note": "device abc123serial for Someone@Example.com",
        },
        "GetUserByEmail": {"email": "someone@example.com", "roles": ["EndUser"]},
    }

    text = json.dumps(capture_fixtures.scrub(captures))

    assert "abc123serial" not in text.lower()
    assert "example.com" not in text.lower()
    assert '"connected": true' in text
    assert "EndUser" in text


def test_scrub_with_nothing_sensitive_changes_nothing() -> None:
    captures = {"shadow_serial-1": {"connected": None, "module_model": "RWM200"}}

    assert capture_fixtures.scrub(captures) == captures
