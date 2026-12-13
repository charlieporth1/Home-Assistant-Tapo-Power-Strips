"""DataUpdateCoordinator and device helpers for TP-Link Tapo & Kasa Power Strips."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any, TypeAlias

from kasa import (
    AuthenticationError,
    Credentials,
    Device,
    DeviceConfig,
    DeviceConnectionParameters,
    DeviceType,
    KasaException,
    Module,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALIAS,
    CONF_CONNECTION_PARAMETERS,
    CONF_CREDENTIALS_HASH,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_POWER_CYCLE_DELAY,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_POWER_CYCLE_DELAY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    get_brand_for_model,
    get_strip_model_info,
)

_LOGGER = logging.getLogger(__name__)

TPLinkStripConfigEntry: TypeAlias = ConfigEntry["TPLinkPowerStripCoordinator"]


def is_power_strip(device: Device) -> bool:
    """Return True if the discovered/connected TP-Link device is a power strip or multi-outlet."""
    if device.device_type == DeviceType.Strip:
        return True
    if device.children:
        return True
    if get_strip_model_info(device.model) is not None:
        return True
    return False


def is_light_child(child: Device) -> bool:
    """Return True if a strip child is a built-in light (e.g., Tapo P306 night light)."""
    if child.device_type == DeviceType.Bulb:
        return True
    if Module.Light in child.modules or "Light" in child.modules:
        return True
    return False


def normalize_mac(mac: str | None) -> str:
    """Normalize a MAC address to lowercase hex without separators."""
    if not mac:
        return ""
    return mac.replace(":", "").replace("-", "").lower()


def format_strip_name(device: Device, custom_alias: str | None = None) -> str:
    """Return a clean human-friendly name for a power strip, handling Tapo alias=None."""
    if custom_alias and custom_alias.strip():
        return custom_alias.strip()
    if device.alias and str(device.alias).strip() and str(device.alias).strip().lower() != "none":
        return str(device.alias).strip()
    brand = get_brand_for_model(device.model)
    model = device.model or "Power Strip"
    mac_suffix = normalize_mac(device.mac)[-4:].upper()
    if mac_suffix:
        return f"{brand} {model} ({mac_suffix})"
    return f"{brand} {model}"


def format_child_name(child: Device, index: int) -> str:
    """Return a clean human-friendly name for a child outlet or night light."""
    if child.alias and str(child.alias).strip() and str(child.alias).strip().lower() != "none":
        return str(child.alias).strip()
    if is_light_child(child):
        return "Night Light"
    return f"Outlet {index + 1}"


def build_device_config(data: dict[str, Any]) -> DeviceConfig:
    """Build a python-kasa DeviceConfig from config entry data."""
    host: str = data[CONF_HOST]
    username: str | None = data.get(CONF_USERNAME)
    password: str | None = data.get(CONF_PASSWORD)
    credentials_hash: str | None = data.get(CONF_CREDENTIALS_HASH)
    raw_conn_params: dict[str, Any] | None = data.get(CONF_CONNECTION_PARAMETERS)

    credentials: Credentials | None = None
    if username and password:
        credentials = Credentials(username=username, password=password)

    conn_params: DeviceConnectionParameters | None = None
    if raw_conn_params:
        try:
            conn_params = DeviceConnectionParameters.from_dict(raw_conn_params)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Ignoring invalid connection_parameters for %s: %s", host, err)

    kwargs: dict[str, Any] = {
        "host": host,
        "timeout": 10,
    }
    if credentials is not None:
        kwargs["credentials"] = credentials
    elif credentials_hash:
        kwargs["credentials_hash"] = credentials_hash
    if conn_params is not None:
        kwargs["connection_type"] = conn_params

    return DeviceConfig(**kwargs)


class TPLinkPowerStripCoordinator(DataUpdateCoordinator[Device]):
    """Coordinator managing local polling & control of a TP-Link Kasa/Tapo power strip."""

    config_entry: TPLinkStripConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: TPLinkStripConfigEntry,
        device: Device,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        self.device = device
        self._io_lock = asyncio.Lock()
        self._strip_name = format_strip_name(device, entry.data.get(CONF_ALIAS))

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{self._strip_name}",
            update_interval=timedelta(seconds=scan_interval),
        )

    @property
    def strip_name(self) -> str:
        """Return the friendly name of the strip."""
        return self._strip_name

    @property
    def power_cycle_delay(self) -> int:
        """Return the configured default power-cycle delay in seconds."""
        return int(
            self.config_entry.options.get(
                CONF_POWER_CYCLE_DELAY, DEFAULT_POWER_CYCLE_DELAY
            )
        )

    @property
    def outlet_children(self) -> list[Device]:
        """Return all child devices that are relay outlets (excluding built-in lights)."""
        return [child for child in self.device.children if not is_light_child(child)]

    @property
    def light_children(self) -> list[Device]:
        """Return all child devices that are built-in lights (e.g. Tapo P306 night light)."""
        return [child for child in self.device.children if is_light_child(child)]

    @property
    def active_outlets_count(self) -> int:
        """Return how many relay outlets are currently powered on."""
        return sum(1 for child in self.outlet_children if child.is_on)

    @property
    def any_outlet_on(self) -> bool:
        """Return True if at least one relay outlet is currently powered on."""
        if self.outlet_children:
            return any(child.is_on for child in self.outlet_children)
        return bool(self.device.is_on)

    @property
    def aggregate_power_w(self) -> float | None:
        """Return total strip power in Watts (parent reading or sum of outlets)."""
        parent_feat = self.device.features.get("current_consumption")
        if parent_feat is not None and parent_feat.value is not None:
            return round(float(parent_feat.value), 3)

        child_readings: list[float] = []
        for child in self.outlet_children:
            feat = child.features.get("current_consumption")
            if feat is not None and feat.value is not None:
                child_readings.append(float(feat.value))
        if child_readings:
            return round(sum(child_readings), 3)
        return None

    async def _async_update_data(self) -> Device:
        """Fetch latest state from the power strip over the local network."""
        async with self._io_lock:
            try:
                await self.device.update()
            except AuthenticationError as err:
                raise ConfigEntryAuthFailed(
                    f"Authentication failed for {self.device.host}: {err}"
                ) from err
            except KasaException as err:
                raise UpdateFailed(
                    f"Error communicating with {self.device.host}: {err}"
                ) from err
            except Exception as err:  # noqa: BLE001
                raise UpdateFailed(
                    f"Unexpected error updating {self.device.host}: {err}"
                ) from err
            return self.device

    async def async_execute(self, coro_factory: Any) -> Any:
        """Run a device command under the I/O lock and refresh coordinator state."""
        async with self._io_lock:
            try:
                result = await coro_factory()
                await self.device.update()
            except AuthenticationError as err:
                raise ConfigEntryAuthFailed(
                    f"Authentication failed for {self.device.host}: {err}"
                ) from err
            except KasaException as err:
                raise HomeAssistantError(
                    f"Command failed on {self.device.host}: {err}"
                ) from err
        self.async_set_updated_data(self.device)
        return result

    async def async_set_all_outlets(
        self, turn_on: bool, stagger_seconds: float = 0.0
    ) -> None:
        """Turn all relay outlets on or off, optionally staggered to prevent inrush spikes."""
        outlets = self.outlet_children
        if not outlets:
            await self.async_execute(
                self.device.turn_on if turn_on else self.device.turn_off
            )
            return

        async with self._io_lock:
            try:
                for idx, child in enumerate(outlets):
                    if turn_on:
                        await child.turn_on()
                    else:
                        await child.turn_off()
                    if stagger_seconds > 0 and idx < len(outlets) - 1:
                        await asyncio.sleep(stagger_seconds)
                await self.device.update()
            except AuthenticationError as err:
                raise ConfigEntryAuthFailed(
                    f"Authentication failed for {self.device.host}: {err}"
                ) from err
            except KasaException as err:
                raise HomeAssistantError(
                    f"Failed to toggle all outlets on {self.device.host}: {err}"
                ) from err
        self.async_set_updated_data(self.device)

    async def async_power_cycle_child(
        self, child: Device, delay: int | None = None
    ) -> None:
        """Turn an outlet off, wait `delay` seconds, then turn it back on."""
        wait_secs = delay if delay is not None else self.power_cycle_delay
        async with self._io_lock:
            try:
                await child.turn_off()
                await self.device.update()
            except KasaException as err:
                raise HomeAssistantError(
                    f"Failed turning off outlet {child.alias or child.device_id}: {err}"
                ) from err
        self.async_set_updated_data(self.device)

        if wait_secs > 0:
            await asyncio.sleep(wait_secs)

        async with self._io_lock:
            try:
                await child.turn_on()
                await self.device.update()
            except KasaException as err:
                raise HomeAssistantError(
                    f"Failed turning on outlet {child.alias or child.device_id}: {err}"
                ) from err
        self.async_set_updated_data(self.device)

    async def async_set_child_alias(self, child: Device, alias: str) -> None:
        """Rename a child outlet directly on the TP-Link hardware."""
        await self.async_execute(lambda: child.set_alias(alias))

    async def async_sync_time(self) -> None:
        """Synchronize the strip's internal clock with Home Assistant's local time."""
        time_mod = self.device.modules.get(Module.Time) or self.device.modules.get("Time")
        if time_mod is None or not hasattr(time_mod, "set_time"):
            raise HomeAssistantError(
                f"{self.strip_name} does not support setting device time"
            )
        now: datetime = dt_util.now()
        await self.async_execute(lambda: time_mod.set_time(now))

    async def async_shutdown(self) -> None:
        """Disconnect cleanly from the TP-Link device."""
        await super().async_shutdown()
        try:
            await self.device.disconnect()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Error disconnecting %s: %s", self.device.host, err)
