"""The Module's LAN console: reading its replies (spec 0001, Local client).

The Module runs a text console on TCP port 9798. The official app never talks
to it (docs/reference/apk-5.1.1.md §2.5); what is known of it comes from the
Home Assistant integration's ``local.py`` and the replies it matched. A
``list`` reply has one property a line, such as
``domestic_temperature:  135 (0x87) {93m}``: the name, the value, and what
looks like the value in hex and its age. Some names are followed by a
``+`` (``schedule_enabled:+ true {74d}``), which is not part of the value.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

type _Value = str | bool | None
"""A property as the console sent it: text, except ``true``, ``false`` and ``null``."""

# The console's answer to ``set <name> <value>``, as the integration matched
# it in 2024: ``#? set 'set_domestic_temperature' to 120 (0x78)``.
_ACKNOWLEDGEMENT: Final = re.compile(
    r"(?:#\?\s*)?set '(?P<name>[^']*)' to (?P<value>\S+)"
)

_KEYWORDS: Final[dict[str, _Value]] = {"true": True, "false": False, "null": None}


def properties(lines: Iterable[str]) -> dict[str, _Value]:
    """Read a ``list`` reply's properties, by name.

    Each value is the quoted text or the first word after the colon, without
    a leading ``+``. Numbers stay text, so the models read them as they read
    the cloud's. A line without a name before a colon, such as the console's
    greeting, is not a property.
    """
    found: dict[str, _Value] = {}
    for line in lines:
        name, colon, rest = line.partition(":")
        name = name.strip()
        if not colon or not name:
            continue
        found[name] = _value(rest)
    return found


def _value(text: str) -> _Value:
    """Read one value: quoted text, which may hold spaces, or the first word.

    A real console marks some properties with a ``+`` after the colon,
    before the value (``timezone:+ 'CST6CDT,...'``); its meaning is unknown,
    and it is dropped, as local.py drops it where it knew of it. ``true``,
    ``false`` and ``null`` are read in any case, as local.py reads them.
    """
    text = text.strip().removeprefix("+").lstrip()
    if text.startswith("'") and (end := text.find("'", 1)) != -1:
        return text[1:end]
    word = text.split(maxsplit=1)[0] if text else ""
    return _KEYWORDS.get(word.lower(), word)


def acknowledges(line: str, name: str, value: str) -> bool:
    """Tell whether ``line`` confirms that property ``name`` was set to ``value``.

    The console names the property and the value it set; a reply naming
    anything else, or any other reply, is not a confirmation.
    """
    found = _ACKNOWLEDGEMENT.match(line.strip())
    return found is not None and (found["name"], found["value"]) == (name, value)


def json_object(text: str) -> dict[str, object] | None:
    """Return the first whole JSON object in ``text``, or None if it holds none.

    The console may put a prompt before it, or spread it over several lines.
    An object cut short by the end of ``text`` is None, not the object inside
    it: the rest of it has not arrived yet.
    """
    decoder = json.JSONDecoder()
    end = len(text.rstrip())
    start = text.find("{")
    while start != -1:
        try:
            found = decoder.raw_decode(text, start)[0]
        except json.JSONDecodeError as err:
            if err.pos >= end:
                return None  # cut short
            found = None
        if isinstance(found, dict):
            return found
        start = text.find("{", start + 1)
    return None
