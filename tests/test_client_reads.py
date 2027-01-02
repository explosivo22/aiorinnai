"""Reading the Account and its Water Heaters through RinnaiClient (seam 1).

Only the network is faked. Responses are the fixtures in tests/fixtures/,
shaped like the app's selection sets.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import aiohttp
import pytest
from aioresponses import CallbackResult
from yarl import URL

import aiorinnai
from aiorinnai import graphql
from tests.fixtures import fixture
from tests.tokens import saved_tokens

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aioresponses import aioresponses

    from aiorinnai.transport import JSONObject

APPSYNC = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)
API_KEY = "da2-dm2g4rqvjbaoxcpo4eccs3k5he"
ACCOUNT_UUID = "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c"


def client(session: aiohttp.ClientSession) -> aiorinnai.RinnaiClient:
    return aiorinnai.RinnaiClient(session=session, tokens=saved_tokens())


def graphql_calls(mock: aioresponses) -> list[JSONObject]:
    """Return the JSON body of each AppSync call, in order."""
    calls = mock.requests.get(("POST", URL(APPSYNC)), [])
    for call in calls:
        assert call.kwargs["headers"]["x-api-key"] == API_KEY
        assert "Authorization" not in call.kwargs["headers"]
    return [call.kwargs["json"] for call in calls]


async def test_get_account_looks_the_account_up_by_its_lowercased_email(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))

    account = await client(session).get_account()

    assert graphql_calls(mock) == [
        {
            "query": graphql.GET_USER_BY_EMAIL,
            "variables": {"email": "someone@example.com", "limit": 10},
        }
    ]
    assert account.id == ACCOUNT_UUID
    assert account.email == "someone@example.com"
    assert (account.firstname, account.lastname) == ("Test", "Person")


def user_pages(*pages: tuple[list[object], str | None]) -> list[JSONObject]:
    """GetUserByEmail responses, one per (items, nextToken) page."""
    return [
        {"data": {"getUserByEmail": {"items": items, "nextToken": token}}}
        for items, token in pages
    ]


async def test_get_account_follows_every_page(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    record = fixture("GetUserByEmail")["data"]["getUserByEmail"]["items"][0]
    for page in user_pages(([], "page-2"), ([record], None)):
        mock.post(APPSYNC, payload=page)

    account = await client(session).get_account()

    variables = [call["variables"] for call in graphql_calls(mock)]
    assert variables == [
        {"email": "someone@example.com", "limit": 10},
        {"email": "someone@example.com", "limit": 10, "nextToken": "page-2"},
    ]
    assert account.id == ACCOUNT_UUID


async def test_an_account_with_no_record_raises_not_found(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=user_pages(([], None))[0])

    with pytest.raises(aiorinnai.RinnaiNotFoundError):
        await client(session).get_account()


@pytest.mark.parametrize(
    "connection",
    [
        None,
        [],
        {"nextToken": None},
        {"items": {}, "nextToken": None},
        {"items": [None], "nextToken": None},
        {"items": [], "nextToken": 7},
        {"items": [{"email": "someone@example.com"}], "nextToken": None},
    ],
    ids=[
        "null",
        "not an object",
        "no items",
        "items not a list",
        "item not an object",
        "next token not a string",
        "record without id",
    ],
)
async def test_an_unreadable_account_response_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, connection: object
) -> None:
    mock.post(APPSYNC, payload={"data": {"getUserByEmail": connection}})

    with pytest.raises(aiorinnai.RinnaiApiError) as raised:
        await client(session).get_account()
    assert type(raised.value) is aiorinnai.RinnaiApiError


async def test_a_next_token_seen_before_raises_instead_of_looping(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    for page in user_pages(([], "again"), ([], "again")):
        mock.post(APPSYNC, payload=page)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).get_account()
    assert len(graphql_calls(mock)) == 2


async def test_graphql_errors_on_a_read_raise_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload={"data": None, "errors": [{"message": "Bad"}]})

    with pytest.raises(aiorinnai.RinnaiApiError, match="Bad"):
        await client(session).get_account()


SHADOW_API = "https://prod.iotapi-rinnai.us/old"
HEATER_ID = "ABC1234567"
STATUS_URL = f"{SHADOW_API}/shadow/serial/{HEATER_ID}"


def heater_responses(mock: aioresponses, *, status: JSONObject | None = None) -> None:
    """Answer one GetDevice and one shadow-by-serial read for the heater."""
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, payload=status or fixture("shadow_serial"))


def bearer(mock: aioresponses, url: str) -> list[str]:
    """Return the Authorization header of each GET to ``url``."""
    return [
        call.kwargs["headers"]["Authorization"]
        for call in mock.requests.get(("GET", URL(url)), [])
    ]


async def test_get_water_heater_reads_the_heater_and_its_module_as_the_app_does(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    tokens = saved_tokens()
    heater_responses(mock)

    heater = await aiorinnai.RinnaiClient(
        session=session, tokens=tokens
    ).get_water_heater(HEATER_ID)

    assert graphql_calls(mock) == [
        {"query": graphql.GET_DEVICE, "variables": {"id": HEATER_ID}}
    ]
    assert bearer(mock, STATUS_URL) == [f"Bearer {tokens['id_token']}"]
    (module_read,) = mock.requests[("GET", URL(STATUS_URL))]
    assert "x-api-key" not in module_read.kwargs["headers"]  # the app sends none
    assert (heater.id, heater.thing_name, heater.device_name) == (
        HEATER_ID,
        HEATER_ID,
        "Garage",
    )
    assert heater.module.online
    assert heater.module.model is aiorinnai.ModuleModel.RWM200


async def test_each_read_reports_the_module_firmware_and_its_firmware_update(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    # Stories 78-79: the app learns of a Firmware Update from the Module read
    # alone (OverviewFragment.checkFirmwareUpdateStatus), so each read is fresh.
    heater_responses(mock)
    heater_responses(mock, status={**fixture("shadow_serial"), "ota_upgrade": True})
    reader = client(session)

    before = await reader.get_water_heater(HEATER_ID)
    after = await reader.get_water_heater(HEATER_ID)

    assert before.module.module_firmware_version == "2.10"
    assert before.module.firmware_update_available is False
    assert after.module.firmware_update_available is True


async def test_an_unknown_water_heater_raises_not_found(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload={"data": {"getDevice": None}})

    with pytest.raises(aiorinnai.RinnaiNotFoundError) as raised:
        await client(session).get_water_heater("NOPE")
    assert bearer(mock, f"{SHADOW_API}/shadow/serial/NOPE") == []
    assert "NOPE" not in str(raised.value)  # a serial is personal data (§10.2)


async def test_an_empty_water_heater_id_is_refused_before_anything_is_sent(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).get_water_heater("")

    assert mock.requests == {}


async def test_the_water_heater_id_is_escaped_in_the_module_path(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(f"{SHADOW_API}/shadow/serial/A%2FB%3F", payload=fixture("shadow_serial"))

    await client(session).get_water_heater("A/B?")

    assert len(bearer(mock, f"{SHADOW_API}/shadow/serial/A%2FB%3F")) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"getDevice": []},
        {"getDevice": {**fixture("GetDevice")["data"]["getDevice"], "id": None}},
        {"getDevice": {**fixture("GetDevice")["data"]["getDevice"], "info": "?"}},
    ],
    ids=["not an object", "null id", "info not an object"],
)
async def test_an_unreadable_water_heater_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, change: JSONObject
) -> None:
    mock.post(APPSYNC, payload={"data": change})
    mock.get(STATUS_URL, payload=fixture("shadow_serial"))

    with pytest.raises(aiorinnai.RinnaiApiError) as raised:
        await client(session).get_water_heater(HEATER_ID)
    assert type(raised.value) is aiorinnai.RinnaiApiError


@pytest.mark.parametrize(
    "status",
    [{"thingName": HEATER_ID}, {"connected": "yes", "thingName": HEATER_ID}],
    ids=["no connected flag", "connected not a boolean"],
)
async def test_an_unreadable_module_status_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, status: JSONObject
) -> None:
    heater_responses(mock, status=status)

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).get_water_heater(HEATER_ID)


@pytest.mark.parametrize("status", [400, 403, 404, 429, 500, 503])
async def test_a_refused_module_read_means_offline_as_in_the_app(
    mock: aioresponses, session: aiohttp.ClientSession, status: int
) -> None:
    """apk-5.1.1.md §2.2: "Any non-200 status means not connected"."""
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, status=status, body='{"message": "Not here"}')

    heater = await client(session).get_water_heater(HEATER_ID)

    assert not heater.module.online
    assert heater.module == aiorinnai.ModuleStatus(connected=False)
    assert heater.module.raw == {}
    assert heater.info is not None  # the rest of the Water Heater still reads
    assert len(bearer(mock, STATUS_URL)) == 1  # refused, not retried


async def test_a_module_read_that_cannot_connect_still_raises(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetDevice"))
    mock.get(STATUS_URL, exception=TimeoutError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client(session).get_water_heater(HEATER_ID)


def device(heater_id: str) -> JSONObject:
    """The GetDevice record of a Water Heater with this id and thing name."""
    record = fixture("GetDevice")["data"]["getDevice"]
    return {**record, "id": heater_id, "thing_name": f"thing-{heater_id}"}


def cloud(
    mock: aioresponses,
    heater_ids: list[str],
    *,
    pages: int = 1,
    refused: Mapping[str, int] | None = None,
    unreachable: frozenset[str] = frozenset(),
) -> None:
    """Fake the Account's cloud: its record, its heaters and their Modules.

    DeviceByUser answers in ``pages`` pages. GetDevice answers by id, so
    concurrent reads get the right record in any order. The Module read of
    each heater in ``refused`` answers with that HTTP status, and that of
    each heater in ``unreachable`` cannot connect.
    """
    listed = fixture("DeviceByUser")["data"]["deviceByUser"]["items"][0]
    items = [{**listed, "id": heater_id} for heater_id in heater_ids]
    per_page = -(-len(items) // pages) if items else 0

    def respond(_url: URL, **kwargs: object) -> CallbackResult:
        body = kwargs["json"]
        assert isinstance(body, dict)
        variables = body["variables"]
        if body["query"] == graphql.GET_USER_BY_EMAIL:
            return CallbackResult(payload=fixture("GetUserByEmail"))
        if body["query"] == graphql.DEVICE_BY_USER:
            page = int(variables.get("nextToken", "0"))
            start = page * per_page
            token = str(page + 1) if page + 1 < pages else None
            connection = {"items": items[start : start + per_page], "nextToken": token}
            return CallbackResult(payload={"data": {"deviceByUser": connection}})
        assert body["query"] == graphql.GET_DEVICE
        return CallbackResult(payload={"data": {"getDevice": device(variables["id"])}})

    mock.post(APPSYNC, callback=respond, repeat=True)
    for heater_id in heater_ids:
        url = f"{SHADOW_API}/shadow/serial/{heater_id}"
        if heater_id in unreachable:
            mock.get(url, exception=aiohttp.ClientConnectionError(), repeat=True)
        elif refused and heater_id in refused:
            mock.get(url, status=refused[heater_id])
        else:
            status = {**fixture("shadow_serial"), "thingName": f"thing-{heater_id}"}
            mock.get(url, payload=status)


async def test_get_water_heaters_reads_every_heater_of_the_account(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cloud(mock, ["H1", "H2", "H3"], pages=2)

    heaters = await client(session).get_water_heaters()

    assert [(heater.id, heater.module.thing_name) for heater in heaters] == [
        ("H1", "thing-H1"),
        ("H2", "thing-H2"),
        ("H3", "thing-H3"),
    ]
    calls = graphql_calls(mock)
    assert [call["variables"] for call in calls[:3]] == [
        {"email": "someone@example.com", "limit": 10},
        {"user_uuid": ACCOUNT_UUID},
        {"user_uuid": ACCOUNT_UUID, "nextToken": "1"},
    ]
    assert [call["query"] for call in calls[1:3]] == [graphql.DEVICE_BY_USER] * 2
    assert sorted(call["variables"]["id"] for call in calls[3:]) == ["H1", "H2", "H3"]


async def test_an_account_with_no_water_heaters_has_an_empty_list(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cloud(mock, [])

    assert await client(session).get_water_heaters() == []


async def test_a_listed_water_heater_without_an_id_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    mock.post(
        APPSYNC,
        payload={"data": {"deviceByUser": {"items": [{"id": 7}], "nextToken": None}}},
    )

    with pytest.raises(aiorinnai.RinnaiApiError):
        await client(session).get_water_heaters()


async def test_one_offline_water_heater_leaves_the_others_online(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cloud(mock, ["H1", "H2"], refused={"H2": 404})

    heaters = await client(session).get_water_heaters()

    assert [(heater.id, heater.module.online) for heater in heaters] == [
        ("H1", True),
        ("H2", False),
    ]


async def test_one_unreachable_water_heater_raises_one_library_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    cloud(mock, ["H1", "H2"], unreachable=frozenset({"H2"}))

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client(session).get_water_heaters()


async def test_a_listed_water_heater_the_cloud_no_longer_knows_raises_not_found(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    listed = fixture("DeviceByUser")
    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    mock.post(APPSYNC, payload=listed)
    mock.post(APPSYNC, payload={"data": {"getDevice": None}})

    with pytest.raises(aiorinnai.RinnaiNotFoundError):
        await client(session).get_water_heaters()


async def test_cancelling_get_water_heaters_cancels_its_reads(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    reading = asyncio.Event()

    async def hang(_url: URL, **_kwargs: object) -> CallbackResult:
        reading.set()
        await asyncio.sleep(10)
        return CallbackResult(payload=fixture("GetDevice"))

    mock.post(APPSYNC, payload=fixture("GetUserByEmail"))
    mock.post(APPSYNC, payload=fixture("DeviceByUser"))
    mock.post(APPSYNC, callback=hang)
    poll = asyncio.create_task(client(session).get_water_heaters())
    await reading.wait()  # the heater read is in flight, inside the TaskGroup

    poll.cancel()

    with pytest.raises(asyncio.CancelledError):
        await poll


CLIENT = aiorinnai.RinnaiClient
"""The client whose methods REQUESTS calls (tests/test_error_categories.py)."""

# Every read by method name, with valid arguments, for the tests that apply to
# all. tests/test_error_categories.py checks every method is here.
type Call = Callable[[aiorinnai.RinnaiClient], Awaitable[object]]
REQUESTS: dict[str, Call] = {
    "get_account": lambda c: c.get_account(),
    "get_water_heater": lambda c: c.get_water_heater(HEATER_ID),
    "get_water_heaters": lambda c: c.get_water_heaters(),
    "get_alert_history": lambda c: c.get_alert_history(HEATER_ID),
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
async def test_a_refused_read_raises_by_category_and_is_not_retried(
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
    assert len(graphql_calls(mock)) == 1


async def test_a_read_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession, call: Call
) -> None:
    mock.post(APPSYNC, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await call(client(session))
    assert len(graphql_calls(mock)) == 2  # one retry, the default
