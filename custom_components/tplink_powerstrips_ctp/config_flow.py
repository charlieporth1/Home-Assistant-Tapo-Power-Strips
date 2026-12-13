"""Config flow and Options flow for TP-Link Tapo & Kasa Power Strips (CTP)."""

from __future__ import annotations

import logging
from typing import Any

from kasa import (
    AuthenticationError,
    Credentials,
    Device,
    DeviceConfig,
    Discover,
    KasaException,
)
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .const import (
    CONF_ALIAS,
    CONF_BROADCAST_TARGET,
    CONF_CONNECTION_PARAMETERS,
    CONF_CREDENTIALS_HASH,
    CONF_HOST,
    CONF_MAC,
    CONF_MODEL,
    CONF_PASSWORD,
    CONF_POWER_CYCLE_DELAY,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_BROADCAST_TARGET,
    DEFAULT_DISCOVERY_TIMEOUT,
    DEFAULT_POWER_CYCLE_DELAY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .coordinator import format_strip_name, is_power_strip, normalize_mac

_LOGGER = logging.getLogger(__name__)


async def _async_probe_device(
    host: str,
    username: str | None = None,
    password: str | None = None,
    credentials_hash: str | None = None,
) -> Device:
    """Discover/connect to a single TP-Link device and update its state."""
    creds = Credentials(username=username, password=password) if username and password else None
    device: Device | None = None
    try:
        device = await Discover.discover_single(
            host,
            credentials=creds,
            discovery_timeout=DEFAULT_DISCOVERY_TIMEOUT,
        )
    except AuthenticationError:
        raise
    except KasaException as err:
        _LOGGER.debug("discover_single failed for %s (%s), trying direct connect", host, err)

    if device is None:
        cfg_kwargs: dict[str, Any] = {"host": host, "timeout": 10}
        if creds is not None:
            cfg_kwargs["credentials"] = creds
        elif credentials_hash:
            cfg_kwargs["credentials_hash"] = credentials_hash
        device = await Device.connect(config=DeviceConfig(**cfg_kwargs))
    else:
        await device.update()

    return device


class TPLinkPowerStripsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TP-Link Tapo & Kasa Power Strips."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize config flow state."""
        self._discovered_strips: dict[str, Device] = {}
        self._selected_host: str | None = None
        self._custom_alias: str | None = None
        self._username: str | None = None
        self._password: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return TPLinkPowerStripsOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Initial step: enter a host/IP directly or scan a broadcast subnet."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = (user_input.get(CONF_HOST) or "").strip()
            broadcast_target = (
                user_input.get(CONF_BROADCAST_TARGET) or DEFAULT_BROADCAST_TARGET
            ).strip()
            self._custom_alias = (user_input.get(CONF_ALIAS) or "").strip() or None
            self._username = (user_input.get(CONF_USERNAME) or "").strip() or None
            self._password = user_input.get(CONF_PASSWORD) or None

            if host:
                self._selected_host = host
                return await self._async_validate_and_create(host, errors, step="user")

            # Discover power strips on the specified broadcast target
            return await self._async_discover_strips(broadcast_target)

        schema = vol.Schema(
            {
                vol.Optional(CONF_HOST, default=""): str,
                vol.Optional(
                    CONF_BROADCAST_TARGET, default=DEFAULT_BROADCAST_TARGET
                ): str,
                vol.Optional(CONF_ALIAS, default=""): str,
                vol.Optional(CONF_USERNAME, default=""): str,
                vol.Optional(CONF_PASSWORD, default=""): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def _async_discover_strips(self, target: str) -> ConfigFlowResult:
        """Scan for TP-Link Kasa/Tapo power strips on the given broadcast target."""
        creds = (
            Credentials(username=self._username, password=self._password)
            if self._username and self._password
            else None
        )
        try:
            found = await Discover.discover(
                target=target,
                discovery_timeout=DEFAULT_DISCOVERY_TIMEOUT,
                credentials=creds,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Discovery on %s failed: %s", target, err)
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Optional(CONF_HOST, default=""): str,
                        vol.Optional(CONF_BROADCAST_TARGET, default=target): str,
                        vol.Optional(CONF_ALIAS, default=self._custom_alias or ""): str,
                        vol.Optional(CONF_USERNAME, default=self._username or ""): str,
                        vol.Optional(CONF_PASSWORD, default=""): str,
                    }
                ),
                errors={"base": "cannot_connect"},
            )

        self._discovered_strips = {}
        configured_macs = {
            normalize_mac(entry.unique_id)
            for entry in self._async_current_entries()
            if entry.unique_id
        }

        for ip, dev in found.items():
            try:
                if not is_power_strip(dev):
                    continue
                mac_norm = normalize_mac(dev.mac)
                if mac_norm and mac_norm in configured_macs:
                    continue
                self._discovered_strips[ip] = dev
            finally:
                await dev.disconnect()

        if not self._discovered_strips:
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Optional(CONF_HOST, default=""): str,
                        vol.Optional(CONF_BROADCAST_TARGET, default=target): str,
                        vol.Optional(CONF_ALIAS, default=self._custom_alias or ""): str,
                        vol.Optional(CONF_USERNAME, default=self._username or ""): str,
                        vol.Optional(CONF_PASSWORD, default=""): str,
                    }
                ),
                errors={"base": "no_strips_found"},
            )

        return await self.async_step_pick_device()

    async def async_step_pick_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick one of the discovered power strips."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            self._selected_host = host
            return await self._async_validate_and_create(host, errors, step="pick_device")

        options = {
            ip: f"{format_strip_name(dev)} — {dev.model} ({ip})"
            for ip, dev in sorted(self._discovered_strips.items())
        }
        return self.async_show_form(
            step_id="pick_device",
            data_schema=vol.Schema({vol.Required(CONF_HOST): vol.In(options)}),
            errors=errors,
        )

    async def async_step_auth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Prompt for TP-Link/Tapo account credentials when a strip requires KLAP/AES auth."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._username = user_input[CONF_USERNAME].strip()
            self._password = user_input[CONF_PASSWORD]
            assert self._selected_host is not None
            return await self._async_validate_and_create(
                self._selected_host, errors, step="auth"
            )

        return self.async_show_form(
            step_id="auth",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME, default=self._username or ""): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            description_placeholders={"host": self._selected_host or ""},
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication flow when TP-Link credentials become invalid."""
        self._selected_host = entry_data[CONF_HOST]
        self._username = entry_data.get(CONF_USERNAME)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm updated TP-Link/Tapo credentials for an existing entry."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            host = reauth_entry.data[CONF_HOST]
            try:
                dev = await _async_probe_device(host, username=username, password=password)
            except AuthenticationError:
                errors["base"] = "invalid_auth"
            except KasaException:
                errors["base"] = "cannot_connect"
            else:
                new_data = dict(reauth_entry.data)
                new_data[CONF_USERNAME] = username
                new_data[CONF_PASSWORD] = password
                if dev.credentials_hash:
                    new_data[CONF_CREDENTIALS_HASH] = dev.credentials_hash
                if dev.config and dev.config.connection_type:
                    new_data[CONF_CONNECTION_PARAMETERS] = dev.config.connection_type.to_dict()
                await dev.disconnect()
                return self.async_update_reload_and_abort(
                    reauth_entry, data=new_data
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME, default=self._username or ""): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            description_placeholders={"host": reauth_entry.data[CONF_HOST]},
            errors=errors,
        )

    async def _async_validate_and_create(
        self, host: str, errors: dict[str, str], step: str
    ) -> ConfigFlowResult:
        """Connect to `host`, verify it is a power strip, and create the config entry."""
        dev: Device | None = None
        try:
            dev = await _async_probe_device(
                host, username=self._username, password=self._password
            )
        except AuthenticationError:
            if step != "auth":
                return await self.async_step_auth()
            errors["base"] = "invalid_auth"
        except KasaException as err:
            _LOGGER.warning("Cannot connect to TP-Link device at %s: %s", host, err)
            errors["base"] = "cannot_connect"
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Unexpected error probing %s: %s", host, err)
            errors["base"] = "unknown"

        if dev is None:
            if step == "auth":
                return self.async_show_form(
                    step_id="auth",
                    data_schema=vol.Schema(
                        {
                            vol.Required(CONF_USERNAME, default=self._username or ""): str,
                            vol.Required(CONF_PASSWORD): str,
                        }
                    ),
                    description_placeholders={"host": host},
                    errors=errors,
                )
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Optional(CONF_HOST, default=host): str,
                        vol.Optional(
                            CONF_BROADCAST_TARGET, default=DEFAULT_BROADCAST_TARGET
                        ): str,
                        vol.Optional(CONF_ALIAS, default=self._custom_alias or ""): str,
                        vol.Optional(CONF_USERNAME, default=self._username or ""): str,
                        vol.Optional(CONF_PASSWORD, default=""): str,
                    }
                ),
                errors=errors,
            )

        try:
            if not is_power_strip(dev):
                errors["base"] = "not_a_power_strip"
                return self.async_show_form(
                    step_id="user",
                    data_schema=vol.Schema(
                        {
                            vol.Optional(CONF_HOST, default=host): str,
                            vol.Optional(
                                CONF_BROADCAST_TARGET, default=DEFAULT_BROADCAST_TARGET
                            ): str,
                            vol.Optional(CONF_ALIAS, default=self._custom_alias or ""): str,
                            vol.Optional(CONF_USERNAME, default=self._username or ""): str,
                            vol.Optional(CONF_PASSWORD, default=""): str,
                        }
                    ),
                    errors=errors,
                )

            mac_norm = normalize_mac(dev.mac) or dev.device_id
            await self.async_set_unique_id(mac_norm)
            self._abort_if_unique_id_configured(updates={CONF_HOST: host})

            title = format_strip_name(dev, self._custom_alias)
            entry_data: dict[str, Any] = {
                CONF_HOST: host,
                CONF_MODEL: dev.model,
                CONF_MAC: dev.mac,
                CONF_ALIAS: title,
            }
            if self._username and self._password:
                entry_data[CONF_USERNAME] = self._username
                entry_data[CONF_PASSWORD] = self._password
            if dev.credentials_hash:
                entry_data[CONF_CREDENTIALS_HASH] = dev.credentials_hash
            if dev.config and dev.config.connection_type:
                entry_data[CONF_CONNECTION_PARAMETERS] = dev.config.connection_type.to_dict()

            return self.async_create_entry(title=title, data=entry_data)
        finally:
            await dev.disconnect()


class TPLinkPowerStripsOptionsFlow(OptionsFlow):
    """Handle options for TP-Link Tapo & Kasa Power Strips."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure polling interval and default power-cycle delay."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current_scan = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        current_delay = self.config_entry.options.get(
            CONF_POWER_CYCLE_DELAY, DEFAULT_POWER_CYCLE_DELAY
        )

        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current_scan): vol.All(
                    vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                ),
                vol.Required(CONF_POWER_CYCLE_DELAY, default=current_delay): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=120)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
