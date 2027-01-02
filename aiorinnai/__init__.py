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

Commands take a `WaterHeater` snapshot, check their arguments against what
the app offers before sending anything, and raise on failure.
"""

from __future__ import annotations

from aiorinnai.alerts import Alert, AlertKind
from aiorinnai.auth import Tokens, TokensCallback
from aiorinnai.client import RinnaiClient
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
from aiorinnai.local import RinnaiLocalClient
from aiorinnai.models import (
    SENSITIVE_KEYS,
    Account,
    AccountRole,
    AlertHistoryEntry,
    LocalSystemInfo,
    LocalWaterHeater,
    ModuleModel,
    ModuleStatus,
    RecirculationSchedule,
    WaterHeater,
    WaterHeaterInfo,
    WaterHeaterShadow,
)
from aiorinnai.values import TemperatureUnit, TimeWindow, Timezone, Weekday

__version__ = "0.5.1"

__all__ = [
    "SENSITIVE_KEYS",
    "Account",
    "AccountRole",
    "Alert",
    "AlertHistoryEntry",
    "AlertKind",
    "LocalSystemInfo",
    "LocalWaterHeater",
    "ModuleModel",
    "ModuleStatus",
    "RecirculationSchedule",
    "RinnaiAccountNotConfirmedError",
    "RinnaiAccountNotFoundError",
    "RinnaiApiError",
    "RinnaiAuthenticationError",
    "RinnaiClient",
    "RinnaiConnectionError",
    "RinnaiError",
    "RinnaiInvalidCredentialsError",
    "RinnaiLocalClient",
    "RinnaiNotFoundError",
    "RinnaiPasswordResetRequiredError",
    "RinnaiRateLimitError",
    "RinnaiValidationError",
    "TemperatureUnit",
    "TimeWindow",
    "Timezone",
    "Tokens",
    "TokensCallback",
    "WaterHeater",
    "WaterHeaterInfo",
    "WaterHeaterShadow",
    "Weekday",
]
