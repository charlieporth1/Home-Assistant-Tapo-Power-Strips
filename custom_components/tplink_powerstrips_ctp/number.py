"""Number platform for TP-Link Tapo & Kasa Power Strips (Auto-off timer, thresholds, etc.)."""

from __future__ import annotations

from kasa import Device, Feature

from homeassistant.components.number import NumberEntity, NumberMode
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

NUMBER_ICONS: dict[str, str] = {
    "auto_off_minutes": "mdi:timer-cog-outline",
    "power_protection_threshold": "mdi:flash-alert-outline",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up number entities for a TP-Link power strip and its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[NumberEntity] = []

    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.Number:
            entities.append(TPLinkFeatureNumber(coordinator, device, feat_id))

    for idx, child in enumerate(device.children):
        child_is_light = is_light_child(child)
        for feat_id, feature in child.features.items():
            if feature.type != Feature.Type.Number:
                continue
            # Brightness on light children is already handled by the LightEntity
            if child_is_light and feat_id == "brightness":
                continue
            entities.append(
                TPLinkFeatureNumber(coordinator, child, feat_id, child_index=idx)
            )

    async_add_entities(entities)


class TPLinkFeatureNumber(TPLinkStripBaseEntity, NumberEntity):
    """Number entity backed by a native python-kasa Number Feature."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native feature number."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_number_{feature_id}"
        self._attr_name = feature.name
        self._attr_entity_category = feature_entity_category(feature)
        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)
        self._attr_native_min_value = float(feature.minimum_value)
        self._attr_native_max_value = float(feature.maximum_value)
        self._attr_native_step = 1.0
        if feature.unit:
            self._attr_native_unit_of_measurement = str(feature.unit)
        if feature_id in NUMBER_ICONS:
            self._attr_icon = NUMBER_ICONS[feature_id]

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    @property
    def native_value(self) -> float | None:
        """Return current numeric value of the native feature."""
        feat = self._feature
        if feat is None or feat.value is None:
            return None
        return float(feat.value)

    async def async_set_native_value(self, value: float) -> None:
        """Set the numeric value on the TP-Link device."""
        feat = self._feature
        if feat is not None:
            await self.coordinator.async_execute(lambda: feat.set_value(int(round(value))))
