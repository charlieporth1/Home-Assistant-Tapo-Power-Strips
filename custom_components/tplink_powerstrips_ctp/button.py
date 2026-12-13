"""Button platform for TP-Link Tapo & Kasa Power Strips (Power Cycle, Reboot, Firmware, Time)."""

from __future__ import annotations

from kasa import Device, Feature, Module

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import (
    TPLinkPowerStripCoordinator,
    TPLinkStripConfigEntry,
    is_light_child,
)
from .entity import (
    TPLinkStripBaseEntity,
    feature_enabled_default,
    feature_entity_category,
)

ACTION_ICONS: dict[str, str] = {
    "reboot": "mdi:restart",
    "check_latest_firmware": "mdi:cloud-refresh",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up button entities for a TP-Link power strip and its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[ButtonEntity] = []

    # 1. Native Action features on parent strip (e.g., reboot, check_latest_firmware)
    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.Action:
            entities.append(TPLinkFeatureButton(coordinator, device, feat_id))

    # 2. Sync Device Time button if Time module supports set_time
    time_mod = device.modules.get(Module.Time) or device.modules.get("Time")
    if time_mod is not None and hasattr(time_mod, "set_time"):
        entities.append(TPLinkSyncTimeButton(coordinator))

    # 3. Per-outlet Power Cycle button + native child Action features
    for idx, child in enumerate(device.children):
        if not is_light_child(child):
            entities.append(TPLinkOutletPowerCycleButton(coordinator, child, idx))
        for feat_id, feature in child.features.items():
            if feature.type == Feature.Type.Action:
                entities.append(
                    TPLinkFeatureButton(coordinator, child, feat_id, child_index=idx)
                )

    async_add_entities(entities)


class TPLinkFeatureButton(TPLinkStripBaseEntity, ButtonEntity):
    """Button entity backed by a native python-kasa Action Feature."""

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native action button."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_button_{feature_id}"
        self._attr_name = feature.name
        self._attr_entity_category = feature_entity_category(feature)
        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)
        if feature_id == "reboot":
            self._attr_device_class = ButtonDeviceClass.RESTART
        if feature_id in ACTION_ICONS:
            self._attr_icon = ACTION_ICONS[feature_id]

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    async def async_press(self) -> None:
        """Trigger the native action on the TP-Link device."""
        feat = self._feature
        if feat is not None:
            await self.coordinator.async_execute(feat.set_value)


class TPLinkOutletPowerCycleButton(TPLinkStripBaseEntity, ButtonEntity):
    """Button to power-cycle an individual outlet (off -> wait -> on)."""

    _attr_name = "Power Cycle"
    _attr_icon = "mdi:power-cycle"

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        child: Device,
        index: int,
    ) -> None:
        """Initialize the outlet power-cycle button."""
        super().__init__(coordinator, child, child_index=index)
        self._attr_unique_id = f"{self.device_uid_prefix}_power_cycle"

    async def async_press(self) -> None:
        """Power cycle this outlet using the configured delay."""
        await self.coordinator.async_power_cycle_child(self.target_device)


class TPLinkSyncTimeButton(TPLinkStripBaseEntity, ButtonEntity):
    """Button to sync the strip's internal clock with Home Assistant time."""

    _attr_name = "Sync Time"
    _attr_icon = "mdi:clock-sync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: TPLinkPowerStripCoordinator) -> None:
        """Initialize the sync time button."""
        super().__init__(coordinator, coordinator.device)
        self._attr_unique_id = f"{self.device_uid_prefix}_sync_time"

    async def async_press(self) -> None:
        """Sync device clock with HA local time."""
        await self.coordinator.async_sync_time()
