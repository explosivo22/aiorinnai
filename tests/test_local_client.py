"""RinnaiLocalClient against a fake LAN console on 127.0.0.1 (seam 1).

Only the network is faked: each test runs a real TCP server
(tests/console_server.py) and checks the command lines the client sent.
The console is the integration's, not the app's, which has no LAN control
(docs/reference/apk-5.1.1.md §2.5).
"""

from __future__ import annotations

import asyncio
import json
import socket
from typing import TYPE_CHECKING

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import aiorinnai
from tests.console_server import Chunk, Console, Reset, acknowledge, serving
from tests.fixtures import console_reply, console_sysinfo

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from tests.console_server import Reply


def client(console: Console, **options: float) -> aiorinnai.RinnaiLocalClient:
    return aiorinnai.RinnaiLocalClient("127.0.0.1", port=console.port, **options)


def listing(_: str) -> Reply:
    return [Chunk(console_reply("list"))]


async def test_get_status_lists_the_properties_into_a_snapshot() -> None:
    async with serving(Console(listing)) as console:
        status = await client(console).get_status()

    assert console.commands == ["list"]
    assert status.info.domestic_temperature == 130
    assert status.shadow.recirculation_duration == 5


async def test_a_console_that_stays_open_ends_its_reply_by_going_quiet() -> None:
    async with serving(Console(listing, stay_open=True)) as console:
        status = await client(console).get_status()

    assert status.info.domestic_temperature == 130


async def test_the_real_greeting_ends_at_once() -> None:
    """Within 0.4 s: only a greeting read as ended waits less than 0.5 s of quiet."""
    async with serving(Console(listing)) as console:
        status = await client(console, request_timeout=0.4).get_status()

    assert status.info.domestic_temperature == 130


async def test_a_console_without_a_greeting_is_read_the_same() -> None:
    async with serving(Console(listing, greeting=b"")) as console:
        status = await client(console).get_status()

    assert status.info.domestic_temperature == 130


async def test_the_command_waits_for_a_late_greeting() -> None:
    """As the integration does: a console may not read what came before it."""
    async with serving(Console(listing, greeting_pause=0.5)) as console:
        status = await client(console).get_status()

    assert console.thrown_away == [b""]
    assert status.info.domestic_temperature == 130


async def test_a_console_that_hangs_up_after_greeting_is_a_connection_error() -> None:
    console_ = Console(listing, greeting=b"monitor\n", hang_up_after_greeting=True)

    async with serving(console_) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError, match="without answering"):
            await client(console).get_status()

    assert console.commands == []


async def test_a_reply_that_starts_late_and_comes_in_pieces_is_read_whole() -> None:
    whole = console_reply("list")

    def slow(_: str) -> Reply:
        return [Chunk(whole[:100], pause=0.3), Chunk(whole[100:], pause=0.3)]

    async with serving(Console(slow)) as console:
        status = await client(console).get_status()

    assert status.raw["temperature_table"] == "2"


async def test_a_reset_after_the_reply_keeps_the_reply() -> None:
    def then_reset(command: str) -> Reply:
        return [*listing(command), Reset(pause=0.1)]

    async with serving(Console(then_reset, stay_open=True)) as console:
        status = await client(console).get_status()

    assert status.info.domestic_temperature == 130


