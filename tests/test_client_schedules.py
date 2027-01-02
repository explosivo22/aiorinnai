"""Recirculation Schedules through RinnaiClient (seam 1).

Only the network is faked. Requests are the app's, from the decompiled
``CreateScheduleFragment`` and ``ScheduleFragment`` (docs/reference/
apk-5.1.1.md §4.1): the shadow PATCH first, then, once it is accepted, the
GraphQL mutation; toggling and deleting send only their mutation.
"""

from __future__ import annotations

import dataclasses
import json
import uuid
from datetime import UTC, datetime, time
from typing import TYPE_CHECKING, Any

import aiohttp
import pytest
from yarl import URL

import aiorinnai
from aiorinnai import Weekday, graphql
from tests.fixtures import fixture
from tests.test_client_commands import (
    COGNITO,
    SHADOW,
    accept,
    client,
    patches,
    water_heater,
)
from tests.tokens import refreshed

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioresponses import aioresponses

    from aiorinnai.transport import JSONObject

APPSYNC = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)

# Sunday 27 December 2026, 18:00: inside a Sunday 17:30-19:00 window.
SUNDAY_EVENING = datetime(2026, 12, 27, 18, 0)  # noqa: DTZ001  # wall-clock time
# Tuesday 29 December 2026, 18:00: the same time on a day it does not run.
TUESDAY_EVENING = datetime(2026, 12, 29, 18, 0)  # noqa: DTZ001  # as above

EVENINGS: dict[str, Any] = {
    "name": "Evenings",
    "days": [Weekday.SATURDAY, Weekday.SUNDAY],
    "start": time(17, 30),
    "end": time(19, 0),
}


def mutations(mock: aioresponses) -> list[JSONObject]:
    """Return the JSON body of each AppSync call, checking its API key."""
    calls = mock.requests.get(("POST", URL(APPSYNC)), [])
    for call in calls:
        assert "Authorization" not in call.kwargs["headers"]
    return [call.kwargs["json"] for call in calls]


def created(mock: aioresponses) -> None:
    mock.post(APPSYNC, payload=fixture("CreateDeviceSchedule"))


async def test_create_sends_the_apps_shadow_command_then_its_mutation(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    created(mock)

    schedule = await client(session).create_recirculation_schedule(
        water_heater(), **EVENINGS, now=TUESDAY_EVENING
    )

    assert patches(mock) == [{"schedule_enabled": True}]
    (body,) = mutations(mock)
    assert body["query"] == graphql.CREATE_DEVICE_SCHEDULE
    sent = body["variables"]["input"]
    assert uuid.UUID(sent.pop("id")).version == 4  # the app's random UUID
    assert sent == {
        "serial_id": "ABC1234567",
        "name": "Evenings",
        "days": ["{0=Su,6=S}"],
        "times": ["{start=17:30,end=19:00}"],
        "schedule_date": "29/12/2026 18:00",
        "active": True,
    }
    assert body["variables"].keys() == {"input"}
    assert schedule.name == "Evenings"
    assert schedule.days == (Weekday.SUNDAY, Weekday.SATURDAY)
    assert schedule.times == aiorinnai.TimeWindow(start=time(17, 30), end=time(19, 0))


@pytest.mark.parametrize(
    "now",
    [
        SUNDAY_EVENING,
        datetime(2026, 12, 27, 17, 30),  # noqa: DTZ001  # the first minute
        datetime(2026, 12, 27, 19, 0, 59),  # noqa: DTZ001  # the last minute
        datetime(2026, 12, 27, 18, 0, tzinfo=UTC),  # its own wall-clock time
    ],
)
async def test_create_starts_recirculation_when_now_is_inside_the_window(
    mock: aioresponses, session: aiohttp.ClientSession, now: datetime
) -> None:
    accept(mock)
    created(mock)

    await client(session).create_recirculation_schedule(
        water_heater(), **EVENINGS, now=now
    )

    assert patches(mock) == [
        {"schedule_enabled": True, "set_recirculation_enabled": True}
    ]


@pytest.mark.parametrize(
    "now",
    [
        TUESDAY_EVENING,
        datetime(2026, 12, 27, 17, 29, 59),  # noqa: DTZ001  # a minute early
        datetime(2026, 12, 27, 19, 1),  # noqa: DTZ001  # a minute late
    ],
)
async def test_create_leaves_recirculation_alone_outside_the_window(
    mock: aioresponses, session: aiohttp.ClientSession, now: datetime
) -> None:
    accept(mock)
    created(mock)

    await client(session).create_recirculation_schedule(
        water_heater(), **EVENINGS, now=now
    )

    assert patches(mock) == [{"schedule_enabled": True}]


async def test_create_without_now_uses_the_local_clock(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    created(mock)
    before = datetime.now()  # noqa: DTZ005  # the local clock, as the app uses

    await client(session).create_recirculation_schedule(water_heater(), **EVENINGS)

    (body,) = mutations(mock)
    stamp = datetime.strptime(  # noqa: DTZ007  # a wall-clock stamp
        body["variables"]["input"]["schedule_date"], "%d/%m/%Y %H:%M"
    )
    assert before.replace(second=0, microsecond=0) <= stamp <= datetime.now()  # noqa: DTZ005


async def test_create_trims_the_name_as_the_app_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    created(mock)

    await client(session).create_recirculation_schedule(
        water_heater(), **{**EVENINGS, "name": "  Evenings "}, now=TUESDAY_EVENING
    )

    (body,) = mutations(mock)
    assert body["variables"]["input"]["name"] == "Evenings"


async def test_days_may_be_given_as_the_apps_abbreviations(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    created(mock)

    await client(session).create_recirculation_schedule(
        water_heater(), **{**EVENINGS, "days": ["S", "Su", "S"]}, now=TUESDAY_EVENING
    )

    (body,) = mutations(mock)
    assert body["variables"]["input"]["days"] == ["{0=Su,6=S}"]


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"name": "   "},
        {"days": []},
        {"days": ["Mo"]},
        {"days": "Su"},  # a string, not a collection of days
        {"start": time(19, 0)},  # start equal to end
        {"start": time(20, 0)},  # start after end
        {"start": time(17, 30, 15)},  # seconds the app cannot write
        {"end": time(19, 0, 0, 1)},
        {"start": time(17, 30, tzinfo=UTC)},  # times are wall-clock times
    ],
)
async def test_an_invalid_schedule_is_refused_before_anything_is_sent(
    mock: aioresponses, session: aiohttp.ClientSession, changes: dict[str, object]
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).create_recirculation_schedule(
            water_heater(), **{**EVENINGS, **changes}, now=TUESDAY_EVENING
        )
    assert not mock.requests


