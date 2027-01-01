"""Define tests for the API."""

import pytest
import aiohttp
import json
import asyncio
from aresponses import ResponsesMockServer

from vaillant_plus_cn_api import VaillantApiClient
from vaillant_plus_cn_api.const import API_HOST
from vaillant_plus_cn_api.errors import InvalidAuthError, RequestError, InvalidCredentialsError
from .conftest import TEST_USERNAME, TEST_PASSWORD

@pytest.mark.asyncio
async def test_api_session() -> None:
    """Test the API client automatically create a new session when session arg is None.
    """
    api = VaillantApiClient()
    assert api._session is not None
    await api.close()
    assert api._session.closed is True

@pytest.mark.asyncio
async def test_api_request_session(aresponses: ResponsesMockServer) -> None:
    """Test the API client automatically create a new session if old session closed.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({
                "access_token": "at1",
                "active": True,
                "client_id": "app-w",
                "code": 200,
                "expires_in": 2591999,
                "giz_refresh_token": "giz_r_t1",
                "giz_token": "giz_t1",
                "giz_uid": "giz_u1",
                "license": "made by iot",
                "platform": 0,
                "refresh_token": "r_t1",
                "scope": "server",
                "token_type": "bearer",
                "user_id": "1234",
                "username": "u1"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    api = VaillantApiClient()
    await api._session.close()
    await api.login(TEST_USERNAME, TEST_PASSWORD)
    assert api._session is not None
    assert api._session.closed is True
    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_request_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raising an exception upon HTTP error.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text="",
            content_type="application/json",
            status=500,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(RequestError):
            await api.login(TEST_USERNAME, TEST_PASSWORD)
    
    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_request_timeout_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raising an exception upon client error.
       Then the client should close session if the session was created during request.
       (not use_running_session)
    Args:
        aresponses: An aresponses server.
    """

    async def response_handler(request):
        await asyncio.sleep(0.1)
        return aresponses.Response(
            text=json.dumps({
                "access_token": "at1",
                "active": True,
                "client_id": "app-w",
                "code": 200,
                "expires_in": 2591999,
                "giz_refresh_token": "giz_r_t1",
                "giz_token": "giz_t1",
                "giz_uid": "giz_u1",
                "license": "made by iot",
                "platform": 0,
                "refresh_token": "r_t1",
                "scope": "server",
                "token_type": "bearer",
                "user_id": "1234",
                "username": "u1"
            }),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        response_handler,
    )

    api = VaillantApiClient()
    await api._session.close()

    def _new_session() -> aiohttp.ClientSession:
        return aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(0.05),
            raise_for_status=False,
        )
    api._new_session = _new_session

    with pytest.raises(asyncio.TimeoutError):
        await api.login(TEST_USERNAME, TEST_PASSWORD)
    
    assert api._session.closed
    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_invalid_auth_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raising an exception when auth failed.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({
                "code": "500"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidCredentialsError):
            await api.login(TEST_USERNAME, TEST_PASSWORD)

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_login(aresponses: ResponsesMockServer) -> None:
    """Test the API client login process.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({
                "access_token": "123",
                "active": True,
                "client_id": "app-w",
                "code": 200,
                "expires_in": 2591999,
                "giz_refresh_token": "giz_r_t1",
                "giz_token": "giz_t1",
                "giz_uid": "giz_u1",
                "license": "made by iot",
                "platform": 0,
                "refresh_token": "r_t1",
                "scope": "server",
                "token_type": "bearer",
                "user_id": "1",
                "username": "u1"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        token = await api.login(TEST_USERNAME, TEST_PASSWORD)
        assert token.access_token == "123"
        assert token.uid == "1"
        assert token.username == TEST_USERNAME
        assert token.password == TEST_PASSWORD
        assert token.refresh_token == "r_t1"

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_device_list_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raise an auth error when using an invalid token to get device list.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 9006,
                "msg": "token 过期",
                "data": "Invalid token: 123"
            }),
            content_type="application/json",
            status=424,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidAuthError):
            await api.get_device_list()

    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_get_device_list_request_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raise an auth error when using an invalid token to get device list.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 9006,
                "msg": "token 过期",
                "data": "Invalid token: 123"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(RequestError):
            await api.get_device_list()

    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_get_device_list(aresponses: ResponsesMockServer) -> None:
    """Test the API client get device list method.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": [
                    {
                        "allBindList": [
                            {
                                "ctime": "1900-01-01 00:00:00",
                                "devAlias": "威精灵",
                                "devLabel": None,
                                "deviceSn": None,
                                "did": "1",
                                "homeId": 2,
                                "homeName": "家",
                                "isManger": 1,
                                "isOnline": 1,
                                "lastOfflineTime": "2023-12-31 23:59:59",
                                "mac": "12345678abcd",
                                "modelInfo": {
                                    "aliasName": "两用炉",
                                    "model": "model1"
                                },
                                "platform": 0,
                                "productId": 3,
                                "productKey": "abcdefg",
                                "productName": "威精灵",
                                "roomId": 5,
                                "roomName": "home",
                                "serialNumber": "6",
                                "servicesCount": 7,
                                "sno": "8",
                                "verboseName": "威能温控器"
                            }
                        ],
                        "deviceCount": 1,
                        "groupCount": 1,
                        "groupList": [
                            {
                                "bindList": [
                                    {
                                        "ctime": "1900-01-01 00:00:00",
                                        "devAlias": "威精灵",
                                        "devLabel": None,
                                        "deviceSn": None,
                                        "did": "1",
                                        "homeId": 2,
                                        "homeName": "家",
                                        "isManger": 1,
                                        "isOnline": 1,
                                        "lastOfflineTime": "2023-12-31 23:59:59",
                                        "mac": "12345678abcd",
                                        "modelInfo": {
                                            "aliasName": "两用炉",
                                            "model": "model1"
                                        },
                                        "productId": 3,
                                        "productKey": "abcdefg",
                                        "productName": "威精灵",
                                        "roomId": 5,
                                        "roomName": "home",
                                        "serialNumber": "6",
                                        "servicesCount": 7,
                                        "sno": "8",
                                        "verboseName": "威能温控器"
                                    }
                                ],
                                "id": 8,
                                "name": "家"
                            }
                        ],
                        "id": 9,
                        "location": "未设置地理位置",
                        "locationId": "",
                        "name": "家",
                        "shareBindList": []
                    }
                ],
                "display": None,
                "msg": "本次请求成功!"
            }
),
            content_type="text/html",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        devices = await api.get_device_list()
        assert len(devices) == 1
        assert devices[0].id == "1"
        assert devices[0].mac == "12345678abcd"
        assert devices[0].product_key == "abcdefg"
        assert devices[0].is_online == True
        # A vSMART is platform 0, as against the gateway's 1.
        assert devices[0].platform == 0

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_device_list_gateway(aresponses: ResponsesMockServer) -> None:
    """A familyCONNECT gateway parses with the fields that identify its family.

    The entry below is the shape a real gateway returns: `platform` 1 rather
    than 0, its serial in `deviceSn` with `serialNumber` left empty, a
    `subProductKey` for the appliances behind it, and no `modelInfo` at all.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": [
                    {
                        "allBindList": [
                            {
                                "ctime": "1900-01-01 00:00:00",
                                "devAlias": "\u58c1\u6302\u7089",
                                "devLabel": None,
                                "deviceSn": "21254300100488060976033764N7",
                                "did": "gw1",
                                "isManger": 1,
                                "isOnline": 1,
                                "lastOfflineTime": None,
                                "mac": "206ef1dfc6ec",
                                "modelInfo": None,
                                "platform": 1,
                                "productId": 81,
                                "productKey": "dab9eda3bec64b9b8a76508b2f5a3e3a",
                                "productName": "\u667a\u80fd\u7f51\u5173",
                                "serialNumber": "",
                                "servicesCount": 0,
                                "sno": "90965336777646038926",
                                "subProductKey": "f133295f1c569096fec70c47c623dcfc",
                                "verboseName": "WiFiGateway"
                            }
                        ],
                        "deviceCount": 1,
                        "groupCount": 1,
                        "groupList": [],
                        "id": 9,
                        "shareBindList": []
                    }
                ],
                "msg": "\u672c\u6b21\u8bf7\u6c42\u6210\u529f!"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        devices = await api.get_device_list()
        assert len(devices) == 1
        device = devices[0]

        # The family discriminator, which is what callers should branch on.
        assert device.platform == 1
        assert device.product_id == 81
        assert device.product_verbose_name == "WiFiGateway"

        # A gateway keeps its serial in deviceSn and leaves serialNumber blank.
        assert device.device_sn == "21254300100488060976033764N7"
        assert device.serial_number == ""

        # It fronts other appliances.
        assert device.sub_product_key == "f133295f1c569096fec70c47c623dcfc"

        # No model information, which must not break parsing (see #27/#28).
        assert device.model == ""
        assert device.model_alias == ""


def _bind_entry(did: str, **overrides) -> dict:
    """One entry of a bind list, with only the fields the parser reads."""
    entry = {
        "ctime": "1900-01-01 00:00:00",
        "devAlias": "壁挂炉",
        "deviceSn": None,
        "did": did,
        "isManger": 1,
        "isOnline": 1,
        "mac": f"mac{did}",
        "modelInfo": None,
        "platform": 0,
        "productId": 3,
        "productKey": "pk",
        "productName": "n",
        "serialNumber": "",
        "servicesCount": 0,
        "sno": "s",
        "verboseName": "v",
    }
    entry.update(overrides)
    return entry


@pytest.mark.asyncio
async def test_api_get_device_list_spans_homes_and_shares(
    aresponses: ResponsesMockServer,
) -> None:
    """Every home is read, shared devices included, each did returned once.

    `data` is a list of homes, not a wrapper around one. Reading only
    `data[0]["allBindList"]` hid every device in a second home and every
    device shared from another account, with no error to explain the absence.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": [
                    {
                        "id": 1,
                        "allBindList": [_bind_entry("1")],
                        "shareBindList": [_bind_entry("2", devAlias="共享炉")],
                    },
                    # A second home. All of this was invisible before.
                    {
                        "id": 2,
                        # did 1 is bound in both homes.
                        "allBindList": [_bind_entry("3"), _bind_entry("1")],
                        "shareBindList": [],
                    },
                    # The cloud has been seen returning nulls in these slots.
                    {"id": 3, "allBindList": None, "shareBindList": None},
                ],
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        devices = await api.get_device_list()

        # Devices from both homes, the share included, and did 1 only once.
        assert [d.id for d in devices] == ["1", "2", "3"]

        # A share is a real device, not a stub.
        assert devices[1].dev_alias == "共享炉"

        # The name the owner gave the device in the app.
        assert devices[0].dev_alias == "壁挂炉"


