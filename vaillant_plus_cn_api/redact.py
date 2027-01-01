"""Helpers to redact sensitive data before writing to debug logs."""
from __future__ import annotations

import os
import re
from typing import Any

REDACTED = "**REDACTED**"
FULL_LOG_ENV_VAR = "VAILLANT_PLUS_FULL_LOG"

# Keys carrying credentials, tokens, home/location names, or device identifiers.
# Kept aligned with home-assistant-vaillant-plus diagnostics redaction so debug
# logs can be shared on bug reports without leaking PII.
SENSITIVE_KEYS = frozenset(
    {
        # Auth & account credentials
        "Authorization",
        "access_token",
        "giz_refresh_token",
        "giz_token",
        "giz_uid",
        "password",
        "refresh_token",
        "token",
        "uid",
        "userMobile",
        "user_id",
        "username",
        # Bind list / home / device identifiers
        "alias",
        "devAlias",
        "devLabel",
        "deviceSn",
        "device_sn",
        "did",
        "homeName",
        "location",
        "locationId",
        "location_id",
        "mac",
        "name",
        "roomName",
        "serialNumber",
        "serial_number",
        "sno",
        # Gateway device attributes (often hex-encoded ASCII)
        "Gateway_traceability_number",
        "WiFi_IP",
        "WiFi_SSID",
        "device_serial_number",
        "gateway_sn",
        "location_group",
        "traceability_number",
    }
)

_SENSITIVE_URL_RE = re.compile(
    r"(app/(?:device/control|device/getWifiVersion"
    r"|device/ebusCheck/[^/?]+"
    r"|deviceAlarm/getDeviceAlarmDetail|job/getNextExecuteTime"
    r"|job/delete|qweather/outDoorTmp|qweather/outDoorAir"
    r"|device/getGasConsumptionStatistics/[^/?]+/[^/?]+)/)[^/?]+"
)
_SENSITIVE_SCALAR_DATA_URLS = frozenset(
    {
        "app/device/ota/status",
        "app/device/ota/notify",
    }
)
_INVALID_TOKEN_RE = re.compile(r"(Invalid token:\s*)[^\s\"'\}]+")


def redact_data(data: Any) -> Any:
    """Return a copy of data with sensitive values replaced."""
    if isinstance(data, dict):
        return {
            key: REDACTED if key in SENSITIVE_KEYS else redact_data(value)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [redact_data(item) for item in data]
    return data


def redact_request_payload(url: str, payload: Any) -> Any:
    """Redact sensitive fields in an outbound JSON request payload."""
    redacted = redact_data(payload)
    base_url = url.split("?", 1)[0]
    if (
        base_url in _SENSITIVE_SCALAR_DATA_URLS
        and isinstance(redacted, dict)
        and isinstance(redacted.get("data"), str)
    ):
        redacted["data"] = REDACTED
    return redacted


def redact_url(url: str) -> str:
    """Redact device IDs or MAC addresses embedded in API endpoint paths."""
    return _SENSITIVE_URL_RE.sub(rf"\1{REDACTED}", url)


def redact_text(text: str) -> str:
    """Redact bearer tokens echoed back in raw error response bodies."""
    return _INVALID_TOKEN_RE.sub(rf"\1{REDACTED}", text)


def should_redact_logs(redact_logs: bool | None = None) -> bool:
    """Return whether logs should be redacted.

    An explicit ``redact_logs`` value takes precedence; otherwise redaction is
    enabled unless ``VAILLANT_PLUS_FULL_LOG`` is set to a truthy value.
    """
    if redact_logs is not None:
        return redact_logs
    return os.getenv(FULL_LOG_ENV_VAR, "").strip().lower() not in (
        "1",
        "true",
        "yes",
        "on",
    )
