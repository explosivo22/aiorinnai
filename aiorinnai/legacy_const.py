"""Constants used by RinnaiWaterHeater"""

from __future__ import annotations

import logging

LOGGER = logging.getLogger("aiorinnai")

POOL_ID = "us-east-1_OcwpRQbMM"
CLIENT_ID = "5ghq3i6k4p9s7dfu34ckmec91"
POOL_REGION = "us-east-1"

SHADOW_ENDPOINT = "https://d1coipyopavzuf.cloudfront.net/api/device_shadow/input"
SHADOW_ENDPOINT_PATCH = "https://698suy4zs3.execute-api.us-east-1.amazonaws.com/Prod/thing/{thing_name}/shadow"


COMMAND_URL = "https://d1coipyopavzuf.cloudfront.net/api/device_shadow/input"

COMMAND_HEADERS = {
    "User-Agent": "okhttp/3.12.1",
    "Content-Type": "application/x-www-form-urlencoded",
}
