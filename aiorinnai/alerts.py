"""The Alert catalogue: what each Alert code means, in the app's words.

Two tables, both copied from APK 5.1.1 (docs/reference/apk-5.1.1.md §6).
The first is the descriptions the app's Alert History shows
(``Common.allAlertDescription``, read by ``ErrorHistoryAdapter`` and
``AlertDetailFragment``). The second is the board error codes
(``assets/board_error_codes.json``), which the app shows only on the
Dealer's Product information screen, for codes read from the board over
Bluetooth, never for a cloud code. Using them for cloud codes the first table
lacks is the spec's choice (story 75), so that more codes are explained.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

_CONTROL_R: Final = MappingProxyType(
    {
        "02": "No Burner Operation During Freeze Protection",
        "03": "Power Interruption During Bath Fill",
        "05": "ByPass Flow Control Device",
        "07": "Circulation Flow Rate Below 2.1 GPM",
        "10": "Air Supply, Exhaust Blockage or Condensate Trap is Full",
        "11": "No Ignition (Heater Not Turning On)",
        "12": "No Flame",
        "13": "Combustion",
        "14": "Thermal Fuse (Heat Exchanger Overheat) or Overheat Sensor (ODS)",
        "15": "Venturi Control",
        "16": "High Outgoing Water Temperature",
        "17": "Venturi Blockage",
        "19": "Electrical Grounding",
        "21": "Data Transfer Error",
        "25": "Condensate Pump Error or Drain Is Clogged (Accessory Pump)",
        "30": "Flammable Vapor Sensor",
        "31": "Burner Thermocouple",
        "32": "Outgoing Water Temperature Thermistor Fault",
        "33": "Heat Exchanger Thermistor",
        "34": "Combustion Air Temperature Thermistor Fault",
        "35": "Tank Temperature Sensor",
        "38": "Exhaust Gas Temperature Sensor",
        "41": "Freeze Protection Sensor (External Water heaters)",
        "51": "Inlet Water Temperature Thermistor",
        "52": "Modulating Solenoid Valve Signal/Fuel Valve",
        "54": "High Exhaust Fuel Temperature",
        "55": "Service Soon: Maintenance Service is Recommended",
        "57": "Burner Overheat Bi-Metal Switch",
        "58": "Secondary Heat Exchanger Sensor",
        "61": "Combustion Fan Motor",
        "63": "Recirculation Low Flow",
        "65": "Water Flow Servo",
        "66": "Bypass Flow Servo",
        "70": "PC Board Fault",
        "71": "Fuel Solenoid Valve Circuit",
        "72": "Flame Sensing Device/Flame Rod Fault",
        "73": "Burner Thermocouple Fault",
        "79": "Water Leakage Detected",
        "LC": "Scale Build-up in Heat Exchanger",
        "SS (55)": "Service Soon (SS) Alert (Flush Heat Exchanger)",
        "FE": "Flammable Vapors Detected",
        "FF": "Maintenance Indicator/Maintenance Has Been Performed",
        "SE": "Cascade Diagnostic Display (Commercial Units Only)",
    }
)
"""``Common.allAlertDescription``, code to description, as the app's Alert
History shows it."""

_BOARD: Final = MappingProxyType(
    {
        "FFF": "Maintenance Indicator",
        "999": "PC Board Mismatch",
        "890": "Freeze Issue",
        "720": "Flame Rod Fault",
        "710": "Solenoid Valve Circuit",
        "700": "PC Board",
        "681": "Hot Water Supply Temperature Abnormality",
        "670": "3-Way Valves",
        "661": "ByPass Flow Sensor",
        "651": "Water Flow Control Device",
        "631": "DHW Recirculation Pump",
        "610": "Combustion Fan Motor",
        "540": "High Exhaust Gas Temperature",
        "520": "Solenoid Valve Circuit",
        "443": "Low Water Cut-Off (LWCO)",
        "430": "High / Low Water Pressure",
        "400": "Pressure Sensor",
        "393": "Outdoor Thermistor",
        "380": "Exhaust Gas Temperature Sensor",
        "363": "Return Thermistor",
        "353": "Supply Thermistor",
        "341": "Inlet Thermistor",
        "340": "Inlet Thermistor",
        "331": "Heat Exchanger Thermistor",
        "330": "Heat Exchanger Thermistor",
        "320": "Outgoing Water Temperature Thermistor",
        "321": "Outgoing Water Temperature Thermistor",
        "310": "Freeze Protection Thermistor",
        "250": "Condensate Pump Error or Drain Is Clogged",
        "220": "Gas Valve Adjustment",
        "210": "Data Transfer Error",
        "190": "Electrical Grounding",
        "180": "Gas Valve Adjustment Limit",
        "170": "Venturi Blockage",
        "160": "High Outgoing Water Temperature",
        "161": "High Outgoing Water Temperature",
        "150": "Venturi Control",
        "140": "Heat Exchanger Overheat",
        "120": "Flame Failure",
        "110": "No Ignition (Unit Not Turning On)",
        "100": "Air Supply or Exhaust Blockage/Condensate Trap is Full",
        "021": "Too Long DHW Continuous Operation",
        "LC": "Scale Build-up in Heat Exchanger",
        "71": "Solenoid Valve Circuit",
        "66": "Bypass Servo",
        "54": "High Exhaust Gas Temperature",
        "51": "Inlet Thermistor",
        "38": "Exhaust Thermistor",
        "25": "Condensate Pump (Accessory)",
        "22": "Gas Valve Adjustment",
        "21": "Data Transfer Error",
        "18": "Gas Valve Adjustment Limit",
        "17": "Venturi Blockage",
        "15": "Venturi Control",
        "5": "Bypass Flow Control Device",
        "63": "Recirculation Low Flow",
        "33": "Heat Exchanger Thermistor",
        "16": "High Outgoing Temperature",
        "LC0": "Scale Buildup (1 Override)",
        "79": "Check the internal elements and plumbing for leakage.",
        "LC8": "Scale Buildup (9 Overrides)",
        "LC2": "Scale Buildup (3 Overrides)",
        "LC1": "Scale Buildup (2 Overrides)",
        "61": "Combustion Fan",
        "52": "Gas Valve",
        "LC6": "Scale Buildup (7 Overrides)",
        "LC7": "Scale Buildup (8 Overrides)",
        "32": "Outgoing Thermistor",
        "41": "Freeze Protection Thermistor",
        "65": "Water Flow Control",
        "34": "Lime Detecting Thermistor",
        "LC9": "Scale Buildup (10 Overrides)",
        "19": "Electrical Grounding",
        "LC5": "Scale Buildup (6 Overrides)",
        "55": "Service Soon",
        "11": "No Ignition (Heater Not Turning On)",
        "LC3": "Scale Buildup (4 Overrides)",
        "70": "PC Board",
        "03": (
            "Power Interruption During Bath Fill "
            "(Water will not flow when power returns)"
        ),
        "12": "No Flame",
        "10": "Air Supply or Exhaust Blockage / Condensate Trap is Full",
        "57": (
            "Ensure that burner is not clogged and that the flame is stable "
            "with the light blue color."
        ),
        "14": "Heat Exchanger Overheat",
        "72": "Flame Rod",
        "FF": "Maintenance Indicator",
        "LC4": "Scale Buildup (5 Overrides)",
        "371": "Indirect Thermistor",
        "831": "Indirect Tank Temperature",
        "SE": "Cascade Diagnostic Display",
        "SS": "Service Soon",
        "NO CODE": "Nothing happens when DHW water flow is activated",
        "303": "Secondary Thermistor",
        "763": "0-10V Input",
        "35": "Tank Upper Thermistor",
        "36": "Tank Lower Thermistor",
    }
)
"""``board_error_codes.json``: each entry's ``error_id`` to its ``message``,
which the Dealer's Product information screen shows
(``ProductInformationFragment``)."""


def _describe(code: str) -> str | None:
    """Return what an Alert code means, or None for a code neither table holds.

    The Control-R table first, as the app's Alert History reads it; then the
    board table's message. The code is matched exactly, as the Alert History
    matches it: ``"2"`` is not ``"02"``.
    """
    return _CONTROL_R.get(code) or _BOARD.get(code)


class AlertKind(StrEnum):
    """Whether an Alert is an error or a warning, as the app labels it."""

    ERROR = "error"
    """Reported as ``error_code``: the Water Heater cannot run as asked."""
    WARNING = "warning"
    """Reported as ``warning_code``: it needs attention but can run."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Alert:
    """A fault a Water Heater reports: its kind and its code."""

    kind: AlertKind
    code: str
    """The code, trimmed as the app trims it to look it up, such as ``"11"``."""

    @property
    def description(self) -> str | None:
        """What the code means, in the app's words; None if neither table has it.

        The app's Alert History text where it has one, else the message of
        the app's board error code (see the module docstring).
        """
        return _describe(self.code)
