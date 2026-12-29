# Coding standards

These standards apply to all code in this repository. Read them before you write or review code here; they bind human contributors and coding agents alike.

**MUST**, **MUST NOT**, **SHOULD** and **MAY** have their [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) meanings. A rule marked *(project convention)* is a deliberate local choice, not something an upstream document requires. Every other rule cites the primary source it follows.

---

## 1. Scope and precedence

1. This file governs **how code is written**: style, typing, design, errors, logging, tests, tooling, packaging.
2. [CLAUDE.md](CLAUDE.md) governs **workflow**: commands, gotchas, versioning, and when to update [.github/mistakes.md](.github/mistakes.md). Read `.github/mistakes.md` before changing anything.
3. Where CLAUDE.md's *Layout* or *Conventions* sections describe the pre-rewrite code (attrs classes, `LOGGER` in `const.py`, Python 3.11, `run_in_executor` for pycognito), new and rewritten code follows **this file**, and CLAUDE.md is updated in the same change.
4. Commits follow [.github/instructions/commits.instructions.md](.github/instructions/commits.instructions.md). Versioning follows the SimVer section of CLAUDE.md. Neither is repeated here.
5. Domain names come from [GLOSSARY.md](GLOSSARY.md) (see §3.3).
6. When a tool and this file disagree, fix whichever one is wrong in the same PR. Never leave a known conflict in place.

---

## 2. Language level

