"""Sensor platform for TP-Link Tapo & Kasa Power Strips (Power, Energy, Diagnostics)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from kasa import Device, Feature

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import (
    TPLinkPowerStripCoordinator,
    TPLinkStripConfigEntry,
    format_child_name,
)
from .entity import (
    TPLinkStripBaseEntity,
    feature_enabled_default,
    feature_entity_category,
)

# Map python-kasa sensor feature IDs to Home Assistant device class, state class, unit, and icon
FEATURE_SENSOR_METADATA: dict[
    str, tuple[SensorDeviceClass | None, SensorStateClass | None, str | None, str | None]
] = {
    "current_consumption": (
        SensorDeviceClass.POWER,
        SensorStateClass.MEASUREMENT,
        UnitOfPower.WATT,
        "mdi:flash",
    ),
    "voltage": (
        SensorDeviceClass.VOLTAGE,
        SensorStateClass.MEASUREMENT,
        UnitOfElectricPotential.VOLT,
        "mdi:sine-wave",
    ),
    "current": (
        SensorDeviceClass.CURRENT,
        SensorStateClass.MEASUREMENT,
        UnitOfElectricCurrent.AMPERE,
        "mdi:current-ac",
    ),
    "consumption_today": (
        SensorDeviceClass.ENERGY,
        SensorStateClass.TOTAL_INCREASING,
        UnitOfEnergy.KILO_WATT_HOUR,
        "mdi:lightning-bolt-circle",
    ),
    "consumption_this_month": (
        SensorDeviceClass.ENERGY,
        SensorStateClass.TOTAL_INCREASING,
        UnitOfEnergy.KILO_WATT_HOUR,
        "mdi:calendar-month",
    ),
    "consumption_total": (
        SensorDeviceClass.ENERGY,
        SensorStateClass.TOTAL_INCREASING,
        UnitOfEnergy.KILO_WATT_HOUR,
        "mdi:counter",
    ),
    "rssi": (
        SensorDeviceClass.SIGNAL_STRENGTH,
        SensorStateClass.MEASUREMENT,
        SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        "mdi:wifi",
    ),
    "signal_level": (
        None,
        SensorStateClass.MEASUREMENT,
        None,
        "mdi:wifi-strength-3",
    ),
    "on_since": (
        SensorDeviceClass.TIMESTAMP,
        None,
        None,
        "mdi:clock-start",
    ),
    "device_time": (
        SensorDeviceClass.TIMESTAMP,
        None,
        None,
        "mdi:clock-outline",
    ),
    "auto_off_at": (
        SensorDeviceClass.TIMESTAMP,
        None,
        None,
        "mdi:timer-off",
    ),
    "ssid": (None, None, None, "mdi:wifi-settings"),
    "current_firmware_version": (None, None, None, "mdi:chip"),
    "available_firmware_version": (None, None, None, "mdi:package-up"),
    "homekit_setup_code": (None, None, None, "mdi:home-assistant"),
    "matter_setup_code": (None, None, None, "mdi:qrcode"),
}

ENERGY_SENSOR_IDS = {
    "current_consumption",
    "voltage",
    "current",
    "consumption_today",
    "consumption_this_month",
    "consumption_total",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities for a TP-Link power strip and its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[SensorEntity] = []

    # 1. Active outlets count sensor on parent strip
    if coordinator.outlet_children:
        entities.append(TPLinkActiveOutletsSensor(coordinator))

    # 2. If parent lacks native current_consumption but children have it, add aggregate power sensor
    has_parent_power = "current_consumption" in device.features
    has_child_power = any(
        "current_consumption" in ch.features for ch in coordinator.outlet_children
    )
    if not has_parent_power and has_child_power:
        entities.append(TPLinkAggregatePowerSensor(coordinator))

    # 3. All native Sensor features on parent strip
    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.Sensor:
            entities.append(TPLinkFeatureSensor(coordinator, device, feat_id))

    # 4. All native Sensor features on each child outlet / light
    for idx, child in enumerate(device.children):
        for feat_id, feature in child.features.items():
            if feature.type == Feature.Type.Sensor:
                entities.append(
                    TPLinkFeatureSensor(coordinator, child, feat_id, child_index=idx)
                )

    async_add_entities(entities)


class TPLinkActiveOutletsSensor(TPLinkStripBaseEntity, SensorEntity):
    """Sensor reporting how many relay outlets on the strip are currently ON."""

    _attr_name = "Active Outlets"
    _attr_icon = "mdi:power-plug"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: TPLinkPowerStripCoordinator) -> None:
        """Initialize the active outlets sensor."""
        super().__init__(coordinator, coordinator.device)
        self._attr_unique_id = f"{self.device_uid_prefix}_active_outlets"

    @property
    def native_value(self) -> int:
        """Return count of currently powered-on relay outlets."""
        return self.coordinator.active_outlets_count

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List each outlet's name and on/off status."""
        outlets = self.coordinator.outlet_children
        return {
            "total_outlets": len(outlets),
            "outlets": {
                format_child_name(ch, idx): bool(ch.is_on)
                for idx, ch in enumerate(outlets)
            },
        }


class TPLinkAggregatePowerSensor(TPLinkStripBaseEntity, SensorEntity):
    """Aggregated power sensor summed from child outlets when parent has no meter."""

    _attr_name = "Total Current Consumption"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_icon = "mdi:flash"

    def __init__(self, coordinator: TPLinkPowerStripCoordinator) -> None:
        """Initialize the aggregate power sensor."""
        super().__init__(coordinator, coordinator.device)
        self._attr_unique_id = f"{self.device_uid_prefix}_aggregate_power"

    @property
    def native_value(self) -> float | None:
        """Return summed power draw in Watts across all metered outlets."""
        return self.coordinator.aggregate_power_w


class TPLinkFeatureSensor(TPLinkStripBaseEntity, SensorEntity):
    """Sensor entity backed by a native python-kasa Sensor Feature."""

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native feature sensor."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_sensor_{feature_id}"
        self._attr_name = feature.name

        meta = FEATURE_SENSOR_METADATA.get(feature_id)
        if meta is not None:
            dev_class, state_class, unit, icon = meta
            self._attr_device_class = dev_class
            self._attr_state_class = state_class
            self._attr_native_unit_of_measurement = unit
            self._attr_icon = icon
        elif feature.unit:
            self._attr_native_unit_of_measurement = str(feature.unit)

        # Energy/power sensors should always be primary (not tucked away in Diagnostic)
        if feature_id in ENERGY_SENSOR_IDS:
            self._attr_entity_category = None
        else:
            self._attr_entity_category = feature_entity_category(feature)

        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)

        if feature_id in ("current_consumption", "voltage", "current"):
            self._attr_suggested_display_precision = 2
        elif feature_id in ("consumption_today", "consumption_this_month", "consumption_total"):
            self._attr_suggested_display_precision = 3

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    @property
    def native_value(self) -> Any:
        """Return the native value formatted for Home Assistant."""
        feat = self._feature
        if feat is None or feat.value is None:
            return None
        val = feat.value
        if self.device_class == SensorDeviceClass.TIMESTAMP:
            if isinstance(val, datetime):
                if val.tzinfo is None:
                    return val.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
                return val
            return None
        if isinstance(val, float):
            return round(val, 4)
        return val
