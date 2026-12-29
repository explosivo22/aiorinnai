"""Tests for scripts/check-commit-msg, run the way the commit-msg hook runs it."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parent.parent / "scripts" / "check-commit-msg"


def check(tmp_path: Path, message: str) -> subprocess.CompletedProcess[str]:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(message, encoding="utf-8")
    return subprocess.run(  # noqa: S603 - runs the repo's own script
        [CHECK, path], capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(
    "message",
    [
        "feat(transport): add the one request path\n",
        "fix: correct the retry count\n\nBody text.\n",
        "build!: move to hatchling\n",
        "docs(errors)!: rename the error tree\n",
        "# a git comment first\nchore: tidy\n",
        "Merge branch 'main' into rebuild\n",
        'Revert "feat: add x"\n',
        "fixup! feat: add x\n",
    ],
)
def test_a_conventional_message_passes(tmp_path: Path, message: str) -> None:
    result = check(tmp_path, message)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("add the one request path\n", "type"),
        ("feature: add x\n", "type"),
        ("feat(): add x\n", "type"),
        ("feat:add x\n", "type"),
        ("feat: \n", "type"),
        ("feat: add x.\n", "period"),
        ("", "empty"),
    ],
)
def test_a_broken_message_fails_with_its_reason(
    tmp_path: Path, message: str, reason: str
) -> None:
    result = check(tmp_path, message)

    assert result.returncode == 1
    assert reason in result.stderr


def test_an_unlisted_scope_fails(tmp_path: Path) -> None:
    result = check(tmp_path, "docs(readme): shorten the API keys\n")

    assert result.returncode == 1
    assert "scope 'readme'" in result.stderr


@pytest.mark.parametrize("scope", ["client", "reference", "ci"])
def test_a_listed_scope_passes(tmp_path: Path, scope: str) -> None:
    result = check(tmp_path, f"docs({scope}): shorten the API keys\n")

    assert result.returncode == 0, result.stderr


def test_a_long_subject_warns_but_passes(tmp_path: Path) -> None:
    result = check(
        tmp_path, "feat(transport): add the error tree and one request path\n"
    )

    assert result.returncode == 0
    assert "50" in result.stderr
