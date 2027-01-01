"""Module to help store and retrieve credentials"""

from __future__ import annotations
from dataclasses import dataclass, field

import json
import base64

from .const import (
    APP_ID,
    CONF_APP_ID,
    CONF_DID,
    CONF_MAC,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_TOKEN,
    CONF_UID,
    CONF_USERNAME,
)

@dataclass
class User:
    token: Token
    devices: list[Device] = field(default_factory=list)

@dataclass
class Device:
    id: str
    mac: str
    product_key: str
    product_id: int
    product_name: str
    product_verbose_name: str
    is_online: bool
    is_manager: bool
    group_id: int
    sno: str
    create_time: str
    # Not every bound device carries model information: the API returns
    # `"modelInfo": null` for device types it does not describe, e.g. an
    # eloCIRC. Such devices must still be listable.
    model_alias: str = ""
    model: str = ""
    serial_number: str = ""
    services_count: int = 0
    last_offline_time: str = ""
    # Which product family the cloud puts this device in. Observed: 0 for the
    # vSMART thermostat (productId 75), 1 for the familyCONNECT WiFi gateway
    # (productId 81). Unlike `product_key` this is not per-SKU, so consumers
    # can tell the families apart without maintaining a list of product keys.
    platform: int | None = None
    # The gateway carries its serial here and leaves `serial_number` empty;
    # the vSMART does the opposite. Check both.
    device_sn: str = ""
    # Set when the device fronts other appliances, as a gateway does.
    sub_product_key: str = ""
    # The name the user gave this device in the app - "壁挂炉" for a boiler,
    # "威精灵" for a thermostat. Unlike `product_name` it is chosen by the
    # owner, so it is the name they expect to see.
    dev_alias: str = ""
    # Hardware/protocol generation reported by getBindList (e.g. "ngb" for
    # Next-Gen Boilers). Empty on older devices that do not report one.
    generation: str = ""
    # Capability flags reported by getBindList (e.g. "soaping_mode", "zcw",
    # "rapid_heating", "leaving_mode", "legionella", "ch_timing", "dhw_timing").
    capability: list[str] = field(default_factory=list)
    # QWeather / home location identifier from the parent home in getBindList.
    location_id: str = ""

    def has_capability(self, capability: str) -> bool:
        """Return True if this device advertises the given capability flag."""
        return capability in self.capability

@dataclass
class Token:
    app_id: str
    username: str
    password: str
    access_token: str = ""
    uid: str = ""
    refresh_token: str = ""

    def serialize(self) -> str:
        """Serialize token object into a JSON string."""

        payload = {
            f"{CONF_APP_ID}": self.app_id,
            f"{CONF_USERNAME}": self.username,
            f"{CONF_PASSWORD}": self.password,
            f"{CONF_TOKEN}": self.access_token,
            f"{CONF_UID}": self.uid,
        }
        if self.refresh_token:
            payload[f"{CONF_REFRESH_TOKEN}"] = self.refresh_token
        s = json.dumps(payload)
        return base64.b64encode(s.encode("ascii")).decode("ascii")

    @classmethod
    def deserialize(cls, token: str) -> Token:
        """Deserialize JSON string into a token object."""

        data = json.loads(base64.b64decode(token.encode("ascii")))
        return Token(
            app_id=data[CONF_APP_ID],
            username=data[CONF_USERNAME],
            password=data[CONF_PASSWORD],
            access_token=data[CONF_TOKEN],
            uid=data[CONF_UID],
            refresh_token=data.get(CONF_REFRESH_TOKEN, ""),
        )

    @classmethod
    def equals(cls, token1: Token, token2: Token) -> bool:
        """Compare if two tokens equals"""
        return (
            token1.app_id == token2.app_id
            and token1.username == token2.username
            and token1.password == token2.password
            and token1.access_token == token2.access_token
            and token1.uid == token2.uid
            and token1.refresh_token == token2.refresh_token
        )
