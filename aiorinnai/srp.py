"""The SRP maths of Cognito's ``USER_SRP_AUTH`` flow (ADR 0001).

It matches the app's AWS Android SDK ``CognitoUser.AuthenticationHelper``,
recorded in docs/reference/apk-5.1.1.md §1.5: SHA-256, the 3072-bit group of
RFC 5054, an HKDF keyed by ``u`` and the "Caldera Derived Key" info string. Nothing here
does I/O; `aiorinnai.auth` sends the values.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
from typing import TYPE_CHECKING, Final, override

from aiorinnai.errors import RinnaiApiError

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

type RandomBytes = Callable[[int], bytes]

_N_HEX: Final = (
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D"
    "C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D"
    "670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9"
    "DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64"
    "ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7"
    "ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6B"
    "F12FFA06D98A0864D87602733EC86A64521F2B18177B200C"
    "BBE117577A615D6C770988C0BAD946E208E24FA074E5AB31"
    "43DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF"
)
_N: Final = int(_N_HEX, 16)
_G: Final = 2
_INFO: Final = b"Caldera Derived Key\x01"
_RANDOM_SIZE: Final = 128  # bytes of the private ephemeral, as the app draws
# Plain hex digits only: int(..., 16) would also take a sign, "0x" or spaces.
_HEX: Final = re.compile(r"[0-9a-fA-F]+")

_WEEKDAYS: Final = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS: Final = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)  # fmt: skip


def _hash_hex(hex_string: str) -> int:
    return int(hashlib.sha256(bytes.fromhex(hex_string)).hexdigest(), 16)


def _pad_hex(value: int) -> str:
    """Hex of ``value`` as AWS hashes it: even length, never read as negative."""
    hex_string = f"{value:x}"
    if len(hex_string) % 2:
        return f"0{hex_string}"
    if hex_string[0] in "89abcdef":
        return f"00{hex_string}"
    return hex_string


_K: Final = _hash_hex(f"00{_N_HEX}0{_G:x}")


def secret_hash(username: str, client_id: str, client_secret: str) -> str:
    """Return Cognito's ``SECRET_HASH`` for an app client that has a secret."""
    digest = hmac.new(
        client_secret.encode(), (username + client_id).encode(), hashlib.sha256
    ).digest()
    return base64.b64encode(digest).decode()


def timestamp(moment: datetime) -> str:
    """Format a UTC time as Cognito's ``PASSWORD_VERIFIER`` expects.

    For example ``Mon Jan 5 07:08:09 UTC 2026``: English names, and a day of
    the month with no leading zero.
    """
    return (
        f"{_WEEKDAYS[moment.weekday()]} {_MONTHS[moment.month - 1]} {moment.day} "
        f"{moment:%H:%M:%S} UTC {moment.year}"
    )


class SrpSession:
    """One SRP exchange: a private ephemeral and the proof built from it."""

    __slots__ = ("_a", "_big_a", "_pool_name")

    def __init__(
        self, pool_name: str, *, random_bytes: RandomBytes = secrets.token_bytes
    ) -> None:
        """Draw the private ephemeral.

        Args:
            pool_name: The user pool id after its region and underscore.
            random_bytes: The random source; tests pass a fixed one.
        """
        self._pool_name = pool_name
        self._a = int.from_bytes(random_bytes(_RANDOM_SIZE), "big") % _N
        self._big_a = pow(_G, self._a, _N)

    @override
    def __repr__(self) -> str:
        return "SrpSession()"  # the ephemeral is a secret (§10.1)

    @property
    def a_hex(self) -> str:
        """The public value ``SRP_A`` sent with ``InitiateAuth``."""
        return f"{self._big_a:x}"

    def signature(
        self,
        *,
        user_id: str,
        password: str,
        salt_hex: str,
        b_hex: str,
        secret_block: str,
        timestamp: str,
    ) -> str:
        """Return ``PASSWORD_CLAIM_SIGNATURE`` for a ``PASSWORD_VERIFIER`` challenge.

        Args:
            user_id: The challenge's ``USER_ID_FOR_SRP``.
            password: The Account's password.
            salt_hex: The challenge's ``SALT``.
            b_hex: The challenge's ``SRP_B``.
            secret_block: The challenge's ``SECRET_BLOCK``, base64.
            timestamp: The `timestamp` sent alongside the signature.

        The app reads ``SALT`` and ``SRP_B`` as integers, so leading zero
        bytes in them do not count. The app also aborts when ``u`` is 0; that
        needs a SHA-256 of 0, so it is not checked.

        Raises:
            RinnaiApiError: The challenge is malformed or unsafe to answer.
        """
        if not (_HEX.fullmatch(salt_hex) and _HEX.fullmatch(b_hex)):
            raise RinnaiApiError("Cognito sent an SRP challenge that is not hex")
        try:
            block = base64.b64decode(secret_block, validate=True)
        except binascii.Error:
            # from None: the decoder's message can quote the input (§10.1).
            raise RinnaiApiError("Cognito sent a malformed SRP challenge") from None
        big_b = int(b_hex, 16)
        salt = _pad_hex(int(salt_hex, 16))
        if big_b % _N == 0:
            raise RinnaiApiError("Cognito sent an SRP challenge that is unsafe")
        u = _hash_hex(_pad_hex(self._big_a) + _pad_hex(big_b))
        identity = hashlib.sha256(
            f"{self._pool_name}{user_id}:{password}".encode()
        ).hexdigest()
        x = _hash_hex(salt + identity)
        s = pow(big_b - _K * pow(_G, x, _N), self._a + u * x, _N)
        prk = hmac.new(
            bytes.fromhex(_pad_hex(u)), bytes.fromhex(_pad_hex(s)), hashlib.sha256
        ).digest()
        key = hmac.new(prk, _INFO, hashlib.sha256).digest()[:16]
        message = (
            self._pool_name.encode() + user_id.encode() + block + timestamp.encode()
        )
        proof = hmac.new(key, message, hashlib.sha256).digest()
        return base64.b64encode(proof).decode()
