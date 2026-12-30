"""Tests for scripts/check-commit-msg, run the way the commit-msg hook runs it."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parent.parent / "scripts" / "check-commit-msg"


def check(tmp_path: Path, message: str) -> subprocess.CompletedProcess[str]:
    """Run the check from ``tmp_path``, so it sees only that folder's index."""
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(message, encoding="utf-8")
    return subprocess.run(  # noqa: S603 - runs the repo's own script
        [CHECK, path], capture_output=True, text=True, check=False, cwd=tmp_path
    )


def stage(tmp_path: Path, *files: str) -> None:
    """Make ``tmp_path`` a git repository with ``files`` staged."""
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)  # noqa: S603 - fixed git command
    for name in files:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x\n", encoding="utf-8")
    subprocess.run([*git, "add", *files], check=True)  # noqa: S603 - fixed git command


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


@pytest.mark.parametrize(
    "message", ["feat(client): add schedules\n", "fix!: drop the old client\n"]
)
def test_a_library_change_without_a_changelog_line_fails(
    tmp_path: Path, message: str
) -> None:
    stage(tmp_path, "aiorinnai/client.py")

    result = check(tmp_path, message)

    assert result.returncode == 1
    assert "CHANGELOG.md" in result.stderr


@pytest.mark.parametrize(
    ("message", "files"),
    [
        ("feat(client): add schedules\n", ("aiorinnai/client.py", "CHANGELOG.md")),
        ("fix(client): tidy\n\nChangelog: none\n", ("aiorinnai/client.py",)),
        ("refactor(client): split a method\n", ("aiorinnai/client.py",)),
        ("fix: correct a test\n", ("tests/test_client.py",)),
    ],
)
def test_a_change_users_see_needs_a_changelog_line_and_nothing_else_does(
    tmp_path: Path, message: str, files: tuple[str, ...]
) -> None:
    stage(tmp_path, *files)

    result = check(tmp_path, message)

    assert result.returncode == 0, result.stderr
