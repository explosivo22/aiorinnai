"""The Module's LAN address for the live scripts.

An address given on the command line wins; otherwise the scripts read
``AIORINNAI_MODULE_HOST``, then ``.local/module-host`` at the repo root, which
is git-ignored. Keeping it there lets an agent run the read-only captures
without being told the address each time.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

ENV: Final = "AIORINNAI_MODULE_HOST"
FILE: Final = Path(__file__).resolve().parent.parent / ".local" / "module-host"
MISSING: Final = f"no host: give one, set {ENV}, or write it to .local/module-host"


def host(given: str | None) -> str | None:
    """Return the host to use, or None if none is given or kept."""
    if given:
        return given
    if kept := os.environ.get(ENV, "").strip():
        return kept
    try:
        return FILE.read_text("utf-8").strip() or None
    except FileNotFoundError:
        return None
