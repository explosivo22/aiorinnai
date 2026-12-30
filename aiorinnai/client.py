"""The Rinnai Control-R cloud client."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Final, Self, override
from urllib.parse import quote

from aiorinnai.auth import Auth, parse_tokens
from aiorinnai.const import (
    DEFAULT_CONNECTION_RETRIES,
    DEFAULT_REQUEST_TIMEOUT,
    SHADOW_API_URL,
)
from aiorinnai.errors import (
    RinnaiApiError,
    RinnaiError,
    RinnaiNotFoundError,
    RinnaiValidationError,
)
from aiorinnai.graphql import (
    CREATE_DEVICE_SCHEDULE,
    DELETE_DEVICE_SCHEDULE,
    DEVICE_BY_USER,
    ERROR_BY_DATE,
    GET_DEVICE,
    GET_USER_BY_EMAIL,
    UPDATE_DEVICE,
    UPDATE_DEVICE_SCHEDULE,
    UPDATE_RINNAI_USER,
)
from aiorinnai.models import (
    Account,
    AccountRole,
    AlertHistoryEntry,
    ModuleStatus,
    RecirculationSchedule,
    WaterHeater,
    parse,
)
from aiorinnai.transport import Transport
from aiorinnai.values import (
    TemperatureUnit,
    checked_account_profile,
    checked_duration,
    checked_recirculation_schedule,
    checked_temperature,
    checked_timezone,
    checked_water_heater_name,
    encode_days,
    encode_schedule_date,
    encode_window,
    runs_at,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import time
    from types import TracebackType

    import aiohttp

    from aiorinnai.auth import Tokens, TokensCallback
    from aiorinnai.srp import RandomBytes
    from aiorinnai.transport import JSONObject
    from aiorinnai.values import TimeWindow, Weekday

_LOGGER = logging.getLogger(__name__)

# How the app's profile screen shows a stored country code: as its name, which
# its Save then sends (EditUserProfileFragment.initLayout; Constants.COUNTRY_CODE).
_COUNTRY_NAMES: Final = {"CA": "Canada", "US": "United States"}


class RinnaiClient:
    """Talk to the Rinnai Control-R cloud for one Account.

    Every request has its own timeout, even on a supplied session. Timeouts and
    connection failures are retried; HTTP error responses are not. The client
    caches nothing between calls.

    Sign in once with `sign_in`, or start from saved `tokens`; the client
    then refreshes the tokens itself and reports each change to
    ``on_tokens_updated``, so the password never needs storing.

    Use it as an async context manager, or call `close` when done. Neither
    closes a session you supplied.
    """

    def __init__(
        self,
        *,
        session: aiohttp.ClientSession | None = None,
        tokens: Tokens | None = None,
        on_tokens_updated: TokensCallback | None = None,
        request_timeout: float = DEFAULT_REQUEST_TIMEOUT,
        connection_retries: int = DEFAULT_CONNECTION_RETRIES,
        random_bytes: RandomBytes | None = None,
    ) -> None:
        """Create a client.

        Args:
            session: The HTTP session to use, such as Home Assistant's shared
                one. Without one, the client creates its own and closes it in
                `close`.
            tokens: Tokens saved from ``on_tokens_updated`` or `tokens`, to
                stay signed in without the password.
            on_tokens_updated: Called with the new tokens after every sign-in
                and refresh, so they can be saved. It may be async. An
                exception from it is logged, not raised.
            request_timeout: Seconds each request may take, including reading
                the response.
            connection_retries: How many times to retry a request that timed
                out or could not connect.
            random_bytes: The random source for sign-in's SRP ephemeral. For
                tests only, to make sign-in repeatable; the default is
                `secrets.token_bytes`.

        Raises:
            RinnaiValidationError: ``tokens`` are malformed or from an unknown
                app client, ``request_timeout`` is not positive, or
                ``connection_retries`` is negative.
        """
        if request_timeout <= 0:
            raise RinnaiValidationError(
                f"request_timeout must be positive, not {request_timeout}"
            )
        if connection_retries < 0:
            raise RinnaiValidationError(
                f"connection_retries must not be negative, not {connection_retries}"
            )
        self._transport = Transport(
            session,
            request_timeout=request_timeout,
            connection_retries=connection_retries,
        )
        self._auth = Auth(
            self._transport,
            tokens=None if tokens is None else parse_tokens(tokens),
            on_tokens_updated=on_tokens_updated,
            random_bytes=random_bytes,
        )

    @override
    def __repr__(self) -> str:
        return "RinnaiClient()"  # never the tokens (§10.3)

    @property
    def tokens(self) -> Tokens | None:
        """A copy of the current tokens, or None before any sign-in."""
        return self._auth.tokens

    @property
    def account_id(self) -> str:
        """The Account's stable id, its Cognito ``sub``.

        Suits a config entry's unique id, and shows whether a reauth signed in
        to the same Account.

        Raises:
            RinnaiAuthenticationError: The client holds no ID token yet: sign
                in, or make a request after restoring 0.5.1 tokens.
            RinnaiApiError: The ID token carries no ``sub``.
        """
        return self._auth.account_id

    async def sign_in(self, email: str, password: str) -> None:
        """Sign in to the Account as the official app does, and keep its tokens.

        Uses Cognito ``USER_SRP_AUTH`` through the app's current app client,
        so saved tokens from the old client move to the current one. The
        password is used for this call only and never kept.

        Raises:
            RinnaiValidationError: ``email`` or ``password`` is empty; nothing
                was sent.
            RinnaiInvalidCredentialsError: The password is wrong.
            RinnaiAccountNotFoundError: No Account has this email.
            RinnaiAccountNotConfirmedError: The Account's email is unconfirmed.
            RinnaiPasswordResetRequiredError: The Account must reset or set a
                new password first.
            RinnaiRateLimitError: Cognito is throttling sign-ins.
            RinnaiConnectionError: Cognito could not be reached.
            RinnaiApiError: Cognito sent something the library cannot use.
        """
        if not email or not password:
            raise RinnaiValidationError("Sign-in needs an email and a password")
        await self._auth.sign_in(email, password)

    async def get_account(self) -> Account:
        """Fetch the signed-in Account.

        Looks the Account up by the email in its ID token, lowercased, as the
        app does.

        Raises:
            RinnaiNotFoundError: The cloud has no record of the Account.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The cloud sent GraphQL errors or a response the
                library cannot read.
        """
        email = (await self._auth.email()).lower()
        records = await self._items(
            GET_USER_BY_EMAIL,
            {"email": email, "limit": 10},
            "getUserByEmail",
            "an Account",
        )
        if not records:
            raise RinnaiNotFoundError("Rinnai cloud has no record of the Account")
        return parse(Account, records[0], "an Account")

    async def get_water_heaters(self) -> list[WaterHeater]:
        """Fetch every Water Heater of the Account, for one coordinator poll.

        Lists them with the app's ``DeviceByUser``, following every page,
        then reads each as `get_water_heater` does, all at once. A Module
        read the cloud refuses means that Water Heater is offline, as in the
        app; any other failure to read one fails the whole call.

        Raises:
            RinnaiNotFoundError: The cloud has no record of the Account, or of
                a Water Heater it lists.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The cloud sent GraphQL errors or a response the
                library cannot read.
        """
        account = await self.get_account()
        listed = await self._items(
            DEVICE_BY_USER, {"user_uuid": account.id}, "deviceByUser", "Water Heaters"
        )
        water_heater_ids: list[str] = []
        for item in listed:
            water_heater_id = item.get("id")
            if not isinstance(water_heater_id, str) or not water_heater_id:
                raise RinnaiApiError("Rinnai cloud listed a Water Heater with no id")
            water_heater_ids.append(water_heater_id)
        try:
            async with asyncio.TaskGroup() as group:
                reads = [
                    group.create_task(self.get_water_heater(water_heater_id))
                    for water_heater_id in water_heater_ids
                ]
        except ExceptionGroup as failures:
            failure = _one_error(failures)
        else:
            return [read.result() for read in reads]
        # Raised here, not in the except clause, so it keeps its own cause.
        raise failure

    async def get_water_heater(self, water_heater_id: str) -> WaterHeater:
        """Fetch one Water Heater, as the app refreshes it after a command.

        Reads the Water Heater with the app's ``GetDevice``, then its Module's
        connection with the app's shadow-by-serial read, which carries the ID
        token. As in the app, a Module read answered with any HTTP error
        status means the Module is offline: ``module.online`` is False and
        ``module.raw`` is empty.

        Args:
            water_heater_id: The Water Heater's ``id``, as `WaterHeater.id`
                gives it.

        Raises:
            RinnaiValidationError: ``water_heater_id`` is empty; nothing was
                sent.
            RinnaiNotFoundError: The cloud knows no Water Heater with this id.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The cloud sent GraphQL errors or a response the
                library cannot read.
        """
        if not water_heater_id:
            raise RinnaiValidationError("A Water Heater id is needed")
        data = await self._transport.graphql(GET_DEVICE, {"id": water_heater_id})
        record: object = data.get("getDevice")
        if record is None:
            # No id in the message: it is the serial, which is personal data.
            raise RinnaiNotFoundError("Rinnai cloud has no such Water Heater")
        if not isinstance(record, dict):
            raise RinnaiApiError(
                "Rinnai cloud sent a Water Heater that is not an object"
            )
        status = await self._module_status(water_heater_id)
        return parse(WaterHeater, {**record, "module": status}, "a Water Heater")

    async def get_alert_history(
        self, water_heater_id: str, *, max_pages: int | None = 1
    ) -> list[AlertHistoryEntry]:
        """Fetch a Water Heater's Alert History, newest first, as the app does.

        Sends the app's ``ErrorByDate`` with the Water Heater's id, sorted
        newest first (``AlertDetailFragment``). By default it reads one page,
        as the app does, so a poll costs one request; older entries on later
        pages are then left out. Each entry's `AlertHistoryEntry.alert` says
        what it records; an entry with no code is kept, as the app lists it.

        Args:
            water_heater_id: The Water Heater's ``id``, as `WaterHeater.id`
                gives it.
            max_pages: The most pages to read, one request each; None to read
                the whole history.

        Raises:
            RinnaiValidationError: ``water_heater_id`` is empty, or
                ``max_pages`` is below 1; nothing was sent.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The cloud sent GraphQL errors or a response the
                library cannot read.
        """
        if not water_heater_id:
            raise RinnaiValidationError("A Water Heater id is needed")
        if max_pages is not None and max_pages < 1:
            raise RinnaiValidationError(
                f"max_pages must be at least 1, or None, not {max_pages}"
            )
        entries = await self._items(
            ERROR_BY_DATE,
            {"serial_id": water_heater_id, "sortDirection": "DESC"},
            "errorByDate",
            "Alerts",
            max_pages=max_pages,
        )
        return [parse(AlertHistoryEntry, entry, "an Alert") for entry in entries]

    async def set_temperature(
        self,
        water_heater: WaterHeater,
        *,
        temperature: float,
        unit: TemperatureUnit = TemperatureUnit.FAHRENHEIT,
    ) -> None:
        """Set the Water Heater's target temperature, as the app does.

        Sends the app's payload: priority status on, and the set-point in °F.
        The cloud may report the old set-point for a few minutes afterwards.

        Args:
            water_heater: The Water Heater to change.
            temperature: One of ``water_heater.temperature_options``; or, in
                Celsius, one of those as the app shows it in Celsius
                (``round((F - 32) * 5 / 9)``, so 49 °C is 120 °F).
            unit: The unit ``temperature`` is in.

        Raises:
            RinnaiValidationError: The Water Heater does not offer
                ``temperature``; nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        fahrenheit = checked_temperature(
            temperature, unit, water_heater.temperature_options
        )
        await self._set_shadow(
            water_heater,
            {"set_priority_status": True, "set_domestic_temperature": fahrenheit},
        )

    async def start_recirculation(
        self, water_heater: WaterHeater, *, duration: int | None = None
    ) -> None:
        """Start Recirculation, as the app's start button does.

        Sends only the app's start payload. With ``duration``, first sets the
        duration exactly as `set_recirculation_duration` does, then starts,
        as a user of the app would; when setting the duration fails, nothing
        is started. The cloud may report the old state for a few minutes.

        Args:
            water_heater: The Water Heater to change.
            duration: Minutes to run, one of
                ``water_heater.recirculation_duration_options``; or None to
                keep the duration already set.

        Raises:
            RinnaiValidationError: The Module does not offer ``duration``;
                nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        if duration is not None:
            await self.set_recirculation_duration(water_heater, duration=duration)
        await self._set_shadow(water_heater, {"set_recirculation_enabled": True})

    async def stop_recirculation(self, water_heater: WaterHeater) -> None:
        """Stop Recirculation, as the app's stop button does.

        The cloud may report the old state for a few minutes afterwards.

        Raises:
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        await self._set_shadow(water_heater, {"set_recirculation_enabled": False})

    async def set_recirculation_duration(
        self, water_heater: WaterHeater, *, duration: int
    ) -> None:
        """Set how long Recirculation runs. This also stops Recirculation.

        Sends the app's payload, which sets the duration and turns
        Recirculation off together; start it again with `start_recirculation`.
        The cloud may report the old duration for a few minutes afterwards.

        Args:
            water_heater: The Water Heater to change.
            duration: Minutes, one of
                ``water_heater.recirculation_duration_options``.

        Raises:
            RinnaiValidationError: The Module does not offer ``duration``;
                nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        minutes = checked_duration(
            duration, water_heater.recirculation_duration_options
        )
        await self._set_shadow(
            water_heater,
            {"recirculation_duration": minutes, "set_recirculation_enabled": False},
        )

    async def set_vacation_mode(
        self, water_heater: WaterHeater, *, enabled: bool
    ) -> None:
        """Turn Vacation Mode on or off, as the app does.

        On sends the app's holiday flag. Off clears it and enables the
        Recirculation Schedules again, as the app's payload does. The cloud
        may report the old state for a few minutes afterwards.

        Args:
            water_heater: The Water Heater to change.
            enabled: True to turn Vacation Mode on, False to turn it off.

        Raises:
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        desired: JSONObject = (
            {"schedule_holiday": True}
            if enabled
            else {"schedule_holiday": False, "schedule_enabled": True}
        )
        await self._set_shadow(water_heater, desired)

    async def set_operation_enabled(
        self, water_heater: WaterHeater, *, enabled: bool
    ) -> None:
        """Turn the Water Heater on or off, which the official app never does.

        Unverified: sends ``set_operation_enabled``, which the cloud's shadow
        model holds but no screen of the official app writes (apk-5.1.1.md
        §4). 0.5.1 sent it too; whether the Water Heater obeys is not proven.
        The cloud may report the old state for a few minutes afterwards.

        Args:
            water_heater: The Water Heater to change.
            enabled: True to turn it on, False to turn it off.

        Raises:
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        await self._set_shadow(water_heater, {"set_operation_enabled": enabled})

    async def request_maintenance_retrieval(self, water_heater: WaterHeater) -> None:
        """Ask the Module for fresh diagnostic values, as the app's status screen does.

        The values arrive in the Water Heater's ``info`` on a later read,
        which may take a few minutes.

        Raises:
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        await self._set_shadow(water_heater, {"do_maintenance_retrieval": True})

    async def set_timezone(self, water_heater: WaterHeater, *, timezone: str) -> None:
        """Set the Water Heater's timezone, which its schedules run by.

        The cloud may report the old timezone for a few minutes afterwards.

        Args:
            water_heater: The Water Heater to change.
            timezone: A `Timezone`, or the POSIX string of one.

        Raises:
            RinnaiValidationError: ``timezone`` is not one the app offers;
                nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command.
        """
        zone = checked_timezone(timezone)
        await self._set_shadow(water_heater, {"timezone": zone.value})

    async def rename_water_heater(
        self, water_heater: WaterHeater, *, name: str
    ) -> None:
        """Rename the Water Heater, as the app's Edit screen saves its name.

        Sends the app's ``UpdateDevice`` with the id and the name only
        (``EditDeviceFragment``). That screen also resends the timezone it
        shows; this sends none, and `set_timezone` changes it instead.

        Args:
            water_heater: The Water Heater to rename.
            name: Its new name, of letters, digits, spaces, hyphens and
                underscores, as the app's field allows; trimmed, as the app
                trims it.

        Raises:
            RinnaiValidationError: The name is empty or holds a character the
                app refuses; nothing was sent.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the name, or did not
                confirm it.
        """
        device_name = checked_water_heater_name(name)
        data = await self._transport.graphql(
            UPDATE_DEVICE,
            {"input": {"id": water_heater.id, "device_name": device_name}},
        )
        _confirmed(data, "updateDevice", "the new name")

    async def update_account(
        self,
        account: Account,
        *,
        firstname: str | None = None,
        lastname: str | None = None,
        street: str | None = None,
        city: str | None = None,
        state: str | None = None,
        country: str | None = None,
        zip_code: str | None = None,
        phone_country_code: str | None = None,
        phone: str | None = None,
    ) -> None:
        """Change the Account's profile, as the app's personal profile screen saves it.

        Sends the app's ``UpdateRinnaiUser`` with every field that screen
        saves (``EditUserProfileFragment.updatePersonalProfile``): the id,
        the email, which the screen shows but does not let anyone change,
        and the nine fields below. Whatever is not given keeps the Account's
        value, as the screen shows it: a missing value is empty, and a
        stored country of ``US`` or ``CA`` is its name, ``United States`` or
        ``Canada``. Every field is then checked as the app checks it; see
        `checked_account_profile` in ``aiorinnai.values``. A field the
        Account lacks must be given, as the app's form makes its user fill
        it in. The state, country and dialling code come from pickers in the
        app; the library checks only that they are present.

        Args:
            account: The Account, from `get_account`.
            firstname: A new first name.
            lastname: A new last name.
            street: A new street address.
            city: A new city.
            state: A new state or province, by name, as the app's list
                names it.
            country: A new country, by name, such as ``United States``.
            zip_code: A new ZIP or postal code; saved as ``zip``.
            phone_country_code: A new dialling code, such as ``+1``.
            phone: A new phone number, of 10 digits.

        Raises:
            RinnaiValidationError: The Account is a Dealer's, which the app
                saves through its Pro screen instead; or the app could not
                save this profile. Nothing was sent.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the profile, or did not
                confirm it.
        """
        # MainActivity.isPersonal: an Account whose roles hold Dealer is a Pro.
        if account.roles is not None and AccountRole.DEALER in account.roles:
            raise RinnaiValidationError(
                "A Dealer's Account is saved through the app's Pro profile, "
                "which the library does not offer"
            )
        stored_country = _COUNTRY_NAMES.get(account.country or "", account.country)
        profile = checked_account_profile(
            email=account.email or "",
            firstname=_kept(firstname, account.firstname),
            lastname=_kept(lastname, account.lastname),
            street=_kept(street, account.street),
            city=_kept(city, account.city),
            state=_kept(state, account.state),
            country=_kept(country, stored_country),
            zip_code=_kept(zip_code, account.zip),
            phone_country_code=_kept(phone_country_code, account.phone_country_code),
            phone=_kept(phone, account.phone),
        )
        data = await self._transport.graphql(
            UPDATE_RINNAI_USER, {"input": {"id": account.id, **profile}}
        )
        _confirmed(data, "updateRinnaiUser", "the profile")

    async def create_recirculation_schedule(
        self,
        water_heater: WaterHeater,
        *,
        name: str,
        days: Iterable[Weekday],
        start: time,
        end: time,
        now: datetime | None = None,
    ) -> RecirculationSchedule:
        """Create a Recirculation Schedule, as the app's schedule screen does.

        First sends the app's shadow command, which enables the Water
        Heater's schedules and, when ``now`` falls inside the new window on
        one of its days, starts Recirculation; then, once that is accepted,
        creates the schedule, active, with an id of its own. A retry after a
        timeout resends that id, so it never creates a second schedule. If
        the first attempt did land, the cloud should refuse the repeated id
        (unverified), which raises `RinnaiApiError`.

        Args:
            water_heater: The Water Heater it runs on.
            name: Its name, of the characters the app's field allows;
                trimmed, as the app trims it.
            days: The days it runs on.
            start: When it starts each day, in the Water Heater's local
                time, on a minute of
                ``water_heater.recirculation_schedule_minute_step``.
            end: When it ends, after ``start`` on the same day, likewise.
            now: The local time to check the window against; by default this
                machine's clock, as the app uses the phone's. Pass the Water
                Heater's local time (in Home Assistant, ``dt_util.now()``)
                when this machine's timezone differs. It also dates the
                schedule, as the app does.

        Returns:
            The schedule as the cloud saved it, with the id that changing or
            deleting it needs.

        Raises:
            RinnaiValidationError: The app could not save this schedule: a
                name that is empty or holds a character the app refuses; no
                days, or one that is not a `Weekday`; or a start not before
                the end, or a time that is not a wall-clock time on the
                Module's minute step. Nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command or the
                schedule, or did not confirm it.
        """
        name, chosen, window = checked_recirculation_schedule(
            name,
            days,
            start,
            end,
            minute_step=water_heater.recirculation_schedule_minute_step,
        )
        return await self._save_recirculation_schedule(
            document=CREATE_DEVICE_SCHEDULE,
            result="createDeviceSchedule",
            water_heater=water_heater,
            # The app makes the id itself (CreateScheduleFragment).
            fields={"id": str(uuid.uuid4()), "active": True},
            name=name,
            days=chosen,
            window=window,
            now=now,
        )

    async def update_recirculation_schedule(
        self,
        water_heater: WaterHeater,
        recirculation_schedule: RecirculationSchedule,
        *,
        name: str | None = None,
        days: Iterable[Weekday] | None = None,
        start: time | None = None,
        end: time | None = None,
        now: datetime | None = None,
    ) -> RecirculationSchedule:
        """Change a Recirculation Schedule's name, days or times, as the app does.

        Sends the same shadow command as `create_recirculation_schedule`,
        then, once it is accepted, saves the schedule with every field the
        app's edit sends; whatever is not given keeps the schedule's value.
        Like the app, it does not send whether the schedule is active, which
        should leave that as it is (unverified); see
        `set_recirculation_schedule_active`.

        Args:
            water_heater: The Water Heater it runs on.
            recirculation_schedule: The schedule to change, from
                ``water_heater.schedule``.
            name: A new name, as for `create_recirculation_schedule`.
            days: New days.
            start: A new start, as for `create_recirculation_schedule`.
            end: A new end, after the start.
            now: As for `create_recirculation_schedule`.

        Returns:
            The schedule as the cloud saved it.

        Raises:
            RinnaiValidationError: The schedule belongs to another Water
                Heater, or the app could not save it as changed, as for
                `create_recirculation_schedule`. Nothing was sent.
            RinnaiAuthenticationError: The tokens were refused; sign in again.
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the command or the
                change, or did not confirm it.
        """
        current = recirculation_schedule
        if current.serial_id is not None and current.serial_id != water_heater.id:
            raise RinnaiValidationError(
                "That Recirculation Schedule belongs to another Water Heater"
            )
        name, chosen, window = checked_recirculation_schedule(
            current.name or "" if name is None else name,
            current.days if days is None else days,
            current.times.start if start is None else start,
            current.times.end if end is None else end,
            minute_step=water_heater.recirculation_schedule_minute_step,
        )
        return await self._save_recirculation_schedule(
            document=UPDATE_DEVICE_SCHEDULE,
            result="updateDeviceSchedule",
            water_heater=water_heater,
            fields={"id": current.id},
            name=name,
            days=chosen,
            window=window,
            now=now,
        )

    async def set_recirculation_schedule_active(
        self, recirculation_schedule: RecirculationSchedule, *, active: bool
    ) -> RecirculationSchedule:
        """Make a Recirculation Schedule active, or pause it without deleting it.

        Sends only the schedule's id and the flag, as the app's switch does;
        the app sends no shadow command with it.

        Args:
            recirculation_schedule: The schedule, from a Water Heater's
                ``schedule``.
            active: True to run it, False to pause it.

        Returns:
            The schedule as the cloud saved it.

        Raises:
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the change, or did not
                confirm it.
        """
        data = await self._transport.graphql(
            UPDATE_DEVICE_SCHEDULE,
            {"input": {"id": recirculation_schedule.id, "active": active}},
        )
        return _saved(data, "updateDeviceSchedule")

    async def delete_recirculation_schedule(
        self, recirculation_schedule: RecirculationSchedule
    ) -> None:
        """Delete a Recirculation Schedule, as the app's delete button does.

        Sends only the schedule's id; the app sends no shadow command with it.

        Args:
            recirculation_schedule: The schedule, from a Water Heater's
                ``schedule``.

        Raises:
            RinnaiConnectionError: The Rinnai cloud could not be reached.
            RinnaiApiError: The Rinnai cloud rejected the deletion, or did
                not confirm it.
        """
        data = await self._transport.graphql(
            DELETE_DEVICE_SCHEDULE, {"input": {"id": recirculation_schedule.id}}
        )
        _saved(data, "deleteDeviceSchedule")

    async def _save_recirculation_schedule(
        self,
        *,
        document: str,
        result: str,
        water_heater: WaterHeater,
        fields: JSONObject,
        name: str,
        days: tuple[Weekday, ...],
        window: TimeWindow,
        now: datetime | None,
    ) -> RecirculationSchedule:
        """Save a created or edited schedule, as ``CreateScheduleFragment`` does.

        First the shadow command: schedules enabled, and Recirculation
        started when ``now`` is inside the window. Then, once that is
        accepted, the mutation with ``fields`` and the schedule's name, days,
        window and date (apk-5.1.1.md §4.1).
        """
        moment = datetime.now() if now is None else now  # noqa: DTZ005  # the app's local clock
        desired: JSONObject = {"schedule_enabled": True}
        if runs_at(days, window, moment):
            desired["set_recirculation_enabled"] = True
        await self._set_shadow(water_heater, desired)
        schedule_input: JSONObject = {
            **fields,
            "serial_id": water_heater.id,
            "name": name,
            "days": [encode_days(days)],
            "times": [encode_window(window)],
            "schedule_date": encode_schedule_date(moment),
        }
        data = await self._transport.graphql(document, {"input": schedule_input})
        return _saved(data, result)

    async def _set_shadow(self, water_heater: WaterHeater, desired: JSONObject) -> None:
        """Send a command: PATCH the desired state to the Water Heater's shadow.

        The app's ``updateDeviceShadow`` (apk-5.1.1.md §2.2, §4): the ID token
        as Bearer, the desired attributes as a JSON body, and any HTTP 200 is
        success; its body says nothing more.
        """
        thing_name = quote(water_heater.thing_name, safe="")
        await self._transport.request(
            "PATCH",
            f"{SHADOW_API_URL}/thing/{thing_name}/shadow",
            body=desired,
            tokens=self._auth,
        )

    async def _module_status(self, water_heater_id: str) -> ModuleStatus:
        """Read a Module's connection with the app's shadow-by-serial read.

        As in the app, any refusal (an HTTP status of 400 or above, after the
        one refresh and retry a 401 gets) means the Module is not connected
        (apk-5.1.1.md §2.2: "Any non-200 status means not connected"). A
        timeout or network failure carries no status, so it still raises.
        """
        try:
            status = await self._transport.request_json(
                "GET",
                f"{SHADOW_API_URL}/shadow/serial/{quote(water_heater_id, safe='')}",
                tokens=self._auth,
                error_body=_module_refused,
            )
        except _ModuleRefusedError as refused:
            _LOGGER.debug("The Module read answered HTTP %s: offline", refused.status)
            return ModuleStatus(connected=False)
        return parse(ModuleStatus, status, "a Module status")

    async def _items(
        self,
        document: str,
        variables: Mapping[str, object],
        connection: str,
        what: str,
        *,
        max_pages: int | None = None,
    ) -> list[JSONObject]:
        """Run a paged query and return the items of every page.

        Follows ``nextToken`` until the cloud sends none, as the app's lists
        do (story 29), or until ``max_pages`` pages are read.

        Raises:
            RinnaiConnectionError: As for `Transport.graphql`.
            RinnaiApiError: As for `Transport.graphql`; a page is not a
                connection of objects; or a ``nextToken`` repeats, which
                would page forever.
        """
        items: list[JSONObject] = []
        page_variables = dict(variables)
        seen: set[str] = set()
        pages_read = 0
        while True:
            data = await self._transport.graphql(document, page_variables)
            pages_read += 1
            page = data.get(connection)
            if not isinstance(page, dict):
                raise RinnaiApiError(f"Rinnai cloud sent no list of {what}")
            page_items: object = page.get("items")
            if not isinstance(page_items, list) or not all(
                isinstance(item, dict) for item in page_items
            ):
                raise RinnaiApiError(f"Rinnai cloud sent an unreadable list of {what}")
            items.extend(page_items)
            next_token: object = page.get("nextToken")
            if next_token is None or pages_read == max_pages:
                return items
            if not isinstance(next_token, str) or next_token in seen:
                raise RinnaiApiError(
                    f"Rinnai cloud sent an unusable page token for {what}"
                )
            seen.add(next_token)
            page_variables = {**variables, "nextToken": next_token}

    async def close(self) -> None:
        """Close the session the client created, if any; never a supplied one."""
        await self._transport.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()


