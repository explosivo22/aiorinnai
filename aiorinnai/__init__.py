"""aiorinnai - Async Python library for the Rinnai Control-R API.

This library provides an async interface for authenticating with and
controlling Rinnai water heaters via the Rinnai Control-R cloud service.

Example:
    ```python
    import asyncio
    from aiorinnai import API


    async def main():
        api = API()
        await api.async_login("user@example.com", "password")

        # Get user info with all devices
        user_info = await api.user.get_info()

        # Control a device
        device = user_info["devices"]["items"][0]
        await api.device.start_recirculation(device, duration=5)

        await api.close()


    asyncio.run(main())
    ```
"""

from __future__ import annotations

from aiorinnai.api import API
from aiorinnai.auth import Tokens, TokensCallback
from aiorinnai.client import RinnaiClient
from aiorinnai.device import Device
from aiorinnai.errors import (
    RinnaiAccountNotConfirmedError,
    RinnaiAccountNotFoundError,
    RinnaiApiError,
    RinnaiAuthenticationError,
    RinnaiConnectionError,
    RinnaiError,
    RinnaiInvalidCredentialsError,
    RinnaiNotFoundError,
    RinnaiPasswordResetRequiredError,
    RinnaiRateLimitError,
    RinnaiValidationError,
)
from aiorinnai.legacy_errors import (
    AWS_EXCEPTIONS,
    CloudError,
    PasswordChangeRequired,
    RequestError,
    Unauthenticated,
    UnknownError,
    UserExists,
    UserNotConfirmed,
    UserNotFound,
)
from aiorinnai.types import (
    APIResponse,
    DeviceInfo,
    ShadowData,
    TemperatureUnit,
    UserInfo,
)
from aiorinnai.user import User

__version__ = "0.5.1"

__all__ = [
    # Core classes
    "API",
    # Utilities
    "AWS_EXCEPTIONS",
    # Type definitions
    "APIResponse",
    # Cloud/Auth exceptions
    "CloudError",
    "Device",
    "DeviceInfo",
    "PasswordChangeRequired",
    "RequestError",
    "RinnaiAccountNotConfirmedError",
    "RinnaiAccountNotFoundError",
    "RinnaiApiError",
    "RinnaiAuthenticationError",
    "RinnaiClient",
    "RinnaiConnectionError",
    "RinnaiError",
    "RinnaiInvalidCredentialsError",
    "RinnaiNotFoundError",
    "RinnaiPasswordResetRequiredError",
    "RinnaiRateLimitError",
    "RinnaiValidationError",
    "ShadowData",
    "TemperatureUnit",
    "Tokens",
    "TokensCallback",
    "Unauthenticated",
    "UnknownError",
    "User",
    "UserExists",
    "UserInfo",
    "UserNotConfirmed",
    "UserNotFound",
]
