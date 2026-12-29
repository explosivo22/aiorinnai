"""The one error a failed task group raises (seam 2, client.py).

A public call cannot make a task raise a bug, so `_one_error` is tested directly.
"""

from __future__ import annotations

import aiorinnai
from aiorinnai.client import _one_error


def test_one_error_stands_for_a_group_of_library_errors() -> None:
    first = aiorinnai.RinnaiConnectionError("first")
    group = ExceptionGroup("reads", [first, aiorinnai.RinnaiApiError("second")])

    assert _one_error(group) is first


def test_one_error_hides_no_bug_among_library_errors() -> None:
    bug = KeyError("bug")
    group = ExceptionGroup("reads", [aiorinnai.RinnaiConnectionError("outage"), bug])

    assert _one_error(group) is bug
