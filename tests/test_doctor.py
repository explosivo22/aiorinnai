"""Tests for scripts/doctor, run the way a developer or hook runs it."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCTOR = REPO / "scripts" / "doctor"


def run_doctor(*args: str, doctor: Path = DOCTOR) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - runs the repo's own script with test-chosen args
        [str(doctor), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def copy_doctor(tmp_path: Path, requires_python: str) -> Path:
    """Copy the doctor into a fake repo whose pyproject has this floor."""
    (tmp_path / "scripts").mkdir()
    doctor = tmp_path / "scripts" / "doctor"
    shutil.copy2(DOCTOR, doctor)
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "x"\nrequires-python = "{requires_python}"\n'
    )
    return doctor


def test_passes_for_a_working_interpreter() -> None:
    result = run_doctor(sys.executable)

    assert result.returncode == 0, result.stderr
    version = ".".join(str(part) for part in sys.version_info[:3])
    assert f"Python {version}" in result.stdout


def test_fails_when_the_interpreter_cannot_start(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-python"

    result = run_doctor(str(missing))

    assert result.returncode == 1
    assert f"cannot run {missing}" in result.stderr


def test_fails_below_the_project_floor(tmp_path: Path) -> None:
    doctor = copy_doctor(tmp_path, ">=3.99")

    result = run_doctor(sys.executable, doctor=doctor)

    assert result.returncode == 1
    assert "below the project floor 3.99" in result.stderr


def test_reads_the_floor_from_pyproject(tmp_path: Path) -> None:
    floor = f"{sys.version_info.major}.{sys.version_info.minor}"
    doctor = copy_doctor(tmp_path, f">={floor}")

    result = run_doctor(sys.executable, doctor=doctor)

    assert result.returncode == 0, result.stderr
    assert f"floor {floor}" in result.stdout


def test_fails_when_asyncio_cannot_run(tmp_path: Path) -> None:
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / "asyncio.py").write_text(
        "def run(main):\n    raise OSError('event loop unavailable')\n"
    )
    broken = tmp_path / "broken-python"
    broken.write_text(
        f'#!/bin/sh\nPYTHONPATH="{shadow}" exec "{sys.executable}" "$@"\n'
    )
    broken.chmod(0o755)

    result = run_doctor(str(broken))

    assert result.returncode == 1
    assert "cannot run asyncio" in result.stderr
    assert "event loop unavailable" in result.stderr


def test_fails_when_the_dev_tools_are_not_installed(tmp_path: Path) -> None:
    venv = tmp_path / "venv"
    subprocess.run(  # noqa: S603 - builds an empty venv with the test's own Python
        [sys.executable, "-m", "venv", "--without-pip", str(venv)],
        check=True,
        timeout=60,
    )
    bare = venv / "bin" / "python"

    result = run_doctor(str(bare))

    assert result.returncode == 1
    assert "missing dev tools" in result.stderr
    assert "ruff" in result.stderr
    assert "--group dev" in result.stderr


def test_fails_when_uv_sync_left_a_lock_file(tmp_path: Path) -> None:
    doctor = copy_doctor(tmp_path, ">=3.12")
    (tmp_path / "uv.lock").write_text("version = 1\n")

    result = run_doctor(sys.executable, doctor=doctor)

    assert result.returncode == 1
    assert "uv.lock" in result.stderr
    assert "pip install --group dev -e ." in result.stderr
