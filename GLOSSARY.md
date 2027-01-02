# Rinnai Control-R

Controlling and monitoring Rinnai tankless water heaters through the Control-R cloud service and the heater's local network interface.

## Language

### Hardware

**Water Heater**:
The Rinnai appliance a user owns and controls; the subject of every command and reading.
_Avoid_: Device, heater, unit, appliance

**Module**:
The Control-R WiFi adapter fitted to a **Water Heater**, which connects it to the cloud and to the local network and carries its own firmware.
_Avoid_: Controller, gateway, adapter, thing

**Console**:
The **Module**'s text interface on the local network (TCP port 9798), which takes commands such as `list` and `set` without the cloud; the official app never uses it.
_Avoid_: LAN API, local API, telnet

### Account

**Account**:
A Rinnai Control-R login, identified by an email address, that owns one or more **Water Heaters**.
_Avoid_: User, profile, customer

### Operation

**Vacation Mode**:
A **Water Heater** setting that suspends normal heating and schedules while the household is away.
_Avoid_: Holiday mode, away mode

**Recirculation**:
Pumping hot water through the plumbing loop so that hot water reaches the taps sooner, run for a chosen number of minutes.
_Avoid_: Circulation, pump run

**Recirculation Schedule**:
A named, weekly set of days and time windows during which a **Water Heater** runs **Recirculation** automatically; it can be active or inactive.
_Avoid_: Schedule (bare), timer, program

**Maintenance Retrieval**:
A request for the **Module** to read fresh diagnostic values from the **Water Heater** and report them to the cloud.
_Avoid_: Refresh, poll

### Diagnostics

**Alert**:
A fault the **Water Heater** reports with a short code; it is either an error (the heater cannot run as asked) or a warning (it needs attention but can run).
_Avoid_: Fault, error code (as a noun for the whole event), notification

**Alert History**:
The dated list of **Alerts** a **Water Heater** has reported.
_Avoid_: Error log, error history

**Firmware Update**:
A new firmware version for the **Module**, offered by the cloud and installed on request.
_Avoid_: OTA, upgrade

### People

**Dealer**:
A Rinnai installer or service company, signed in with an **Account** of its own, that can watch other **Accounts**' **Water Heaters**.
_Avoid_: Pro, contractor, installer

**Dealer Monitoring**:
A **Dealer**'s access to watch a **Water Heater**, requested for it and accepted, declined or cancelled by the **Dealer**; in the app, the **Account** that owns the **Water Heater** neither sees nor answers it.
_Avoid_: Sharing, dealer access
