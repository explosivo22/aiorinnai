"""Tests for scripts/try_local.py and scripts/module_host.py, against a fake console."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.console_server import Chunk, Console, Reply, acknowledge, serving
from tests.fixtures import console_reply
from tests.scripts import keep_no_host, load

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

try_local = load("try_local")
module_host = load("module_host")


@pytest.fixture(autouse=True)
def no_kept_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    keep_no_host(monkeypatch, tmp_path)


def answer(listed: bytes) -> Callable[[str], Reply]:
    def reply(command: str) -> Reply:
        return acknowledge(command) if command.startswith("set ") else [Chunk(listed)]

    return reply


async def test_it_sends_the_listed_set_point_back_with_priority_status() -> None:
    async with serving(Console(answer(console_reply("list")))) as fake:
        said = await try_local.check("127.0.0.1", fake.port)

    assert fake.commands == [
        "list",
        "set set_priority_status true",
        "set set_domestic_temperature 130",
    ]
    assert said.endswith("set_domestic_temperature 130")


async def test_it_sends_nothing_when_priority_status_is_off() -> None:
    listed = console_reply("list").replace(
        b"priority_status:  true", b"priority_status:  false"
    )
    async with serving(Console(answer(listed))) as fake:
        with pytest.raises(SystemExit, match="sent nothing"):
            await try_local.check("127.0.0.1", fake.port)

    assert fake.commands == ["list"]


def test_main_prints_the_confirmation(capsys: pytest.CaptureFixture[str]) -> None:
    async def confirmed(host: str, port: int) -> str:
        return f"confirmed {host}:{port}"

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(try_local, "check", confirmed)
        assert try_local.main(["try_local.py", "192.0.2.10", "9798"]) == 0

    assert capsys.readouterr().out == "confirmed 192.0.2.10:9798\n"


def test_main_prints_a_library_error_and_exits_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    port = str(_refused_port())

    assert try_local.main(["try_local.py", "127.0.0.1", port]) == 1
    assert "Connection refused" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv", [["try_local.py"], ["try_local.py", "h", "port"], ["t", "h", "1", "2"]]
)
def test_main_without_a_usable_host_or_port_prints_usage_and_exits_2(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert try_local.main(argv) == 2
    assert "usage" in capsys.readouterr().err


def test_the_host_given_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(module_host.ENV, "192.0.2.20")

    assert module_host.host("192.0.2.10") == "192.0.2.10"


def test_the_host_kept_in_the_environment_comes_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(module_host.ENV, " 192.0.2.20\n")
    module_host.FILE.write_text("192.0.2.30\n")

    assert module_host.host(None) == "192.0.2.20"


def test_the_host_kept_in_the_file_comes_last() -> None:
    module_host.FILE.write_text("192.0.2.30\n")

    assert module_host.host(None) == "192.0.2.30"


def test_an_empty_file_keeps_no_host() -> None:
    module_host.FILE.write_text("\n")

    assert module_host.host(None) is None


def test_no_file_keeps_no_host() -> None:
    assert module_host.host(None) is None


def _refused_port() -> int:
    import socket  # noqa: PLC0415  # only this test needs a free port

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port
