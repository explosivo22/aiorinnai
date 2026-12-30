"""Alerts read from the cloud's records (seam 2, models.py).

The current codes come from ``Device.info``; Alert History entries from the
app's ``ErrorByDate`` items, read as ``ErrorHistoryAdapter`` reads them
(docs/reference/apk-5.1.1.md §6.1).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from aiorinnai import (
    Alert,
    AlertHistoryEntry,
    AlertKind,
    RinnaiApiError,
    WaterHeaterInfo,
)
from aiorinnai.models import parse
from tests.fixtures import fixture

if TYPE_CHECKING:
    from aiorinnai.transport import JSONObject


def info(**codes: object) -> WaterHeaterInfo:
    record: JSONObject = fixture("GetDevice")["data"]["getDevice"]["info"]
    return parse(WaterHeaterInfo, {**record, **codes}, "a test payload")


def test_a_water_heater_reporting_blank_codes_has_no_current_alerts() -> None:
    reported = info()

    assert (reported.error_code, reported.warning_code) == ("", "")
    assert reported.alerts == ()


def test_a_current_error_code_is_an_error_alert() -> None:
    assert info(error_code="11").alerts == (Alert(kind=AlertKind.ERROR, code="11"),)


def test_a_current_warning_code_is_a_warning_alert() -> None:
    assert info(warning_code="LC").alerts == (Alert(kind=AlertKind.WARNING, code="LC"),)


def test_an_error_and_a_warning_are_both_current_alerts_error_first() -> None:
    assert info(error_code="12", warning_code="55").alerts == (
        Alert(kind=AlertKind.ERROR, code="12"),
        Alert(kind=AlertKind.WARNING, code="55"),
    )


def test_a_current_code_is_trimmed_as_the_app_trims_it_and_kept_as_sent() -> None:
    reported = info(error_code=" 11 ")

    assert reported.error_code == " 11 "
    assert reported.alerts == (Alert(kind=AlertKind.ERROR, code="11"),)


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_a_null_or_blank_code_is_no_alert(blank: str | None) -> None:
    assert info(error_code=blank, warning_code=blank).alerts == ()


def test_an_unknown_current_code_is_kept_with_no_description() -> None:
    (alert,) = info(error_code="A7").alerts

    assert alert.code == "A7"
    assert alert.description is None


def item(index: int = 0, **changes: object) -> JSONObject:
    items: list[JSONObject] = fixture("ErrorByDate")["data"]["errorByDate"]["items"]
    return {**items[index], **changes}


def entry(index: int = 0, **changes: object) -> AlertHistoryEntry:
    return parse(AlertHistoryEntry, item(index, **changes), "an Alert")


def test_an_entry_reads_its_alert_and_times() -> None:
    first = entry()

    assert first.id == "5f0c2a1e-8b7d-4c3a-9e6f-1a2b3c4d5e6f"
    assert first.serial_id == "ABC1234567"
    assert first.alert == Alert(kind=AlertKind.ERROR, code="11")
    assert first.active is True
    assert first.created_at == "2026-12-20T08:15:30.123Z"
    assert first.updated_at == "2026-12-20T08:15:31.456Z"
    assert first.raw == item()


def test_an_entry_with_only_a_warning_code_is_a_warning() -> None:
    assert entry(1).alert == Alert(kind=AlertKind.WARNING, code="LC")


def test_an_entry_with_both_codes_is_its_error_as_in_the_app() -> None:
    assert entry(error_code="12", warning_code="55").alert == Alert(
        kind=AlertKind.ERROR, code="12"
    )


def test_a_blank_error_code_still_wins_over_a_warning_as_in_the_app() -> None:
    """``ErrorHistoryAdapter`` checks for null only, then trims to look up."""
    blank = entry(error_code=" ", warning_code="55").alert

    assert blank == Alert(kind=AlertKind.ERROR, code="")
    assert blank.description is None


def test_a_blank_warning_code_is_a_warning_with_no_code() -> None:
    assert entry(error_code=None, warning_code="").alert == Alert(
        kind=AlertKind.WARNING, code=""
    )


def test_an_entry_with_no_code_is_kept_with_no_alert() -> None:
    assert entry(error_code=None, warning_code=None).alert is None


def test_an_entry_code_is_trimmed_as_the_app_trims_it() -> None:
    assert entry(error_code="11 ").alert == Alert(kind=AlertKind.ERROR, code="11")


@pytest.mark.parametrize("required", ["id", "serial_id", "updatedAt"])
def test_an_entry_without_a_field_the_app_requires_is_an_api_error(
    required: str,
) -> None:
    broken = item()
    del broken[required]

    with pytest.raises(RinnaiApiError):
        parse(AlertHistoryEntry, broken, "an Alert")


@pytest.mark.parametrize("field", ["id", "serial_id"])
def test_an_entry_with_an_empty_id_is_an_api_error(field: str) -> None:
    with pytest.raises(RinnaiApiError):
        parse(AlertHistoryEntry, {**item(), field: ""}, "an Alert")


def test_an_unknown_extra_field_is_kept_in_raw() -> None:
    assert entry(new_field=1).raw["new_field"] == 1
