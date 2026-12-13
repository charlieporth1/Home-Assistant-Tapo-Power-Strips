"""Select platform for TP-Link Tapo & Kasa Power Strips (native Choice features)."""

from __future__ import annotations

from kasa import Device, Feature

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TPLinkPowerStripCoordinator, TPLinkStripConfigEntry
from .entity import (
    TPLinkStripBaseEntity,
    feature_enabled_default,
    feature_entity_category,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up select entities for any native Choice features on the strip or its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[SelectEntity] = []

    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.Choice and feature.choices:
            entities.append(TPLinkFeatureSelect(coordinator, device, feat_id))

    for idx, child in enumerate(device.children):
        for feat_id, feature in child.features.items():
            if feature.type == Feature.Type.Choice and feature.choices:
                entities.append(
                    TPLinkFeatureSelect(coordinator, child, feat_id, child_index=idx)
                )

    async_add_entities(entities)


class TPLinkFeatureSelect(TPLinkStripBaseEntity, SelectEntity):
    """Select entity backed by a native python-kasa Choice Feature."""

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native feature select."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_select_{feature_id}"
        self._attr_name = feature.name
        self._attr_options = list(feature.choices or [])
        self._attr_entity_category = feature_entity_category(feature)
        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    @property
    def current_option(self) -> str | None:
        """Return currently selected option."""
        feat = self._feature
        if feat is None or feat.value is None:
            return None
        return str(feat.value)

    async def async_select_option(self, option: str) -> None:
        """Apply selected option to the TP-Link device."""
        feat = self._feature
        if feat is not None:
            await self.coordinator.async_execute(lambda: feat.set_value(option))
