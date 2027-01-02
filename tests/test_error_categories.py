"""Every public request method has error-category tests (CODING_STANDARDS.md §12.7).

Each ``tests/test_client_*.py`` that tests requests keeps a ``REQUESTS`` table,
keyed by the method's name, that drives its tests of refused statuses and of a
lost connection. A new public method of ``RinnaiClient`` fails this test until
it is in one of those tables, or in ``EXEMPT`` with the reason.
``tests/test_local_client.py`` keeps one for `RinnaiLocalClient`.
"""

from __future__ import annotations

import importlib
import inspect
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import aiorinnai

if TYPE_CHECKING:
    from collections.abc import Callable

TESTS = Path(__file__).parent

EXEMPT = {
    "close": "sends no request",
    "sign_in": "Cognito answers by error code; test_client_auth.py tests each code",
}


def tables() -> dict[str, dict[str, Callable[..., object]]]:
    """Return each test module's REQUESTS table, by module name."""
    found: dict[str, dict[str, Callable[..., object]]] = {}
    for path in sorted(TESTS.glob("test_client_*.py")):
        module = importlib.import_module(f"tests.{path.stem}")
        table = getattr(module, "REQUESTS", None)
        if table is not None:
            found[path.stem] = table
    return found


def request_methods(client: type = aiorinnai.RinnaiClient) -> set[str]:
    """Return the public coroutine methods of a client class."""
    return {
        name
        for name, member in inspect.getmembers(client)
        if not name.startswith("_") and inspect.iscoroutinefunction(member)
    }


def test_every_public_request_method_is_in_an_error_category_table() -> None:
    tabled = {name for table in tables().values() for name in table}

    missing = request_methods() - tabled - EXEMPT.keys()

    assert not missing, f"add these to a REQUESTS table: {sorted(missing)}"


def test_every_table_entry_names_a_request_method() -> None:
    tabled = {name for table in tables().values() for name in table}

    assert tabled <= request_methods() - EXEMPT.keys()


@pytest.mark.parametrize(
    ("module", "name"),
    [(module, name) for module, table in tables().items() for name in table],
)
def test_each_entry_calls_the_method_it_is_named_for(module: str, name: str) -> None:
    call = tables()[module][name]

    assert name in call.__code__.co_names


def test_every_public_local_method_is_in_the_local_table() -> None:
    table = importlib.import_module("tests.test_local_client").REQUESTS

    assert set(table) == request_methods(aiorinnai.RinnaiLocalClient)


@pytest.mark.parametrize(
    "name", sorted(importlib.import_module("tests.test_local_client").REQUESTS)
)
def test_each_local_entry_calls_the_method_it_is_named_for(name: str) -> None:
    call = importlib.import_module("tests.test_local_client").REQUESTS[name]

    assert name in call.__code__.co_names
