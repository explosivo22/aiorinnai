"""Tests for scripts/release-notes, run the way the release workflow runs it."""

from __future__ import annotations

import subprocess
from pathlib import Path

RELEASE_NOTES = Path(__file__).resolve().parent.parent / "scripts" / "release-notes"

CHANGELOG = """\
# Changelog

Intro text.

## [Unreleased]

### Added

- Something not released yet.

## [0.6.10] - 2027-03-01

### Fixed

- A later fix.

## [0.6.0] - 2027-01-15

### Changed

- Python 3.12 or later is required.

### Removed

- The `setup.py` shim.

## [0.5.1] - 2026-10-01

[Unreleased]: https://github.com/explosivo22/aiorinnai/compare/0.6.10...HEAD
[0.6.10]: https://github.com/explosivo22/aiorinnai/compare/0.6.0...0.6.10
[0.6.0]: https://github.com/explosivo22/aiorinnai/compare/0.5.1...0.6.0
"""


def release_notes(
    version: str, tmp_path: Path, changelog: str = CHANGELOG
) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(changelog)
    return subprocess.run(  # noqa: S603 - runs the repo's own script with test-chosen args
        [str(RELEASE_NOTES), version, str(path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_prints_the_section_for_the_version(tmp_path: Path) -> None:
    result = release_notes("0.6.0", tmp_path)

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        "### Changed\n"
        "\n"
        "- Python 3.12 or later is required.\n"
        "\n"
        "### Removed\n"
        "\n"
        "- The `setup.py` shim.\n"
    )


def test_fails_when_the_version_has_no_section(tmp_path: Path) -> None:
    result = release_notes("0.7.0", tmp_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "no entries under '## [0.7.0]'" in result.stderr


def test_does_not_match_a_longer_version(tmp_path: Path) -> None:
    result = release_notes("0.6.1", tmp_path)

    assert result.returncode == 1
    assert "A later fix" not in result.stdout


def test_fails_when_the_section_is_empty(tmp_path: Path) -> None:
    result = release_notes("0.5.1", tmp_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "no entries under '## [0.5.1]'" in result.stderr


def test_stops_at_the_link_references(tmp_path: Path) -> None:
    changelog = (
        "## [0.6.0] - 2027-01-15\n"
        "\n"
        "- Only entry.\n"
        "\n"
        "[0.6.0]: https://github.com/explosivo22/aiorinnai/compare/0.5.1...0.6.0\n"
    )

    result = release_notes("0.6.0", tmp_path, changelog)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "- Only entry.\n"


def test_fails_when_the_changelog_is_missing(tmp_path: Path) -> None:
    missing = tmp_path / "nowhere" / "CHANGELOG.md"

    result = subprocess.run(  # noqa: S603 - runs the repo's own script with test-chosen args
        [str(RELEASE_NOTES), "0.6.0", str(missing)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 1
    assert f"cannot read {missing}" in result.stderr
