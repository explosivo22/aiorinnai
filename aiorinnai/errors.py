"""The errors aiorinnai raises.

Every failure leaves a public method as one of four categories, so a caller
can tell a wrong password from an outage from a bad response from a bad
argument (CODING_STANDARDS.md §7.1):

- `RinnaiAuthenticationError`: the Account must sign in again.
- `RinnaiConnectionError`: the Rinnai cloud or the Water Heater could not be
  reached; try again later.
- `RinnaiApiError`: the Rinnai cloud answered, but rejected the request or sent
  something the library cannot use.
- `RinnaiValidationError`: an argument was refused before anything was sent.
"""

from __future__ import annotations


class RinnaiError(Exception):
    """Base class for every error aiorinnai raises."""


class RinnaiAuthenticationError(RinnaiError):
    """The Account's credentials or tokens were rejected; sign in again."""


class RinnaiInvalidCredentialsError(RinnaiAuthenticationError):
    """The password is wrong, or the refresh token has expired or been revoked."""


class RinnaiAccountNotFoundError(RinnaiAuthenticationError):
    """No Account exists for the email address."""


class RinnaiAccountNotConfirmedError(RinnaiAuthenticationError):
    """The Account exists but its email address has not been confirmed."""


class RinnaiPasswordResetRequiredError(RinnaiAuthenticationError):
    """The Account must reset its password before it can sign in."""


class RinnaiConnectionError(RinnaiError):
    """The Rinnai cloud could not be reached: a timeout, network failure or 5xx."""


class RinnaiRateLimitError(RinnaiConnectionError):
    """The Rinnai cloud is throttling requests; try again later."""


class RinnaiApiError(RinnaiError):
    """The Rinnai cloud rejected the request or sent a response that is unusable."""


class RinnaiNotFoundError(RinnaiApiError):
    """The Rinnai cloud has no record of the Water Heater or Account asked for."""


class RinnaiValidationError(RinnaiError, ValueError):
    """An argument was refused before any request was sent."""
