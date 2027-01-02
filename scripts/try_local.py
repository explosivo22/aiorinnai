#!/usr/bin/env python3
"""Check a Module's console end to end, changing nothing.

Usage: python scripts/try_local.py [HOST] [PORT]

Reads the status, then sends the set-point it shows back with
`RinnaiLocalClient.set_temperature`, which sends ``set_priority_status true``
first, as every temperature change does. It sends nothing unless priority
status is already on, so the Water Heater keeps every setting. Prints what
the console confirmed; a library error is printed and exits 1. HOST comes from
``AIORINNAI_MODULE_HOST`` or ``.local/module-host`` when not given.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Final

import module_host

from aiorinnai import RinnaiError, RinnaiLocalClient
from aiorinnai.const import LOCAL_PORT

USAGE: Final = "usage: python scripts/try_local.py [HOST] [PORT]"


async def check(host: str, port: int) -> str:
    """Resend the listed set-point; return what the console confirmed."""
    local = RinnaiLocalClient(host, port=port)
    status = await local.get_status()
    temperature = status.shadow.set_domestic_temperature
    if temperature is None or status.shadow.priority_status is not True:
        sys.exit("sent nothing: no set-point listed, or priority status is not on")
    await local.set_temperature(status, temperature=temperature)
    return (
        f"confirmed: set_priority_status true, set_domestic_temperature {temperature}"
    )


def main(argv: list[str]) -> int:
    """Run the check; return the exit status."""
    args = argv[1:]
    if len(args) > 2 or (len(args) == 2 and not args[1].isdigit()):  # noqa: PLR2004  # [HOST] [PORT]
        print(USAGE, file=sys.stderr)
        return 2
    host = module_host.host(args[0] if args else None)
    if host is None:
        print(f"{USAGE}\n{module_host.MISSING}", file=sys.stderr)
        return 2
    port = int(args[1]) if len(args) == 2 else LOCAL_PORT  # noqa: PLR2004  # as above
    try:
        print(asyncio.run(check(host, port)))
    except RinnaiError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
