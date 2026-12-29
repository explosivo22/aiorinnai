"""aiorinnai: an async client for Rinnai Control-R Water Heaters.

It talks to the Rinnai Control-R cloud exactly as the official app does.

Example:
    ```python
    import asyncio

    from aiorinnai import RinnaiClient


    async def main() -> None:
        async with RinnaiClient() as client:
            await client.sign_in("someone@example.com", "password")
            for water_heater in await client.get_water_heaters():
                print(water_heater.device_name, water_heater.module.online)


    asyncio.run(main())
    ```

The 0.5.1 `API` and its errors remain until the rebuild replaces them
(spec 0001).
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
from aiorinnai.models import (
    SENSITIVE_KEYS,
    Account,
    AccountRole,
    ModuleModel,
    ModuleStatus,
    WaterHeater,
    WaterHeaterInfo,
    WaterHeaterShadow,
)
from aiorinnai.types import APIResponse, TemperatureUnit

__version__ = "0.5.1"

__all__ = [
    "API",
    "AWS_EXCEPTIONS",
    "SENSITIVE_KEYS",
    "APIResponse",
    "Account",
    "AccountRole",
    "CloudError",
    "Device",
    "ModuleModel",
    "ModuleStatus",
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
    "TemperatureUnit",
    "Tokens",
    "TokensCallback",
    "Unauthenticated",
    "UnknownError",
    "UserExists",
    "UserNotConfirmed",
    "UserNotFound",
    "WaterHeater",
    "WaterHeaterInfo",
    "WaterHeaterShadow",
]
