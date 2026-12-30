"""Alert History through RinnaiClient (seam 1).

Only the network is faked. The request is the app's ``AlertDetailFragment``:
``ErrorByDate`` with the Water Heater's id and ``sortDirection: DESC``
(docs/reference/apk-5.1.1.md §3), so the newest Alert comes first.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import aiohttp
import pytest

import aiorinnai
from aiorinnai import Alert, AlertKind, graphql
from tests.fixtures import fixture
from tests.test_client_reads import APPSYNC, client, graphql_calls

if TYPE_CHECKING:
    from aioresponses import aioresponses

    from aiorinnai.transport import JSONObject

HEATER_ID = "ABC1234567"
FIRST_PAGE = {"serial_id": HEATER_ID, "sortDirection": "DESC"}


def pages(*pages: tuple[list[object], str | None]) -> list[JSONObject]:
    """ErrorByDate responses, one per (items, nextToken) page."""
    return [
        {"data": {"errorByDate": {"items": items, "nextToken": token}}}
        for items, token in pages
    ]


async def test_get_alert_history_sends_the_apps_query_and_keeps_its_order(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=fixture("ErrorByDate"))

    history = await client(session).get_alert_history(HEATER_ID)

    assert graphql_calls(mock) == [
        {"query": graphql.ERROR_BY_DATE, "variables": FIRST_PAGE}
    ]
    assert [entry.alert for entry in history] == [
        Alert(kind=AlertKind.ERROR, code="11"),
        Alert(kind=AlertKind.WARNING, code="LC"),
    ]
    assert [entry.created_at for entry in history] == [
        "2026-12-20T08:15:30.123Z",
        "2026-11-02T19:40:00.000Z",
    ]


async def test_get_alert_history_follows_every_page(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    newer, older = fixture("ErrorByDate")["data"]["errorByDate"]["items"]
    for page in pages(([newer], "page-2"), ([older], None)):
        mock.post(APPSYNC, payload=page)

    history = await client(session).get_alert_history(HEATER_ID)

    assert [call["variables"] for call in graphql_calls(mock)] == [
        FIRST_PAGE,
        {**FIRST_PAGE, "nextToken": "page-2"},
    ]
    assert [entry.id for entry in history] == [newer["id"], older["id"]]


async def test_a_water_heater_with_no_alerts_has_an_empty_history(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, payload=pages(([], None))[0])

    assert await client(session).get_alert_history(HEATER_ID) == []


async def test_an_empty_water_heater_id_is_refused_before_anything_is_sent(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    with pytest.raises(aiorinnai.RinnaiValidationError):
        await client(session).get_alert_history("")

    assert graphql_calls(mock) == []


@pytest.mark.parametrize(
    "response",
    [
        {"data": None, "errors": [{"message": "Bad"}]},
        {"data": {"errorByDate": None}},
        {"data": {"errorByDate": {"items": [{"id": "x"}], "nextToken": None}}},
        {
            "data": {
                "errorByDate": {
                    "items": [
                        {
                            **fixture("ErrorByDate")["data"]["errorByDate"]["items"][0],
                            "error_code": 11,
                        }
                    ],
                    "nextToken": None,
                }
            }
        },
    ],
    ids=["graphql errors", "no connection", "entry without fields", "code a number"],
)
async def test_an_unreadable_alert_history_raises_the_api_error(
    mock: aioresponses, session: aiohttp.ClientSession, response: JSONObject
) -> None:
    mock.post(APPSYNC, payload=response)

    with pytest.raises(aiorinnai.RinnaiApiError) as raised:
        await client(session).get_alert_history(HEATER_ID)
    assert type(raised.value) is aiorinnai.RinnaiApiError


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (500, aiorinnai.RinnaiConnectionError),
        (400, aiorinnai.RinnaiApiError),
        (401, aiorinnai.RinnaiApiError),  # AppSync takes no Account token
    ],
)
async def test_a_refused_alert_history_raises_by_category(
    mock: aioresponses,
    session: aiohttp.ClientSession,
    status: int,
    error: type[aiorinnai.RinnaiError],
) -> None:
    mock.post(APPSYNC, status=status)

    with pytest.raises(error) as raised:
        await client(session).get_alert_history(HEATER_ID)
    assert type(raised.value) is error
    assert len(graphql_calls(mock)) == 1


async def test_an_alert_history_that_cannot_connect_raises_the_connection_error(
    mock: aioresponses, session: aiohttp.ClientSession
) -> None:
    mock.post(APPSYNC, exception=aiohttp.ClientConnectionError(), repeat=True)

    with pytest.raises(aiorinnai.RinnaiConnectionError):
        await client(session).get_alert_history(HEATER_ID)
