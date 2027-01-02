"""The LAN console's replies, read directly (seam 2).

The console on TCP port 9798 is the integration's, not the app's: the app has
no LAN control (docs/reference/apk-5.1.1.md §2.5). The reply shapes here come
from the integration's ``local.py`` and the replies it matched in 2024.
"""

from __future__ import annotations

import json

import pytest

from aiorinnai import console
from tests.fixtures import console_sysinfo


def test_a_list_reply_reads_as_properties() -> None:
    lines = [
        "                  domestic_temperature:  135 (0x87) {93m}",
        "                     operation_enabled:  true {2h}",
    ]

    assert console.properties(lines) == {
        "domestic_temperature": "135",
        "operation_enabled": True,
    }


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("set_domestic_temperature: +120 (0x78) {5m}", "120"),
        ("schedule_holiday: +true {70d}", True),
        ("set_domestic_temperature: null", None),
        ("wifi_ssid: 'Home Net 5G' {1h}", "Home Net 5G"),
        ("heater_serial_number: 'ABC123'", "ABC123"),
        ("wifi_signal_strength: -61 {2m}", "-61"),
        ("error_code: ", ""),
        ("operation_enabled: TRUE {2h}", True),
        ("set_domestic_temperature: NULL", None),
        ("m05_fan_frequency: +0 (0x0)", "0"),
        ("model: +RUR199iN", "+RUR199iN"),
    ],
)
def test_each_value_form_reads_as_sent(
    line: str,
    value: str | bool | None,  # noqa: FBT001  # a parametrized value
) -> None:
    name = line.partition(":")[0]

    assert console.properties([line]) == {name: value}


def test_lines_that_are_not_properties_are_left_out() -> None:
    lines = ["monitor", "help for help", "", "   : 12", "list"]

    assert console.properties(lines) == {}


@pytest.mark.parametrize(
    ("line", "name", "value"),
    [
        (
            "#? set 'set_domestic_temperature' to 120 (0x78)",
            "set_domestic_temperature",
            "120",
        ),
        (
            "#? set 'set_recirculation_enabled' to true",
            "set_recirculation_enabled",
            "true",
        ),
        ("set 'schedule_holiday' to false", "schedule_holiday", "false"),
    ],
)
def test_a_set_is_acknowledged_by_the_console_naming_what_it_set(
    line: str, name: str, value: str
) -> None:
    assert console.acknowledges(line, name, value)


@pytest.mark.parametrize(
    "line",
    [
        "#? set 'set_domestic_temperature' to 125 (0x7d)",  # another value
        "#? set 'domestic_temperature' to 120 (0x78)",  # another property
        "#? unknown property 'set_domestic_temperature'",
        "#? set 'set_domestic_temperature' to 1200",
        "",
    ],
)
def test_any_other_reply_does_not_acknowledge_the_set(line: str) -> None:
    assert not console.acknowledges(line, "set_domestic_temperature", "120")


SYSINFO = console_sysinfo()


@pytest.mark.parametrize(
    "text",
    [
        json.dumps(SYSINFO),
        "#? " + json.dumps(SYSINFO),
        json.dumps(SYSINFO, indent=2),
        "{ not json\n" + json.dumps(SYSINFO),
    ],
    ids=["bare", "prompt", "pretty", "after-a-stray-brace"],
)
def test_the_first_json_object_in_a_reply_is_found(text: str) -> None:
    assert console.json_object(text) == SYSINFO


@pytest.mark.parametrize(
    "text",
    ["unknown command", '{"sysinfo": {"fw": ', "[1, 2]", ""],
    ids=["no-json", "cut-short", "not-an-object", "empty"],
)
def test_a_reply_without_a_whole_json_object_has_none(text: str) -> None:
    assert console.json_object(text) is None


def test_an_object_cut_short_is_not_mistaken_for_the_one_inside_it() -> None:
    """Pretty-printed JSON arrives a line at a time: wait for the outer object."""
    first_lines = (
        '{\n  "sysinfo": {\n    "serial-number": "ABC123",\n    "fw": "238"\n  }'
    )

    assert console.json_object(first_lines) is None
