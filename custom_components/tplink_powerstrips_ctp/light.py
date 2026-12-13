"""Light platform for TP-Link Power Strips with built-in lights (e.g. Tapo P306 Night Light)."""

from __future__ import annotations

from typing import Any

from kasa import Device, Module

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import (
    TPLinkPowerStripCoordinator,
    TPLinkStripConfigEntry,
    is_light_child,
)
from .entity import TPLinkStripBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TPLinkStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up built-in light entities (e.g. Tapo P306 night light)."""
    coordinator = entry.runtime_data
    entities: list[LightEntity] = []

    for idx, child in enumerate(coordinator.device.children):
        if is_light_child(child):
            entities.append(TPLinkStripNightLight(coordinator, child, idx))

    async_add_entities(entities)


class TPLinkStripNightLight(TPLinkStripBaseEntity, LightEntity):
    """Light entity for a built-in dimmable night light on a TP-Link power strip."""

    _attr_name = "Light"

    def __init__(
        self,
        coordinator: TPLinkPowerStripCoordinator,
        child: Device,
        index: int,
    ) -> None:
        """Initialize the strip night light."""
        super().__init__(coordinator, child, child_index=index)
        self._attr_unique_id = f"{self.device_uid_prefix}_light"
        has_brightness = (
            "brightness" in child.features
            or Module.Brightness in child.modules
            or "Brightness" in child.modules
        )
        if has_brightness:
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
            self._attr_color_mode = ColorMode.BRIGHTNESS
        else:
            self._attr_supported_color_modes = {ColorMode.ONOFF}
            self._attr_color_mode = ColorMode.ONOFF

    @property
    def is_on(self) -> bool:
        """Return True if the night light is on."""
        return bool(self.target_device.is_on)

    @property
    def brightness(self) -> int | None:
        """Return brightness scaled to Home Assistant 0-255 range."""
        if self._attr_color_mode != ColorMode.BRIGHTNESS:
            return None
        feat = self.target_device.features.get("brightness")
        if feat is None or feat.value is None:
            return None
        pct = max(0, min(100, int(feat.value)))
        return round(pct * 255 / 100)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the night light, optionally setting brightness."""
        child = self.target_device
        if ATTR_BRIGHTNESS in kwargs and self._attr_color_mode == ColorMode.BRIGHTNESS:
            pct = max(1, min(100, round(int(kwargs[ATTR_BRIGHTNESS]) * 100 / 255)))
            light_mod = child.modules.get(Module.Light) or child.modules.get("Light")
            if light_mod is not None and hasattr(light_mod, "set_brightness"):
                async def _set_on_and_brightness() -> None:
                    if not child.is_on:
                        await child.turn_on()
                    await light_mod.set_brightness(pct)

                await self.coordinator.async_execute(_set_on_and_brightness)
                return
            feat = child.features.get("brightness")
            if feat is not None:
                async def _set_feat_brightness() -> None:
                    if not child.is_on:
                        await child.turn_on()
                    await feat.set_value(pct)

                await self.coordinator.async_execute(_set_feat_brightness)
                return

        await self.coordinator.async_execute(child.turn_on)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the night light."""
        child = self.target_device
        await self.coordinator.async_execute(child.turn_off)
