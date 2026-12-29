"""Type definitions for the aiorinnai library.

This module provides a dataclass for structured API responses and a
temperature unit enum with conversion helpers, for the 0.5.1 commands.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class TemperatureUnit(Enum):
    """Temperature unit enumeration with conversion helpers.

    Rinnai water heaters use Fahrenheit internally, so conversions
    are provided for Celsius input.
    """

    FAHRENHEIT = "fahrenheit"
    CELSIUS = "celsius"

    @staticmethod
    def celsius_to_fahrenheit(celsius: float) -> int:
        """Convert Celsius to Fahrenheit, rounded to nearest integer.

        Args:
            celsius: Temperature in degrees Celsius.

        Returns:
            Temperature in degrees Fahrenheit as an integer.

        Example:
            >>> TemperatureUnit.celsius_to_fahrenheit(40)
            104
            >>> TemperatureUnit.celsius_to_fahrenheit(60)
            140
        """
        return round((celsius * 9 / 5) + 32)

    @staticmethod
    def fahrenheit_to_celsius(fahrenheit: float) -> float:
        """Convert Fahrenheit to Celsius.

        Args:
            fahrenheit: Temperature in degrees Fahrenheit.

        Returns:
            Temperature in degrees Celsius.

        Example:
            >>> TemperatureUnit.fahrenheit_to_celsius(104)
            40.0
            >>> TemperatureUnit.fahrenheit_to_celsius(140)
            60.0
        """
        return (fahrenheit - 32) * 5 / 9


@dataclass
class APIResponse:
    """Structured response from API operations.

    Provides a consistent interface for all API call results,
    allowing callers to check success status and access either
    data or error information.

    Attributes:
        success: Whether the API call was successful.
        data: Response data if successful, None otherwise.
        error: Error message if unsuccessful, None otherwise.

    Example:
        ```python
        response = await device.set_temperature(dev, 120)
        if response.success:
            print("Temperature set successfully")
        else:
            print(f"Failed: {response.error}")
        ```
    """

    success: bool
    data: dict[str, Any] | None = None
    error: str | None = None


# Validation constants
MIN_TEMPERATURE_F = 100
MAX_TEMPERATURE_F = 140
MIN_TEMPERATURE_C = 38  # ~100°F
MAX_TEMPERATURE_C = 60  # ~140°F
MIN_RECIRCULATION_DURATION = 1
MAX_RECIRCULATION_DURATION = 60


def validate_temperature(
    temp: int | float,
    unit: TemperatureUnit = TemperatureUnit.FAHRENHEIT,
) -> int:
    """Validate and convert temperature to Fahrenheit.

    Args:
        temp: Temperature value to validate.
        unit: Temperature unit (Fahrenheit or Celsius).

    Returns:
        Temperature in Fahrenheit as an integer.

    Raises:
        ValueError: If temperature is outside valid range (100-140°F or ~38-60°C).
    """
    if unit == TemperatureUnit.CELSIUS:
        if not MIN_TEMPERATURE_C <= temp <= MAX_TEMPERATURE_C:
            raise ValueError(
                f"Temperature must be between {MIN_TEMPERATURE_C} and "
                f"{MAX_TEMPERATURE_C}°C, got {temp}°C"
            )
        return TemperatureUnit.celsius_to_fahrenheit(temp)
    else:
        if not MIN_TEMPERATURE_F <= temp <= MAX_TEMPERATURE_F:
            raise ValueError(
                f"Temperature must be between {MIN_TEMPERATURE_F} and "
                f"{MAX_TEMPERATURE_F}°F, got {temp}°F"
            )
        return int(temp)


def validate_duration(duration: int) -> int:
    """Validate recirculation duration.

    Args:
        duration: Duration in minutes.

    Returns:
        Validated duration.

    Raises:
        ValueError: If duration is outside valid range (1-60 minutes).
    """
    if not MIN_RECIRCULATION_DURATION <= duration <= MAX_RECIRCULATION_DURATION:
        raise ValueError(
            f"Duration must be between {MIN_RECIRCULATION_DURATION} and "
            f"{MAX_RECIRCULATION_DURATION} minutes, got {duration}"
        )
    return duration


def validate_thing_name(dev: dict[str, Any]) -> str:
    """Validate device has a thing_name.

    Args:
        dev: Device dictionary.

    Returns:
        The thing_name value.

    Raises:
        ValueError: If thing_name is missing or empty.
    """
    thing_name = dev.get("thing_name")
    if not thing_name or not isinstance(thing_name, str):
        raise ValueError("Device must have a 'thing_name' attribute")
    result: str = thing_name
    return result