@pytest.mark.asyncio
async def test_api_control_device(aresponses: ResponsesMockServer) -> None:
    """Test the API client control device method.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/control/1",
        "post",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": None,
                "display": None,
                "msg": "本次请求成功!"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        await api.control_device("1", {
            "DHW_setpoint": 45.5
        })

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_control_device_auth_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raise an auth error when controlling the device.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/control/1",
        "post",
        aresponses.Response(
            text=json.dumps({
                "code": 9006,
                "msg": "token 过期",
                "data": "Invalid token: 123"
            }),
            content_type="application/json",
            status=424,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidAuthError):
            await api.control_device("1", {
                "DHW_setpoint": 45.5
            })
    
    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_get_device_info_request_error(aresponses: ResponsesMockServer) -> None:
    """Test the API client raise an auth error when getting device info.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/control/1",
        "post",
        aresponses.Response(
            text=json.dumps({
                "code": "11111111",
                "message": "Unknown code",
                "data": None,
                "display": None
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(RequestError):
            await api.control_device("1", {
                "DHW_setpoint": 45.5
            })

    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_request_with_auth_header(aresponses: ResponsesMockServer) -> None:
    """Test the API client request process with proper authorization header.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({
                "access_token": "123",
                "active": True,
                "client_id": "app-w",
                "code": 200,
                "expires_in": 2591999,
                "giz_refresh_token": "giz_r_t1",
                "giz_token": "giz_t1",
                "giz_uid": "giz_u1",
                "license": "made by iot",
                "platform": 0,
                "refresh_token": "r_t1",
                "scope": "server",
                "token_type": "bearer",
                "user_id": "1",
                "username": "u1"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/control/1",
        "post",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": None,
                "display": None,
                "msg": "本次请求成功!"
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        token = await api.login(TEST_USERNAME, TEST_PASSWORD)
        assert token.access_token == "123"
        assert token.uid == "1"
        assert token.username == TEST_USERNAME
        assert token.password == TEST_PASSWORD
        assert token.refresh_token == "r_t1"
        await api.control_device("1", {
            "Test": 0
        })

    aresponses.assert_plan_strictly_followed()

@pytest.mark.asyncio
async def test_api_get_device_list_without_model_info(
    aresponses: ResponsesMockServer,
) -> None:
    """Devices the API has no model information for must not break the listing.

    The API returns `"modelInfo": null` for device types it does not describe,
    e.g. an eloCIRC. Such a device used to raise
    `TypeError: 'NoneType' object is not subscriptable`, which made every
    account owning one unusable, including the supported devices in it.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": [
                    {
                        "allBindList": [
                            {
                                "did": "1",
                                "mac": "12345678abcd",
                                "productKey": "abcdefg",
                                "productId": 3,
                                "productName": "eloCIRC",
                                "verboseName": "循环水魔方",
                                "isOnline": 1,
                                "isManger": 1,
                                "groupId": 2,
                                "sno": "8",
                                "ctime": "1900-01-01 00:00:00",
                                "lastOfflineTime": "2023-12-31 23:59:59",
                                "modelInfo": None,
                            },
                            {
                                "did": "2",
                                "mac": "12345678abce",
                                "productKey": "abcdefg",
                                "productId": 3,
                                "productName": "威精灵",
                                "verboseName": "威能温控器",
                                "isOnline": 1,
                                "isManger": 1,
                                "groupId": 2,
                                "sno": "8",
                                "ctime": "1900-01-01 00:00:00",
                                "lastOfflineTime": "2023-12-31 23:59:59",
                                "modelInfo": {
                                    "aliasName": "两用炉",
                                    "model": "model1",
                                },
                                "serialNumber": "6",
                                "servicesCount": 7,
                            },
                        ],
                    }
                ],
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        device_list = await api.get_device_list()

    assert len(device_list) == 2

    unsupported = device_list[0]
    assert unsupported.id == "1"
    assert unsupported.model_alias == ""
    assert unsupported.model == ""
    assert unsupported.serial_number == ""
    assert unsupported.services_count == 0

    supported = device_list[1]
    assert supported.id == "2"
    assert supported.model == "model1"
    assert supported.serial_number == "6"

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_device_list_without_data(
    aresponses: ResponsesMockServer,
) -> None:
    """An account without any bound device returns an empty list.

    Args:
        aresponses: An aresponses server.
    """
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": []}),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        assert await api.get_device_list() == []

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "expected_ids"),
    [
        ([{"id": 42, "type": "CH", "status": "Suspend"}], [42]),
        ({"id": 42, "type": "CH", "status": "Active"}, [42]),
        ({"records": [{"id": 42, "status": "Suspend"}]}, [42]),
        ({"list": [{"id": 42, "status": "Suspend"}, {"no_id": True}]}, [42]),
        ({"records": []}, []),
        ([], []),
        (None, []),
    ],
)
async def test_api_get_job_list(
    aresponses: ResponsesMockServer, payload, expected_ids
) -> None:
    """Test reading cloud schedule jobs from /app/job/list."""
    captured = {}

    async def handler(request):
        captured["json"] = await request.json()
        return aresponses.Response(
            text=json.dumps({"code": 200, "data": payload}),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/list",
        "post",
        handler,
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        jobs = await api.get_job_list("206ef1dfc6ec")

    assert [job["id"] for job in jobs] == expected_ids
    assert captured["json"]["data"] == {"type": "CH", "mac": "206ef1dfc6ec"}
    assert captured["json"]["version"] == "1.0"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_update_job_status(aresponses: ResponsesMockServer) -> None:
    """Test activating a cloud schedule job via /app/job/updateStatus."""
    captured = {}

    async def handler(request):
        captured["json"] = await request.json()
        return aresponses.Response(
            text=json.dumps({"code": 200, "data": None, "msg": "ok"}),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/updateStatus",
        "post",
        handler,
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        await api.update_job_status(12345, status="Active", execute=True)

    assert captured["json"]["data"] == {
        "id": 12345,
        "status": "Active",
        "execute": True,
    }
    assert captured["json"]["version"] == "1.0"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_update_job(aresponses: ResponsesMockServer) -> None:
    """Test saving a cloud schedule job via /app/job/update."""
    captured = {}
    job_payload = {
        "id": 12345,
        "mac": "206ef1dfc6ec",
        "productKey": "dab9eda3bec64b9b8a76508b2f5a3e3a",
        "type": "CH",
        "status": "Active",
        "outOfTimingValue": 50,
        "timing": [],
    }

    async def handler(request):
        captured["json"] = await request.json()
        return aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/update",
        "post",
        handler,
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        await api.update_job(job_payload)

    assert captured["json"]["data"] == job_payload
    assert captured["json"]["version"] == "1.0"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_next_job_execute_time(
    aresponses: ResponsesMockServer,
) -> None:
    """Test querying the next schedule run via /app/job/getNextExecuteTime."""
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/getNextExecuteTime/206ef1dfc6ec",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": "2026-12-12 06:00:00"}),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        result = await api.get_next_job_execute_time("206ef1dfc6ec")

    assert result == "2026-12-12 06:00:00"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_job_errors(aresponses: ResponsesMockServer) -> None:
    """Non-200 response codes raise RequestError and 424 raises InvalidAuthError."""
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/list",
        "post",
        aresponses.Response(
            text=json.dumps({"code": 500, "msg": "bad request"}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/updateStatus",
        "post",
        aresponses.Response(
            text=json.dumps({"code": 9006, "msg": "token 过期"}),
            content_type="application/json",
            status=424,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(RequestError, match="bad request"):
            await api.get_job_list("206ef1dfc6ec")

        with pytest.raises(InvalidAuthError):
            await api.update_job_status(12345)

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_debug_logs_redact_sensitive_data(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """Debug and warning logs redact tokens, credentials, home names, and device IDs."""
    import logging

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps(
                {
                    "access_token": "secret-access-token",
                    "refresh_token": "secret-refresh-token",
                    "giz_token": "secret-giz-token",
                    "giz_refresh_token": "secret-giz-refresh",
                    "giz_uid": "secret-giz-uid",
                    "user_id": "secret-user-id",
                    "username": "secret-phone-number",
                    "code": 200,
                }
            ),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps(
                {
                    "code": 200,
                    "data": [
                        {
                            "id": 1,
                            "name": "MyPrivateHome",
                            "location": "Secret City District",
                            "locationId": "101210411",
                            "allBindList": [
                                {
                                    "did": "secret-did-xyz",
                                    "mac": "aabbccddeeff",
                                    "sno": "secret-sno-123",
                                    "serialNumber": "SECRET-SERIAL-001",
                                    "deviceSn": "SECRET-DEV-SN-002",
                                    "homeName": "MyPrivateHome",
                                    "devAlias": "MasterBedroom",
                                    "roomName": "Kitchen",
                                    "productName": "vSMART pro",
                                    "verboseName": "威能温控器",
                                    "modelInfo": {
                                        "model": "turboMAX",
                                        "aliasName": "两用炉",
                                    },
                                    "isOnline": 1,
                                }
                            ],
                            "shareBindList": [],
                        }
                    ],
                }
            ),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/control/secret-did-xyz",
        "post",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/getNextExecuteTime/aabbccddeeff",
        "get",
        aresponses.Response(
            text=json.dumps(
                {
                    "code": 9006,
                    "msg": "token 过期",
                    "data": "Invalid token: secret-access-token",
                }
            ),
            content_type="application/json",
            status=424,
        ),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        await api.login("secret-phone-number", "super-secret-password")
        await api.get_device_list()
        await api.control_device("secret-did-xyz", {"DHW_setpoint": 50})
        with pytest.raises(InvalidAuthError):
            await api.get_next_job_execute_time("aabbccddeeff")

    aresponses.assert_plan_strictly_followed()

    api_logs = "\n".join(
        r.getMessage()
        for r in caplog.records
        if r.name == "vaillant_plus_cn_api"
    )

    for secret in (
        "secret-access-token",
        "secret-refresh-token",
        "secret-giz-token",
        "secret-giz-refresh",
        "secret-giz-uid",
        "secret-user-id",
        "secret-phone-number",
        "super-secret-password",
        "MyPrivateHome",
        "Secret City District",
        "101210411",
        "secret-did-xyz",
        "aabbccddeeff",
        "secret-sno-123",
        "SECRET-SERIAL-001",
        "SECRET-DEV-SN-002",
        "MasterBedroom",
        "Kitchen",
    ):
        assert secret not in api_logs, f"Leaked secret in logs: {secret}"

    assert "**REDACTED**" in api_logs
    assert "turboMAX" in api_logs
    assert "'DHW_setpoint': 50" in api_logs


@pytest.mark.asyncio
async def test_api_full_log_option_disables_redaction(
    aresponses: ResponsesMockServer, caplog, monkeypatch
) -> None:
    """Passing redact_logs=False or setting VAILLANT_PLUS_FULL_LOG=1 logs full payloads."""
    import logging

    for _ in range(2):
        aresponses.add(
            API_HOST.removeprefix("https://"),
            "/app/device/control/secret-did-xyz",
            "post",
            aresponses.Response(
                text=json.dumps({"code": 200, "data": {"did": "secret-did-xyz"}}),
                content_type="application/json",
                status=200,
            ),
        )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")

    # 1. Explicit redact_logs=False
    caplog.clear()
    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session, redact_logs=False)
        await api.control_device("secret-did-xyz", {"DHW_setpoint": 50})

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-did-xyz" in api_logs
    assert "**REDACTED**" not in api_logs

    # 2. Environment variable VAILLANT_PLUS_FULL_LOG=1
    monkeypatch.setenv("VAILLANT_PLUS_FULL_LOG", "1")
    caplog.clear()
    async with aiohttp.ClientSession() as session:
        api_env = VaillantApiClient(session=session)
        assert api_env._redact_logs is False
        await api_env.control_device("secret-did-xyz", {"DHW_setpoint": 50})

        # Explicit redact_logs=True still overrides the environment variable
        api_forced = VaillantApiClient(session=session, redact_logs=True)
        assert api_forced._redact_logs is True

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-did-xyz" in api_logs
    assert "**REDACTED**" not in api_logs

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_refresh_token_success(aresponses: ResponsesMockServer) -> None:
    """Refreshing a token posts grant_type=refresh_token with Basic auth."""
    from vaillant_plus_cn_api import Token
    from vaillant_plus_cn_api.const import APP_AUTH

    captured = {}

    async def handler(request):
        captured["query"] = dict(request.query)
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = await request.text()
        return aresponses.Response(
            text=json.dumps({
                "code": 200,
                "access_token": "new-at",
                "refresh_token": "new-rt",
                "user_id": "uid-2",
                "username": TEST_USERNAME,
            }),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        handler,
    )

    old_token = Token(
        app_id="app1",
        username=TEST_USERNAME,
        password=TEST_PASSWORD,
        access_token="old-at",
        uid="uid-1",
        refresh_token="old-rt",
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        new_token = await api.refresh_token(old_token)

    assert captured["query"] == {"grant_type": "refresh_token"}
    assert captured["auth"] == f"Basic {APP_AUTH}"
    assert "old-rt" in captured["body"]
    assert new_token.access_token == "new-at"
    assert new_token.refresh_token == "new-rt"
    assert new_token.uid == "uid-2"
    assert new_token.username == TEST_USERNAME
    assert new_token.password == TEST_PASSWORD
    assert api._access_token == "new-at"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_refresh_token_errors(aresponses: ResponsesMockServer) -> None:
    """Missing, rejected, or non-200 refresh responses raise InvalidAuthError."""
    from vaillant_plus_cn_api import Token

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({"code": 500, "msg": "invalid refresh token"}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({"code": 9006, "msg": "token 过期"}),
            content_type="application/json",
            status=424,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidAuthError):
            await api.refresh_token(Token(app_id="1", username="u", password="p"))

        token = Token(
            app_id="1",
            username="u",
            password="p",
            access_token="at",
            uid="uid",
            refresh_token="rt",
        )
        with pytest.raises(InvalidAuthError):
            await api.refresh_token(token)

        with pytest.raises(InvalidAuthError):
            await api.refresh_token(token)

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_device_list_parses_generation_and_capability(
    aresponses: ResponsesMockServer,
) -> None:
    """getBindList populates Device.generation and Device.capability."""
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({
                "code": 200,
                "data": [
                    {
                        "id": 1,
                        "allBindList": [
                            {
                                "did": "d-ngb",
                                "mac": "aa11bb22cc33",
                                "productKey": "dab9eda3bec64b9b8a76508b2f5a3e3a",
                                "productId": 81,
                                "productName": "familyCONNECT",
                                "verboseName": "WiFiGateway",
                                "isOnline": 1,
                                "isManger": 1,
                                "groupId": 1,
                                "sno": "sno1",
                                "ctime": "2026-01-01 00:00:00",
                                "generation": "ngb",
                                "capability": ["soaping_mode", "zcw", None, "rapid_heating"],
                                "modelInfo": {"model": "ecoTEC pro", "aliasName": "两用炉"},
                            },
                            {
                                "did": "d-legacy",
                                "mac": "aa11bb22cc44",
                                "productKey": "ea61c58a699b4c03bd8ed959d52c5326",
                                "productId": 75,
                                "productName": "vSMART pro",
                                "verboseName": "威能温控器",
                                "isOnline": 1,
                                "isManger": 1,
                                "groupId": 1,
                                "sno": "sno2",
                                "ctime": "2026-01-01 00:00:00",
                                "generation": None,
                                "capability": "unexpected-non-list",
                            },
                        ],
                        "shareBindList": [],
                    }
                ],
            }),
            content_type="application/json",
            status=200,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        devices = await api.get_device_list()

    assert len(devices) == 2
    ngb, legacy = devices
    assert ngb.generation == "ngb"
    assert ngb.capability == ["soaping_mode", "zcw", "rapid_heating"]
    assert ngb.has_capability("soaping_mode") is True
    assert ngb.has_capability("legionella") is False
    assert legacy.generation == ""
    assert legacy.capability == []
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_get_gas_consumption_statistics(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """Gas consumption statistics support daily/monthly periods and redact device IDs."""
    import logging
    from vaillant_plus_cn_api import GAS_STATISTICS_DAILY, GAS_STATISTICS_MONTHLY

    daily_payload = {
        "unit": "m³",
        "chartData": {
            "labels": ["12-29", "12-30"],
            "totalValues": [3.2, 2.8],
            "chValues": [2.5, 2.1],
            "dhwValues": [0.7, 0.7],
        },
        "detailData": [{"day": "2026-12-30", "total": 2.8, "ch": 2.1, "dhw": 0.7}],
    }
    monthly_payload = {
        "unit": "m³",
        "chartData": {"labels": ["2026-12"], "totalValues": [85.4]},
        "detailData": [{"month": "2026-12", "total": 85.4, "ch": 65.0, "dhw": 20.4}],
    }

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getGasConsumptionStatistics/daily/pk123/secret-did-99",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": daily_payload}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getGasConsumptionStatistics/monthly/pk123/secret-did-99",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": monthly_payload}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getGasConsumptionStatistics/daily/pk123/secret-did-99",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getGasConsumptionStatistics/daily/pk123/secret-did-99",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 500, "msg": "stats error"}),
            content_type="application/json",
            status=200,
        ),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        assert (
            await api.get_gas_consumption_statistics(
                "pk123", "secret-did-99", GAS_STATISTICS_DAILY
            )
            == daily_payload
        )
        assert (
            await api.get_gas_consumption_statistics(
                "pk123", "secret-did-99", GAS_STATISTICS_MONTHLY
            )
            == monthly_payload
        )
        assert (
            await api.get_gas_consumption_statistics("pk123", "secret-did-99")
            == {}
        )
        with pytest.raises(RequestError, match="stats error"):
            await api.get_gas_consumption_statistics("pk123", "secret-did-99")
        with pytest.raises(ValueError, match="Unsupported gas statistics period"):
            await api.get_gas_consumption_statistics(
                "pk123", "secret-did-99", "yearly"
            )

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-did-99" not in api_logs
    assert "getGasConsumptionStatistics/daily/pk123/**REDACTED**" in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_fault_code_and_alarm_endpoints(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """Fault code lookup, fault list, and alarm detail endpoints parse data and redact IDs."""
    import logging

    fault_codes = [{"faultCode": "F.22", "reason": ["Water pressure too low"]}]
    fault_list = [{"did": "secret-did-77", "faultCode": "F.22"}]
    alarm_detail = {
        "did": "secret-did-77",
        "faultCode": "F.22",
        "faultCodeVO": {"reason": ["Dry fire"], "solveMethod": ["Refill water"]},
    }

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/faultCode/getAllFaultCode",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": fault_codes}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/faultCode/getAllFaultCode",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/deviceAlarm/appFaultList/42",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": fault_list}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/deviceAlarm/appFaultList/42",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/deviceAlarm/getDeviceAlarmDetail/secret-did-77",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": alarm_detail}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/deviceAlarm/getDeviceAlarmDetail/secret-did-77",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        assert await api.get_all_fault_codes() == fault_codes
        assert await api.get_all_fault_codes() == []
        assert await api.get_fault_list(42) == fault_list
        assert await api.get_fault_list(42) == []
        assert await api.get_device_alarm_detail("secret-did-77") == alarm_detail
        assert await api.get_device_alarm_detail("secret-did-77") == {}

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-did-77" not in api_logs
    assert "getDeviceAlarmDetail/**REDACTED**" in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_ota_and_firmware_endpoints(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """OTA status, Wi-Fi version, latest version, and notify endpoints work and redact IDs."""
    import logging

    captured: list[dict] = []

    async def capture_handler(response_data):
        async def handler(request):
            captured.append(await request.json())
            return aresponses.Response(
                text=json.dumps({"code": 200, "data": response_data}),
                content_type="application/json",
                status=200,
            )

        return handler

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getWifiVersion/aabbccddeeff",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": {"version": "04020010"}}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getWifiVersion/aabbccddeeff",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/version/getVersionByPk",
        "post",
        await capture_handler({"wifiSoftVersion": "04020012"}),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/version/getVersionByPk",
        "post",
        await capture_handler(None),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/ota/status",
        "post",
        await capture_handler(
            {"status": 1, "softVersion": "04020012", "upgradeText": "Bug fixes"}
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/ota/status",
        "post",
        await capture_handler(None),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/ota/notify",
        "post",
        await capture_handler({"started": True}),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/ota/notify",
        "post",
        await capture_handler(None),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        assert await api.get_wifi_version("aabbccddeeff") == {"version": "04020010"}
        assert await api.get_wifi_version("aabbccddeeff") == {}
        assert await api.get_latest_version("pk1", "subpk1") == {
            "wifiSoftVersion": "04020012"
        }
        assert await api.get_latest_version("pk1") == {}
        assert await api.get_ota_status("secret-ota-did") == {
            "status": 1,
            "softVersion": "04020012",
            "upgradeText": "Bug fixes",
        }
        assert await api.get_ota_status("secret-ota-did") == {}
        assert await api.notify_ota("secret-ota-did") == {"started": True}
        assert await api.notify_ota("secret-ota-did") == {}

    assert captured[0]["data"] == {"productKey": "pk1", "subPk": "subpk1"}
    assert captured[2]["data"] == "secret-ota-did"
    assert captured[4]["data"] == "secret-ota-did"

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "aabbccddeeff" not in api_logs
    assert "secret-ota-did" not in api_logs
    assert "getWifiVersion/**REDACTED**" in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_device_list_parses_home_location_id(
    aresponses: ResponsesMockServer,
) -> None:
    """Devices inherit locationId from their home entry in getBindList."""
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps(
                {
                    "code": 200,
                    "data": [
                        {
                            "locationId": "101020100",
                            "allBindList": [
                                {
                                    "did": "d1",
                                    "mac": "m1",
                                    "productKey": "pk1",
                                    "productId": 81,
                                    "productName": "Gateway",
                                    "verboseName": "WiFiGateway",
                                    "isOnline": 1,
                                    "isManger": 1,
                                    "groupId": 1,
                                    "sno": "s1",
                                    "ctime": "2026-01-01",
                                }
                            ],
                            "shareBindList": [],
                        }
                    ],
                }
            ),
            content_type="application/json",
            status=200,
        ),
    )
    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        devices = await api.get_device_list()
    assert len(devices) == 1
    assert devices[0].location_id == "101020100"
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_schedule_add_and_delete(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """add_job and delete_job send expected payloads and redact deleted job IDs."""
    import logging

    captured: list[dict] = []

    async def add_handler(request):
        captured.append(await request.json())
        return aresponses.Response(
            text=json.dumps({"code": 200, "data": {"id": 98765}}),
            content_type="application/json",
            status=200,
        )

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/add",
        "post",
        add_handler,
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/job/delete/98765",
        "delete",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    job_payload = {"mac": "secret-mac-99", "type": "CH", "time": "07:00"}
    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        created = await api.add_job(job_payload)
        await api.delete_job(98765)

    assert created == {"id": 98765}
    assert captured[0]["data"] == job_payload
    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-mac-99" not in api_logs
    assert "job/delete/**REDACTED**" in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_messages_and_maintenance(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """Message count, message list, and maintenance detail endpoints parse cleanly."""
    import logging

    captured: list[dict] = []

    async def capture_handler(response_data):
        async def handler(request):
            captured.append(await request.json())
            return aresponses.Response(
                text=json.dumps({"code": 200, "data": response_data}),
                content_type="application/json",
                status=200,
            )

        return handler

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/count",
        "post",
        await capture_handler({"count": 3}),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/count",
        "post",
        await capture_handler(5),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/count",
        "post",
        await capture_handler(None),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/appMessageList",
        "post",
        await capture_handler(
            {"records": [{"id": 1, "title": "Maintenance due"}]}
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/appMessageList",
        "post",
        await capture_handler(None),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/messageDetailByMaintenance",
        "post",
        await capture_handler({"remainDays": 30}),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/message/messageDetailByMaintenance",
        "post",
        await capture_handler(None),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        assert await api.get_unread_message_count() == 3
        assert await api.get_unread_message_count() == 5
        assert await api.get_unread_message_count() == 0
        assert await api.get_message_list(
            user_mobile="13800138000", page=1, size=10, message_type=2
        ) == [{"id": 1, "title": "Maintenance due"}]
        assert await api.get_message_list() == []
        assert await api.get_maintenance_detail("secret-mac-88", "dp1") == {
            "remainDays": 30
        }
        assert await api.get_maintenance_detail("secret-mac-88") == {}

    assert captured[3]["data"] == {
        "current": 1,
        "size": 10,
        "query": {"userMobile": "13800138000", "type": 2},
    }
    assert captured[5]["data"] == {"mac": "secret-mac-88", "dataPoint": "dp1"}

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "13800138000" not in api_logs
    assert "secret-mac-88" not in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_ebus_weather_and_alias(
    aresponses: ResponsesMockServer, caplog
) -> None:
    """eBUS check, QWeather temperature/air quality, and device alias endpoints work and redact."""
    import logging

    captured: list[dict] = []

    async def capture_handler(response_data):
        async def handler(request):
            captured.append(await request.json())
            return aresponses.Response(
                text=json.dumps({"code": 200, "data": response_data}),
                content_type="application/json",
                status=200,
            )

        return handler

    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/ebusCheck/pk1/secret-mac-77",
        "post",
        await capture_handler({"status": "ok"}),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/qweather/outDoorTmp/101020100",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": {"temp": "18", "humidity": "55"}}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/qweather/outDoorTmp/101020100",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": None}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/qweather/outDoorAir/101020100",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": 32}),
            content_type="application/json",
            status=200,
        ),
    )
    aresponses.add(
        API_HOST.removeprefix("https://"),
        "/app/device/updateDeviceAlias",
        "post",
        await capture_handler(None),
    )

    caplog.set_level(logging.DEBUG, logger="vaillant_plus_cn_api")
    caplog.clear()

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        assert await api.check_ebus("pk1", "secret-mac-77") == {"status": "ok"}
        assert await api.get_outdoor_temperature("101020100") == {
            "temp": "18",
            "humidity": "55",
        }
        assert await api.get_outdoor_temperature("101020100") == {}
        assert await api.get_outdoor_air_quality("101020100") == 32
        await api.update_device_alias("pk1", "secret-mac-77", "Living Room Boiler")

    assert captured[1]["data"] == {
        "alias": "Living Room Boiler",
        "mac": "secret-mac-77",
        "productKey": "pk1",
    }

    api_logs = "\n".join(
        r.getMessage() for r in caplog.records if r.name == "vaillant_plus_cn_api"
    )
    assert "secret-mac-77" not in api_logs
    assert "101020100" not in api_logs
    assert "Living Room Boiler" not in api_logs
    assert "ebusCheck/pk1/**REDACTED**" in api_logs
    assert "outDoorTmp/**REDACTED**" in api_logs
    assert "outDoorAir/**REDACTED**" in api_logs
    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_400_and_429_raise_request_error_with_retry_after(
    aresponses: ResponsesMockServer,
) -> None:
    """HTTP 400 validation and 429 rate-limit errors raise RequestError, not InvalidAuthError."""
    host = API_HOST.removeprefix("https://")
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 400, "msg": "invalid parameter"}),
            content_type="application/json",
            status=400,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 429, "msg": "too many requests"}),
            content_type="application/json",
            headers={"Retry-After": "45"},
            status=429,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text="rate limited",
            content_type="text/plain",
            headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"},
            status=429,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 9006, "msg": "token 过期"}),
            content_type="application/json",
            status=429,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text="not found",
            content_type="text/plain",
            status=404,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(RequestError) as exc_400:
            await api.get_device_list()
        assert not isinstance(exc_400.value, InvalidAuthError)
        assert exc_400.value.status == 400
        assert exc_400.value.retry_after is None

        with pytest.raises(RequestError) as exc_429_num:
            await api.get_device_list()
        assert not isinstance(exc_429_num.value, InvalidAuthError)
        assert exc_429_num.value.status == 429
        assert exc_429_num.value.retry_after == 45.0
        assert "45" in str(exc_429_num.value)

        with pytest.raises(RequestError) as exc_429_date:
            await api.get_device_list()
        assert exc_429_date.value.status == 429
        assert exc_429_date.value.retry_after == "Wed, 21 Oct 2026 07:28:00 GMT"

        with pytest.raises(RequestError) as exc_429_no_hdr:
            await api.get_device_list()
        assert exc_429_no_hdr.value.status == 429
        assert exc_429_no_hdr.value.retry_after is None

        with pytest.raises(RequestError) as exc_404:
            await api.get_device_list()
        assert exc_404.value.status == 404

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_confirmed_auth_errors_raise_invalid_auth_error(
    aresponses: ResponsesMockServer,
) -> None:
    """HTTP 401, 424, and 4xx responses with confirmed token-expiry payloads raise InvalidAuthError."""
    host = API_HOST.removeprefix("https://")
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(text="unauthorized", status=401),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 9006, "msg": "token 过期"}),
            content_type="application/json",
            status=424,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 9005, "msg": "invalid token"}),
            content_type="application/json",
            status=403,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 403, "msg": "permission denied"}),
            content_type="application/json",
            status=403,
        ),
    )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidAuthError):
            await api.get_device_list()

        with pytest.raises(InvalidAuthError):
            await api.get_device_list()

        with pytest.raises(InvalidAuthError):
            await api.get_device_list()

        with pytest.raises(RequestError) as exc_403:
            await api.get_device_list()
        assert exc_403.value.status == 403

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_refresh_token_invalid_grant_and_non_auth_errors(
    aresponses: ResponsesMockServer,
) -> None:
    """HTTP 400 invalid_grant raises InvalidAuthError during refresh, while 400 validation and 429 stay RequestError."""
    from vaillant_plus_cn_api.model import Token

    host = API_HOST.removeprefix("https://")
    aresponses.add(
        host,
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({"error": "invalid_grant", "error_description": "Invalid refresh token"}),
            content_type="application/json",
            status=400,
        ),
    )
    aresponses.add(
        host,
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({"error": "invalid_request", "msg": "bad parameter"}),
            content_type="application/json",
            status=400,
        ),
    )
    aresponses.add(
        host,
        "/auth/oauth/token",
        "post",
        aresponses.Response(
            text=json.dumps({"error": "invalid_grant"}),
            content_type="application/json",
            headers={"Retry-After": "15"},
            status=429,
        ),
    )
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"error": "invalid_grant"}),
            content_type="application/json",
            status=400,
        ),
    )

    token = Token(
        app_id="1",
        username="u",
        password="p",
        access_token="at",
        uid="uid",
        refresh_token="expired-rt",
    )
    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)

        with pytest.raises(InvalidAuthError):
            await api.refresh_token(token)

        with pytest.raises(RequestError) as exc_400:
            await api.refresh_token(token)
        assert not isinstance(exc_400.value, InvalidAuthError)
        assert exc_400.value.status == 400

        with pytest.raises(RequestError) as exc_429:
            await api.refresh_token(token)
        assert not isinstance(exc_429.value, InvalidAuthError)
        assert exc_429.value.status == 429
        assert exc_429.value.retry_after == 15.0

        # Non-refresh endpoints keep HTTP 400 invalid_grant as RequestError.
        with pytest.raises(RequestError) as exc_other_400:
            await api.get_device_list()
        assert not isinstance(exc_other_400.value, InvalidAuthError)
        assert exc_other_400.value.status == 400

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_malformed_error_codes_fall_through_to_request_error(
    aresponses: ResponsesMockServer,
) -> None:
    """Unhashable list/dict code values in 4xx payloads do not raise TypeError."""
    host = API_HOST.removeprefix("https://")
    for payload in ({"code": []}, {"code": {"nested": 9006}}, {"code": True}):
        aresponses.add(
            host,
            "/app/device/getBindList",
            "get",
            aresponses.Response(
                text=json.dumps(payload),
                content_type="application/json",
                status=400,
            ),
        )

    async with aiohttp.ClientSession() as session:
        api = VaillantApiClient(session=session)
        for _ in range(3):
            with pytest.raises(RequestError) as exc_info:
                await api.get_device_list()
            assert not isinstance(exc_info.value, InvalidAuthError)
            assert exc_info.value.status == 400

    aresponses.assert_plan_strictly_followed()


