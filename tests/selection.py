"""Read the field tree a GraphQL document selects, to shape fixtures by it.

Usage: python -m tests.selection OPERATION   (GetUserByEmail, DeviceByUser, ...)
prints a skeleton response, every leaf null, to fill in as a new fixture.

Handles what the app's documents use: one operation, arguments, and nested
selection sets; no fragments, aliases or directives.
"""

from __future__ import annotations

import json
import re
import sys
from typing import TYPE_CHECKING

from aiorinnai import graphql

if TYPE_CHECKING:
    from collections.abc import Iterator

# A field's selections, or None for a leaf.
type Selection = dict[str, Selection | None]

_SYMBOL = re.compile(r"\(|\)|\{|\}|[_A-Za-z][_0-9A-Za-z]*")


def selection(document: str) -> Selection:
    """Return the fields ``document`` selects, nested as it nests them."""
    symbols = iter(_without_arguments(_SYMBOL.findall(document)))
    next(symbol for symbol in symbols if symbol == "{")  # past the operation name
    return _read(symbols)


def _without_arguments(symbols: list[str]) -> list[str]:
    kept, depth = [], 0
    for symbol in symbols:
        depth += {"(": 1, ")": -1}.get(symbol, 0)
        if depth == 0 and symbol != ")":
            kept.append(symbol)
    return kept


def _read(symbols: Iterator[str]) -> Selection:
    fields: Selection = {}
    last: str | None = None
    for symbol in symbols:
        if symbol == "}":
            return fields
        if symbol == "{":
            assert last is not None, "a selection set with no field"
            fields[last] = _read(symbols)
        else:
            fields[symbol] = None
            last = symbol
    return fields


def skeleton(fields: Selection) -> dict[str, object]:
    """Return a response with every selected field, each leaf null."""
    return {
        name: None if inner is None else skeleton(inner)
        for name, inner in fields.items()
    }


# Every GraphQL document the library sends, by operation: the one registry
# the drift, fixture-shape and redaction tests read. Add a new document here.
DOCUMENTS = {
    "GetUserByEmail": graphql.GET_USER_BY_EMAIL,
    "DeviceByUser": graphql.DEVICE_BY_USER,
    "GetDevice": graphql.GET_DEVICE,
    "ErrorByDate": graphql.ERROR_BY_DATE,
    "CreateDeviceSchedule": graphql.CREATE_DEVICE_SCHEDULE,
    "UpdateDeviceSchedule": graphql.UPDATE_DEVICE_SCHEDULE,
    "DeleteDeviceSchedule": graphql.DELETE_DEVICE_SCHEDULE,
    "UpdateDevice": graphql.UPDATE_DEVICE,
    "UpdateRinnaiUser": graphql.UPDATE_RINNAI_USER,
    "CreateRinnaiUser": graphql.CREATE_RINNAI_USER,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in DOCUMENTS:
        sys.exit(f"usage: python -m tests.selection {{{','.join(DOCUMENTS)}}}")
    print(json.dumps({"data": skeleton(selection(DOCUMENTS[sys.argv[1]]))}, indent=2))  # noqa: T201
