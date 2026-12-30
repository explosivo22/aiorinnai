"""The GraphQL documents match the app's (CODING_STANDARDS.md §12.13, story 113).

The library sends each operation exactly as APK 5.1.1 does, except that it
selects none of the third-party secrets nothing uses (spec 0001, GraphQL
documents; CODING_STANDARDS.md §10.4).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from aiorinnai import graphql

REFERENCE = Path(__file__).resolve().parent.parent / "docs" / "reference" / "graphql"

# Selected by the app, dropped by the library: SmartThings tokens and OAuth
# callback values.
DROPPED: tuple[str, ...] = (
    "st_accesstoken",
    "st_refreshtoken",
    "callbackurl_oauthtoken",
    "callbackurl_statecallback",
)

DOCUMENTS = {
    "GetUserByEmail": graphql.GET_USER_BY_EMAIL,
    "DeviceByUser": graphql.DEVICE_BY_USER,
    "GetDevice": graphql.GET_DEVICE,
    "ErrorByDate": graphql.ERROR_BY_DATE,
    "CreateDeviceSchedule": graphql.CREATE_DEVICE_SCHEDULE,
    "UpdateDeviceSchedule": graphql.UPDATE_DEVICE_SCHEDULE,
    "DeleteDeviceSchedule": graphql.DELETE_DEVICE_SCHEDULE,
}


def without_dropped(document: str) -> str:
    for name in DROPPED:
        document = re.sub(rf" {name}(?= )", "", document)
    return document


@pytest.mark.parametrize(("operation", "document"), DOCUMENTS.items())
def test_each_document_is_the_apps_without_its_third_party_secrets(
    operation: str, document: str
) -> None:
    app = (REFERENCE / f"{operation}.graphql").read_text(encoding="utf-8").strip()

    assert document == without_dropped(app)


@pytest.mark.parametrize("document", DOCUMENTS.values())
def test_no_document_selects_a_third_party_secret(document: str) -> None:
    for name in DROPPED:
        assert name not in document.split()


def test_the_app_documents_do_select_the_dropped_fields() -> None:
    """Guards the drift test: dropping must remove something real."""
    app = (REFERENCE / "GetDevice.graphql").read_text(encoding="utf-8")

    for name in DROPPED:
        assert f" {name} " in app
