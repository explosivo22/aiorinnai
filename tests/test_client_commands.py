"""Shadow commands through RinnaiClient (seam 1).

Only the network is faked. Each payload is the app's, copied from
docs/reference/apk-5.1.1.md §4; the PATCH goes to the app's shadow URL with
the ID token as Bearer (§2.2).
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

import aiohttp
import pytest
from yarl import URL

import aiorinnai
from tests.fixtures import fixture
from tests.tokens import SECRET_HASH_ACCOUNT_ID, claims, refreshed, saved_tokens

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioresponses import aioresponses

    from aiorinnai.transport import JSONObject

SHADOW = "https://prod.iotapi-rinnai.us/old/thing/ABC1234567/shadow"
COGNITO = "https://cognito-idp.us-east-1.amazonaws.com/"

# One token set for the client and the checks on what it sent: a token
# minted again a second later carries another ``exp``, so a fresh
# saved_tokens() in a check would fail whenever a second boundary fell
# between the two. An hour's lifetime outlasts the suite.
TOKENS = saved_tokens()


def client(session: aiohttp.ClientSession) -> aiorinnai.RinnaiClient:
    return aiorinnai.RinnaiClient(session=session, tokens=TOKENS)


def water_heater(
    *, shadow: JSONObject | None = None, module: JSONObject | None = None
) -> aiorinnai.WaterHeater:
    """The fixture Water Heater, with shadow fields or Module status changed."""
    record: JSONObject = fixture("GetDevice")["data"]["getDevice"]
    record["shadow"] = {**record["shadow"], **(shadow or {})}
    status = {**fixture("shadow_serial"), **(module or {})}
    return aiorinnai.WaterHeater.from_dict({**record, "module": status})


def patches(mock: aioresponses, url: str = SHADOW) -> list[object]:
    """Return the JSON body of each PATCH to ``url``, checking its Bearer."""
    calls = mock.requests.get(("PATCH", URL(url)), [])
    for call in calls:
        assert call.kwargs["headers"]["Authorization"] == (
            f"Bearer {TOKENS['id_token']}"
        )
        assert "x-api-key" not in call.kwargs["headers"]
    return [call.kwargs["json"] for call in calls]


def accept(mock: aioresponses, times: int = 1) -> None:
    """Answer the next ``times`` PATCHes as the cloud does: HTTP 200."""
    for _ in range(times):
        mock.patch(SHADOW, body="success")


async def test_set_temperature_sends_the_apps_payload(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).set_temperature(water_heater(), temperature=125)

    assert patches(mock) == [
        {"set_priority_status": True, "set_domestic_temperature": 125}
    ]


async def test_a_celsius_temperature_is_sent_as_its_fahrenheit_option(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).set_temperature(
        water_heater(), temperature=49, unit=aiorinnai.TemperatureUnit.CELSIUS
    )

    assert patches(mock) == [
        {"set_priority_status": True, "set_domestic_temperature": 120}
    ]


async def test_a_temperature_within_the_water_heaters_own_limits_is_sent(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    hot = water_heater(shadow={"maximum_domestic_temperature": "185"})

    await client(session).set_temperature(hot, temperature=185)

    assert patches(mock) == [
        {"set_priority_status": True, "set_domestic_temperature": 185}
    ]


async def test_limits_that_leave_nothing_still_let_a_wheel_value_through(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    inverted = water_heater(
        shadow={
            "minimum_domestic_temperature": "140",
            "maximum_domestic_temperature": "120",
        }
    )

    await client(session).set_temperature(inverted, temperature=185)

    assert patches(mock) == [
        {"set_priority_status": True, "set_domestic_temperature": 185}
    ]


@pytest.mark.parametrize(
    ("temperature", "unit"),
    [
        (121, aiorinnai.TemperatureUnit.FAHRENHEIT),
        (120.5, aiorinnai.TemperatureUnit.FAHRENHEIT),
        (145, aiorinnai.TemperatureUnit.FAHRENHEIT),  # above the shadow's 140
        (48, aiorinnai.TemperatureUnit.CELSIUS),
    ],
)
async def test_a_temperature_the_water_heater_does_not_offer_sends_nothing(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    temperature: float,
    unit: aiorinnai.TemperatureUnit,
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).set_temperature(
            water_heater(), temperature=temperature, unit=unit
        )
    assert not mock.requests


async def test_start_recirculation_sends_only_the_enabled_flag(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).start_recirculation(water_heater())

    assert patches(mock) == [{"set_recirculation_enabled": True}]


async def test_start_recirculation_with_a_duration_sets_it_then_starts(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock, times=2)

    await client(session).start_recirculation(water_heater(), duration=45)

    assert patches(mock) == [
        {"recirculation_duration": 45, "set_recirculation_enabled": False},
        {"set_recirculation_enabled": True},
    ]


async def test_stop_recirculation_clears_the_enabled_flag(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).stop_recirculation(water_heater())

    assert patches(mock) == [{"set_recirculation_enabled": False}]


async def test_set_recirculation_duration_sends_the_apps_payload(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).set_recirculation_duration(water_heater(), duration=60)

    assert patches(mock) == [
        {"recirculation_duration": 60, "set_recirculation_enabled": False}
    ]


async def test_a_control_r_module_offers_the_longer_durations(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    control_r = water_heater(module={"module_model": "Control-R"})

    await client(session).set_recirculation_duration(control_r, duration=360)

    assert patches(mock) == [
        {"recirculation_duration": 360, "set_recirculation_enabled": False}
    ]


@pytest.mark.parametrize("duration", [10, 120, 0])  # 120 is not offered on RWM200
async def test_a_duration_the_module_does_not_offer_sends_nothing(
    mock: aioresponses, session: aiohttp.ClientSession, duration: int
) -> None:
    rinnai = client(session)
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await rinnai.set_recirculation_duration(water_heater(), duration=duration)
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await rinnai.start_recirculation(water_heater(), duration=duration)
    assert not mock.requests


async def test_a_failed_duration_does_not_start_recirculation(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.patch(SHADOW, status=400)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).start_recirculation(water_heater(), duration=15)
    assert patches(mock) == [
        {"recirculation_duration": 15, "set_recirculation_enabled": False}
    ]


@pytest.mark.parametrize(
    ("enabled", "payload"),
    [
        (True, {"schedule_holiday": True}),
        (False, {"schedule_holiday": False, "schedule_enabled": True}),
    ],
)
async def test_set_vacation_mode_sends_the_apps_payloads(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    enabled: bool,  # noqa: FBT001  # a parametrized value
    payload: JSONObject,
) -> None:
    accept(mock)

    await client(session).set_vacation_mode(water_heater(), enabled=enabled)

    assert patches(mock) == [payload]


@pytest.mark.parametrize("enabled", [True, False])
async def test_set_operation_enabled_sends_the_operation_flag(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    enabled: bool,  # noqa: FBT001  # a parametrized value
) -> None:
    accept(mock)

    await client(session).set_operation_enabled(water_heater(), enabled=enabled)

    assert patches(mock) == [{"set_operation_enabled": enabled}]


async def test_request_maintenance_retrieval_sends_its_flag(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)

    await client(session).request_maintenance_retrieval(water_heater())

    assert patches(mock) == [{"do_maintenance_retrieval": True}]


@pytest.mark.parametrize(
    "timezone", [aiorinnai.Timezone.NEWFOUNDLAND, "MST7"], ids=["enum", "string"]
)
async def test_set_timezone_sends_the_posix_string(
    mock: aioresponses, session: aiohttp.ClientSession, timezone: str
) -> None:
    accept(mock)

    await client(session).set_timezone(water_heater(), timezone=timezone)

    (sent,) = patches(mock)
    assert sent == {"timezone": str(timezone)}
    assert isinstance(sent, dict)
    assert type(sent["timezone"]) is str  # the POSIX string, not the enum


@pytest.mark.parametrize("timezone", ["America/Chicago", "UTC", ""])
async def test_a_timezone_off_the_apps_list_sends_nothing(
    mock: aioresponses, session: aiohttp.ClientSession, timezone: str
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).set_timezone(water_heater(), timezone=timezone)
    assert not mock.requests


CLIENT = aiorinnai.RinnaiClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Every command by method name, with valid arguments, for the tests that apply
# to them all. tests/test_error_categories.py checks every method is here.
type Command = Callable[
    [aiorinnai.RinnaiClient, aiorinnai.WaterHeater], Awaitable[None]
]
REQUESTS: dict[str, Command] = {
    "set_temperature": lambda c, h: c.set_temperature(h, temperature=120),
    "start_recirculation": lambda c, h: c.start_recirculation(h),
    "stop_recirculation": lambda c, h: c.stop_recirculation(h),
    "set_recirculation_duration": lambda c, h: c.set_recirculation_duration(
        h, duration=15
    ),
    "set_vacation_mode": lambda c, h: c.set_vacation_mode(h, enabled=True),
    "set_operation_enabled": lambda c, h: c.set_operation_enabled(h, enabled=True),
    "request_maintenance_retrieval": lambda c, h: c.request_maintenance_retrieval(h),
    "set_timezone": lambda c, h: c.set_timezone(h, timezone=aiorinnai.Timezone.GUAM),
}


@pytest.fixture(params=sorted(REQUESTS))
def command(request: pytest.FixtureRequest) -> Command:
    return REQUESTS[request.param]


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, aiorinnai.RinnaiApiError),
        (404, aiorinnai.RinnaiApiError),
        (403, aiorinnai.RinnaiAuthenticationError),
        (429, aiorinnai.RinnaiRateLimitError),
        (500, aiorinnai.RinnaiConnectionError),
        (503, aiorinnai.RinnaiConnectionError),
    ],
)
async def test_a_refused_command_raises_by_category_and_is_not_retried(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    command: Command,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.patch(SHADOW, status=status, repeat=True)

    with pytest.raises(error) as raised:
        await command(client(session), water_heater())

    assert type(raised.value) is error
    assert len(patches(mock)) == 1


async def test_a_command_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, command: Command
) -> None:
    mock.patch(SHADOW, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await command(client(session), water_heater())
    assert len(patches(mock)) == 2  # one retry, the default


async def test_a_timed_out_command_is_retried_once(
    mock: aioresponses, session: aiohttp.ClientSession, command: Command
) -> None:
    mock.patch(SHADOW, exception=TimeoutError())
    mock.patch(SHADOW, body="success", repeat=True)

    await command(client(session), water_heater())

    assert len(patches(mock)) == 2


async def test_a_401_refreshes_once_and_resends_the_command(
    mock: aioresponses, session: aiohttp.ClientSession, command: Command
) -> None:
    mock.patch(SHADOW, status=401)
    mock.post(COGNITO, payload=refreshed())
    mock.patch(SHADOW, body="success", repeat=True)

    await command(client(session), water_heater())

    calls = mock.requests[("PATCH", URL(SHADOW))]
    bearers = [call.kwargs["headers"]["Authorization"] for call in calls]
    assert bearers[0] == f"Bearer {TOKENS['id_token']}"
    assert claims(bearers[1].removeprefix("Bearer "))["name"] == "refreshed"
    assert calls[0].kwargs["json"] == calls[1].kwargs["json"]


async def test_a_second_401_raises_the_authentication_error(
    mock: aioresponses, session: aiohttp.ClientSession, command: Command
) -> None:
    mock.patch(SHADOW, status=401, repeat=True)
    mock.post(COGNITO, payload=refreshed())

    with pytest.raises(aiorinnai.RinnaiAuthenticationError):
        await command(client(session), water_heater())
    assert len(mock.requests[("POST", URL(COGNITO))]) == 1


async def test_a_revoked_refresh_token_raises_invalid_credentials(
    mock: aioresponses, session: aiohttp.ClientSession, command: Command
) -> None:
    mock.patch(SHADOW, status=401)
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await command(client(session), water_heater())


async def test_a_command_carries_the_clients_own_timeout(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    rinnai = aiorinnai.RinnaiClient(session=session, tokens=TOKENS, request_timeout=4.5)

    await rinnai.stop_recirculation(water_heater())

    (call,) = mock.requests[("PATCH", URL(SHADOW))]
    assert call.kwargs["timeout"] == aiohttp.ClientTimeout(total=4.5)


async def test_the_thing_name_is_escaped_in_the_path(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    record: JSONObject = fixture("GetDevice")["data"]["getDevice"]
    record["thing_name"] = "a/b?c"
    odd = aiorinnai.WaterHeater.from_dict(
        {**record, "module": fixture("shadow_serial")}
    )
    url = "https://prod.iotapi-rinnai.us/old/thing/a%2Fb%3Fc/shadow"
    mock.patch(url, body="success")

    await client(session).stop_recirculation(odd)

    assert patches(mock, url) == [{"set_recirculation_enabled": False}]


async def test_no_secret_reaches_the_log_or_an_error_on_a_command(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aiorinnai")
    tokens = saved_tokens()
    mock.patch(SHADOW, status=401, repeat=True)
    mock.post(COGNITO, payload=refreshed(refresh_token=True))
    rinnai = aiorinnai.RinnaiClient(session=session, tokens=tokens)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError) as rejected:
        await rinnai.set_temperature(water_heater(), temperature=120)

    current = rinnai.tokens
    assert current is not None
    secrets = {
        tokens["id_token"],
        tokens["access_token"],
        tokens["refresh_token"],
        current["id_token"],
        current["access_token"],
        current["refresh_token"],
        SECRET_HASH_ACCOUNT_ID,
    }
    texts = [caplog.text, repr(rinnai)]
    chain: BaseException | None = rejected.value
    while chain is not None:
        texts += [str(chain), repr(chain)]
        chain = chain.__cause__ or chain.__context__
    for text in texts:
        for secret in secrets:
            assert secret not in text
