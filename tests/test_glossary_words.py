"""Shipped prose avoids the glossary's _Avoid_ words (CODING_STANDARDS.md §3.3).

Checked: every string in the package (docstrings and messages), and
MIGRATION.md and CHANGELOG.md, with code spans in single or double backticks
left out, so an app class such as ``EditUserProfileFragment`` may still be
named as code.

The words come from GLOSSARY.md, so a new _Avoid_ word is checked as soon as it
is listed. A word with a legitimate use goes in ``REVIEWED`` with that use; the
reviewer checks those by judgement.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import aiorinnai

ROOT = Path(__file__).parent.parent
PACKAGE = Path(aiorinnai.__file__).resolve().parent
DOCS = ("MIGRATION.md", "CHANGELOG.md")

REVIEWED = {
    "Device": "the cloud's type name, and the app's Alert text",
    "heater": "part of Water Heater",
    "unit": "a temperature unit",
    "thing": "the IoT thing name",
    "User": "RinnaiUser, User-Agent and Cognito's user pool",
    "Circulation": "the app's Alert text",
    "Fault": "the app's Alert text",
    "Schedule": "avoided only bare; Recirculation Schedule is the term",
    "Refresh": "refreshing tokens",
    "poll": "the integration's coordinator poll",
    "error code": "the error_code field",
}

CODE = re.compile(r"``[^`]*``|`[^`]*`")


def avoided_words() -> list[str]:
    """Return every _Avoid_ word in GLOSSARY.md, without its note."""
    lines = (ROOT / "GLOSSARY.md").read_text(encoding="utf-8").splitlines()
    return [
        re.sub(r"\s*\(.*\)", "", word).strip()
        for line in lines
        if line.startswith("_Avoid_:")
        for word in line.removeprefix("_Avoid_:").split(",")
    ]


def prose() -> list[tuple[str, str]]:
    """Return each piece of checked prose with where it comes from."""
    found = [
        (f"{path.name}:{node.lineno}", node.value)
        for path in sorted(PACKAGE.glob("*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    for name in DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        found += [
            (f"{name}:{number}", line)
            for number, line in enumerate(text.splitlines(), start=1)
        ]
    return [(where, CODE.sub("", text)) for where, text in found]


def test_every_reviewed_word_is_still_avoided() -> None:
    assert REVIEWED.keys() <= set(avoided_words())


@pytest.mark.parametrize(
    "word", [word for word in avoided_words() if word not in REVIEWED]
)
def test_shipped_prose_never_uses_an_avoided_word(word: str) -> None:
    pattern = re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])", re.IGNORECASE)

    uses = [where for where, text in prose() if pattern.search(text)]

    assert not uses, f"{word!r} is avoided in GLOSSARY.md: {uses}"
