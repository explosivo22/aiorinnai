"""Load the repo's scripts as modules, as ``python scripts/<name>.py`` finds them."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from types import ModuleType

    import pytest

SCRIPTS: Final = Path(__file__).resolve().parent.parent / "scripts"


def load(name: str) -> ModuleType:
    """Import ``scripts/<name>.py``, with the scripts folder on the path."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return importlib.import_module(name)


def keep_no_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Hide a host kept for the live scripts, so no test can reach a Module."""
    monkeypatch.delenv(load("module_host").ENV, raising=False)
    monkeypatch.setattr(load("module_host"), "FILE", tmp_path / "module-host")
