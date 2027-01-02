"""Every public request method has error-category tests (CODING_STANDARDS.md §12.7).

Each test module that tests requests keeps a ``REQUESTS`` table, keyed by the
method's name, that drives its tests of refused requests and of a lost
connection, and names the client class it calls as ``CLIENT``. Every client
`aiorinnai` exports, found by its public coroutine methods, fails this test
until each of those methods is in one of its tables, or in ``EXEMPT`` with
the reason.
"""

from __future__ import annotations

import ast
import importlib
import inspect
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import aiorinnai

if TYPE_CHECKING:
    from collections.abc import Callable

TESTS = Path(__file__).parent

EXEMPT: dict[tuple[type, str], str] = {
    (aiorinnai.RinnaiClient, "close"): "sends no request",
    (aiorinnai.RinnaiClient, "sign_in"): (
        "Cognito answers by error code; test_client_auth.py tests each code"
    ),
}

type Table = dict[str, Callable[..., object]]


def request_methods(client: type) -> set[str]:
    """Return the public coroutine methods of a client class."""
    return {
        name
        for name, member in inspect.getmembers(client)
        if not name.startswith("_") and inspect.iscoroutinefunction(member)
    }


def clients() -> list[type]:
    """Return every class aiorinnai exports that has public coroutine methods."""
    exported = (getattr(aiorinnai, name) for name in aiorinnai.__all__)
    return [
        value for value in exported if inspect.isclass(value) and request_methods(value)
    ]


def table_modules() -> list[str]:
    """Return every test module that assigns a top-level ``REQUESTS``."""
    found = []
    for path in sorted(TESTS.glob("test_*.py")):
        for node in ast.parse(path.read_text("utf-8")).body:
            targets: list[ast.expr] = []
            if isinstance(node, ast.AnnAssign):
                targets = [node.target]
            elif isinstance(node, ast.Assign):
                targets = node.targets
            if any(isinstance(t, ast.Name) and t.id == "REQUESTS" for t in targets):
                found.append(path.stem)
    return found


def tables() -> dict[str, tuple[type, Table]]:
    """Return each module's client and REQUESTS table, by module name."""
    found: dict[str, tuple[type, Table]] = {}
    for name in table_modules():
        module = importlib.import_module(f"tests.{name}")
        client = getattr(module, "CLIENT", None)
        assert inspect.isclass(client), f"{name} has REQUESTS but no CLIENT class"
        found[name] = (client, module.REQUESTS)
    return found


def tabled(client: type) -> set[str]:
    return {
        name
        for table_client, table in tables().values()
        if table_client is client
        for name in table
    }


def exempt(client: type) -> set[str]:
    return {name for exempt_client, name in EXEMPT if exempt_client is client}


def test_the_clients_are_found() -> None:
    """Guards against a change making the tests below pass vacuously."""
    assert {aiorinnai.RinnaiClient, aiorinnai.RinnaiLocalClient} <= set(clients())


@pytest.mark.parametrize("client", clients(), ids=lambda client: client.__name__)
def test_every_public_request_method_is_in_an_error_category_table(
    client: type,
) -> None:
    missing = request_methods(client) - tabled(client) - exempt(client)

    assert not missing, f"add these to a REQUESTS table: {sorted(missing)}"


@pytest.mark.parametrize("client", clients(), ids=lambda client: client.__name__)
def test_every_table_entry_names_a_request_method(client: type) -> None:
    assert tabled(client) <= request_methods(client) - exempt(client)


def test_every_table_is_for_an_exported_client() -> None:
    assert {client for client, _ in tables().values()} <= set(clients())


@pytest.mark.parametrize(
    ("module", "name"),
    [(module, name) for module, (_, table) in tables().items() for name in table],
)
def test_each_entry_calls_the_method_it_is_named_for(module: str, name: str) -> None:
    call = tables()[module][1][name]

    assert name in call.__code__.co_names
