"""A name no consumer may use starts with an underscore (CODING_STANDARDS.md §3.2.1).

A top-level name in an internal module needs no underscore only when the
package exports it, or another of the package's modules imports it. Tests
don't count: they may import a module's private names.
"""

from __future__ import annotations

import ast
from pathlib import Path

import aiorinnai

PACKAGE = Path(aiorinnai.__file__).resolve().parent
MODULES = sorted(p for p in PACKAGE.glob("*.py") if p.name != "__init__.py")


def defined_names(tree: ast.Module) -> set[str]:
    """Return the top-level names a module defines without an underscore."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.TypeAlias) and isinstance(node.name, ast.Name):
            names.add(node.name.id)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return {name for name in names if not name.startswith("_")}


def imported_names(tree: ast.Module, module: str) -> set[str]:
    """Return the names this module takes from ``aiorinnai.<module>``.

    Counts ``from aiorinnai.<module> import name`` and, after
    ``from aiorinnai import <module>``, every ``<module>.name``.
    """
    names: set[str] = set()
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == f"aiorinnai.{module}":
                names |= {alias.name for alias in node.names}
            elif node.module == "aiorinnai":
                aliases |= {
                    alias.asname or alias.name
                    for alias in node.names
                    if alias.name == module
                }
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in aliases
        ):
            names.add(node.attr)
    return names


def unused_public_names() -> dict[str, set[str]]:
    """Map each internal module to its names that need an underscore."""
    trees = {path.stem: ast.parse(path.read_text("utf-8")) for path in MODULES}
    init = ast.parse((PACKAGE / "__init__.py").read_text("utf-8"))
    exported = set(aiorinnai.__all__)
    found: dict[str, set[str]] = {}
    for module, tree in trees.items():
        used = exported | imported_names(init, module)
        for other, other_tree in trees.items():
            if other != module:
                used |= imported_names(other_tree, module)
        if unused := defined_names(tree) - used:
            found[module] = unused
    return found


def test_every_internal_name_starts_with_an_underscore() -> None:
    assert unused_public_names() == {}, (
        "Prefix these with an underscore, or import them where they are used"
    )


def test_the_check_follows_a_module_imported_whole() -> None:
    tree = ast.parse("from aiorinnai import values\nx = values.TABLE\n")
    assert imported_names(tree, "values") == {"TABLE"}


def test_the_check_sees_a_public_name_nothing_uses() -> None:
    tree = ast.parse("A: int = 1\n_B = 2\ndef c(): ...\nclass D: ...\ntype E = int\n")
    assert defined_names(tree) == {"A", "c", "D", "E"}
