"""Endpoints, app identifiers and defaults, copied from the official app.

Every value here comes from the Rinnai Central Android app 5.1.1 (build 358);
see docs/reference/apk-5.1.1.md. The keys look like secrets but are public: the
app ships them to every phone (CODING_STANDARDS.md §10.5).
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Final

GRAPHQL_URL: Final = (
    "https://s34ox7kri5dsvdr43bfgp6qh6i.appsync-api.us-east-1.amazonaws.com/graphql"
)
GRAPHQL_API_KEY: Final = "da2-dm2g4rqvjbaoxcpo4eccs3k5he"  # public: shipped in the app

USER_AGENT: Final = f"aiorinnai/{version('aiorinnai')}"

DEFAULT_REQUEST_TIMEOUT: Final = 10.0  # seconds; the app's OkHttp default
DEFAULT_CONNECTION_RETRIES: Final = 1