async def test_a_refused_shadow_command_creates_nothing(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.patch(SHADOW, status=400)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).create_recirculation_schedule(
            water_heater(), **EVENINGS, now=TUESDAY_EVENING
        )
    assert mutations(mock) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"createDeviceSchedule": None}},
        {"data": {"createDeviceSchedule": "Evenings"}},
        {"data": None, "errors": [{"message": "Conditional check failed"}]},
        {"data": {"createDeviceSchedule": {"id": "x", "days": ["{1=Mo}"]}}},
    ],
)
async def test_a_create_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, payload: JSONObject
) -> None:
    accept(mock)
    mock.post(APPSYNC, payload=payload)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).create_recirculation_schedule(
            water_heater(), **EVENINGS, now=TUESDAY_EVENING
        )


async def test_a_retried_create_resends_the_same_id(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    """The id is the app's own, so a retry can never create a second schedule."""
    accept(mock)
    mock.post(APPSYNC, exception=TimeoutError())
    created(mock)

    await client(session).create_recirculation_schedule(
        water_heater(), **EVENINGS, now=TUESDAY_EVENING
    )

    first, second = mutations(mock)
    assert first == second


def weekdays() -> aiorinnai.RecirculationSchedule:
    """The fixture Water Heater's schedule: Weekdays, 06:00-08:00, Monday-Friday."""
    (schedule,) = water_heater().schedule or ()
    return schedule


def updated(mock: aioresponses) -> None:
    mock.post(APPSYNC, payload=fixture("UpdateDeviceSchedule"))


async def test_update_sends_the_apps_shadow_command_then_every_field(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    updated(mock)

    schedule = await client(session).update_recirculation_schedule(
        water_heater(), weekdays(), **EVENINGS, now=TUESDAY_EVENING
    )

    assert patches(mock) == [{"schedule_enabled": True}]
    assert mutations(mock) == [
        {
            "query": graphql.UPDATE_DEVICE_SCHEDULE,
            "variables": {
                "input": {
                    "id": "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
                    "serial_id": "ABC1234567",
                    "name": "Evenings",
                    "days": ["{0=Su,6=S}"],
                    "times": ["{start=17:30,end=19:00}"],
                    "schedule_date": "29/12/2026 18:00",
                    # No "active": an edit leaves it as it was, as in the app.
                }
            },
        }
    ]
    assert schedule.name == "Evenings"


async def test_update_keeps_what_it_is_not_given(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    updated(mock)

    await client(session).update_recirculation_schedule(
        water_heater(), weekdays(), end=time(9, 15), now=TUESDAY_EVENING
    )

    ((body,),) = [mutations(mock)]
    assert body["variables"]["input"] | {"schedule_date": None} == {
        "id": "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
        "serial_id": "ABC1234567",
        "name": "Weekdays",
        "days": ["{1=M,2=T,3=W,4=Th,5=F}"],
        "times": ["{start=06:00,end=09:15}"],
        "schedule_date": None,
    }


async def test_update_starts_recirculation_when_now_is_inside_the_new_window(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    accept(mock)
    updated(mock)

    await client(session).update_recirculation_schedule(
        water_heater(),
        weekdays(),
        days=[Weekday.SUNDAY],
        start=time(17, 0),
        end=time(19, 0),
        now=SUNDAY_EVENING,
    )

    assert patches(mock) == [
        {"schedule_enabled": True, "set_recirculation_enabled": True}
    ]


@pytest.mark.parametrize(
    "changes",
    [{"name": " "}, {"days": []}, {"start": time(8, 0)}, {"end": time(5, 0)}],
)
async def test_an_invalid_update_is_refused_before_anything_is_sent(
    mock: aioresponses, session: aiohttp.ClientSession, changes: dict[str, Any]
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).update_recirculation_schedule(
            water_heater(), weekdays(), **changes, now=TUESDAY_EVENING
        )
    assert not mock.requests


async def test_a_refused_shadow_command_updates_nothing(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.patch(SHADOW, status=500)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client(session).update_recirculation_schedule(
            water_heater(), weekdays(), name="Mornings", now=TUESDAY_EVENING
        )
    assert mutations(mock) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"updateDeviceSchedule": None}},
        {"data": None, "errors": [{"message": "Conditional check failed"}]},
    ],
)
async def test_an_update_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, payload: JSONObject
) -> None:
    accept(mock)
    mock.post(APPSYNC, payload=payload)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).update_recirculation_schedule(
            water_heater(), weekdays(), name="Mornings", now=TUESDAY_EVENING
        )


