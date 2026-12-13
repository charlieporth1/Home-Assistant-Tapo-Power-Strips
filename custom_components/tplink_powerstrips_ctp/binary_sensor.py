"""Binary sensor platform for TP-Link Tapo & Kasa Power Strips."""

from __future__ import annotations

from kasa import Device, Feature

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TPLinkPowerStripCoordinator, TPLinkStripConfigEntry
from .entity import (
    TPLinkStripBaseEntity,
    feature_enabled_default,
    feature_entity_category,
)

BINARY_SENSOR_DEVICE_CLASSES: dict[str, BinarySensorDeviceClass] = {
    "overheated": BinarySensorDeviceClass.HEAT,
    "overloaded": BinarySensorDeviceClass.PROBLEM,
    "cloud_connection": BinarySensorDeviceClass.CONNECTIVITY,
    "update_available": BinarySensorDeviceClass.UPDATE,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor entities for a TP-Link power strip and its outlets."""
    coordinator = entry.runtime_data
    device = coordinator.device
    entities: list[BinarySensorEntity] = []

    for feat_id, feature in device.features.items():
        if feature.type == Feature.Type.BinarySensor:
            entities.append(TPLinkFeatureBinarySensor(coordinator, device, feat_id))

    for idx, child in enumerate(device.children):
        for feat_id, feature in child.features.items():
            if feature.type == Feature.Type.BinarySensor:
                entities.append(
                    TPLinkFeatureBinarySensor(
                        coordinator, child, feat_id, child_index=idx
                    )
                )

    async_add_entities(entities)


class TPLinkFeatureBinarySensor(TPLinkStripBaseEntity, BinarySensorEntity):
    """Binary sensor backed by a native python-kasa BinarySensor Feature."""

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        feature_id: str,
        child_index: int | None = None,
    ) -> None:
        """Initialize the native feature binary sensor."""
        super().__init__(coordinator, target_device, child_index=child_index)
        self._feature_id = feature_id
        feature = target_device.features[feature_id]
        self._attr_unique_id = f"{self.device_uid_prefix}_binary_{feature_id}"
        self._attr_name = feature.name
        self._attr_device_class = BINARY_SENSOR_DEVICE_CLASSES.get(feature_id)
        # Keep safety binary sensors (overheated / overloaded) primary
        if feature_id in ("overheated", "overloaded"):
            self._attr_entity_category = None
        else:
            self._attr_entity_category = feature_entity_category(feature)
        self._attr_entity_registry_enabled_default = feature_enabled_default(feature)

    @property
    def _feature(self) -> Feature | None:
        return self.target_device.features.get(self._feature_id)

    @property
    def is_on(self) -> bool | None:
        """Return the boolean state of the native binary sensor."""
        feat = self._feature
        if feat is None or feat.value is None:
            return None
        return bool(feat.value)
