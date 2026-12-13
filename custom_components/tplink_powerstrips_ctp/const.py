"""Constants and model registry for TP-Link Tapo & Kasa Power Strips (CTP)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

DOMAIN: Final = "tplink_powerstrips_ctp"
MANUFACTURER: Final = "TP-Link"

# Config entry keys
CONF_HOST: Final = "host"
CONF_USERNAME: Final = "username"
CONF_PASSWORD: Final = "password"
CONF_CREDENTIALS_HASH: Final = "credentials_hash"
CONF_CONNECTION_PARAMETERS: Final = "connection_parameters"
CONF_ALIAS: Final = "alias"
CONF_MODEL: Final = "model"
CONF_MAC: Final = "mac"
CONF_BROADCAST_TARGET: Final = "broadcast_target"

# Options keys
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_POWER_CYCLE_DELAY: Final = "power_cycle_delay"
CONF_INCLUDE_DIAGNOSTICS: Final = "include_diagnostics"

# Defaults
DEFAULT_SCAN_INTERVAL: Final = 15
MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 300
DEFAULT_POWER_CYCLE_DELAY: Final = 5
DEFAULT_DISCOVERY_TIMEOUT: Final = 5
DEFAULT_BROADCAST_TARGET: Final = "255.255.255.255"

# Service names
SERVICE_POWER_CYCLE_OUTLET: Final = "power_cycle_outlet"
SERVICE_ALL_OUTLETS_ON: Final = "all_outlets_on"
SERVICE_ALL_OUTLETS_OFF: Final = "all_outlets_off"
SERVICE_SET_OUTLET_ALIAS: Final = "set_outlet_alias"
SERVICE_SYNC_TIME: Final = "sync_time"
SERVICE_SCAN_NETWORK: Final = "scan_network"

# Service attribute keys
ATTR_DELAY: Final = "delay"
ATTR_STAGGER_SECONDS: Final = "stagger_seconds"
ATTR_OUTLET_INDEX: Final = "outlet_index"
ATTR_ALIAS: Final = "alias"
ATTR_TARGET: Final = "target"
ATTR_TIMEOUT: Final = "timeout"

# Platforms supported by this integration
PLATFORMS: Final[list[str]] = [
    "switch",
    "sensor",
    "binary_sensor",
    "light",
    "number",
    "select",
    "button",
]


@dataclass(frozen=True, slots=True)
class StripModelInfo:
    """Metadata describing a known TP-Link Kasa or Tapo power strip model."""

    model: str
    brand: str
    description: str
    outlets: int
    has_energy_monitoring: bool = False
    has_night_light: bool = False
    has_usb: bool = False
    outdoor: bool = False


# Comprehensive registry of known TP-Link Kasa & Tapo power strips and multi-outlet devices.
# Note: The integration also dynamically recognizes ANY device reporting DeviceType.Strip
# or exposing child sockets, so future/regional variants work automatically.
KNOWN_STRIP_MODELS: Final[dict[str, StripModelInfo]] = {
    # --- Kasa Smart Power Strips & Multi-Outlet Plugs ---
    "HS300": StripModelInfo(
        model="HS300",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Power Strip, 6-Outlet with Energy Monitoring",
        outlets=6,
        has_energy_monitoring=True,
        has_usb=True,
    ),
    "KP303": StripModelInfo(
        model="KP303",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Power Strip, 3-Outlet",
        outlets=3,
        has_usb=True,
    ),
    "KP400": StripModelInfo(
        model="KP400",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Outdoor Plug, 2-Outlet",
        outlets=2,
        outdoor=True,
    ),
    "EP40": StripModelInfo(
        model="EP40",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Outdoor Plug, 2-Outlet",
        outlets=2,
        outdoor=True,
    ),
    "EP40A": StripModelInfo(
        model="EP40A",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Outdoor Plug, 2-Outlet (HomeKit)",
        outlets=2,
        outdoor=True,
    ),
    "EP40M": StripModelInfo(
        model="EP40M",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Outdoor Plug, 2-Outlet (Matter)",
        outlets=2,
        outdoor=True,
    ),
    "KP200": StripModelInfo(
        model="KP200",
        brand="Kasa",
        description="Kasa Smart Wi-Fi In-Wall Outlet, 2-Outlet",
        outlets=2,
    ),
    "HS107": StripModelInfo(
        model="HS107",
        brand="Kasa",
        description="Kasa Smart Wi-Fi Plug, 2-Outlet",
        outlets=2,
    ),
    # --- Tapo Smart Power Strips & Multi-Outlet Plugs ---
    "P300": StripModelInfo(
        model="P300",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Power Strip, 3-Outlet",
        outlets=3,
        has_usb=True,
    ),
    "P304": StripModelInfo(
        model="P304",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Power Strip, 4-Outlet",
        outlets=4,
    ),
    "P304M": StripModelInfo(
        model="P304M",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Power Strip, 4-Outlet (Matter + Energy Monitoring)",
        outlets=4,
        has_energy_monitoring=True,
    ),
    "P306": StripModelInfo(
        model="P306",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Outlet Extender, 3-Outlet + USB + Night Light",
        outlets=4,
        has_night_light=True,
        has_usb=True,
    ),
    "P316": StripModelInfo(
        model="P316",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Power Strip, 6-Outlet",
        outlets=6,
        has_usb=True,
    ),
    "P316M": StripModelInfo(
        model="P316M",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Power Strip, 6-Outlet (Matter + Energy Monitoring)",
        outlets=6,
        has_energy_monitoring=True,
        has_usb=True,
    ),
    "P400M": StripModelInfo(
        model="P400M",
        brand="Tapo",
        description="Tapo Smart Wi-Fi Outdoor Plug, 2-Outlet (Matter)",
        outlets=2,
        outdoor=True,
    ),
    "P210M": StripModelInfo(
        model="P210M",
        brand="Tapo",
        description="Tapo Smart Wi-Fi In-Wall Outlet, 2-Outlet (Matter)",
        outlets=2,
    ),
}


def get_strip_model_info(model: str | None) -> StripModelInfo | None:
    """Return known StripModelInfo for a model string (handles regional suffixes like 'HS300(US)')."""
    if not model:
        return None
    base = model.split("(")[0].strip().upper()
    return KNOWN_STRIP_MODELS.get(base)


def get_brand_for_model(model: str | None, device_family: str | None = None) -> str:
    """Determine whether a strip is Tapo or Kasa."""
    info = get_strip_model_info(model)
    if info:
        return info.brand
    if device_family and "TAPO" in device_family.upper():
        return "Tapo"
    if model and model.strip().upper().startswith("P3"):
        return "Tapo"
    if model and model.strip().upper().startswith("P4"):
        return "Tapo"
    if model and model.strip().upper().startswith("P2"):
        return "Tapo"
    return "Kasa"