@pytest.mark.parametrize("active", [True, False])
async def test_set_active_sends_only_the_id_and_the_flag(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    active: bool,  # noqa: FBT001  # a parametrized value
) -> None:
    updated(mock)

    schedule = await client(session).set_recirculation_schedule_active(
        weekdays(), active=active
    )

    assert mutations(mock) == [
        {
            "query": graphql.UPDATE_DEVICE_SCHEDULE,
            "variables": {
                "input": {
                    "id": "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
                    "active": active,
                }
            },
        }
    ]
    assert patches(mock) == []  # the app sends no shadow command
    assert schedule.id == "7c9e6679-7425-40de-944b-e07fc1f90ae7"


async def test_delete_sends_only_the_id(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("DeleteDeviceSchedule"))

    await client(session).delete_recirculation_schedule(weekdays())

    assert mutations(mock) == [
        {
            "query": graphql.DELETE_DEVICE_SCHEDULE,
            "variables": {"input": {"id": "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f"}},
        }
    ]
    assert patches(mock) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"data": {"deleteDeviceSchedule": None}},
        {"data": None, "errors": [{"message": "Conditional check failed"}]},
    ],
)
async def test_a_delete_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, payload: JSONObject
) -> None:
    mock.post(APPSYNC, payload=payload)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).delete_recirculation_schedule(weekdays())


async def test_a_toggle_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload={"data": {"updateDeviceSchedule": None}})

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).set_recirculation_schedule_active(
            weekdays(), active=False
        )


CLIENT = aiorinnai.RinnaiClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Every schedule call by method name, with valid arguments, for the tests that
# apply to all. tests/test_error_categories.py checks every method is here.
type Call = Callable[[aiorinnai.RinnaiClient], Awaitable[object]]
REQUESTS: dict[str, Call] = {
    "create_recirculation_schedule": lambda c: c.create_recirculation_schedule(
        water_heater(), **EVENINGS, now=TUESDAY_EVENING
    ),
    "update_recirculation_schedule": lambda c: c.update_recirculation_schedule(
        water_heater(), weekdays(), name="Mornings", now=TUESDAY_EVENING
    ),
    "set_recirculation_schedule_active": lambda c: c.set_recirculation_schedule_active(
        weekdays(), active=False
    ),
    "delete_recirculation_schedule": lambda c: c.delete_recirculation_schedule(
        weekdays()
    ),
}


