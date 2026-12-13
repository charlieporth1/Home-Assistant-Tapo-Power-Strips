"""Switch platform for TP-Link Tapo & Kasa Power Strips."""

from __future__ import annotations

from typing import Any

from kasa import Device, Feature

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import (
    TPLinkPowerStripCoordinator,
    TPLinkStripConfigEntry,
    format_child_name,
    is_light_child,
)
from .entity import (
    TPLinkStripBaseEntity,
    feature_enabled_default,
    feature_entity_category,
)

# Feature IDs handled by dedicated entities (avoid duplicates)
SKIP_SWITCH_FEATURES = {"state"}

SWITCH_ICONS: dict[str, str] = {
    "led": "mdi:led-on",
    "auto_off_enabled": "mdi:timer-off-outline",
    "auto_update_enabled": "mdi:update",
    "child_lock": "mdi:lock-outline",
    "power_protection_enabled": "mdi:shield-alert-outline",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up switch entities for a TP-Link power strip and all its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[SwitchEntity] = []

    # 1. Master all-outlets switch on parent strip
    entities.append(TPLinkStripMasterSwitch(coordinator))

    # 2. Native switch features on parent strip (e.g., LED, auto_update_enabled)
    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.Switch and feat_id not in SKIP_SWITCH_FEATURES:
            entities.append(TPLinkFeatureSwitch(coordinator, device, feat_id))

    # 3. Individual outlet switches + per-outlet native switch features (e.g., auto_off_enabled)
    for idx, child in enumerate(device.children):
        if not is_light_child(child):
            entities.append(TPLinkOutletSwitch(coordinator, child, idx))
        for feat_id, feature in child.features.items():
            if feature.type == Feature.Type.Switch and feat_id not in SKIP_SWITCH_FEATURES:
                entities.append(
                    TPLinkFeatureSwitch(coordinator, child, feat_id, child_index=idx)
                )

    async_add_entities(entities)


class TPLinkStripMasterSwitch(TPLinkStripBaseEntity, SwitchEntity):
    """Master switch controlling all relay outlets on the power strip."""

    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_icon = "mdi:power-socket-us"
    _attr_name = "All Outlets"

    def __init__(self, coordinator: TPLinkPowerStripCoordinator) -> None:
        """Initialize the master switch."""
        super().__init__(coordinator, coordinator.device)
        self._attr_unique_id = f"{self.device_uid_prefix}_all_outlets"

    @property
    def is_on(self) -> bool:
        """Return True if any relay outlet on the strip is powered on."""
        return self.coordinator.any_outlet_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose summary attributes for the power strip."""
        dev = self.coordinator.device
        return {
            "host": dev.host,
            "model": dev.model,
            "mac": dev.mac,
            "active_outlets": self.coordinator.active_outlets_count,
            "total_outlets": len(self.coordinator.outlet_children),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on all relay outlets on the strip."""
        await self.coordinator.async_set_all_outlets(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off all relay outlets on the strip."""
        await self.coordinator.async_set_all_outlets(False)


class TPLinkOutletSwitch(TPLinkStripBaseEntity, SwitchEntity):
    """Switch entity controlling an individual outlet on a TP-Link power strip."""

    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_name = "Power"

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        child: Device,
        index: int,
    ) -> None:
        """Initialize the individual outlet switch."""
        super().__init__(coordinator, child, child_index=index)
        self._attr_unique_id = f"{self.device_uid_prefix}_power"

    @property
    def is_on(self) -> bool:
        """Return True if this outlet is powered on."""
        return bool(self.target_device.is_on)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose native outlet metadata."""
        child = self.target_device
        attrs: dict[str, Any] = {
            "outlet_index": (self._child_index or 0) + 1,
            "child_device_id": child.device_id,
            "native_alias": format_child_name(child, self._child_index or 0),
        }
        on_since = child.features.get("on_since")
        if on_since is not None and on_since.value is not None:
            attrs["on_since"] = str(on_since.value)
        return attrs

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn this outlet on."""
        child = self.target_device
        await self.coordinator.async_execute(child.turn_on)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn this outlet off."""
        child = self.target_device
        await self.coordinator.async_execute(child.turn_off)


class TPLinkFeatureSwitch(TPLinkStripBaseEntity, SwitchEntity):
    """Generic switch entity backed by a native python-kasa Switch Feature."""

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native feature switch."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_switch_{feature_id}"
        self._attr_name = feature.name
        self._attr_entity_category = feature_entity_category(feature)
        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)
        if feature_id in SWITCH_ICONS:
            self._attr_icon = SWITCH_ICONS[feature_id]

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    @property
    def is_on(self) -> bool | None:
        """Return current boolean value of the native feature."""
        feat = self._feature
        if feat is None or feat.value is None:
            return None
        return bool(feat.value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the native feature."""
        feat = self._feature
        if feat is not None:
            await self.coordinator.async_execute(lambda: feat.set_value(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the native feature."""
        feat = self._feature
        if feat is not None:
            await self.coordinator.async_execute(lambda: feat.set_value(False))
