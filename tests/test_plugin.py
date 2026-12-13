"""Unit tests for TP-Link Tapo & Kasa Power Strips (CTP)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock

import pytest

from custom_components.tplink_powerstrips_ctp.const import (
    KNOWN_STRIP_MODELS,
    get_brand_for_model,
    get_strip_model_info,
)
from custom_components.tplink_powerstrips_ctp.coordinator import (
    format_child_name,
    format_strip_name,
    is_light_child,
    is_power_strip,
    normalize_mac,
)


def test_known_strip_models_registry() -> None:
    """Verify major Kasa and Tapo power strips are registered."""
    for model in ("HS300", "KP303", "KP400", "EP40", "P300", "P304M", "P306", "P316M", "P400M"):
        info = get_strip_model_info(model)
        assert info is not None, f"{model} missing from registry"
        assert info.outlets >= 2

    # Regional suffix handling
    hs300_us = get_strip_model_info("HS300(US)")
    assert hs300_us is not None
    assert hs300_us.brand == "Kasa"
    assert hs300_us.has_energy_monitoring is True

    p306 = get_strip_model_info("P306(US)")
    assert p306 is not None
    assert p306.brand == "Tapo"
    assert p306.has_night_light is True


def test_brand_detection() -> None:
    """Verify brand detection for known and unknown future models."""
    assert get_brand_for_model("HS300") == "Kasa"
    assert get_brand_for_model("KP303") == "Kasa"
    assert get_brand_for_model("P306") == "Tapo"
    assert get_brand_for_model("P399M") == "Tapo"
    assert get_brand_for_model("UNKNOWN", "SMART.TAPOPLUG") == "Tapo"
    assert get_brand_for_model("UNKNOWN", "IOT.SMARTPLUGSWITCH") == "Kasa"


def test_normalize_mac() -> None:
    """Verify MAC normalization."""
    assert normalize_mac("B0:A7:B9:C3:2E:3C") == "b0a7b9c32e3c"
    assert normalize_mac("58-D8-12-14-B2-88") == "58d81214b288"
    assert normalize_mac(None) == ""


@dataclass
class _FakeDevice:
    model: str
    device_type: Any
    alias: str | None = None
    mac: str = "58:D8:12:14:B2:88"
    device_id: str = "dev_1"
    children: list[Any] = field(default_factory=list)
    modules: dict[str, Any] = field(default_factory=dict)
    features: dict[str, Any] = field(default_factory=dict)
    is_on: bool = False
    hw_info: dict[str, Any] = field(default_factory=dict)
    host: str = "192.168.14.86"


def test_format_strip_name_handles_tapo_none_alias() -> None:
    """Tapo strips often report alias=None; ensure clean fallback naming."""
    from kasa import DeviceType

    tapo = _FakeDevice(model="P306", device_type=DeviceType.Strip, alias=None)
    assert format_strip_name(tapo) == "Tapo P306 (B288)"
    assert format_strip_name(tapo, custom_alias="Office Strip") == "Office Strip"

    kasa = _FakeDevice(
        model="HS300",
        device_type=DeviceType.Strip,
        alias="Server Rack Strip",
        mac="B0:A7:B9:C3:2E:3C",
    )
    assert format_strip_name(kasa) == "Server Rack Strip"


def test_is_power_strip_and_light_child() -> None:
    """Verify strip recognition and Tapo P306 night light child detection."""
    from kasa import DeviceType

    outlet = _FakeDevice(model="P306", device_type=DeviceType.StripSocket, alias="Desk Lamp")
    night_light = _FakeDevice(
        model="P306",
        device_type=DeviceType.Bulb,
        alias="Night Light",
        modules={"Light": object(), "Brightness": object()},
    )
    strip = _FakeDevice(
        model="P306",
        device_type=DeviceType.Strip,
        children=[outlet, night_light],
    )
    single_plug = _FakeDevice(model="HS103", device_type=DeviceType.Plug, children=[])

    assert is_power_strip(strip) is True
    assert is_power_strip(single_plug) is False
    assert is_light_child(outlet) is False
    assert is_light_child(night_light) is True
    assert format_child_name(outlet, 0) == "Desk Lamp"
    assert format_child_name(_FakeDevice(model="P306", device_type=DeviceType.StripSocket), 2) == "Outlet 3"
    assert format_child_name(_FakeDevice(model="P306", device_type=DeviceType.Bulb), 4) == "Night Light"
