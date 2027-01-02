"""Committed fixtures hold no one's real ids, addresses or email.

A captured reply is scrubbed by script and reviewed by hand; this is the check
behind both. Hand-made fixtures use the documentation ranges (RFC 5737 for
IPv4, RFC 7042 for MAC addresses, example.com for email) and the made-up ids
below; anything else of those shapes is taken for a real one.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Final

import pytest

from tests.fixtures import PROVENANCE

FIXTURES: Final = Path(__file__).resolve().parent / "fixtures"
FILES: Final = sorted(
    path for pattern in ("*.json", "*.txt") for path in FIXTURES.glob(pattern)
)

_DOCUMENTATION_NETWORKS: Final = tuple(
    ipaddress.ip_network(net)
    for net in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "127.0.0.0/8")
)
_MADE_UP_UUIDS: Final = frozenset(
    {
        "1d2e3f40-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
        "5f0c2a1e-8b7d-4c3a-9e6f-1a2b3c4d5e6f",
        "6c1b7a2e-1f0d-4b8e-9a3c-5d2e7f8a9b0c",
        "7c9e6679-7425-40de-944b-e07fc1f90ae7",
        "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
    }
)
_MADE_UP_DSNS: Final = frozenset({"AC000W000000001"})

_IPV4: Final = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_MAC: Final = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
_UUID: Final = re.compile(r"\b[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}\b")
_DSN: Final = re.compile(r"\bAC\d{3}W\d{6,}\b")
_EMAIL: Final = re.compile(r"[\w.%+-]+@([\w-]+(?:\.[\w-]+)+)")


def _documentation_ip(text: str) -> bool:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:  # not an address, such as a version 300.1.2.3
        return True
    return any(address in network for network in _DOCUMENTATION_NETWORKS)


def leaks(text: str) -> list[str]:
    """Return every value in ``text`` that looks like a real id or address."""
    found = [ip for ip in _IPV4.findall(text) if not _documentation_ip(ip)]
    found += [
        mac
        for mac in _MAC.findall(text)
        if not mac.lower().replace("-", ":").startswith("00:00:5e:00:53:")
    ]
    found += [
        uuid for uuid in _UUID.findall(text) if uuid.lower() not in _MADE_UP_UUIDS
    ]
    found += [dsn for dsn in _DSN.findall(text) if dsn not in _MADE_UP_DSNS]
    found += [
        match[0]
        for match in _EMAIL.finditer(text)
        if match[1].lower() not in {"example.com", "example.org", "example.net"}
    ]
    return found


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_a_fixture_holds_no_real_id_or_address(path: Path) -> None:
    assert leaks(path.read_text("utf-8")) == []


@pytest.mark.parametrize(
    "text",
    [
        "local_ip: '192.168.1.40' {3m}",
        '"mac-address":"a4:cf:12:9b:00:7e"',
        '"uuid":"0f8e3a52-6c1d-4b27-9e44-2d7a61c0b9f3"',
        '"ayla-dsn":"AC000W012345678"',
        '"email":"owner@gmail.com"',
    ],
)
def test_a_real_looking_value_is_caught(text: str) -> None:
    assert leaks(text) != []


@pytest.mark.parametrize(
    "text",
    [
        "192.0.2.10 00:00:5e:00:53:01 AC000W000000001 someone@example.com",
        '"firmware-version":"238" "boot-date":"2027-01-02T10:20:25-0600"',
        "build 300.1.2.3",
    ],
)
def test_a_documentation_value_is_not_caught(text: str) -> None:
    assert leaks(text) == []


def test_every_fixture_says_where_it_came_from() -> None:
    assert sorted(PROVENANCE) == sorted(path.name for path in FILES)
