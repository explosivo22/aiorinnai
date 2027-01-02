"""Tests for scripts/capture_console.py, run against a fake console here."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.console_server import Chunk, Console, Reply, acknowledge, serving
from tests.fixtures import console_reply
from tests.scripts import keep_no_host, load

if TYPE_CHECKING:
    from pathlib import Path

capture_console = load("capture_console")


@pytest.fixture(autouse=True)
def short_quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake console stays quiet after each reply; end it sooner."""
    monkeypatch.setattr(capture_console, "_QUIET", 0.2)


@pytest.fixture(autouse=True)
def no_kept_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    keep_no_host(monkeypatch, tmp_path)


def test_without_a_host_it_prints_usage_and_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert capture_console.main(["capture_console.py"]) == 2
    assert "no host" in capsys.readouterr().err


def test_with_a_port_that_is_not_a_number_it_prints_usage_and_exits_2() -> None:
    assert capture_console.main(["capture_console.py", "h", "port"]) == 2


def answer(command: str) -> Reply:
    return [Chunk(console_reply("list" if command == "list" else "sysinfo"))]


async def test_it_captures_each_reply_as_sent_greeting_included() -> None:
    async with serving(Console(answer)) as fake:
        replies = await capture_console.capture("127.0.0.1", fake.port)

    assert fake.commands == ["list", "sysinfo"]
    assert replies == {
        "list": "# monitor\n#   help for help\n" + console_reply("list").decode(),
        "sysinfo": "# monitor\n#   help for help\n" + console_reply("sysinfo").decode(),
    }


def test_scrub_replaces_each_sensitive_value_in_both_replies() -> None:
    replies = {
        "list": "heater_serial_number: 'ABC1234567' {93m}\nwifi_ssid: 'Home Net'\n",
        "sysinfo": "#? "
        + json.dumps({"sysinfo": {"serial-number": "ABC1234567", "fw": "238"}}),
    }

    scrubbed = capture_console.scrub(replies)

    assert scrubbed == {
        "list": "heater_serial_number: 'heater_serial_number-1' {93m}\n"
        "wifi_ssid: 'wifi_ssid-2'\n",
        "sysinfo": "#? "
        + json.dumps(
            {"sysinfo": {"serial-number": "heater_serial_number-1", "fw": "238"}}
        ),
    }


def test_scrub_without_sensitive_values_changes_nothing() -> None:
    replies = {"list": "domestic_temperature: 120 (0x78)\n"}

    assert capture_console.scrub(replies) == replies


def test_scrub_replaces_a_short_value_under_a_sensitive_key() -> None:
    """A real console named its network 'IoT': too short to sweep, not to hide."""
    replies = {
        "list": "wifi_ssid:  'IoT' {8d}\nmodel_note:  'IoT ready' {1d}\n",
        "sysinfo": json.dumps({"sysinfo": {"local-ip": "1.2"}}),
    }

    assert capture_console.scrub(replies) == {
        "list": "wifi_ssid:  'wifi_ssid-1' {8d}\nmodel_note:  'IoT ready' {1d}\n",
        "sysinfo": json.dumps({"sysinfo": {"local-ip": "local-ip-2"}}),
    }


def answer_with_sets(command: str) -> Reply:
    if command.startswith("set "):
        return acknowledge(command)
    return answer(command)


async def test_resend_sends_the_listed_value_back_and_captures_the_reply() -> None:
    """The real set-point is 130; sending it again changes nothing."""
    async with serving(Console(answer_with_sets)) as fake:
        replies = await capture_console.capture(
            "127.0.0.1", fake.port, resend="set_domestic_temperature"
        )

    assert fake.commands == ["list", "set set_domestic_temperature 130", "sysinfo"]
    assert replies["set"] == (
        "# monitor\n#   help for help\n"
        "#? set 'set_domestic_temperature' to 130 (0x82)\n"
    )


async def test_resend_writes_a_flag_as_the_console_lists_it() -> None:
    async with serving(Console(answer_with_sets)) as fake:
        await capture_console.capture("127.0.0.1", fake.port, resend="schedule_enabled")

    assert fake.commands[1] == "set schedule_enabled true"


async def test_resend_of_a_property_it_cannot_send_back_sends_no_set() -> None:
    """Missing, null and quoted values have no form known to be safe to send."""
    for name in ("no_such_property", "model", "timezone"):
        async with serving(Console(answer_with_sets)) as fake:
            with pytest.raises(SystemExit, match=name):
                await capture_console.capture("127.0.0.1", fake.port, resend=name)

        assert fake.commands == ["list"]


def test_set_without_a_name_prints_usage_and_exits_2() -> None:
    assert capture_console.main(["capture_console.py", "127.0.0.1", "--set"]) == 2
