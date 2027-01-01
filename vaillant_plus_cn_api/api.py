"""Define API client to interact with the Vaillant API."""
from __future__ import annotations

import json
import logging
from typing import Any, cast

from aiohttp import ClientSession, ClientTimeout, FormData
from aiohttp.client_exceptions import ClientError, ClientResponseError

from .const import (
    LOGGER,
    API_HOST,
    APP_KEY,
    APP_AUTH,
    DEFAULT_USER_AGENT,
    GAS_STATISTICS_DAILY,
    GAS_STATISTICS_MONTHLY,
    JOB_STATUS_ACTIVE,
    JOB_TYPE_CH,
)
from .errors import RequestError, InvalidAuthError, InvalidCredentialsError
from .model import Token, Device
from .redact import (
    redact_data,
    redact_request_payload,
    redact_text,
    redact_url,
    should_redact_logs,
)

DEFAULT_LIMIT = 288
DEFAULT_TIMEOUT = 20

# HTTP status codes that unconditionally signal expired or invalid auth.
# 424 is returned by Vaillant's Spring Cloud gateway when a bearer token expires
# (for example: `{"code":9006,"msg":"token 过期","data":"Invalid token: ..."}`).
AUTH_ERROR_HTTP_STATUSES = frozenset({401, 424})
# Business error codes treated as token expiry / auth failure by the Vaillant app.
AUTH_ERROR_CODES = frozenset({8151, 9004, 9005, 9006})


