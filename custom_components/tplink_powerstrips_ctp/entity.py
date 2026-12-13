"""Base entity classes for TP-Link Tapo & Kasa Power Strips."""

from __future__ import annotations

from kasa import Device, Feature

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, get_brand_for_model
from .coordinator import (
    TPLinkPowerStripCoordinator,
    format_child_name,
    is_light_child,
    normalize_mac,
)


def feature_entity_category(feature: Feature) -> EntityCategory | None:
    """Map a python-kasa Feature.Category to a Home Assistant EntityCategory."""
    if feature.category == Feature.Category.Config:
        return EntityCategory.CONFIG
    if feature.category in (Feature.Category.Info, Feature.Category.Debug):
        return EntityCategory.DIAGNOSTIC
    return None


def feature_enabled_default(feature: Feature) -> bool:
    """Determine if a feature entity should be enabled by default."""
    # Always enable Primary, Config, and Info features; keep verbose Debug features
    # enabled if they are useful (like rssi/firmware), disable raw IDs/payloads by default.
    if feature.id in ("device_id", "matter_setup_payload"):
        return False
    return True


def build_parent_device_info(coordinator: TPLinkPowerStripCoordinator) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for the parent power strip."""
    dev = coordinator.device
    mac_norm = normalize_mac(dev.mac) or dev.device_id
    brand = get_brand_for_model(dev.model)
    hw_info = dev.hw_info or {}
    return DeviceInfo(
        identifiers={(DOMAIN, f"strip_{mac_norm}")},
        manufacturer=f"{MANUFACTURER} {brand}",
        model=dev.model,
        name=coordinator.strip_name,
        sw_version=hw_info.get("sw_ver"),
        hw_version=hw_info.get("hw_ver"),
        configuration_url=f"http://{dev.host}",
    )


def build_child_device_info(
    coordinator: TPLinkPowerStripCoordinator, child: Device, index: int
) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for an individual outlet or night light child."""
    parent = coordinator.device
    mac_norm = normalize_mac(parent.mac) or parent.device_id
    brand = get_brand_for_model(parent.model)
    child_name = format_child_name(child, index)
    model_suffix = "Night Light" if is_light_child(child) else f"Outlet {index + 1}"
    return DeviceInfo(
        identifiers={(DOMAIN, f"child_{child.device_id}")},
        via_device=(DOMAIN, f"strip_{mac_norm}"),
        manufacturer=f"{MANUFACTURER} {brand}",
        model=f"{parent.model} ({model_suffix})",
        name=f"{coordinator.strip_name} - {child_name}",
    )


class TPLinkStripBaseEntity(CoordinatorEntity[TPLinkPowerStripCoordinator]):
    """Base entity for parent strip or child outlet entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        target_device: Device,
        child_index: int | None = None,
    ) -> None:
        """Initialize the base entity."""
        super().__init__(coordinator)
        self._target_device = target_device
        self._child_index = child_index
        self._is_child = child_index is not None

        if self._is_child and child_index is not None:
            self._attr_device_info = build_child_device_info(
                coordinator, target_device, child_index
            )
        else:
            self._attr_device_info = build_parent_device_info(coordinator)

    @property
    def target_device(self) -> Device:
        """Return the current kasa Device (parent or child) from the coordinator."""
        if not self._is_child:
            return self.coordinator.device
        for child in self.coordinator.device.children:
            if child.device_id == self._target_device.device_id:
                return child
        return self._target_device

    @property
    def device_uid_prefix(self) -> str:
        """Return a stable unique ID prefix for this parent or child device."""
        if self._is_child:
            return f"child_{self._target_device.device_id}"
        mac_norm = normalize_mac(self.coordinator.device.mac) or self.coordinator.device.device_id
        return f"strip_{mac_norm}"