@pytest.fixture(params=sorted(REQUESTS))
def call(request: pytest.FixtureRequest) -> Call:
    return REQUESTS[request.param]


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (400, aiorinnai.RinnaiApiError),
        (401, aiorinnai.RinnaiApiError),  # AppSync takes no Account token
        (429, aiorinnai.RinnaiRateLimitError),
        (500, aiorinnai.RinnaiConnectionError),
    ],
)
async def test_a_refused_mutation_raises_by_category_and_is_not_retried(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    call: Call,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    accept(mock)
    mock.post(APPSYNC, status=status, repeat=True)

    with pytest.raises(error) as raised:
        await call(client(session))

    assert type(raised.value) is error
    assert len(mutations(mock)) == 1


async def test_a_mutation_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, call: Call
) -> None:
    accept(mock)
    mock.post(APPSYNC, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await call(client(session))
    assert len(mutations(mock)) == 2  # one retry, the default


async def test_an_rwm200_schedule_runs_on_quarter_hours(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    rwm200 = water_heater()  # the fixture's Module is an RWM200
    assert rwm200.recirculation_schedule_minute_step == 15
    control_r = water_heater(module={"module_model": "Control-R"})
    assert control_r.recirculation_schedule_minute_step == 1

    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).create_recirculation_schedule(
            rwm200, **{**EVENINGS, "start": time(17, 35)}, now=TUESDAY_EVENING
        )
    assert not mock.requests

    accept(mock)
    created(mock)
    await client(session).create_recirculation_schedule(
        control_r, **{**EVENINGS, "start": time(17, 35)}, now=TUESDAY_EVENING
    )
    (body,) = mutations(mock)
    assert body["variables"]["input"]["times"] == ["{start=17:35,end=19:00}"]


async def test_a_schedule_of_another_water_heater_is_not_updated(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    other = dataclasses.replace(weekdays(), serial_id="XYZ9876543")

    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).update_recirculation_schedule(
            water_heater(), other, name="Mornings", now=TUESDAY_EVENING
        )
    assert not mock.requests


SAVES: dict[str, Call] = {
    "create": REQUESTS["create_recirculation_schedule"],
    "update": REQUESTS["update_recirculation_schedule"],
}


@pytest.mark.parametrize("save", list(SAVES.values()), ids=list(SAVES))
async def test_a_refused_token_on_the_shadow_command_is_an_authentication_error(
    mock: aioresponses, session: aiohttp.ClientSession, save: Call
) -> None:
    mock.patch(SHADOW, status=403)

    with pytest.raises(aiorinnai.RinnaiAuthenticationError) as raised:
        await save(client(session))

    assert type(raised.value) is aiorinnai.RinnaiAuthenticationError
    assert mutations(mock) == []


@pytest.mark.parametrize("save", list(SAVES.values()), ids=list(SAVES))
async def test_a_401_on_the_shadow_command_refreshes_once_and_saves(
    mock: aioresponses, session: aiohttp.ClientSession, save: Call
) -> None:
    mock.patch(SHADOW, status=401)
    mock.post(COGNITO, payload=refreshed())
    accept(mock)
    saved = fixture("CreateDeviceSchedule")["data"]["createDeviceSchedule"]
    mock.post(
        APPSYNC,
        payload={
            "data": {"createDeviceSchedule": saved, "updateDeviceSchedule": saved}
        },
    )

    await save(client(session))

    assert len(mock.requests[("PATCH", URL(SHADOW))]) == 2
    assert len(mock.requests[("POST", URL(COGNITO))]) == 1
    assert len(mutations(mock)) == 1


@pytest.mark.parametrize("save", list(SAVES.values()), ids=list(SAVES))
async def test_a_revoked_refresh_token_on_the_shadow_command_is_invalid_credentials(
    mock: aioresponses, session: aiohttp.ClientSession, save: Call
) -> None:
    mock.patch(SHADOW, status=401)
    mock.post(
        COGNITO,
        status=400,
        body=json.dumps({"__type": "NotAuthorizedException", "message": "Revoked"}),
    )

    with pytest.raises(aiorinnai.RinnaiInvalidCredentialsError):
        await save(client(session))
    assert mutations(mock) == []