def _parse_retry_after(value: str | None) -> float | str | None:
    """Parse an HTTP Retry-After header as non-negative seconds or preserve HTTP-date."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        seconds = float(stripped)
    except ValueError:
        return stripped
    return max(0.0, seconds)


def _extract_retry_after(headers: Any) -> float | str | None:
    """Extract and parse Retry-After from response headers if supplied."""
    if not headers:
        return None
    raw = headers.get("Retry-After")
    if raw is None:
        raw = headers.get("retry-after")
    return _parse_retry_after(raw)


def _is_auth_failure(
    status: int, content: str, *, treat_invalid_grant_as_auth: bool = False
) -> bool:
    """Return True when a 4xx HTTP response represents a confirmed auth failure."""
    if status == 429:
        return False
    if status in AUTH_ERROR_HTTP_STATUSES:
        return True
    if not content:
        return False
    try:
        payload = json.loads(content)
    except ValueError:
        return False
    if not isinstance(payload, dict):
        return False
    code = payload.get("code")
    if isinstance(code, int) and not isinstance(code, bool) and code in AUTH_ERROR_CODES:
        return True
    if payload.get("msg") == "token 过期":
        return True
    error = payload.get("error")
    if error == "invalid_token":
        return True
    if treat_invalid_grant_as_auth and error == "invalid_grant":
        return True
    return False


class VaillantApiClient:
    """Define the API client."""

    def __init__(
        self,
        *,
        app_key: str = APP_KEY,
        app_auth: str = APP_AUTH,
        user_agent: str = DEFAULT_USER_AGENT,
        logger: logging.Logger = LOGGER,
        session: ClientSession | None = None,
        redact_logs: bool | None = None,
    ) -> None:
        """Initialize.

        Args:
            app_key: App key.
            app_auth: The username & password combination for authorization.
            logger: The logger to use.
            session: An optional aiohttp ClientSession.
            redact_logs: Redact sensitive fields in logs (default True unless
                VAILLANT_PLUS_FULL_LOG is set). Set False for full unredacted logs.
        """
        self._application_key: str = app_key
        self._application_auth: str = app_auth
        self._access_token: str = ""
        self._user_agent: str = user_agent
        self._logger = logger
        self._redact_logs: bool = should_redact_logs(redact_logs)
        self._owns_session: bool = session is None
        self._session: ClientSession = session or self._new_session()

    def _new_session(self) -> ClientSession:
        return ClientSession(
            timeout=ClientTimeout(total=DEFAULT_TIMEOUT),
            raise_for_status=False,
        )

    async def close(self) -> None:
        """Close the internally created aiohttp ClientSession, if owned."""
        if (
            self._owns_session
            and self._session is not None
            and not self._session.closed
        ):
            await self._session.close()

    async def __aenter__(self) -> VaillantApiClient:
        """Enter async context manager."""
        return self

    async def __aexit__(self, *_exc: object) -> None:
        """Exit async context manager and close owned session."""
        await self.close()

    async def _request(
        self,
        method: str,
        url: str,
        *,
        treat_invalid_grant_as_auth: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Make a request against the API.

        Args:
            method: An HTTP method.
            url: A relative API endpoint.
            **kwargs: Additional kwargs to send with the request.

        Returns:
            An API response payload.

        Raises:
            RequestError: Raised upon an underlying HTTP error.
        """

        kwargs.setdefault("params", {})
        kwargs.setdefault("headers", {})

        kwargs["headers"]["appkey"] = self._application_key
        kwargs["headers"]["User-Agent"] = self._user_agent

        if "Authorization" not in kwargs["headers"] and self._access_token != "":
            kwargs["headers"]["Authorization"] = f"Bearer {self._access_token}"

        if use_running_session := self._session and not self._session.closed:
            session = self._session
        else:
            session = self._new_session()

        log_url = redact_url(url) if self._redact_logs else url
        if not self._redact_logs:
            self._logger.debug("Request %s %s with args: %s", method.upper(), log_url, kwargs)
        elif "json" in kwargs:
            self._logger.debug(
                "Request %s %s with payload: %s",
                method.upper(),
                log_url,
                redact_request_payload(url, kwargs["json"]),
            )
        else:
            self._logger.debug("Request %s %s", method.upper(), log_url)

        try:
            async with session.request(method, f"{API_HOST}/{url}", **kwargs) as resp:
                data = {}
                if 400 <= resp.status < 500:
                    content = await resp.text()
                    if _is_auth_failure(
                        resp.status,
                        content,
                        treat_invalid_grant_as_auth=treat_invalid_grant_as_auth,
                    ):
                        # Example error: Invalid auth. Status: 424. Content: {"code":9006,"msg":"token 过期","data":"Invalid token: xxxx"}
                        self._logger.warning(
                            "Invalid auth. Status: %s. Content: %s",
                            resp.status,
                            redact_text(content) if self._redact_logs else content,
                        )
                        raise InvalidAuthError

                    self._logger.error(
                        "Request Error. Status: %s. Content: %s",
                        resp.status,
                        redact_text(content) if self._redact_logs else content,
                    )
                    resp.raise_for_status()
                elif 200 == resp.status:
                    data = await resp.json(content_type=None)
                else:
                    content = await resp.text()
                    self._logger.error(
                        "Request Error. Status: %s. Content: %s",
                        resp.status,
                        redact_text(content) if self._redact_logs else content,
                    )
                    resp.raise_for_status()
        except ClientResponseError as err:
            retry_after = _extract_retry_after(err.headers)
            message = f"Error requesting data from {url}: {err}"
            if retry_after is not None:
                message = f"{message} (Retry-After: {retry_after})"
            raise RequestError(
                message,
                status=err.status,
                retry_after=retry_after,
            ) from err
        except ClientError as err:
            raise RequestError(f"Error requesting data from {url}: {err}") from err
        finally:
            if not use_running_session:
                await session.close()

        self._logger.debug(
            "Received data for %s: %s",
            log_url,
            redact_data(data) if self._redact_logs else data,
        )

        return cast(dict[str, Any], data)

    def update_token(self, token: Token) -> None:
        """Update access token."""
        self._access_token = token.access_token

    async def login(self, username: str, password: str) -> Token:
        """Login to get uid and token."""
        data = {
            "appkey": self._application_key,
            "scope": "server",
            "username": username,
            "password": password,
        }
        headers = {
            "Authorization": f"Basic {self._application_auth}",
        }
        resp = await self._request(
            "post", "auth/oauth/token?grant_type=password", data=FormData(data), headers=headers
        )
        if resp is None or resp["code"] != 200 or resp["access_token"] is None:
            raise InvalidCredentialsError

        token = Token(
            app_id=self._application_key,
            username=username,
            password=password,
            access_token=resp["access_token"],
            uid=resp["user_id"],
            refresh_token=resp.get("refresh_token") or "",
        )

        self.update_token(token)

        return token

    async def refresh_token(self, token: Token) -> Token:
        """Refresh an OAuth session using an existing refresh token.

        Raises:
            InvalidAuthError: Raised when ``token.refresh_token`` is empty or
                the cloud rejects the refresh token.
            RequestError: Raised upon an underlying HTTP error.
        """
        if not token.refresh_token:
            raise InvalidAuthError("No refresh_token available")

        headers = {
            "Authorization": f"Basic {self._application_auth}",
        }
        resp = await self._request(
            "post",
            "auth/oauth/token?grant_type=refresh_token",
            data=FormData({"refresh_token": token.refresh_token}),
            headers=headers,
            treat_invalid_grant_as_auth=True,
        )
        if (
            not isinstance(resp, dict)
            or resp.get("code") != 200
            or not resp.get("access_token")
        ):
            raise InvalidAuthError("Failed to refresh token")

        new_token = Token(
            app_id=token.app_id or self._application_key,
            username=token.username,
            password=token.password,
            access_token=resp["access_token"],
            uid=resp.get("user_id") or token.uid,
            refresh_token=resp.get("refresh_token") or token.refresh_token,
        )
        self.update_token(new_token)
        return new_token

    async def get_device_list(self) -> list[Device]:
        """Get device list."""
        resp = await self._request(
            "get",
            f"app/device/getBindList?appKey={self._application_key}&version=1.0",
        )
        if resp.get("code") != 200:
            raise RequestError

        data = resp.get("data") or []
        if len(data) == 0:
            return []

        # `data` is a list of homes, not a wrapper around one. Reading only
        # data[0] made every device in a second home invisible, with no error
        # to explain why. `shareBindList` holds devices another account shared
        # into this home, which were dropped for the same reason.
        devices: list[Device] = []
        seen: set[str] = set()
        for home in data:
            if not isinstance(home, dict):
                continue
            home_location_id = str(home.get("locationId") or "")
            for key in ("allBindList", "shareBindList"):
                for entry in home.get(key) or []:
                    device_id = entry.get("did")
                    # A device can appear in more than one home's list; keep
                    # the first, so the result has one entry per did.
                    if device_id is None or device_id in seen:
                        continue
                    seen.add(device_id)
                    devices.append(
                        self._parse_device(entry, location_id=home_location_id)
                    )

        return devices

    def _parse_device(
        self, d: dict[str, Any], *, location_id: str = ""
    ) -> Device:
        """Build a device from one entry of the bind list.

        Devices the API has no model information for are returned with
        `"modelInfo": null`; they are still bound to the account and must not
        break the whole listing.
        """
        model_info = d.get("modelInfo") or {}
        if not model_info:
            self._logger.debug(
                "Device has no model information: %s",
                redact_data(d) if self._redact_logs else d,
            )

        raw_capability = d.get("capability")
        capability = (
            [str(item) for item in raw_capability if item is not None]
            if isinstance(raw_capability, list)
            else []
        )

        return Device(
            id=d.get("did"),
            mac=d.get("mac"),
            product_key=d.get("productKey"),
            product_id=d.get("productId"),
            product_name=d.get("productName"),
            product_verbose_name=d.get("verboseName"),
            is_online=d.get("isOnline") == 1,
            is_manager=d.get("isManger") == 1,
            group_id=d.get("groupId"),
            sno=d.get("sno"),
            create_time=d.get("ctime"),
            last_offline_time=d.get("lastOfflineTime"),
            model_alias=model_info.get("aliasName") or "",
            model=model_info.get("model") or "",
            dev_alias=d.get("devAlias") or "",
            serial_number=d.get("serialNumber") or "",
            services_count=d.get("servicesCount") or 0,
            platform=d.get("platform"),
            device_sn=d.get("deviceSn") or "",
            sub_product_key=d.get("subProductKey") or "",
            generation=d.get("generation") or "",
            capability=capability,
            location_id=str(d.get("locationId") or location_id or ""),
        )

    async def control_device(self, device_id: str, attrs: dict[str, Any]):
        """Control device."""
        resp = await self._request(
            "post",
            f"app/device/control/{device_id}",
            json={
                "appKey": self._application_key,
                "data": {
                    "attrs": attrs
                },
                "version": "1.0"
            }
        )
        if resp.get("code") != 200:
            raise RequestError

    @staticmethod
    def _check_response(resp: Any, default_message: str) -> dict[str, Any]:
        """Validate the standard vicapi response envelope."""
        if not isinstance(resp, dict) or resp.get("code") != 200:
            message = resp.get("msg") if isinstance(resp, dict) else resp
            raise RequestError(message or default_message)
        return resp

    async def get_job_list(
        self, mac: str, job_type: str = JOB_TYPE_CH
    ) -> list[dict[str, Any]]:
        """Return the cloud schedule jobs configured for a device."""
        resp = await self._request(
            "post",
            "app/job/list",
            json={
                "appKey": self._application_key,
                "data": {"type": job_type, "mac": mac},
                "version": "1.0",
            },
        )
        data = self._check_response(resp, "Failed to get job list").get("data")

        # Read defensively: a list of jobs, a paged dict, or a single job.
        if isinstance(data, dict):
            for key in ("records", "list"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                data = [data]
        if not isinstance(data, list):
            return []

        return [
            job
            for job in data
            if isinstance(job, dict) and job.get("id") is not None
        ]

    async def update_job_status(
        self,
        job_id: int | str,
        status: str = JOB_STATUS_ACTIVE,
        execute: bool = True,
    ) -> None:
        """Change a cloud schedule job's status (Active / Suspend)."""
        resp = await self._request(
            "post",
            "app/job/updateStatus",
            json={
                "appKey": self._application_key,
                "data": {
                    "id": job_id,
                    "status": status,
                    "execute": execute,
                },
                "version": "1.0",
            },
        )
        self._check_response(resp, "Failed to update job status")

    async def update_job(self, job: dict[str, Any]) -> None:
        """Save a cloud schedule job without pushing it to the device."""
        resp = await self._request(
            "post",
            "app/job/update",
            json={
                "appKey": self._application_key,
                "data": job,
                "version": "1.0",
            },
        )
        self._check_response(resp, "Failed to update job")

    async def add_job(self, job: dict[str, Any]) -> Any:
        """Create a new cloud schedule job."""
        resp = await self._request(
            "post",
            "app/job/add",
            json={
                "appKey": self._application_key,
                "data": job,
                "version": "1.0",
            },
        )
        return self._check_response(resp, "Failed to add job").get("data")

    async def delete_job(self, job_id: int | str) -> None:
        """Delete a cloud schedule job by ID."""
        resp = await self._request(
            "delete",
            f"app/job/delete/{job_id}?appKey={self._application_key}&version=1.0",
        )
        self._check_response(resp, "Failed to delete job")

    async def get_next_job_execute_time(self, mac: str) -> Any:
        """Return the next scheduled execution time for a device."""
        resp = await self._request(
            "get",
            f"app/job/getNextExecuteTime/{mac}?appKey={self._application_key}&version=1.0",
        )
        return self._check_response(
            resp, "Failed to get next job execute time"
        ).get("data")

    async def get_gas_consumption_statistics(
        self,
        product_key: str,
        device_id: str,
        period: str = GAS_STATISTICS_DAILY,
    ) -> dict[str, Any]:
        """Return gas consumption statistics (m³) for a device.

        Args:
            product_key: Device product key.
            device_id: Device ID (``did``).
            period: ``GAS_STATISTICS_DAILY`` (``"daily"``) or
                ``GAS_STATISTICS_MONTHLY`` (``"monthly"``).

        Returns:
            The ``data`` payload (typically ``unit``, ``chartData``, and
            ``detailData``), or an empty dict when absent.
        """
        if period not in (GAS_STATISTICS_DAILY, GAS_STATISTICS_MONTHLY):
            raise ValueError(
                f"Unsupported gas statistics period: {period!r}; "
                f"expected {GAS_STATISTICS_DAILY!r} or {GAS_STATISTICS_MONTHLY!r}"
            )
        resp = await self._request(
            "get",
            f"app/device/getGasConsumptionStatistics/{period}/{product_key}/{device_id}"
            f"?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get gas consumption statistics"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_all_fault_codes(self) -> Any:
        """Return the cloud fault code lookup table."""
        resp = await self._request(
            "get",
            f"app/faultCode/getAllFaultCode?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get all fault codes"
        ).get("data")
        return data if data is not None else []

    async def get_fault_list(self, group_id: int | str) -> list[dict[str, Any]]:
        """Return the active/recent fault list for a home group."""
        resp = await self._request(
            "get",
            f"app/deviceAlarm/appFaultList/{group_id}"
            f"?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get fault list"
        ).get("data")
        return data if isinstance(data, list) else []

    async def get_device_alarm_detail(self, device_id: str) -> dict[str, Any]:
        """Return detailed alarm/fault information for a device."""
        resp = await self._request(
            "get",
            f"app/deviceAlarm/getDeviceAlarmDetail/{device_id}"
            f"?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get device alarm detail"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_wifi_version(self, mac: str) -> dict[str, Any]:
        """Return the installed Wi-Fi module firmware version for a device MAC."""
        resp = await self._request(
            "get",
            f"app/device/getWifiVersion/{mac}"
            f"?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get Wi-Fi version"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_latest_version(
        self, product_key: str, sub_product_key: str = ""
    ) -> dict[str, Any]:
        """Return the latest available firmware version for a product key."""
        resp = await self._request(
            "post",
            "app/device/version/getVersionByPk",
            json={
                "appKey": self._application_key,
                "data": {
                    "productKey": product_key,
                    "subPk": sub_product_key,
                },
                "version": "1.0",
            },
        )
        data = self._check_response(
            resp, "Failed to get latest firmware version"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_ota_status(self, device_id: str) -> dict[str, Any]:
        """Return the OTA upgrade status for a device."""
        resp = await self._request(
            "post",
            "app/device/ota/status",
            json={
                "appKey": self._application_key,
                "data": device_id,
                "version": "1.0",
            },
        )
        data = self._check_response(
            resp, "Failed to get device OTA status"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def notify_ota(self, device_id: str) -> dict[str, Any]:
        """Trigger an OTA firmware upgrade notification for a device."""
        resp = await self._request(
            "post",
            "app/device/ota/notify",
            json={
                "appKey": self._application_key,
                "data": device_id,
                "version": "1.0",
            },
        )
        data = self._check_response(
            resp, "Failed to trigger device OTA upgrade"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_unread_message_count(self) -> int:
        """Return the unread message count for the logged-in account."""
        resp = await self._request(
            "post",
            "app/message/count",
            json={
                "appKey": self._application_key,
                "version": "1.0",
            },
        )
        data = self._check_response(
            resp, "Failed to get unread message count"
        ).get("data")
        if isinstance(data, dict):
            count = data.get("count", 0)
        else:
            count = data
        if isinstance(count, bool) or not isinstance(count, int):
            try:
                return int(count)
            except (TypeError, ValueError):
                return 0
        return count

    async def get_message_list(
        self,
        user_mobile: str = "",
        page: int = 1,
        size: int = 20,
        message_type: int | str | None = None,
    ) -> list[dict[str, Any]]:
        """Return account notifications and maintenance messages."""
        query: dict[str, Any] = {}
        if user_mobile:
            query["userMobile"] = user_mobile
        if message_type is not None:
            query["type"] = message_type

        resp = await self._request(
            "post",
            "app/message/appMessageList",
            json={
                "appKey": self._application_key,
                "data": {
                    "current": page,
                    "size": size,
                    "query": query,
                },
                "version": "1.0",
            },
        )
        data = self._check_response(resp, "Failed to get message list").get("data")
        if isinstance(data, dict):
            for key in ("records", "list"):
                if isinstance(data.get(key), list):
                    return [item for item in data[key] if isinstance(item, dict)]
            return []
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []

    async def get_maintenance_detail(
        self, mac: str, data_point: str = ""
    ) -> dict[str, Any]:
        """Return maintenance message details for a device."""
        payload: dict[str, Any] = {"mac": mac}
        if data_point:
            payload["dataPoint"] = data_point

        resp = await self._request(
            "post",
            "app/message/messageDetailByMaintenance",
            json={
                "appKey": self._application_key,
                "data": payload,
                "version": "1.0",
            },
        )
        data = self._check_response(
            resp, "Failed to get maintenance detail"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def check_ebus(self, product_key: str, mac: str) -> Any:
        """Run an eBUS communication diagnostic check for a gateway."""
        resp = await self._request(
            "post",
            f"app/device/ebusCheck/{product_key}/{mac}",
            json={
                "appKey": self._application_key,
                "version": "1.0",
            },
        )
        return self._check_response(resp, "Failed to run eBUS check").get("data")

    async def get_outdoor_temperature(self, location_id: str) -> dict[str, Any]:
        """Return outdoor temperature and humidity for a QWeather location ID."""
        resp = await self._request(
            "get",
            f"app/qweather/outDoorTmp/{location_id}"
            f"?appKey={self._application_key}&version=1.0",
        )
        data = self._check_response(
            resp, "Failed to get outdoor temperature"
        ).get("data")
        return data if isinstance(data, dict) else {}

    async def get_outdoor_air_quality(self, location_id: str) -> Any:
        """Return outdoor PM2.5 / air quality data for a QWeather location ID."""
        resp = await self._request(
            "get",
            f"app/qweather/outDoorAir/{location_id}"
            f"?appKey={self._application_key}&version=1.0",
        )
        return self._check_response(
            resp, "Failed to get outdoor air quality"
        ).get("data")

    async def update_device_alias(
        self, product_key: str, mac: str, alias: str
    ) -> None:
        """Update the user-visible device alias in the Vaillant cloud."""
        resp = await self._request(
            "post",
            "app/device/updateDeviceAlias",
            json={
                "appKey": self._application_key,
                "data": {
                    "alias": alias,
                    "mac": mac,
                    "productKey": product_key,
                },
                "version": "1.0",
            },
        )
        self._check_response(resp, "Failed to update device alias")
