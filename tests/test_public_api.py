"""The public namespace is exactly `__all__` (CODING_STANDARDS.md §5.1)."""

from __future__ import annotations

import aiorinnai


def test_every_public_name_resolves() -> None:
    for name in aiorinnai.__all__:
        assert hasattr(aiorinnai, name), name


def test_all_has_no_duplicates() -> None:
    assert len(aiorinnai.__all__) == len(set(aiorinnai.__all__))


def test_every_rinnai_error_is_public() -> None:
    errors = {
        name
        for name, value in vars(aiorinnai.errors).items()
        if isinstance(value, type) and issubclass(value, aiorinnai.RinnaiError)
    }
    assert errors <= set(aiorinnai.__all__)