def refused_port() -> int:
    """A port of 127.0.0.1 that nothing listens on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


async def test_a_refused_connection_is_a_connection_error() -> None:
    local = aiorinnai.RinnaiLocalClient("127.0.0.1", port=refused_port())

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await local.get_status()

    assert (
        str(caught.value) == "Cannot talk to the Module's console: Connection refused"
    )


async def test_a_failure_the_system_gives_no_number_is_named_in_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def lost(*_: object, **__: object) -> object:
        raise ConnectionResetError

    monkeypatch.setattr(asyncio, "open_connection", lost)

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await aiorinnai.RinnaiLocalClient("127.0.0.1").get_status()

    assert str(caught.value) == (
        "Cannot talk to the Module's console: the connection failed"
    )


async def test_a_reset_before_any_reply_is_a_connection_error() -> None:
    async with serving(Console(lambda _: [Reset(pause=0.1)])) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError, match="Cannot talk"):
            await client(console).get_status()


async def test_a_console_that_never_answers_times_out() -> None:
    async with serving(Console(lambda _: [], stay_open=True)) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError, match="in time"):
            await client(console, request_timeout=0.3).get_status()


async def test_a_console_that_closes_without_answering_is_a_connection_error() -> None:
    async with serving(Console(lambda _: [])) as console:
        with pytest.raises(
            aiorinnai.RinnaiConnectionError, match="without answering 'list'"
        ):
            await client(console).get_status()


async def test_a_list_without_properties_is_an_api_error() -> None:
    answer = [Chunk(b"unknown command\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError, match="listed no properties"):
            await client(console).get_status()


async def test_a_property_the_library_cannot_read_is_an_api_error() -> None:
    answer = [Chunk(b"domestic_temperature: 12.5\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(
            aiorinnai.RinnaiApiError,
            match="Module's console sent a status the library cannot read",
        ):
            await client(console).get_status()


async def test_a_reply_that_is_not_utf_8_is_an_api_error() -> None:
    answer = [Chunk(b"wifi_ssid: '\xff\xfe'\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError, match="not UTF-8"):
            await client(console).get_status()


async def test_cancelling_a_read_cancels_it() -> None:
    async with serving(Console(lambda _: [], stay_open=True)) as console:
        task = asyncio.create_task(client(console).get_status())
        await asyncio.sleep(0.1)
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.wait_for(console.client_closed.wait(), 1.0)


async def test_a_console_that_echoes_each_command_is_read_the_same() -> None:
    status = await snapshot()

    async with serving(Console(listing, echo=True)) as listed:
        assert (await client(listed).get_status()).info.domestic_temperature == 130
    async with serving(Console(echo=True)) as console:
        await client(console).stop_recirculation(status)


async def test_an_echo_alone_is_no_answer() -> None:
    status = await snapshot()

    async with serving(Console(lambda _: [], echo=True)) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError, match="without answering"):
            await client(console).stop_recirculation(status)


async def test_a_greeting_that_comes_with_the_reply_is_not_the_reply() -> None:
    late = [Chunk(b"# monitor\n#   help for help\n")]

    async with serving(Console(lambda _: late, greeting=b"")) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError, match="without answering"):
            await client(console).get_status()


async def test_a_last_line_without_a_newline_counts() -> None:
    status = await snapshot()

    def unterminated(command: str) -> Reply:
        (chunk,) = acknowledge(command)
        assert isinstance(chunk, Chunk)
        return [Chunk(chunk.data.removesuffix(b"\n"))]

    async with serving(Console(unterminated)) as closing:
        await client(closing).stop_recirculation(status)
    async with serving(Console(unterminated, stay_open=True)) as open_:
        await client(open_).stop_recirculation(status)


async def test_a_confirmation_after_other_lines_counts() -> None:
    status = await snapshot()

    def chatty(command: str) -> Reply:
        return [Chunk(b"#? writing\n"), *acknowledge(command)]

    async with serving(Console(chatty, stay_open=True)) as console:
        await client(console, request_timeout=1.0).stop_recirculation(status)


@pytest.mark.parametrize("host", ["192.168..1", "bad\x00host", "a" * 64 + ".lan"])
async def test_a_host_that_cannot_be_one_is_a_connection_error(host: str) -> None:
    with pytest.raises(aiorinnai.RinnaiConnectionError, match="not a host name"):
        await aiorinnai.RinnaiLocalClient(host).check_connection()


@pytest.mark.parametrize("port", [0, -1, 65536])
def test_a_port_that_cannot_be_one_is_refused(port: int) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        aiorinnai.RinnaiLocalClient("127.0.0.1", port=port)


SYSINFO = console_sysinfo()


@pytest.mark.parametrize(
    "sent",
    [
        json.dumps(SYSINFO) + "\n",
        "#? " + json.dumps(SYSINFO) + "\n",
        json.dumps(SYSINFO, indent=2) + "\n",
    ],
    ids=["bare", "prompt", "pretty"],
)
async def test_get_system_info_keeps_the_object_the_console_sends(sent: str) -> None:
    # Left open: the reply ends as soon as the object is whole.
    answer = [Chunk(sent.encode())]

    async with serving(Console(lambda _: answer, stay_open=True)) as console:
        info = await client(console, request_timeout=1.0).get_system_info()

    assert console.commands == ["sysinfo"]
    assert info.serial_number == "serial-number-5"
    assert info.raw == SYSINFO


async def test_system_info_without_a_json_object_is_an_api_error() -> None:
    answer = [Chunk(b"unknown command\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError, match="no system info"):
            await client(console).get_system_info()


async def test_check_connection_asks_for_system_info() -> None:
    answer = [Chunk(json.dumps(SYSINFO).encode() + b"\n")]

    async with serving(Console(lambda _: answer)) as console:
        await client(console).check_connection()

    assert console.commands == ["sysinfo"]


async def test_check_connection_raises_when_the_console_is_not_there() -> None:
    local = aiorinnai.RinnaiLocalClient("127.0.0.1", port=refused_port())

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await local.check_connection()


async def test_check_connection_raises_when_something_else_answers() -> None:
    answer = [Chunk(b"HTTP/1.1 400 Bad Request\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError):
            await client(console).check_connection()


async def snapshot() -> aiorinnai.LocalWaterHeater:
    """The fixture's status, as get_status reads it."""
    async with serving(Console(listing)) as console:
        return await client(console).get_status()


