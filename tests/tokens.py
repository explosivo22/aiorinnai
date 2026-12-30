"""Build JWTs and saved tokens for tests.

The JWTs are unsigned: the library reads their claims and never checks a
signature, as the app does (Cognito checks it).
"""

from __future__ import annotations

import base64
import json
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aiorinnai import Tokens
    from aiorinnai.transport import JSONObject

CURRENT_CLIENT_ID = "42iagb39nn9vukjmphb9tda8g8"
LEGACY_CLIENT_ID = "5ghq3i6k4p9s7dfu34ckmec91"
ACCOUNT_ID = "0f3c1a2b-4d5e-6f70-8192-a3b4c5d6e7f8"
# Mixed case, as typed at sign-in; the app looks the Account up lowercased.
EMAIL = "Someone@Example.com"

# Every token expires relative to one moment, read once at import, so two
# tokens made in the same test match even when a second ticks over between
# them. The suite runs in seconds, far inside the 300 s refresh margin, so the
# drift from the real clock cannot change whether a token counts as expiring.
NOW = int(time.time())


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def jwt(**claims: object) -> str:
    """Return an unsigned JWT carrying ``claims``."""
    header = _b64url(json.dumps({"alg": "none"}).encode())
    payload = _b64url(json.dumps(claims).encode())
    return f"{header}.{payload}.sig"


def claims(token: str) -> dict[str, object]:
    """Read a test JWT's claims."""
    payload = token.split(".")[1]
    decoded: dict[str, object] = json.loads(
        base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    )
    return decoded


def id_token(
    *,
    expires_in: int = 3600,
    name: str = "id",
    sub: str = ACCOUNT_ID,
    email: str = EMAIL,
) -> str:
    """An ID token for the test Account; ``name`` tells tokens apart."""
    return jwt(exp=NOW + expires_in, sub=sub, email=email, name=name)


def saved_tokens(
    *,
    expires_in: int = 3600,
    client_id: str = CURRENT_CLIENT_ID,
    name: str = "saved",
) -> Tokens:
    """Saved tokens as Home Assistant would hand them back."""
    token = id_token(expires_in=expires_in, name=name)
    return {
        "id_token": token,
        "access_token": f"access-{name}",
        "refresh_token": f"refresh-{name}",
        "expires_at": NOW + expires_in,
        "username": ACCOUNT_ID,
        "client_id": client_id,
    }


# The secret hash for the test Account's username and the current app client.
SECRET_HASH_ACCOUNT_ID = "6MF99IS9H0sagtzfcVDKJFNGK8KrkjkVA+v/XG4yuNs="  # noqa: S105  # a known answer


def refreshed(*, name: str = "refreshed", refresh_token: bool = False) -> JSONObject:
    result: JSONObject = {
        "IdToken": id_token(name=name),
        "AccessToken": f"access-{name}",
    }
    if refresh_token:
        result["RefreshToken"] = f"refresh-{name}"
    return {"AuthenticationResult": result}
