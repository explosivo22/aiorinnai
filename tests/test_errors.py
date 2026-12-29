"""The error tree consumers catch (spec 0001, Implementation Decisions)."""

from __future__ import annotations

import pytest

import aiorinnai


@pytest.mark.parametrize(
    ("error", "parent"),
    [
        (aiorinnai.RinnaiError, Exception),
        (aiorinnai.RinnaiAuthenticationError, aiorinnai.RinnaiError),
        (aiorinnai.RinnaiInvalidCredentialsError, aiorinnai.RinnaiAuthenticationError),
        (aiorinnai.RinnaiAccountNotFoundError, aiorinnai.RinnaiAuthenticationError),
        (aiorinnai.RinnaiAccountNotConfirmedError, aiorinnai.RinnaiAuthenticationError),
        (
            aiorinnai.RinnaiPasswordResetRequiredError,
            aiorinnai.RinnaiAuthenticationError,
        ),
        (aiorinnai.RinnaiConnectionError, aiorinnai.RinnaiError),
        (aiorinnai.RinnaiRateLimitError, aiorinnai.RinnaiConnectionError),
        (aiorinnai.RinnaiApiError, aiorinnai.RinnaiError),
        (aiorinnai.RinnaiNotFoundError, aiorinnai.RinnaiApiError),
        (aiorinnai.RinnaiValidationError, aiorinnai.RinnaiError),
        (aiorinnai.RinnaiValidationError, ValueError),
    ],
)
def test_error_tree(error: type[Exception], parent: type[Exception]) -> None:
    assert issubclass(error, parent)


def test_the_four_categories_are_disjoint() -> None:
    categories = [
        aiorinnai.RinnaiAuthenticationError,
        aiorinnai.RinnaiConnectionError,
        aiorinnai.RinnaiApiError,
        aiorinnai.RinnaiValidationError,
    ]
    for category in categories:
        others = [other for other in categories if other is not category]
        assert not issubclass(category, tuple(others))


def test_error_keeps_its_message() -> None:
    assert str(aiorinnai.RinnaiApiError("Rinnai cloud said no")) == (
        "Rinnai cloud said no"
    )