class _ModuleRefusedError(RinnaiError):
    """The Module read was refused: offline. Never leaves this module."""

    def __init__(self, status: int) -> None:
        super().__init__(f"The Module read answered HTTP {status}")
        self.status = status


def _module_refused(status: int, _body: bytes) -> RinnaiError:
    """Map every refusal of the Module read to "offline", as the app does."""
    return _ModuleRefusedError(status)


def _saved(data: JSONObject, field: str) -> RecirculationSchedule:
    """Read the schedule a schedule mutation returns, which confirms it."""
    return parse(RecirculationSchedule, data.get(field), "a Recirculation Schedule")


def _kept(given: str | None, stored: str | None) -> str:
    """Return a given profile field, else the Account's, empty when it has none."""
    if given is not None:
        return given
    return stored or ""


def _confirmed(data: JSONObject, field: str, what: str) -> None:
    """Check that a mutation returned its record, as the app checks for success."""
    if not isinstance(data.get(field), dict):
        raise RinnaiApiError(f"Rinnai cloud did not confirm {what}")


def _one_error(failures: ExceptionGroup[Exception]) -> Exception:
    """Return the one error a public method raises for a failed task group.

    Every task raises only library errors, so the first stands for the group
    (§8.5.3). Any other error is a bug: it is returned instead, alone, so
    that it is neither hidden behind a library error nor wrapped in a group.
    """
    for error in failures.exceptions:
        if not isinstance(error, RinnaiError):
            return error
    return failures.exceptions[0]
