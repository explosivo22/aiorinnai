"""Public-API tests import only what consumers import (CODING_STANDARDS.md §12.11).

Seam 1 drives the library through ``aiorinnai``'s ``__all__``, so a refactor of
an internal module cannot break those tests. Module-level tests (seam 2) live
in other files and may import what they test.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import aiorinnai

TESTS = Path(__file__).resolve().parent
# Seam 1: the client tests by name, and every module with a REQUESTS table
# (tests/test_error_categories.py), whatever its name.
SEAM_1 = sorted(
    {*TESTS.glob("test_client*.py")}
    | {
        path
        for path in TESTS.glob("test_*.py")
        if "\nREQUESTS" in path.read_text("utf-8")
    }
)

# (file, name) imports a seam-1 test may make beyond ``__all__``, each with
# its reason. Keep this short: prefer moving the test to a module-level file.
ALLOWED: dict[tuple[str, str], str] = {
    # The signature covers the current time, so it cannot be a literal; the
    # SRP maths has its known answers in tests/test_srp.py.
    ("test_client_auth.py", "aiorinnai.srp.SrpSession"): "computes the signature",
    # Names which operation a request sent; tests/test_graphql.py checks the
    # documents against the app's.
    ("test_client_reads.py", "aiorinnai.graphql"): "names the operation sent",
    ("test_client_alerts.py", "aiorinnai.graphql"): "names the operation sent",
    ("test_client_schedules.py", "aiorinnai.graphql"): "names the operation sent",
    ("test_client_management.py", "aiorinnai.graphql"): "names the operation sent",
    ("test_client_account_flows.py", "aiorinnai.graphql"): "names the operation sent",
}


def _runtime_nodes(tree: ast.Module) -> list[ast.AST]:
    """Every node outside ``if TYPE_CHECKING:`` blocks, which only annotate."""
    nodes: list[ast.AST] = []
    pending: list[ast.AST] = [tree]
    while pending:
        node = pending.pop()
        if (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "TYPE_CHECKING"
        ):
            pending.extend(node.orelse)
            continue
        nodes.append(node)
        pending.extend(ast.iter_child_nodes(node))
    return nodes


def internal_imports(path: Path) -> set[str]:
    """Return each name ``path`` imports at runtime from aiorinnai, beyond __all__."""
    public = set(aiorinnai.__all__)
    found: set[str] = set()
    for node in _runtime_nodes(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "aiorinnai":
                found |= {
                    f"aiorinnai.{alias.name}"
                    for alias in node.names
                    if alias.name not in public
                }
            elif node.module.startswith("aiorinnai."):
                found |= {f"{node.module}.{alias.name}" for alias in node.names}
        elif isinstance(node, ast.Import):
            found |= {
                alias.name
                for alias in node.names
                if alias.name.startswith("aiorinnai.")
            }
    return found


def test_there_are_seam_1_files() -> None:
    """Guards against a rename making the next test pass vacuously."""
    assert len(SEAM_1) >= 4


@pytest.mark.parametrize("path", SEAM_1, ids=[path.name for path in SEAM_1])
def test_a_public_api_test_imports_only_public_names(path: Path) -> None:
    allowed = {name for (file, name) in ALLOWED if file == path.name}
    assert internal_imports(path) == allowed, (
        "Import from `aiorinnai` only names in __all__; move a test of an "
        "internal module to its own file, or list the import in ALLOWED"
    )


def test_the_check_sees_internal_imports(tmp_path: Path) -> None:
    sample = tmp_path / "test_client_sample.py"
    sample.write_text(
        "import aiorinnai.client\n"
        "from aiorinnai import RinnaiClient, graphql\n"
        "from aiorinnai.models import parse\n"
        "if TYPE_CHECKING:\n"
        "    from aiorinnai.transport import JSONObject\n",
        "utf-8",
    )
    assert internal_imports(sample) == {
        "aiorinnai.client",
        "aiorinnai.graphql",
        "aiorinnai.models.parse",
    }