async def test_set_temperature_sends_priority_then_the_set_point() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).set_temperature(status, temperature=125)

    assert console.commands == [
        "set set_priority_status true",
        "set set_domestic_temperature 125",
    ]


async def test_a_celsius_temperature_is_sent_as_its_fahrenheit_option() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).set_temperature(
            status, temperature=49, unit=aiorinnai.TemperatureUnit.CELSIUS
        )

    assert console.commands[-1] == "set set_domestic_temperature 120"


@pytest.mark.parametrize("temperature", [121, 145, 96])
async def test_a_temperature_the_water_heater_does_not_offer_sends_nothing(
    temperature: int,
) -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        with pytest.raises(aiorinnai.RinnaiValidationError):
            await client(console).set_temperature(status, temperature=temperature)

    assert console.commands == []


def refusing(name: str) -> Callable[[str], Reply]:
    """A console that confirms every set but one of ``name``."""

    def answer(command: str) -> Reply:
        if command.split(" ")[1] == name:
            return [Chunk(f"#? unknown property '{name}'\n".encode())]
        return acknowledge(command)

    return answer


async def test_a_set_the_console_does_not_confirm_is_an_api_error_and_stops() -> None:
    status = await snapshot()

    async with serving(Console(refusing("set_priority_status"))) as console:
        with pytest.raises(
            aiorinnai.RinnaiApiError,
            match="did not confirm setting set_priority_status to true",
        ):
            await client(console).set_temperature(status, temperature=125)

    assert console.commands == ["set set_priority_status true"]


async def test_a_set_confirmed_with_another_value_is_an_api_error() -> None:
    status = await snapshot()

    def clamped(command: str) -> Reply:
        return acknowledge(command.replace(" 125", " 120"))

    async with serving(Console(clamped)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError, match="did not confirm"):
            await client(console).set_temperature(status, temperature=125)


async def test_start_recirculation_sends_the_start_only() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).start_recirculation(status)

    assert console.commands == ["set set_recirculation_enabled true"]


async def test_start_recirculation_with_a_duration_sets_it_first() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).start_recirculation(status, duration=30)

    assert console.commands == [
        "set recirculation_duration 30",
        "set set_recirculation_enabled false",
        "set set_recirculation_enabled true",
    ]


async def test_a_duration_the_console_refuses_starts_nothing() -> None:
    status = await snapshot()

    async with serving(Console(refusing("recirculation_duration"))) as console:
        with pytest.raises(aiorinnai.RinnaiApiError):
            await client(console).start_recirculation(status, duration=30)

    assert console.commands == ["set recirculation_duration 30"]


async def test_set_recirculation_duration_sets_it_and_stops_as_the_cloud_does() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).set_recirculation_duration(status, duration=120)

    assert console.commands == [
        "set recirculation_duration 120",
        "set set_recirculation_enabled false",
    ]


@pytest.mark.parametrize("duration", [45, 0, 7])
async def test_a_duration_the_module_does_not_offer_sends_nothing(
    duration: int,
) -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        with pytest.raises(aiorinnai.RinnaiValidationError):
            await client(console).start_recirculation(status, duration=duration)
        with pytest.raises(aiorinnai.RinnaiValidationError):
            await client(console).set_recirculation_duration(status, duration=duration)

    assert console.commands == []


async def test_stop_recirculation_sends_the_stop() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).stop_recirculation(status)

    assert console.commands == ["set set_recirculation_enabled false"]


@pytest.mark.parametrize(
    ("enabled", "commands"),
    [
        (True, ["set schedule_holiday true"]),
        (False, ["set schedule_holiday false", "set schedule_enabled true"]),
    ],
)
async def test_set_vacation_mode_sends_the_clouds_settings(
    enabled: bool,  # noqa: FBT001  # a parametrized value
    commands: list[str],
) -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).set_vacation_mode(status, enabled=enabled)

    assert console.commands == commands


@pytest.mark.parametrize(("enabled", "sent"), [(True, "true"), (False, "false")])
async def test_set_operation_enabled_sends_the_flag(
    enabled: bool,  # noqa: FBT001  # a parametrized value
    sent: str,
) -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).set_operation_enabled(status, enabled=enabled)

    assert console.commands == [f"set set_operation_enabled {sent}"]


