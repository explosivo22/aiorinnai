"""The Alert catalogue (seam 2, alerts.py).

Expected descriptions are read from the tables in docs/reference/apk-5.1.1.md
§6.1 (the app's ``Common.allAlertDescription``) and §6.2 (its
``board_error_codes.json``), not from the library's own tables.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from aiorinnai import Alert, AlertKind


def describe(code: str) -> str | None:
    return Alert(kind=AlertKind.ERROR, code=code).description


FINDINGS = (
    Path(__file__).resolve().parent.parent / "docs" / "reference" / "apk-5.1.1.md"
)


def table(heading: str) -> dict[str, str]:
    """Read the first two columns of the table under ``heading`` in the findings."""
    text = FINDINGS.read_text("utf-8")
    section = text.split(heading, 1)[1].split("\n#", 1)[0]
    rows = re.findall(r"^\| `([^`]+)` \| (.+?) \|", section, flags=re.MULTILINE)
    return dict(rows)


CONTROL_R = table("### 6.1 Control-R alert descriptions")
BOARD = table("### 6.2 Board error codes")


def test_the_findings_tables_are_read_whole() -> None:
    """Guards the next tests: a misread table would make them pass vacuously."""
    assert len(CONTROL_R) == 43
    assert len(BOARD) == 95


@pytest.mark.parametrize(("code", "description"), CONTROL_R.items())
def test_every_control_r_code_has_the_apps_description(
    code: str, description: str
) -> None:
    assert describe(code) == description


@pytest.mark.parametrize(
    ("code", "description"),
    [(code, text) for code, text in BOARD.items() if code not in CONTROL_R],
)
def test_every_other_board_code_has_the_boards_description(
    code: str, description: str
) -> None:
    assert describe(code) == description


def test_a_code_in_both_tables_reads_as_the_control_r_screens_show_it() -> None:
    assert BOARD["10"] != CONTROL_R["10"]

    assert describe("10") == "Air Supply, Exhaust Blockage or Condensate Trap is Full"


@pytest.mark.parametrize("code", ["999999", "", "11 ", "lc", "2"])
def test_a_code_neither_table_holds_has_no_description(code: str) -> None:
    assert describe(code) is None


def test_an_alert_is_described_by_its_code() -> None:
    assert Alert(kind=AlertKind.ERROR, code="11").description == (
        "No Ignition (Heater Not Turning On)"
    )
    assert Alert(kind=AlertKind.WARNING, code="ZZ").description is None


def test_an_alert_names_its_kind() -> None:
    assert [kind.value for kind in AlertKind] == ["error", "warning"]