1. The supported Python floor is whatever `requires-python` says in `pyproject.toml`. Code MUST run on every version from that floor up to the newest CPython release that Home Assistant ships, and the rules here assume a floor of 3.12 or later. Do not give `requires-python` an upper bound. [packaging guide: requires-python](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#python-requires)
2. Every module MUST begin (after its docstring) with `from __future__ import annotations`. Ruff's `lint.isort.required-imports` enforces this (rule `I002`). *Reason:* PEP 649/749 deferred evaluation exists only from 3.14 on. On 3.12 and 3.13 the future import is what lets `TYPE_CHECKING`-only imports and forward references work. PEP 749 states the future import "will continue to work as it did before" on 3.14, and that it will not be deprecated until after the last release without PEP 649 semantics (3.13) reaches end of life. Revisit this rule once `requires-python >= 3.14`. [PEP 749](https://peps.python.org/pep-0749/), [PEP 563](https://peps.python.org/pep-0563/)
3. Do not use any syntax or stdlib API newer than the floor. Ruff's `UP` rules use the target version, which Ruff takes from `requires-python`. Do not set `target-version` separately; it overrides `requires-python`. [Ruff settings: target-version](https://docs.astral.sh/ruff/settings/#target-version)

---

## 3. Style and naming

### 3.1 Formatting
1. Formatting is whatever `ruff format` produces. Do not hand-format, and do not argue style that the formatter decides. [Ruff formatter](https://docs.astral.sh/ruff/formatter/)
2. Do not enable lint rules that conflict with the formatter (`W191`, `E111`, `E114`, `E117`, `D206`, `D300`, `Q000`–`Q004`, `COM812`, `COM819`, and `ISC002` in the configuration the formatter docs describe). [Ruff formatter: conflicting lint rules](https://docs.astral.sh/ruff/formatter/#conflicting-lint-rules)

### 3.2 PEP 8 naming
[PEP 8: naming conventions](https://peps.python.org/pep-0008/#naming-conventions)

| Kind | Form | Example |
|---|---|---|
| Module | short, `lowercase` | `client.py`, `models.py` |
| Class | `CapWords` | `WaterHeater` |
| Exception | `CapWords` ending in `Error` ([N818](https://docs.astral.sh/ruff/rules/error-suffix-on-exception-name/)) | `RinnaiAuthenticationError` |
| Function, method, variable | `lower_snake_case` | `set_temperature` |
| Constant | `UPPER_SNAKE_CASE`, module-level, annotated `Final` | `DEFAULT_TIMEOUT: Final = 10.0` |
| Internal | single leading underscore | `_request`, `_refresh_lock` |

1. Names that are not part of the public API MUST start with an underscore, even in a module that defines `__all__`. [PEP 8: public and internal interfaces](https://peps.python.org/pep-0008/#public-and-internal-interfaces)
2. Do not shadow builtins (`id`, `type`, `input`, `format`) ([A001](https://docs.astral.sh/ruff/rules/builtin-variable-shadowing/)). Use `device_id`, `unit`, and so on.

### 3.3 Domain vocabulary *(project convention)*
1. Classes, methods, parameters, docstrings and error messages MUST use the GLOSSARY terms: **Water Heater**, **Module**, **Account**, **Vacation Mode**, **Recirculation**. The *Avoid* lists are binding: write `WaterHeater`, not `Device`; `Account`, not `User`; `recirculation`, not `circulation`.

   ```python
   # Good
   async def start_recirculation(self, water_heater: WaterHeater, *, duration_minutes: int) -> None: ...
   # Bad
   async def start_circulation(self, device: Device, mins: int) -> None: ...
   ```
2. **Model field names** are the exception. They mirror the API's own field names, converted to `snake_case` and mapped with an alias (§6.2), and are never renamed to interpret the data. Home Assistant asks libraries to "Represent the data the way the API does … Keep the names and the structure". [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)

### 3.4 Imports
1. Imports MUST be at module top level. Do not import inside functions to save startup time: HA flags `import_module` on the event loop. [HA: blocking operations](https://contributors.home-assistant.io/core/internals/blocking-operations/)
2. Guard imports that are only used in annotations with `if TYPE_CHECKING:` (Ruff `TC001`–`TC003`). Types that mashumaro or dataclasses resolve at runtime are exempt (see §13 `runtime-evaluated-base-classes`). [HA: blocking operations](https://contributors.home-assistant.io/core/internals/blocking-operations/)
3. Use absolute imports inside the package (`from aiorinnai.errors import ...`), enforced by `TID252` with `ban-relative-imports = "all"` *(project convention)*.

### 3.5 Programming recommendations
[PEP 8: programming recommendations](https://peps.python.org/pep-0008/#programming-recommendations)
1. Compare to `None` with `is` / `is not`, never `==`.
2. Check types with `isinstance()`, not `type(x) == T`.
3. Be consistent in return statements: either every `return` returns an expression or none does.
4. Never use `print` in library code ([T201](https://docs.astral.sh/ruff/rules/print/)); use logging (§9).
5. Never call `datetime.now()` or `datetime.utcnow()` without a timezone. Use `datetime.now(UTC)` ([DTZ005](https://docs.astral.sh/ruff/rules/call-datetime-now-without-tzinfo/)).
6. Do not leave commented-out code in the tree ([ERA001](https://docs.astral.sh/ruff/rules/commented-out-code/)).

---

## 4. Typing

### 4.1 Completeness
1. The package MUST be type complete. Every function parameter and return value is annotated, and every module, class and instance variable has a known type, except where the typing guide says the type may be inferred (literal constants, enum members, `self`/`cls`, `__init__` return, type aliases). [Typing: libraries, "How much of my library needs types"](https://typing.python.org/en/latest/guides/libraries.html#how-much-of-my-library-needs-types)
2. Ship an empty `aiorinnai/py.typed` and confirm it is in the built wheel (§14.4). HA's Platinum `strict-typing` rule requires the library to "ship a `py.typed` file as described in PEP 561": without it, "mypy treats everything from the library as `Any`". [PEP 561](https://peps.python.org/pep-0561/), [HA: strict-typing](https://contributors.home-assistant.io/core/quality-scale/strict-typing/)
3. `mypy --strict` with the extra checks in §13 MUST pass with zero errors. [mypy: --strict](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-strict)

### 4.2 Syntax
[Typing: best practices](https://typing.python.org/en/latest/reference/best_practices.html)
1. Use built-in generics (`list[int]`, `dict[str, int]`), not `typing.List` / `typing.Dict`. Import abstract types such as `Callable`, `Mapping`, `Sequence`, `Awaitable` from `collections.abc`.
2. Use `X | Y` and `X | None`, never `Union` or `Optional`. Put `None` last.
3. Write `float`, not `int | float`.
4. Declare type aliases with the `type` statement (Python 3.12+, [UP040](https://docs.astral.sh/ruff/rules/non-pep695-type-alias/)), e.g. `type TokensCallback = Callable[[Tokens], Awaitable[None]]`. [typing: type aliases](https://docs.python.org/3/library/typing.html#type-aliases), [PEP 695](https://peps.python.org/pep-0695/)
5. Use `typing.Self` for methods that return their own class (`__aenter__`, alternative constructors). [typing.Self](https://docs.python.org/3/library/typing.html#typing.Self)
6. Decorate every method that overrides a base-class method with `@typing.override`; mypy's `explicit-override` error code enforces it. [PEP 698](https://peps.python.org/pep-0698/), [mypy: explicit-override](https://mypy.readthedocs.io/en/stable/error_code_list2.html)
7. Annotate module constants with `Final`. [typing.Final](https://docs.python.org/3/library/typing.html#typing.Final)
8. Use `Literal[...]` for closed sets of strings in signatures, and `StrEnum` (§6.4) for closed sets that appear in models.

### 4.3 Choosing types
[Typing: best practices, arguments and return types](https://typing.python.org/en/latest/reference/best_practices.html#arguments-and-return-types)
1. Parameters SHOULD take abstract types (`Mapping`, `Sequence`, `Iterable`). Return values SHOULD be concrete types (`list`, `dict`, a model class).
2. Avoid union return types; they force callers into `isinstance()` checks. A command returns `None` and raises on failure (§7.3), never `bool | None` or `Result | Error`.
3. `Any` is allowed only where a type cannot be expressed, and in this library that means raw JSON at the transport boundary. Give it one named alias, e.g. `type JSONObject = dict[str, Any]`, in a single module. If a parameter genuinely accepts any value, annotate it `object`, not `Any`. A callback whose return value is ignored returns `object`. [Typing: best practices, Any vs object](https://typing.python.org/en/latest/reference/best_practices.html#using-any-and-object)
4. Use `TypedDict` only for raw wire shapes: request bodies the library builds, and the JSON-serialisable token dict handed to `on_tokens_updated`. Parsed data is a model (§6), never a `TypedDict`. *(project convention; model rationale in §6)*
5. Use `typing.Protocol` for a seam that tests or callers substitute, such as a transport. Do not add `@runtime_checkable` unless something actually calls `isinstance` on it, because runtime checks "check only the presence of given attributes, ignoring their type signatures". [typing.Protocol](https://docs.python.org/3/library/typing.html#typing.Protocol)
6. `cast()` and `# type: ignore` are last resorts. Every `# type: ignore` MUST name its code (`# type: ignore[arg-type]`) and carry a comment that says why. mypy's `ignore-without-code` and `warn_unused_ignores` enforce this, and Ruff's `PGH003` flags a bare ignore. [mypy: ignore-without-code](https://mypy.readthedocs.io/en/stable/error_code_list2.html), [PGH003](https://docs.astral.sh/ruff/rules/blanket-type-ignore/)

---

## 5. Module and API design

### 5.1 Public surface
1. The public API is exactly what `aiorinnai/__init__.py` lists in `__all__`. Every public name MUST be importable as `from aiorinnai import X`. Consumers (including the HA integration) MUST NOT import from submodules. [PEP 8: public and internal interfaces](https://peps.python.org/pep-0008/#public-and-internal-interfaces)
2. `__init__.py` re-exports names via `from aiorinnai.client import RinnaiClient` and lists them in `__all__`. Under `--strict` (`no_implicit_reexport`), a name that isn't listed is not exported to type checkers. A test MUST assert that every name in `__all__` resolves and that `__all__` has no duplicates. [mypy: --no-implicit-reexport](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-no-implicit-reexport)
3. Every other module is internal. Its names may still be importable, but nothing outside the package may rely on them. *(project convention)*
4. Adding to `__all__` is a feature. Removing or renaming a public name, changing a signature incompatibly, or narrowing an accepted type is breaking under SimVer. Deprecate first: call `warnings.warn(msg, DeprecationWarning, stacklevel=2)` and release that, then remove the name in a later release. [SimVer](https://simversion.github.io/), [warnings.warn](https://docs.python.org/3/library/warnings.html#warnings.warn)

### 5.2 Shape *(HA guidance, project decisions)*
1. **One client.** `RinnaiClient` is the only entry point and the only object an integration stores. It owns authentication, the request path and the error mapping. Model classes hold data; they do not talk to the network. [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)
2. **One request path.** Every HTTP call goes through a single private method that applies the auth header, the per-request timeout, the error mapping and the GraphQL `errors` check. Do not write a second path (see `.github/mistakes.md`, 2026-12-28).
3. **Dependency injection.** The constructor takes an `aiohttp.ClientSession` (§8.4) and an optional `on_tokens_updated` callback. The library creates no global or module-level session, token, cache or lock: several Accounts may run in one process. *(project convention)*
4. **Keyword-only options.** All parameters after the required ones are keyword-only (`*`). Boolean parameters MUST be keyword-only ([FBT001](https://docs.astral.sh/ruff/rules/boolean-type-hint-positional-argument/), [FBT002](https://docs.astral.sh/ruff/rules/boolean-default-value-positional-argument/)). [PEP 3102](https://peps.python.org/pep-3102/)

   ```python
   # Good
   async def set_vacation_mode(self, water_heater: WaterHeater, *, enabled: bool) -> None: ...
   # Bad: client.set_vacation_mode(heater, True)
   async def set_vacation_mode(self, water_heater: WaterHeater, enabled: bool) -> None: ...
   ```
5. **No mutable class-level defaults** ([RUF012](https://docs.astral.sh/ruff/rules/mutable-class-default/)). Use `field(default_factory=...)` in dataclasses. [dataclasses: mutable default values](https://docs.python.org/3/library/dataclasses.html#mutable-default-values)
6. **No interpretation of data.** Do not convert units (°F↔°C), round, or fill in defaults for missing values. Expose what the API reports, plus the unit it reports in. HA's guidance: "A library represents data, it does not interpret it." [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)
7. **Validate before sending.** Every command checks its arguments before any I/O and raises the validation error (§7.1) on bad input. Limits that the Water Heater reports (such as its minimum and maximum temperature) take precedence over hard-coded constants. *(project convention; see mistakes.md)*
8. **Bounded work.** No polling interval, background loop, or retry policy that the caller can't see or stop. Anything that runs in the background (for example a LAN listener) is started explicitly and stopped by `close()`. *(project convention)*

---

## 6. Data models (mashumaro)

1. Each parsed API object is a dataclass that is `frozen=True`, `slots=True` and `kw_only=True`, and inherits `mashumaro.DataClassDictMixin`. mashumaro supports `slots=True` and `kw_only=True`. Frozen instances raise `FrozenInstanceError` on assignment. To make a changed copy, use `dataclasses.replace()`. [dataclasses](https://docs.python.org/3/library/dataclasses.html), [mashumaro: supported types, dataclasses](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/03-supported-types.md)

   *Why models and not TypedDicts (project decision):* frozen dataclasses have value equality, so a coordinator can skip updates when nothing changed. They also give typed attributes, and `to_dict()` feeds HA diagnostics.

### 6.1 Construction
1. Build models only with `Model.from_dict(payload)` inside the client. A `from_dict` failure (`MissingField`, `InvalidFieldValue`, `ExtraKeysError`, `ValueError`) MUST be caught at that call and re-raised as the library's API error, chained with `from err` (§7.2). [mashumaro: from_dict exceptions](https://github.com/Fatal1ty/mashumaro/blob/master/_autodocs/api-reference/mixins-dict.md)
2. Do not set `forbid_extra_keys = True` on models of cloud responses. The cloud adds fields without notice, and a new field must not break every user. *(project convention; option documented in [mashumaro: errors and troubleshooting](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/14-errors-and-troubleshooting.md))*
3. Do not mutate the instance in `__post_deserialize__`; frozen instances forbid it. Normalise input in `__pre_deserialize__(cls, d) -> d` instead, which returns the dict used for field population. [mashumaro: serialization hooks](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/12-serialization-hooks.md)

### 6.2 Field names
1. Map each API key to a `snake_case` attribute with `field(metadata=field_options(alias="apiName"))`. Do not rename fields beyond the case conversion. [mashumaro: field options](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/06-field-options.md)

   ```python
   @dataclass(frozen=True, slots=True, kw_only=True)
   class WaterHeaterInfo(DataClassDictMixin):
       serial_number: str = field(metadata=field_options(alias="serial_id"))
       firmware_version: str | None = field(default=None, metadata=field_options(alias="firmware"))
   ```
2. Fields the API may omit get a default (`None` or `field(default_factory=...)`). A missing required field means the payload is invalid and raises (§6.1).

### 6.3 Raw payload for diagnostics
1. Each top-level model keeps the unmodified payload it was built from, in a field declared with `field(repr=False, compare=False, metadata={"serialize": pass_through, "deserialize": pass_through})`. Populate it in `__pre_deserialize__`. `repr=False` keeps it out of logs and tracebacks; `compare=False` keeps it out of equality. `pass_through` returns the value unchanged and skips conversion. [dataclasses.field](https://docs.python.org/3/library/dataclasses.html#dataclasses.field), [mashumaro: pass_through](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/06-field-options.md)
2. The raw payload may contain personal data (email, serial number, location). The README MUST list the keys an integration has to redact, because HA diagnostics "must never contain sensitive information, like passwords, tokens, or coordinates". [HA: diagnostics](https://contributors.home-assistant.io/core/quality-scale/diagnostics/)

### 6.4 Enums
1. Closed sets of API strings are `StrEnum`s. Members are also `str`, and `auto()` produces the lower-cased member name. [enum.StrEnum](https://docs.python.org/3/library/enum.html#enum.StrEnum)
2. An enum that parses cloud data MUST define an `UNKNOWN` member and a `_missing_` classmethod that returns it. Otherwise one new firmware value makes `from_dict` raise `InvalidFieldValue` for the whole Water Heater. Log the unknown value once at DEBUG. [enum: `_missing_`](https://docs.python.org/3/library/enum.html#enum.Enum._missing_), [mashumaro: Enum fields](https://github.com/Fatal1ty/mashumaro/blob/master/web/docs/03-supported-types.md)

   ```python
   class OperationState(StrEnum):
       ON = "on"
       OFF = "off"
       UNKNOWN = "unknown"

       @classmethod
       @override
       def _missing_(cls, value: object) -> OperationState:
           return cls.UNKNOWN
   ```

### 6.5 Secrets in models
Fields that hold tokens or credentials MUST be declared with `field(repr=False)`. Prefer keeping them out of public models altogether. [dataclasses.field `repr`](https://docs.python.org/3/library/dataclasses.html#dataclasses.field)

---

## 7. Errors

### 7.1 Hierarchy
All exceptions live in `aiorinnai/errors.py` and are exported from `aiorinnai`. The tree MUST let a caller tell a wrong password from an offline service, as HA requires ("Raise your own exceptions for errors … so the integration can tell a wrong password from a device that is offline"). [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/), [HA: action-exceptions](https://contributors.home-assistant.io/core/quality-scale/action-exceptions/)

```
RinnaiError(Exception)                    base: catch-all for callers
├── RinnaiAuthenticationError             bad credentials, revoked/expired refresh token → HA reauth
├── RinnaiConnectionError                 DNS, refused, reset, timeout, 5xx → HA retries later
├── RinnaiApiError                        GraphQL `errors`, unexpected/invalid payload, other 4xx
└── RinnaiValidationError(…, ValueError)  bad argument, raised before any I/O → HA ServiceValidationError
```
The exact names are defined in `errors.py`. The four categories and their meanings are fixed. *(project convention)*

1. Derive from `Exception`, never `BaseException`. End names in `Error`. [PEP 8](https://peps.python.org/pep-0008/#programming-recommendations), [tutorial: user-defined exceptions](https://docs.python.org/3/tutorial/errors.html#user-defined-exceptions)
2. Keep exception classes simple, with only attributes a handler needs (for example `status: int | None`). [tutorial: user-defined exceptions](https://docs.python.org/3/tutorial/errors.html#user-defined-exceptions)
3. Do not raise `Exception`, `RuntimeError` or another builtin for a library failure ([TRY002](https://docs.astral.sh/ruff/rules/raise-vanilla-class/)). The exception is a `ValueError`/`TypeError` raised for a programming error that a type checker would also catch.

### 7.2 Translation and chaining
1. No raw `aiohttp`, `asyncio`, `TimeoutError`, `OSError`, `json` or `mashumaro` exception may leave a public method. Catch them at the boundary where they occur and re-raise the library error with `raise ... from err` ([B904](https://docs.astral.sh/ruff/rules/raise-without-from-inside-except/)). Use `from None` only when the original adds nothing and might leak a secret. [PEP 8](https://peps.python.org/pep-0008/#programming-recommendations), [tutorial: exception chaining](https://docs.python.org/3/tutorial/errors.html#exception-chaining)

   ```python
   try:
       async with self._session.request(method, url, json=body, headers=headers,
                                        timeout=self._timeout) as resp:
           resp.raise_for_status()
           data = await resp.json()
   except TimeoutError as err:
       raise RinnaiConnectionError("Timed out talking to the Rinnai cloud") from err
   except aiohttp.ClientResponseError as err:
       raise _error_for_status(err) from err
   except aiohttp.ClientError as err:
       raise RinnaiConnectionError(f"Cannot reach the Rinnai cloud: {err}") from err
   ```
2. Catch narrowly, and keep the `try` body as small as possible. [PEP 8](https://peps.python.org/pep-0008/#programming-recommendations)
   - Never write bare `except:`; it catches `SystemExit` and `KeyboardInterrupt`.
   - Never write `except Exception` / `except BaseException` in library code ([BLE001](https://docs.astral.sh/ruff/rules/blind-except/)). The one exception is a top-level guard around a user callback (§8.6), which logs and does not re-raise.
3. Map aiohttp's exceptions by their documented hierarchy. [aiohttp: hierarchy of exceptions](https://docs.aiohttp.org/en/stable/client_reference.html#hierarchy-of-exceptions)
   - `TimeoutError`: aiohttp's `ServerTimeoutError`, `ConnectionTimeoutError` and `SocketTimeoutError` all subclass it, and `asyncio.TimeoutError` has been an alias of it since 3.11. It maps to the connection error. [asyncio.TimeoutError](https://docs.python.org/3/library/asyncio-exceptions.html#asyncio.TimeoutError)
   - `ClientConnectionError` maps to the connection error.
   - `ClientResponseError` 401/403 maps to the authentication error, after one token refresh and retry. 5xx maps to the connection error, and any other status to the API error. *(project convention)*
   - `ContentTypeError` and invalid JSON map to the API error.
4. Use `raise` with no argument to re-raise unchanged. Use `err.add_note(...)` to add context to an exception you re-raise, rather than wrapping it a second time. [tutorial: enriching exceptions with notes](https://docs.python.org/3/tutorial/errors.html#enriching-exceptions-with-notes)

### 7.3 Behaviour
1. Commands raise on failure and return `None`. They never return `False`, a status object, or `None`-for-failure. Queries return a model or raise. HA's `action-exceptions` rule requires the integration to raise, "instead of failing silently", and it can only do that if the library raises. [HA: action-exceptions](https://contributors.home-assistant.io/core/quality-scale/action-exceptions/)
2. Error messages are one sentence and name what failed ("Rinnai cloud rejected the temperature change: …"). They MUST NOT contain passwords, tokens, `Authorization` headers or full request bodies: integrations log exceptions and users paste logs into public issues. *(project convention; see §10)*
3. Do not log an exception and then raise it as well. The caller decides whether to log it. *(project convention)*
4. Never drop a failure silently. *(project convention; 0.5.1 did all of these, see `.github/mistakes.md`)*
   - Do not turn a failure or an unexpected response into an empty value (`{}`, `[]`, `None`, `""`). An empty result is returned only when the API itself says the result is empty.
   - "Not found" is its own error, not `None`. That covers an Account with no record after a successful login, and a Water Heater id the API does not know.
   - A response that is missing a field the library needs (such as `id` or `thing_name`), or that fails to parse into a model, raises the API error. Unknown extra fields are not errors: they stay in the raw payload.
   - Every response body goes through the same check: GraphQL `errors`, the HTTP status, and the payload shape. No method may skip it.
   - Map every Cognito error code that is known to the right category. An unknown code raises the base API error with the code in the message; it is never swallowed. A throttling code (`TooManyRequestsException`, `LimitExceededException`) raises the connection error so HA retries later. Wrong credentials raise the authentication error.
   - Do not use `contextlib.suppress`, `except …: pass`, or `except …: return` in library code. The one exception is best-effort cleanup in `close()`, which carries a comment saying why. Ruff enforces `contextlib.suppress` (TID251) and `except …: pass` / `continue` (S110, S112). Review catches `except …: return` and empty-value fallbacks.
   - Tests MUST cover each of these paths with a failing response and assert the exact exception type.

---

## 8. Async

### 8.1 Never block the event loop
1. Blocking code, "whether CPU-bound or I/O-bound, should not be called directly from the event loop thread". The library is asyncio end to end and needs no executor; HA's Platinum `async-dependency` rule requires this. [asyncio: running blocking code](https://docs.python.org/3/library/asyncio-dev.html#running-blocking-code), [HA: async-dependency](https://contributors.home-assistant.io/core/quality-scale/async-dependency/)
2. Library code MUST NOT call any of the following. HA detects these on the loop: [HA: blocking operations](https://contributors.home-assistant.io/core/internals/blocking-operations/)
   - `time.sleep` (use `await asyncio.sleep`)
   - `open` or `pathlib` read/write
   - `os.listdir`, `os.scandir`, `os.walk`, `glob`
   - `requests` / `urllib` / `http.client`
   - `ssl.SSLContext.load_default_certs`, `load_verify_locations`, `load_cert_chain`, `set_default_verify_paths`

   Do not build an `SSLContext`; the injected session handles TLS. Ruff's `ASYNC2xx` rules catch most of these.
3. Do not add a dependency that does blocking I/O, such as boto3, botocore, pycognito or requests. Cognito, AppSync and shadow calls are plain HTTPS requests made through the injected session. *(project decision)*

### 8.2 Timeouts
1. Every network operation MUST have a timeout. Default it to a module constant and let the constructor override it (`request_timeout: float`).
   - **HTTP:** pass `timeout=aiohttp.ClientTimeout(total=...)` on each request. This applies even with an injected session, whose own default is a 300-second total. [aiohttp: timeouts](https://docs.aiohttp.org/en/stable/client_quickstart.html#timeouts)
   - **Anything else** (the LAN TCP client): wrap the awaits in `async with asyncio.timeout(seconds):`. [asyncio.timeout](https://docs.python.org/3/library/asyncio-task.html#timeouts)
2. Catch `TimeoutError` **outside** the `asyncio.timeout()` block. The context manager turns cancellation into `TimeoutError` as it exits, so the error "can only be caught outside of the context manager". [asyncio: timeouts](https://docs.python.org/3/library/asyncio-task.html#timeouts)
3. Do not give an `async def` a `timeout` parameter ([ASYNC109](https://docs.astral.sh/ruff/rules/async-function-with-timeout/)). The timeout is client configuration, and callers can wrap a call in `asyncio.timeout` themselves.

### 8.3 Cancellation
1. Never swallow `asyncio.CancelledError`. It derives from `BaseException`, so `except Exception` does not catch it; keep it that way. If you catch it for cleanup, re-raise it once cleanup is done. Prefer `try/finally` for cleanup. Never call `Task.uncancel()`. [asyncio: task cancellation](https://docs.python.org/3/library/asyncio-task.html#task-cancellation), [asyncio.CancelledError](https://docs.python.org/3/library/asyncio-exceptions.html#asyncio.CancelledError)

   ```python
   # Bad: cancellation is lost and the task keeps running
   try:
       await self._read_frame()
   except BaseException:
       return None
   ```
2. Cleanup in `finally` must itself be quick and must not await anything that can hang without a timeout.

### 8.4 aiohttp session
1. Take the session as a required constructor argument: `RinnaiClient(session: aiohttp.ClientSession, ...)`. The library MUST NOT create, close or reconfigure a session it was given. HA's Platinum `inject-websession` rule requires the library to "accept an HTTP session from the outside", and aiohttp's own guidance is "Don't create a session per request". [HA: inject-websession](https://contributors.home-assistant.io/core/quality-scale/inject-websession/), [aiohttp: make a request](https://docs.aiohttp.org/en/stable/client_quickstart.html#make-a-request)
2. Read the response inside the `async with session.request(...) as resp:` block, so the connection is released.
3. Call `resp.raise_for_status()`; it raises `ClientResponseError` for status ≥ 400. Then parse with `await resp.json()`. [aiohttp: ClientResponse](https://docs.aiohttp.org/en/stable/client_reference.html#aiohttp.ClientResponse.raise_for_status)
4. AppSync returns HTTP 200 with an `errors` array for GraphQL failures. Every GraphQL response MUST go through the one `errors` check in the request path before it is parsed. *(project convention; mistakes.md 2026-12-28)*
5. Do not set headers aiohttp already sets (`Host`, `Content-Length`). Set `Content-Type` correctly for the body: `json=` sends `application/json`. *(mistakes.md 2026-12-28)*

### 8.5 Concurrency
1. Token refresh is single-flight. Guard it with one `asyncio.Lock` per client, used as `async with self._refresh_lock:`. Inside the lock, re-check whether the token is still expired before refreshing, so tasks that waited on the lock reuse the new token. asyncio primitives are not thread-safe; the client is used from one event loop only. [asyncio: synchronization primitives](https://docs.python.org/3/library/asyncio-sync.html)
2. Read token expiry from the JWT `exp` claim locally. Never make a network call just to learn the expiry. *(mistakes.md 2026-12-28)*
3. Run concurrent sub-requests in an `asyncio.TaskGroup`, not with bare `create_task` or `gather`. On failure it cancels the remaining tasks and raises an `ExceptionGroup`, and the public method MUST translate that into one library error. [asyncio: task groups](https://docs.python.org/3/library/asyncio-task.html#task-groups)
4. If a task genuinely has to outlive the call (a LAN listener), keep a strong reference to it ("The event loop only keeps weak references to tasks"), cancel it and await it in `close()` ([RUF006](https://docs.astral.sh/ruff/rules/asyncio-dangling-task/)). [asyncio.create_task](https://docs.python.org/3/library/asyncio-task.html#asyncio.create_task)
5. Every coroutine MUST be awaited. A coroutine that is never awaited does nothing (`RuntimeWarning: coroutine ... was never awaited`), and mypy's `unused-awaitable` code flags it. [asyncio-dev: detect never-awaited coroutines](https://docs.python.org/3/library/asyncio-dev.html#detect-never-awaited-coroutines)

### 8.6 Callbacks
1. `on_tokens_updated` is called after every successful login and every refresh. It receives a JSON-serialisable token mapping, which HA stores in the config entry so that the password is not needed after setup. The library stores no tokens on disk. [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)
2. Type it precisely with a `type` alias, and await it if it is async. An exception from the callback MUST NOT corrupt client state; it is the one place where a broad `except Exception` with `LOGGER.exception(...)` is allowed. *(project convention)*

### 8.7 LAN TCP client
1. Use `asyncio.open_connection`. Follow every `write()` with `await writer.drain()`. Close with `writer.close()` and then `await writer.wait_closed()` in a `finally`. [asyncio streams](https://docs.python.org/3/library/asyncio-stream.html)
2. Read with `readexactly` / `readuntil`, and map `IncompleteReadError`, `LimitOverrunError`, `OSError` and `TimeoutError` to the connection error. [asyncio streams: StreamReader](https://docs.python.org/3/library/asyncio-stream.html#streamreader)

### 8.8 Lifecycle
`RinnaiClient` is an async context manager. `__aenter__` returns `Self`. `__aexit__` and `close()` stop the client's own background tasks and are idempotent. Neither closes the injected session (§8.4). *(project convention)*

---

## 9. Logging

1. Each module that logs defines `_LOGGER = logging.getLogger(__name__)` at module level. Never instantiate `Logger` directly. Never log through the root logger (`logging.info(...)`, [LOG015](https://docs.astral.sh/ruff/rules/root-logger-call/)). [logging HOWTO: configuring logging for a library](https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library), [logging: Logger objects](https://docs.python.org/3/library/logging.html#logger-objects)
2. The library MUST NOT add handlers, set levels, or call `basicConfig`. The HOWTO says: "It is strongly advised that you do not add any handlers other than NullHandler to your library's loggers". Do not add a `NullHandler` either, because the stderr fallback for WARNING and above is "regarded as the best default behaviour". [logging HOWTO: configuring logging for a library](https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library)
3. Pass arguments with %-style placeholders. Do not use f-strings or `.format()` in logging calls ([G004](https://docs.astral.sh/ruff/rules/logging-f-string/)). Formatting is then "deferred until it cannot be avoided". Guard expensive argument computation with `if _LOGGER.isEnabledFor(logging.DEBUG):`. [logging HOWTO: optimization](https://docs.python.org/3/howto/logging.html#optimization)

   ```python
   _LOGGER.debug("Set temperature of %s to %s", water_heater.serial_number, temperature)  # Good
   _LOGGER.debug(f"Set temperature of {water_heater.serial_number} to {temperature}")      # Bad
   ```
4. Use levels as the HOWTO defines them, and add no custom levels. [logging HOWTO: when to use logging](https://docs.python.org/3/howto/logging.html#when-to-use-logging)
   - **DEBUG:** request and response flow, redacted.
   - **WARNING:** something unexpected that the library recovered from.
   - **ERROR:** do not log at ERROR before raising; raise instead (§7.3).
5. Call `_LOGGER.exception` only from inside an exception handler, and do not pass the exception object into the message as well ([TRY401](https://docs.astral.sh/ruff/rules/verbose-log-message/)). [logging: Logger.exception](https://docs.python.org/3/library/logging.html#logging.Logger.exception)
6. Document the logger names (`aiorinnai.*`) in the README. [logging HOWTO: configuring logging for a library](https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library)

---

## 10. Security and secrets *(project convention, grounded in HA diagnostics rules)*

1. Never log, `repr`, or put into an exception message any of the following, at any level including DEBUG:
   - passwords
   - SRP values
   - access, ID or refresh tokens
   - `Authorization` headers
   - AWS credentials

   Users publish HA logs and diagnostics, which "must never contain sensitive information, like passwords, tokens, or coordinates". [HA: diagnostics](https://contributors.home-assistant.io/core/quality-scale/diagnostics/)
2. Request and response bodies are logged only after they pass through a single redaction helper that has its own tests. Personal data (email, serial number, location) is redacted too.
3. Attributes holding secrets are private (`_tokens`) and excluded from any generated `__repr__` (`field(repr=False)`). `RinnaiClient.__repr__` shows no secrets.
4. Request nothing the library doesn't use. For example, do not select third-party token fields in GraphQL queries. *(mistakes.md 2026-12-28)*
5. Hard-coded values that are not secret but look like secrets (Cognito client IDs, pool IDs) live in `const.py` with a comment saying they are public app identifiers. Use a line-level `# noqa: S105` that gives the reason; never disable `S` globally. [S105](https://docs.astral.sh/ruff/rules/hardcoded-password-string/)
6. Use `secrets` / `os.urandom` for any random value used in authentication (for example the SRP ephemeral), never `random`. [secrets](https://docs.python.org/3/library/secrets.html)

---

## 11. Docstrings

1. Every public module, class, function and method has a docstring, and so does `__init__`, which documents the constructor. The class docstring summarises behaviour. [PEP 257](https://peps.python.org/pep-0257/)
2. Use triple double quotes. The summary line is one line, in the imperative mood, ending in a period ("Set the target temperature.", not "Sets …"). Leave a blank line before any further text. Do not restate the signature. [PEP 257](https://peps.python.org/pep-0257/)
3. Use Google style (`Args:`, `Returns:`, `Raises:`), enforced by Ruff's `D` rules with `convention = "google"`. That setting disables the `D` rules that Google style excludes. [Ruff: pydocstyle convention](https://docs.astral.sh/ruff/settings/#lint_pydocstyle_convention) *(the choice of Google over NumPy is a project convention)*
4. Every public method that can raise MUST list its library errors under `Raises:`. That list is the contract the HA integration maps from.
5. Don't repeat type information that the annotations already give. *(project convention)*

```python
async def set_temperature(self, water_heater: WaterHeater, *, temperature: int) -> None:
    """Set the domestic hot water target temperature.

    Args:
        water_heater: The Water Heater to change.
        temperature: Target in the unit the Water Heater reports.

    Raises:
        RinnaiValidationError: The temperature is outside the Water Heater's limits.
        RinnaiAuthenticationError: The Account's credentials were rejected.
        RinnaiConnectionError: The Rinnai cloud could not be reached.
        RinnaiApiError: The Rinnai cloud rejected the command.
    """
```

---

## 12. Testing

1. Tests use pytest, pytest-asyncio in `auto` mode, and aioresponses. pytest-asyncio describes auto mode as "the recommended default" for projects "that use asyncio as their only asynchronous programming library". Async fixtures then need no special decorator. [pytest-asyncio: concepts](https://pytest-asyncio.readthedocs.io/en/latest/concepts.html)
2. Set `asyncio_default_fixture_loop_scope = "function"`. Its unset default is changing, so pin it to stay stable. [pytest-asyncio: configuration](https://pytest-asyncio.readthedocs.io/en/latest/reference/configuration.html)
3. pytest configuration lives **only** in `pyproject.toml`. Delete `pytest.ini`: "`pytest.ini` files take precedence over other files … even when empty", and options from multiple config files are never merged. [pytest: configuration file formats](https://docs.pytest.org/en/stable/reference/customize.html)
4. Run pytest in strict mode (`strict = true`, pytest ≥ 9). This enables `strict_config`, `strict_markers`, `strict_parametrization_ids` and `strict_xfail`. Set `filterwarnings = ["error"]` so that deprecation and resource warnings fail the suite. [pytest: configuration options](https://docs.pytest.org/en/stable/reference/reference.html#configuration-options)
5. Tests MUST NOT touch the network or need credentials. Mock every HTTP call with `aioresponses` (`with aioresponses() as mock:`, or a fixture that yields it). Never configure `passthrough`. Fake the LAN client with a local `asyncio.start_server` on `127.0.0.1` port 0, or with a fake transport behind the Protocol seam. [aioresponses](https://github.com/pnuckowski/aioresponses), [asyncio streams](https://docs.python.org/3/library/asyncio-stream.html)
6. Test data comes from JSON fixtures in `tests/fixtures/`. Each fixture is shaped exactly like the selection set of the app's GraphQL document or REST response it stands for, per the APK reference. Once a live run (rule 11) captures a real response, it replaces the hand-made fixture, scrubbed of all personal data and tokens before commit. *(project convention)*
7. Every public method MUST have tests that cover:
   - the success path, asserting the request that was sent (URL, method, body) as well as the result;
   - each error category it can raise, asserted by **type** with `pytest.raises(SpecificError)` ([PT011](https://docs.astral.sh/ruff/rules/pytest-raises-too-broad/));
   - validation failures, asserting that no request was sent.
8. The suite MUST also include tests for:
   - an injected session is never closed;
   - concurrent calls trigger exactly one token refresh;
   - a 401 is followed by one refresh and one retry, then the authentication error;
   - `on_tokens_updated` is called after login and refresh;
   - no secret appears in captured logs (`caplog`) or in `repr()`;
   - `__all__` is consistent (§5.1);
   - an unknown enum value parses to `UNKNOWN`;
   - cancellation propagates through the request path.
9. Coverage MUST be 100 % for lines and branches: `fail_under = 100` in `[tool.coverage.report]`, with branch coverage on. Never lower it. `# pragma: no cover` is allowed only on code that cannot run under test (for example `if TYPE_CHECKING:`), and each use carries a comment saying why. *(project convention)*
10. Tests are typed like library code. Per-file ignores for tests are limited to what pytest idiom requires (§13). *(project convention)*
11. Tests run at three levels. Every change MUST add tests at each level it touches. *(project convention)*
    - **Public API (the main seam).** The scenarios in rules 7–8, driven only through what `aiorinnai` exports, with the network faked.
    - **Module.** Each internal module with behaviour gets its own direct tests, so that a failure names the module:
      - the SRP maths against fixed known-answer vectors;
      - the secret hash;
      - JWT expiry parsing;
      - the error mapping for every Cognito code, every HTTP status class and every aiohttp exception;
      - the allowed temperature, duration and timezone tables;
      - Celsius conversion;
      - the Recirculation Schedule string encoding, both ways;
      - the Alert catalogue;
      - every model's parsing and scaled properties;
      - the local protocol's parser.
    - **Live.** Tests marked `live` exercise the real cloud with a real Account. They are skipped unless the `RINNAI_EMAIL` and `RINNAI_PASSWORD` environment variables are set, never run in CI, and never send a command that changes a Water Heater except one the test reverts. [pytest: skipping tests](https://docs.pytest.org/en/stable/how-to/skipping.html), [pytest: marking tests](https://docs.pytest.org/en/stable/how-to/mark.html)
12. Pure functions that encode or convert values SHOULD get property-based tests with Hypothesis, alongside the example tests. This covers the Recirculation Schedule encoding round-trip, Celsius conversion, the allowed-value tables and the error mapping. Each property test states the invariant it checks. [Hypothesis docs](https://hypothesis.readthedocs.io/en/latest/)
13. Every GraphQL document the library sends MUST have a test that compares it with the app's document in the APK reference, so that drift from the app fails the suite. *(project convention)*

---

## 13. Tooling configuration

Below is the reference configuration. Every non-default choice is explained in a comment. Prefer an explicit `select` over `extend-select` or `ALL`: Ruff says "Prefer lint.select over lint.extend-select to make your rule set explicit", and "Enabling ALL will implicitly enable new rules whenever you upgrade." [Ruff: linter, rule selection](https://docs.astral.sh/ruff/linter/#rule-selection)

```toml
[tool.ruff]
line-length = 88                     # formatter default; E501 stays on and the formatter wraps best-effort
# target-version is deliberately unset: Ruff derives it from project.requires-python.

[tool.ruff.lint]
select = [
  "A",      # builtin shadowing
  "ARG",    # unused arguments
  "ASYNC",  # blocking calls in async code, dangling timeouts
  "B",      # bugbear (B904 raise-from)
  "BLE",    # blind except
  "C4",     # comprehensions
  "D",      # docstrings (google convention below)
  "DTZ",    # naive datetimes
  "E", "W", # pycodestyle
  "ERA",    # commented-out code
  "F",      # pyflakes
  "FBT",    # boolean positional args
  "G",      # logging format (G004 f-strings)
  "I",      # import sorting + required __future__ import
  "LOG",    # logging misuse (LOG015 root logger)
  "N",      # pep8-naming
  "PERF",   # performance anti-patterns
  "PGH",    # blanket type: ignore / noqa
  "PIE",
  "PL",     # pylint
  "PT",     # pytest style
  "PTH",    # pathlib
  "RET",    # return consistency
  "RSE",    # raise style
  "RUF",    # ruff-specific (RUF006 dangling task, RUF012 mutable class default, RUF100 unused noqa)
  "S",      # bandit: secrets, insecure randomness
  "SIM",
  "SLF",    # private member access
  "T20",    # print
  "TC",     # type-checking-only imports
  "TID",    # banned relative imports and banned APIs (table below)
  "TRY",    # tryceratops
  "UP",     # pyupgrade to the requires-python floor
]
ignore = [
  "TRY003",   # messages carry call-specific context (§7.3); a class per message is not useful
  "PLR0913",  # keyword-only options (§5.2) push argument counts past the default
  "D105",     # magic methods are documented by the data model, not per class
]

[tool.ruff.lint.per-file-ignores]
"tests/**" = [
  "S101",     # pytest uses bare assert
  "SLF001",   # tests may inspect private state
  "PLR2004",  # literal expected values are the point of a test
  "D",        # test names are the documentation
]

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.ruff.lint.isort]
known-first-party = ["aiorinnai"]
required-imports = ["from __future__ import annotations"]   # §2.2

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.ruff.lint.flake8-tidy-imports.banned-api]   # TID251: mechanical rules from §7.3 and §8
"boto3".msg = "blocking AWS SDK; use the in-house async Cognito client (ADR 0001)"
"botocore".msg = "blocking AWS SDK; use the in-house async Cognito client (ADR 0001)"
"pycognito".msg = "blocking; use the in-house async Cognito client (ADR 0001)"
"requests".msg = "blocking HTTP; use the injected aiohttp session (§8.4)"
"contextlib.suppress".msg = "hides failures; raise a library error instead (§7.3.4)"
"time.sleep".msg = "blocks the event loop; use await asyncio.sleep (§8.1)"

[tool.ruff.lint.flake8-bandit]
check-typed-exception = true   # S110/S112 also flag `except SomeError: pass/continue` (§7.3.4)

[tool.ruff.lint.flake8-type-checking]
# mashumaro resolves model annotations at runtime; their types must not move under TYPE_CHECKING.
runtime-evaluated-base-classes = ["mashumaro.DataClassDictMixin"]

[tool.ruff.format]
docstring-code-format = true         # format code examples inside docstrings
exclude = ["*.md"]                   # Markdown examples are laid out by hand (Good/Bad pairs side by side)

[tool.mypy]
strict = true                        # see the list of included flags in the mypy docs
warn_unreachable = true              # not part of --strict
enable_error_code = [                # optional checks, none implied by --strict
  "ignore-without-code",
  "redundant-expr",
  "truthy-bool",
  "possibly-undefined",
  "unused-awaitable",
  "explicit-override",
  "deprecated",
  "exhaustive-match",
]
files = ["aiorinnai", "tests"]
# No global ignore_missing_imports. If a dependency ships no types, add a
# [[tool.mypy.overrides]] entry for that module alone, with a comment saying why.

[tool.pytest]                        # native TOML table, pytest >= 9
strict = true
testpaths = ["tests"]
filterwarnings = ["error"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
markers = ["live: hits the real Rinnai cloud; needs RINNAI_EMAIL and RINNAI_PASSWORD (§12.11)"]

[tool.coverage.run]
source = ["aiorinnai"]
branch = true

[tool.coverage.report]
fail_under = 100                     # 100 % lines and branches (§12.9)
exclude_also = ["if TYPE_CHECKING:"]
```

Sources:
- [Ruff settings](https://docs.astral.sh/ruff/settings/) and [Ruff rules](https://docs.astral.sh/ruff/rules/)
- mypy: [`--strict` flag list](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-strict), [`--warn-unreachable`](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-warn-unreachable), [optional error codes](https://mypy.readthedocs.io/en/stable/error_code_list2.html)
- [pytest configuration](https://docs.pytest.org/en/stable/reference/customize.html)

During the rebuild (spec 0001), `pyproject.toml` may also carry `LEGACY` lists that exempt old 0.5.1 files from these gates. They only shrink: each slice removes the files it replaces.

Rules for using the tools:
1. CI MUST run `ruff format --check`, `ruff check`, `mypy` and `pytest` on every supported Python version. All four must pass before merge.
2. Every `# noqa` MUST name its codes and say why (`# noqa: S105 - public Cognito client id`). Ruff's `PGH004` flags blanket `noqa`, and `RUF100` flags stale ones. [PGH004](https://docs.astral.sh/ruff/rules/blanket-noqa/), [RUF100](https://docs.astral.sh/ruff/rules/unused-noqa/)
3. A mechanical rule is enforced by a check, not left to review. When you add a rule that is a fixed pattern (a banned API, an import shape), add it to the ruff configuration above in the same change. *(project convention)*
4. pre-commit runs the project's own ruff and mypy as `repo: local` hooks, so the hook and CI share one version and one configuration from `pyproject.toml`. Do not pin a separate tool version or extra dependencies in `.pre-commit-config.yaml`. [pre-commit: repository local hooks](https://pre-commit.com/#repository-local-hooks) *(project convention)*
5. Run the tests with asyncio debug mode on (`PYTHONASYNCIODEBUG=1` or `python -X dev`) at least in CI. It logs callbacks slower than 100 ms, which exposes blocking calls. [asyncio-dev: debug mode](https://docs.python.org/3/library/asyncio-dev.html#debug-mode)

---

## 14. Packaging

1. All metadata lives in `pyproject.toml` (no `setup.py` / `setup.cfg`). Build with hatchling: `requires = ["hatchling >= 1.27"]`, `build-backend = "hatchling.build"`. 1.27 is the first hatchling release that supports the standard `license` fields. [packaging: writing pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/)
2. Set `license` to an SPDX expression (`license = "Apache-2.0"`) and use `license-files = ["LICENSE"]`. Do not use the deprecated table form. [packaging: license](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#license-and-license-files)
3. The version is dynamic. Set `dynamic = ["version"]` and `[tool.hatch.version] path = "aiorinnai/__init__.py"`, so `__version__` is the single source. Never edit it unless asked (see CLAUDE.md). [packaging: version](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#version), [Hatch: versioning](https://hatch.pypa.io/latest/version/)
4. Every release publishes **both an sdist and a wheel**. CI checks the wheel's file list for `aiorinnai/py.typed`. HA's requirement: "Be published on PyPI with a source distribution. A library with only binary packages is not accepted." [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)
5. Publish from GitHub Actions via PyPI Trusted Publishing, never with a stored API token: its "tokens minted expire automatically". Every release on PyPI must match a tag in the public repository. [PyPI: trusted publishers](https://docs.pypi.org/trusted-publishers/), [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/)
6. Runtime `dependencies` use lower bounds only (`aiohttp>=3.x`, `mashumaro>=3.x`), never `==` pins or upper caps, so that Home Assistant's resolver can satisfy them. Each dependency MUST have an OSI-approved licence. [HA: Build a Python library](https://contributors.home-assistant.io/core/integrations/api-library/) *(lower-bound-only is a project convention)*
7. Development tools (pytest, ruff, mypy, aioresponses) belong in `[dependency-groups]`, not in an `optional-dependencies` extra. Extras are user-facing features, while dependency groups are "for development tasks such as testing and linting". [packaging: dependencies and requirements](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#dependencies-and-requirements), [PEP 735](https://peps.python.org/pep-0735/)
8. Include the `Typing :: Typed` classifier. Classifiers are only used "for searching and browsing projects on PyPI", so they never replace `requires-python`. [packaging: classifiers](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/#classifiers)

---

## 15. Changes, commits, releases

1. Commits: [.github/instructions/commits.instructions.md](.github/instructions/commits.instructions.md) ([Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)). A breaking public-API change uses `!` or a `BREAKING CHANGE:` footer.
2. Versioning: SimVer `0.MAJOR.UPDATE` per CLAUDE.md and [simversion.github.io](https://simversion.github.io/). Recommend the bump in the PR; do not make it.
3. Changelog: keep `CHANGELOG.md` in [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) form, written by hand for library users. The changelog itself says "Don't let your friends dump git logs into changelogs": commit messages are written for maintainers and include CI and tooling noise. State in the file that the project follows SimVer.
   - Maintain an `Unreleased` section at the top, grouped under Added / Changed / Deprecated / Removed / Fixed / Security. Every PR that changes behaviour a library user can see adds a line; mark breaking changes **Breaking:**. Tooling, CI and test-only changes get no line.
   - The PR that bumps `__version__` renames `Unreleased` to `## [X.Y.Z] - YYYY-MM-DD`, opens a new empty `Unreleased` above it, and updates the compare links at the bottom.
   - The release workflow uses that section, via `scripts/release-notes X.Y.Z`, as the GitHub release notes. It fails before tagging if the section is missing or empty. *(project convention)*
4. A PR that changes a public signature, error type or model field MUST update the docstrings, the README examples and the changelog in the same PR.
5. After a correction or an avoidable tool failure, append an entry to `.github/mistakes.md` (see CLAUDE.md).
