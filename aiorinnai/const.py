"""Endpoints, app identifiers and defaults, copied from the official app.

Every value here comes from the Rinnai Central Android app 5.1.1 (build 358);
see docs/reference/apk-5.1.1.md. The keys look like secrets but are public: the
app ships them to every phone (CODING_STANDARDS.md §10.5).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

GRAPHQL_URL: Final = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)
GRAPHQL_API_KEY: Final = "da2-dm2g4rqvjbaoxcpo4eccs3k5he"  # public: shipped in the app

# The "old" device shadow API: commands, and each Module's connection status
# (docs/reference/apk-5.1.1.md §2.2). It takes the ID token as Bearer.
SHADOW_API_URL: Final = "https://prod.iotapi-rinnai.us/old"

# The Module's LAN console (spec 0001, Local client). Not the app's: it has
# no LAN control (docs/reference/apk-5.1.1.md §2.5); the integration's port.
LOCAL_PORT: Final = 9798

DEFAULT_REQUEST_TIMEOUT: Final = 10.0  # seconds; the app's OkHttp default
DEFAULT_CONNECTION_RETRIES: Final = 1

# Cognito (docs/reference/apk-5.1.1.md §1.1). All public: shipped in the app.
COGNITO_URL: Final = "https://cognito-idp.us-east-1.amazonaws.com/"
USER_POOL_ID: Final = "us-east-1_OcwpRQbMM"
CLIENT_ID: Final = "42iagb39nn9vukjmphb9tda8g8"
CLIENT_SECRET: Final = "1qr15pqvv1plh1i318nbi8s8rahcd9ghdv79dhhgsv9mrj3hklmk"  # noqa: S105  # public: shipped in the app
# The old React Native app's client, which has no secret. Tokens it issued
# keep refreshing through it until the next sign-in (ADR 0002).
_LEGACY_CLIENT_ID: Final = "5ghq3i6k4p9s7dfu34ckmec91"
# Each app client the library refreshes through, and its secret if it has one.
APP_CLIENT_SECRETS: Final[Mapping[str, str | None]] = {
    CLIENT_ID: CLIENT_SECRET,
    _LEGACY_CLIENT_ID: None,
}

# The app refreshes the ID token this long before its exp (TokenManager).
REFRESH_MARGIN: Final = 300  # seconds