async def test_request_maintenance_retrieval_sends_its_flag() -> None:
    status = await snapshot()

    async with serving(Console()) as console:
        await client(console).request_maintenance_retrieval(status)

    assert console.commands == ["set do_maintenance_retrieval true"]


CLIENT = aiorinnai.RinnaiLocalClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Each public method, called as a consumer would, for the error-category
# tests below; tests/test_error_categories.py checks every method is here.
REQUESTS: dict[
    str, Callable[[aiorinnai.RinnaiLocalClient, aiorinnai.LocalWaterHeater], object]
] = {
    "get_status": lambda local, _: local.get_status(),
    "get_system_info": lambda local, _: local.get_system_info(),
    "check_connection": lambda local, _: local.check_connection(),
    "set_temperature": lambda local, status: local.set_temperature(
        status, temperature=120
    ),
    "start_recirculation": lambda local, status: local.start_recirculation(status),
    "stop_recirculation": lambda local, status: local.stop_recirculation(status),
    "set_recirculation_duration": lambda local, status: (
        local.set_recirculation_duration(status, duration=30)
    ),
    "set_vacation_mode": lambda local, status: local.set_vacation_mode(
        status, enabled=True
    ),
    "set_operation_enabled": lambda local, status: local.set_operation_enabled(
        status, enabled=True
    ),
    "request_maintenance_retrieval": lambda local, status: (
        local.request_maintenance_retrieval(status)
    ),
}


async def call(
    name: str, local: aiorinnai.RinnaiLocalClient, status: aiorinnai.LocalWaterHeater
) -> None:
    coroutine = REQUESTS[name](local, status)
    assert asyncio.iscoroutine(coroutine)
    await coroutine


@pytest.mark.parametrize("name", REQUESTS)
async def test_each_method_raises_a_connection_error_when_refused(name: str) -> None:
    status = await snapshot()
    local = aiorinnai.RinnaiLocalClient("127.0.0.1", port=refused_port())

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await call(name, local, status)


@pytest.mark.parametrize("name", REQUESTS)
async def test_each_method_raises_a_connection_error_on_silence(name: str) -> None:
    status = await snapshot()

    async with serving(Console(lambda _: [], stay_open=True)) as console:
        with pytest.raises(aiorinnai.RinnaiConnectionError):
            await call(name, client(console, request_timeout=0.2), status)


@pytest.mark.parametrize("name", REQUESTS)
async def test_each_method_raises_an_api_error_on_an_answer_it_cannot_use(
    name: str,
) -> None:
    status = await snapshot()
    answer = [Chunk(b"#? unknown command\n")]

    async with serving(Console(lambda _: answer)) as console:
        with pytest.raises(aiorinnai.RinnaiApiError):
            await call(name, client(console), status)


def resolve_offline(host: object, *_: object, **__: object) -> object:
    """Stand in for name resolution: encode as the resolver does, then find nothing.

    The real ``socket.getaddrinfo`` encodes a name with IDNA before it asks
    the network, so a malformed name fails the same way here; a name that
    encodes is reported unknown, with no lookup sent.
    """
    if isinstance(host, str):
        host.encode("idna")
    raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")


async def test_a_host_name_nothing_resolves_says_so_without_the_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real run with the placeholder 'HOST' said only 'gaierror'."""
    monkeypatch.setattr(socket, "getaddrinfo", resolve_offline)
    local = aiorinnai.RinnaiLocalClient("water-heater.invalid")

    with pytest.raises(aiorinnai.RinnaiConnectionError) as caught:
        await local.get_status()

    message = str(caught.value)
    assert "host name could not be found" in message
    assert "gaierror" not in message
    assert "water-heater.invalid" not in message


async def library_error(call: Awaitable[None]) -> aiorinnai.RinnaiError | None:
    """Await ``call``; return the library error it raised, letting any other out."""
    try:
        await call
    except aiorinnai.RinnaiError as err:
        return err
    return None


@settings(max_examples=200, deadline=None)
@given(host=st.text(min_size=1, max_size=300))
def test_no_host_raises_anything_but_a_library_error(host: str) -> None:
    """Invariant: whatever the host, only a RinnaiError leaves the client."""
    local = aiorinnai.RinnaiLocalClient(host, request_timeout=1.0)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, "getaddrinfo", resolve_offline)
        failure = asyncio.run(library_error(local.check_connection()))

    assert isinstance(failure, aiorinnai.RinnaiError)


@given(port=st.integers())
def test_no_port_raises_anything_but_a_validation_error(port: int) -> None:
    """Invariant: a port is a client, or the validation error, never another error."""
    try:
        aiorinnai.RinnaiLocalClient("127.0.0.1", port=port)
    except aiorinnai.RinnaiValidationError:
        assert not 0 < port < 65536
