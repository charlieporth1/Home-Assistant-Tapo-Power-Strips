"""TP-Link Tapo & Kasa Power Strips (CTP) integration for Home Assistant."""

from __future__ import annotations

import logging
from typing import Any

from kasa import AuthenticationError, Device, Discover, KasaException
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er

from .const import (
    ATTR_ALIAS,
    ATTR_DELAY,
    ATTR_OUTLET_INDEX,
    ATTR_STAGGER_SECONDS,
    ATTR_TARGET,
    ATTR_TIMEOUT,
    CONF_HOST,
    DEFAULT_BROADCAST_TARGET,
    DEFAULT_DISCOVERY_TIMEOUT,
    DEFAULT_POWER_CYCLE_DELAY,
    DOMAIN,
    PLATFORMS,
    SERVICE_ALL_OUTLETS_OFF,
    SERVICE_ALL_OUTLETS_ON,
    SERVICE_POWER_CYCLE_OUTLET,
    SERVICE_SCAN_NETWORK,
    SERVICE_SET_OUTLET_ALIAS,
    SERVICE_SYNC_TIME,
)
from .coordinator import (
    TPLinkPowerStripCoordinator,
    TPLinkStripConfigEntry,
    build_device_config,
    format_strip_name,
    is_power_strip,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: TPLinkStripConfigEntry
) -> bool:
    """Set up a TP-Link Kasa/Tapo power strip from a config entry."""
    config = build_device_config(dict(entry.data))
    try:
        device = await Device.connect(config=config)
    except AuthenticationError as err:
        raise ConfigEntryAuthFailed(
            f"Authentication failed for {entry.data[CONF_HOST]}: {err}"
        ) from err
    except KasaException as err:
        raise ConfigEntryNotReady(
            f"Unable to connect to TP-Link power strip at {entry.data[CONF_HOST]}: {err}"
        ) from err
    except Exception as err:  # noqa: BLE001
        raise ConfigEntryNotReady(
            f"Unexpected error connecting to {entry.data[CONF_HOST]}: {err}"
        ) from err

    coordinator = TPLinkPowerStripCoordinator(hass, entry, device)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _async_register_services(hass)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: TPLinkStripConfigEntry
) -> None:
    """Reload the integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: TPLinkStripConfigEntry
) -> bool:
    """Unload a TP-Link power strip config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()

    # Unregister services only when the last config entry is unloaded
    remaining = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id
    ]
    if not remaining:
        for svc in (
            SERVICE_POWER_CYCLE_OUTLET,
            SERVICE_ALL_OUTLETS_ON,
            SERVICE_ALL_OUTLETS_OFF,
            SERVICE_SET_OUTLET_ALIAS,
            SERVICE_SYNC_TIME,
            SERVICE_SCAN_NETWORK,
        ):
            hass.services.async_remove(DOMAIN, svc)

    return unload_ok


def _find_coordinator_for_device_id(
    hass: HomeAssistant, device_id: str
) -> tuple[TPLinkPowerStripCoordinator, str | None]:
    """Resolve a Home Assistant device_id to (coordinator, optional child_device_id)."""
    dev_reg = dr.async_get(hass)
    dev_entry = dev_reg.async_get(device_id)
    if dev_entry is None:
        raise HomeAssistantError(f"Unknown device_id: {device_id}")

    child_id: str | None = None
    for domain, ident in dev_entry.identifiers:
        if domain == DOMAIN and ident.startswith("child_"):
            child_id = ident.removeprefix("child_")
            break

    for entry_id in dev_entry.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain == DOMAIN and hasattr(entry, "runtime_data"):
            return entry.runtime_data, child_id

    raise HomeAssistantError(
        f"Device {device_id} does not belong to an active {DOMAIN} entry"
    )


def _find_coordinator_for_entity_id(
    hass: HomeAssistant, entity_id: str
) -> tuple[TPLinkPowerStripCoordinator, str | None]:
    """Resolve a Home Assistant entity_id to (coordinator, optional child_device_id)."""
    ent_reg = er.async_get(hass)
    ent_entry = ent_reg.async_get(entity_id)
    if ent_entry is None or not ent_entry.device_id:
        raise HomeAssistantError(f"Unknown or unlinked entity_id: {entity_id}")
    return _find_coordinator_for_device_id(hass, ent_entry.device_id)


def _resolve_target_child(
    coordinator: TPLinkPowerStripCoordinator,
    child_id: str | None,
    outlet_index: int | None,
) -> Device:
    """Find the target child outlet by child_id or 1-based outlet_index."""
    if child_id:
        for child in coordinator.device.children:
            if child.device_id == child_id:
                return child
    if outlet_index is not None:
        outlets = coordinator.outlet_children
        idx = outlet_index - 1
        if 0 <= idx < len(outlets):
            return outlets[idx]
        raise HomeAssistantError(
            f"outlet_index {outlet_index} out of range (1..{len(outlets)})"
        )
    raise HomeAssistantError(
        "Target an individual outlet entity/device or specify outlet_index (1-based)"
    )


