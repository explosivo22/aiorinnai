"""Tests for the test token helpers in tests/tokens.py."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from tests.tokens import id_token, saved_tokens

if TYPE_CHECKING:
    import pytest


def test_tokens_made_a_second_apart_are_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = saved_tokens()
    later = time.time() + 1
    monkeypatch.setattr(time, "time", lambda: later)

    assert saved_tokens() == first
    assert id_token(name="saved") == first["id_token"]
