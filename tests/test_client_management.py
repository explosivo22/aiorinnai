"""Renaming a Water Heater and editing the Account through RinnaiClient (seam 1).

Only the network is faked. Requests are the app's: ``EditDeviceFragment``
sends ``UpdateDevice`` with the id and the trimmed name, and
``EditUserProfileFragment.updatePersonalProfile`` sends ``UpdateRinnaiUser``
with the eleven fields its personal Save fills (docs/reference/apk-5.1.1.md
§3.2). Renaming sends no timezone (Decision, slice 9).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import aiohttp
import pytest

import aiorinnai
from aiorinnai import graphql
from tests.fixtures import fixture
from tests.test_client_commands import client, water_heater
from tests.test_client_schedules import APPSYNC, mutations

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioresponses import aioresponses


def renamed(mock: aioresponses) -> None:
    mock.post(APPSYNC, payload=fixture("UpdateDevice"))


async def test_rename_sends_the_id_and_the_trimmed_name(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    renamed(mock)

    await client(session).rename_water_heater(water_heater(), name="  Garage_2 - Main ")

    (body,) = mutations(mock)
    assert body["query"] == graphql.UPDATE_DEVICE
    assert body["variables"] == {
        "input": {"id": "ABC1234567", "device_name": "Garage_2 - Main"}
    }


@pytest.mark.parametrize("name", ["", "   ", "Garage!", "Café", "Kitchen\tSink"])
async def test_a_name_the_app_would_not_save_sends_nothing(
    mock: aioresponses, session: aiohttp.ClientSession, name: str
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).rename_water_heater(water_heater(), name=name)

    assert not mock.requests


@pytest.mark.parametrize(
    "answer",
    [
        {"data": {"updateDevice": None}},
        {"data": None, "errors": [{"message": "Not Authorized to access"}]},
    ],
)
async def test_a_rename_the_cloud_does_not_confirm_is_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, answer: object
) -> None:
    mock.post(APPSYNC, payload=answer)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).rename_water_heater(water_heater(), name="Garage")


def account(**changes: object) -> aiorinnai.Account:
    """The fixture Account: its phone, 7 digits, is one the app would refuse."""
    item = fixture("GetUserByEmail")["data"]["getUserByEmail"]["items"][0]
    return aiorinnai.Account.from_dict({**item, **changes})


def saved(mock: aioresponses) -> None:
    mock.post(APPSYNC, payload=fixture("UpdateRinnaiUser"))


async def test_update_account_sends_every_field_of_the_apps_personal_save(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    saved(mock)

    await client(session).update_account(account(), firstname="Pat", phone="3095550123")

    (body,) = mutations(mock)
    assert body["query"] == graphql.UPDATE_RINNAI_USER
    assert body["variables"] == {
        "input": {
            "id": "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c",
            "email": "someone@example.com",
            "firstname": "Pat",
            "lastname": "Person",
            "street": "1 Main St",
            "city": "Springfield",
            "state": "IL",
            # The app shows a stored "US" as its name, and saves the name.
            "country": "United States",
            "zip": "62701",
            "phone_country_code": "+1",
            "phone": "3095550123",
        }
    }


async def test_update_account_trims_every_field_as_the_app_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    saved(mock)

    await client(session).update_account(
        account(email=" someone@example.com "),
        firstname=" Pat ",
        lastname=" Smith-Jones ",
        street=" 22 Oak Ave. ",
        city=" Peoria ",
        state=" Illinois ",
        country=" United States ",
        zip_code=" 61602-1234 ",
        phone_country_code=" +1 ",
        phone=" 3095550123 ",
    )

    (body,) = mutations(mock)
    assert body["variables"]["input"] == {
        "id": "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c",
        "email": "someone@example.com",
        "firstname": "Pat",
        "lastname": "Smith-Jones",
        "street": "22 Oak Ave.",
        "city": "Peoria",
        "state": "Illinois",
        "country": "United States",
        "zip": "61602-1234",
        "phone_country_code": "+1",
        "phone": "3095550123",
    }


@pytest.mark.parametrize(
    ("stored", "zip_code"),
    [("CA", "K1A 0B1"), ("CA", "K1A0B1"), ("us", "62701"), ("Mexico", "K1A 0B1")],
)
async def test_the_zip_follows_the_countrys_pattern_as_in_the_app(
    mock: aioresponses, session: aiohttp.ClientSession, stored: str, zip_code: str
) -> None:
    saved(mock)

    await client(session).update_account(
        account(country=stored), zip_code=zip_code, phone="3095550123"
    )

    (body,) = mutations(mock)
    sent = body["variables"]["input"]
    assert sent["zip"] == zip_code
    assert sent["country"] == {"CA": "Canada"}.get(stored, stored)


GOOD_PHONE = {"phone": "3095550123"}


@pytest.mark.parametrize(
    ("record", "changes"),
    [
        ({}, {}),  # the fixture's 7-digit phone
        ({}, {**GOOD_PHONE, "firstname": " "}),
        ({}, {**GOOD_PHONE, "firstname": "Pat2"}),
        ({}, {**GOOD_PHONE, "firstname": "Zoë"}),
        ({}, {**GOOD_PHONE, "firstname": "P" * 26}),
        ({}, {**GOOD_PHONE, "lastname": "S" * 31}),
        ({}, {**GOOD_PHONE, "lastname": ""}),
        ({"email": None}, GOOD_PHONE),
        ({"email": "not-an-email"}, GOOD_PHONE),
        ({}, {**GOOD_PHONE, "street": ""}),
        ({}, {**GOOD_PHONE, "street": "22 Oak Ave ½"}),
        ({}, {**GOOD_PHONE, "city": "Peoria!"}),
        ({"city": None}, GOOD_PHONE),
        ({}, {**GOOD_PHONE, "state": "  "}),
        ({}, {**GOOD_PHONE, "country": ""}),
        ({}, {**GOOD_PHONE, "zip_code": ""}),
        ({}, {**GOOD_PHONE, "zip_code": "6270"}),
        ({}, {**GOOD_PHONE, "zip_code": "62701-12"}),
        ({}, {**GOOD_PHONE, "zip_code": "٦٢٧٠١"}),  # Arabic-Indic digits
        ({"country": "CA"}, {**GOOD_PHONE, "zip_code": "62701"}),
        ({}, {**GOOD_PHONE, "phone_country_code": ""}),
        ({}, {"phone": ""}),
        ({}, {"phone": "309555012"}),
        ({}, {"phone": "309555012x"}),
        (
            {},
            {"phone": "".join(chr(0xFF10 + int(digit)) for digit in "3095550123")},
        ),  # fullwidth digits
    ],
)
async def test_details_the_app_would_not_save_send_nothing(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    record: dict[str, object],
    changes: dict[str, str],
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).update_account(account(**record), **changes)

    assert not mock.requests


async def test_a_dealers_account_is_refused_as_the_personal_save_is_not_its_own(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).update_account(
            account(roles=["EndUser", "Dealer"]), **GOOD_PHONE
        )

    assert not mock.requests


@pytest.mark.parametrize(
    "answer",
    [
        {"data": {"updateRinnaiUser": None}},
        {"data": None, "errors": [{"message": "Not Authorized to access"}]},
    ],
)
async def test_details_the_cloud_do_not_confirm_are_an_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, answer: object
) -> None:
    mock.post(APPSYNC, payload=answer)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).update_account(account(), **GOOD_PHONE)


CLIENT = aiorinnai.RinnaiClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Both mutations by method name, with valid arguments, for the tests that
# apply to each. tests/test_error_categories.py checks every method is here.
type Call = Callable[[aiorinnai.RinnaiClient], Awaitable[None]]
REQUESTS: dict[str, Call] = {
    "rename_water_heater": lambda c: c.rename_water_heater(
        water_heater(), name="Garage"
    ),
    "update_account": lambda c: c.update_account(account(), **GOOD_PHONE),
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
    mock.post(APPSYNC, status=status, repeat=True)

    with pytest.raises(error) as raised:
        await call(client(session))

    assert type(raised.value) is error
    assert len(mutations(mock)) == 1


async def test_a_mutation_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, call: Call
) -> None:
    mock.post(APPSYNC, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await call(client(session))
    assert len(mutations(mock)) == 2  # one retry, the default