def _async_register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_POWER_CYCLE_OUTLET):
        return

    async def handle_power_cycle(call: ServiceCall) -> None:
        delay: int = call.data.get(ATTR_DELAY, DEFAULT_POWER_CYCLE_DELAY)
        outlet_index: int | None = call.data.get(ATTR_OUTLET_INDEX)
        entity_ids: list[str] = call.data.get("entity_id", [])
        device_ids: list[str] = call.data.get("device_id", [])

        if isinstance(entity_ids, str):
            entity_ids = [entity_ids]
        if isinstance(device_ids, str):
            device_ids = [device_ids]

        targets: list[tuple[TPLinkPowerStripCoordinator, str | None]] = []
        for eid in entity_ids:
            targets.append(_find_coordinator_for_entity_id(hass, eid))
        for did in device_ids:
            targets.append(_find_coordinator_for_device_id(hass, did))

        if not targets:
            raise HomeAssistantError("Specify an entity_id or device_id to power cycle")

        for coordinator, child_id in targets:
            child = _resolve_target_child(coordinator, child_id, outlet_index)
            await coordinator.async_power_cycle_child(child, delay=delay)

    async def handle_all_outlets(call: ServiceCall, turn_on: bool) -> None:
        stagger: float = float(call.data.get(ATTR_STAGGER_SECONDS, 0.0))
        device_ids: list[str] = call.data.get("device_id", [])
        if isinstance(device_ids, str):
            device_ids = [device_ids]
        if not device_ids:
            raise HomeAssistantError("Specify one or more power strip device_ids")
        for did in device_ids:
            coordinator, _ = _find_coordinator_for_device_id(hass, did)
            await coordinator.async_set_all_outlets(turn_on, stagger_seconds=stagger)

    async def handle_all_outlets_on(call: ServiceCall) -> None:
        await handle_all_outlets(call, True)

    async def handle_all_outlets_off(call: ServiceCall) -> None:
        await handle_all_outlets(call, False)

    async def handle_set_outlet_alias(call: ServiceCall) -> None:
        alias: str = call.data[ATTR_ALIAS].strip()
        outlet_index: int | None = call.data.get(ATTR_OUTLET_INDEX)
        device_ids: list[str] = call.data.get("device_id", [])
        entity_ids: list[str] = call.data.get("entity_id", [])
        if isinstance(device_ids, str):
            device_ids = [device_ids]
        if isinstance(entity_ids, str):
            entity_ids = [entity_ids]

        targets: list[tuple[TPLinkPowerStripCoordinator, str | None]] = []
        for eid in entity_ids:
            targets.append(_find_coordinator_for_entity_id(hass, eid))
        for did in device_ids:
            targets.append(_find_coordinator_for_device_id(hass, did))

        if not targets:
            raise HomeAssistantError("Specify an outlet entity_id or device_id")

        for coordinator, child_id in targets:
            child = _resolve_target_child(coordinator, child_id, outlet_index)
            await coordinator.async_set_child_alias(child, alias)

    async def handle_sync_time(call: ServiceCall) -> None:
        device_ids: list[str] = call.data.get("device_id", [])
        if isinstance(device_ids, str):
            device_ids = [device_ids]
        if not device_ids:
            raise HomeAssistantError("Specify one or more power strip device_ids")
        for did in device_ids:
            coordinator, _ = _find_coordinator_for_device_id(hass, did)
            await coordinator.async_sync_time()

    async def handle_scan_network(call: ServiceCall) -> ServiceResponse:
        target: str = call.data.get(ATTR_TARGET, DEFAULT_BROADCAST_TARGET)
        timeout: int = int(call.data.get(ATTR_TIMEOUT, DEFAULT_DISCOVERY_TIMEOUT))
        found = await Discover.discover(target=target, discovery_timeout=timeout)
        strips: list[dict[str, Any]] = []
        for ip, dev in sorted(found.items()):
            try:
                if is_power_strip(dev):
                    strips.append(
                        {
                            "host": ip,
                            "model": dev.model,
                            "name": format_strip_name(dev),
                            "mac": dev.mac,
                            "outlets": len(dev.children),
                        }
                    )
            finally:
                await dev.disconnect()
        return {"target": target, "strips_found": len(strips), "strips": strips}

    hass.services.async_register(
        DOMAIN,
        SERVICE_POWER_CYCLE_OUTLET,
        handle_power_cycle,
        schema=vol.Schema(
            {
                vol.Optional("entity_id"): cv.entity_ids,
                vol.Optional("device_id"): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional(ATTR_OUTLET_INDEX): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=16)
                ),
                vol.Optional(ATTR_DELAY, default=DEFAULT_POWER_CYCLE_DELAY): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=300)
                ),
            }
        ),
    )

    all_outlets_schema = vol.Schema(
        {
            vol.Required("device_id"): vol.All(cv.ensure_list, [cv.string]),
            vol.Optional(ATTR_STAGGER_SECONDS, default=0.0): vol.All(
                vol.Coerce(float), vol.Range(min=0.0, max=30.0)
            ),
        }
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ALL_OUTLETS_ON, handle_all_outlets_on, schema=all_outlets_schema
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ALL_OUTLETS_OFF, handle_all_outlets_off, schema=all_outlets_schema
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_OUTLET_ALIAS,
        handle_set_outlet_alias,
        schema=vol.Schema(
            {
                vol.Optional("entity_id"): cv.entity_ids,
                vol.Optional("device_id"): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional(ATTR_OUTLET_INDEX): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=16)
                ),
                vol.Required(ATTR_ALIAS): cv.string,
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SYNC_TIME,
        handle_sync_time,
        schema=vol.Schema(
            {
                vol.Required("device_id"): vol.All(cv.ensure_list, [cv.string]),
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SCAN_NETWORK,
        handle_scan_network,
        schema=vol.Schema(
            {
                vol.Optional(ATTR_TARGET, default=DEFAULT_BROADCAST_TARGET): cv.string,
                vol.Optional(ATTR_TIMEOUT, default=DEFAULT_DISCOVERY_TIMEOUT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=30)
                ),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
