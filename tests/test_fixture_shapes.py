"""Each fixture has exactly the fields its GraphQL document selects (§12.6).

A hand-made fixture that drops a field, or carries one the app never asks
for, would let a test pass against a response the cloud cannot send.
"""

from __future__ import annotations

import pytest

from tests.fixtures import NAMES, NOT_GRAPHQL, fixture
from tests.selection import DOCUMENTS, Selection, selection, skeleton


def shape(value: object) -> object:
    """Return the key tree of a response: lists merge, leaves become None."""
    if isinstance(value, list):
        merged: dict[str, object] = {}
        for item in value:
            if isinstance(item, dict):
                merged |= _keys(item)
        return merged or None
    if isinstance(value, dict):
        return _keys(value)
    return None


def _keys(value: dict[str, object]) -> dict[str, object]:
    return {name: shape(item) for name, item in value.items()}


def fill(fields: Selection, response: object) -> object:
    """Read ``fields`` as ``response`` would be, null objects left as leaves."""
    if not isinstance(response, dict):
        return None
    return {
        name: None if inner is None else fill(inner, _first(response.get(name)))
        for name, inner in fields.items()
    }


def _first(value: object) -> object:
    return value[0] if isinstance(value, list) and value else value


@pytest.mark.parametrize("operation", list(DOCUMENTS))
def test_a_fixture_has_exactly_the_selected_fields(operation: str) -> None:
    data = fixture(operation)["data"]

    assert shape(data) == fill(selection(DOCUMENTS[operation]), data)


def test_selection_reads_nesting_and_drops_arguments() -> None:
    document = "query Q($id: ID!) { a(id: $id, n: 3) { b c { d } } e }"

    assert selection(document) == {"a": {"b": None, "c": {"d": None}}, "e": None}
    assert skeleton(selection(document)) == {
        "a": {"b": None, "c": {"d": None}},
        "e": None,
    }


def test_every_document_has_a_fixture_and_every_fixture_a_document() -> None:
    """So the tests that read every fixture also cover every document."""
    assert set(NAMES) - NOT_GRAPHQL == set(DOCUMENTS)