@pytest.mark.asyncio
async def test_api_session_ownership_and_cleanup(
    aresponses: ResponsesMockServer,
) -> None:
    """Default client closes its owned session idempotently; injected sessions stay open."""
    # Closing before the first request closes the internally created session idempotently.
    api_unused = VaillantApiClient()
    assert api_unused._owns_session is True
    assert api_unused._session.closed is False
    await api_unused.close()
    assert api_unused._session.closed is True
    await api_unused.close()  # idempotent
    assert api_unused._session.closed is True

    # Async context manager closes the owned session after requests.
    host = API_HOST.removeprefix("https://")
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": []}),
            content_type="application/json",
            status=200,
        ),
    )
    async with VaillantApiClient() as api_owned:
        assert await api_owned.get_device_list() == []
        assert api_owned._session.closed is False
    assert api_owned._session.closed is True

    # Injected session is never closed by client.close() or async context exit.
    aresponses.add(
        host,
        "/app/device/getBindList",
        "get",
        aresponses.Response(
            text=json.dumps({"code": 200, "data": []}),
            content_type="application/json",
            status=200,
        ),
    )
    async with aiohttp.ClientSession() as injected_session:
        async with VaillantApiClient(session=injected_session) as api_borrowed:
            assert api_borrowed._owns_session is False
            assert await api_borrowed.get_device_list() == []
        await api_borrowed.close()
        assert injected_session.closed is False

    aresponses.assert_plan_strictly_followed()






