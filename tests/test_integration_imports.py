"""Every name the Home Assistant integration imports from aiorinnai still resolves.

The integration lives beside this repo in ``../rinnaicontrolr-ha``. Without
it (as in CI) the test skips. A name that stops resolving is a break for the
integration: record it in MIGRATION.md and as **Breaking:** in CHANGELOG.md,
then list it in `KNOWN_BREAKS`.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION = ROOT.parent / "rinnaicontrolr-ha"
MIGRATION = ROOT / "MIGRATION.md"

# (module, name) pairs the integration imports that no longer resolve, each
# recorded in MIGRATION.md. The list only shrinks once the integration moves.
KNOWN_BREAKS: frozenset[tuple[str, str]] = frozenset(
    {
        # Slice 5 removed the 0.5.1 API and its errors; RinnaiClient and the
        # Rinnai*Error tree replace them.
        ("aiorinnai", "API"),
        ("aiorinnai.api", "API"),
        ("aiorinnai.api", "Unauthenticated"),
        ("aiorinnai.errors", "PasswordChangeRequired"),
        ("aiorinnai.errors", "RequestError"),
        ("aiorinnai.errors", "UnknownError"),
        ("aiorinnai.errors", "UserNotConfirmed"),
        ("aiorinnai.errors", "UserNotFound"),
    }
)


# Matched as text, not with ast: the integration targets Home Assistant's newest
# Python, whose syntax the oldest Python this repo supports cannot parse.
_FROM_IMPORT = re.compile(
    r"^[ \t]*from[ \t]+(aiorinnai(?:\.\w+)*)[ \t]+import[ \t]+(\([^)]*\)|[^\n]+)",
    re.MULTILINE,
)


# The integration's own code, not its virtualenv's copy of aiorinnai.
_INTEGRATION_CODE = ("custom_components", "tests")


def integration_imports() -> set[tuple[str, str]]:
    """Return every ``from aiorinnai... import name`` in the integration."""
    imports: set[tuple[str, str]] = set()
    for folder in _INTEGRATION_CODE:
        imports |= _imports_in(INTEGRATION / folder)
    return imports


def _imports_in(folder: Path) -> set[tuple[str, str]]:
    imports: set[tuple[str, str]] = set()
    for path in folder.rglob("*.py"):
        for match in _FROM_IMPORT.finditer(path.read_text(encoding="utf-8")):
            module, names = match.groups()
            for line in names.strip("()").splitlines():
                for item in line.split("#", 1)[0].split(","):
                    if name := item.split(" as ", 1)[0].strip():
                        imports.add((module, name))
    return imports


def resolves(module: str, name: str) -> bool:
    try:
        imported = importlib.import_module(module)
    except ImportError:
        return False
    return hasattr(imported, name)


@pytest.fixture(scope="module")
def imports() -> set[tuple[str, str]]:
    if not INTEGRATION.is_dir():
        pytest.skip(f"the integration is not checked out at {INTEGRATION}")
    return integration_imports()


def test_the_integration_imports_something(imports: set[tuple[str, str]]) -> None:
    """Guards against a moved integration making the next test pass vacuously."""
    assert imports


def test_every_import_resolves_or_is_a_recorded_break(
    imports: set[tuple[str, str]],
) -> None:
    broken = {pair for pair in imports if not resolves(*pair)}
    assert broken == KNOWN_BREAKS & imports, (
        "Record each new break in MIGRATION.md and CHANGELOG.md, then add it to "
        "KNOWN_BREAKS; drop pairs that resolve again or are no longer imported"
    )


@pytest.mark.parametrize(("module", "name"), sorted(KNOWN_BREAKS))
def test_every_known_break_is_in_the_migration_guide(module: str, name: str) -> None:
    guide = MIGRATION.read_text(encoding="utf-8")
    assert module in guide
    assert name in guide
