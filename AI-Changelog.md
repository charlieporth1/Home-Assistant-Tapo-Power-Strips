# AI Changelog — TP-Link Tapo & Kasa Power Strips (CTP)

## [1.0.0] — 2026-12-12

### Summary
Created the **TP-Link Tapo & Kasa Power Strips (CTP)** (`tplink_powerstrips_ctp`) Home Assistant custom integration from scratch in `/Users/charlieporth/SynologyDrive/Projects/HA/Plugins/ha-tp-link-powerstrips-ctp`, deployed it to `max-ubuntu-server`, and verified it live against Home Assistant `2026.12.0` (`python-kasa 0.13.0`) and real Kasa & Tapo power strip hardware.

---

### Environment Discovery on `max-ubuntu-server`
- Connected via SSH (`charlieporth1@192.168.8.250`, reachable via Tailscale/LAN).
- Identified Docker container `home-assistant` running **Home Assistant 2026.12.0** on **Python 3.14** with **`python-kasa 0.13.0`** pre-installed and `/config` mounted at `/mnt/HDD/var/lib/docker/volumes/ha-config/_data`.
- Discovered live TP-Link power strips on IoT VLAN `192.168.14.0/24`:
  - **4× Kasa HS300** (mix of legacy XOR and newer KLAP v2 firmware)
  - **3× Tapo P306** (KLAP v2, `alias=None` quirk, 4 outlets + built-in dimmable Night Light child)
  - **1× Tapo P400M** (KLAP v2, Matter outdoor 2-outlet strip)

---

### Files Created
- `hacs.json` — HACS metadata for custom repository installation.
- `custom_components/tplink_powerstrips_ctp/manifest.json` — Integration manifest (`python-kasa>=0.10.0`, `local_polling`, `config_flow: true`).
- `custom_components/tplink_powerstrips_ctp/const.py` — Domain constants, service names, defaults, and comprehensive `KNOWN_STRIP_MODELS` registry covering Kasa (`HS300`, `KP303`, `KP400`, `EP40`, `EP40A`, `EP40M`, `KP200`, `HS107`) and Tapo (`P300`, `P304`, `P304M`, `P306`, `P316`, `P316M`, `P400M`, `P210M`).
- `custom_components/tplink_powerstrips_ctp/coordinator.py` — `TPLinkPowerStripCoordinator` with serialized `asyncio.Lock` I/O, automatic auth/reauth error handling, Tapo `alias=None` friendly naming fallback, night light child detection, aggregate power calculation, staggered all-outlets switching, outlet power-cycling, hardware alias updates, and clock sync.
- `custom_components/tplink_powerstrips_ctp/entity.py` — Base entity class with parent/child `DeviceInfo` hierarchy (`via_device`) and clean `EntityCategory` mapping.
- `custom_components/tplink_powerstrips_ctp/config_flow.py` — Config flow supporting direct IP/host entry, cross-VLAN broadcast discovery, automatic KLAP/AES credential prompting, `reauth` flow, and `OptionsFlow` (`scan_interval`, `power_cycle_delay`).
- `custom_components/tplink_powerstrips_ctp/__init__.py` — Integration lifecycle, platform forwarding, and 6 custom Home Assistant services (`power_cycle_outlet`, `all_outlets_on`, `all_outlets_off`, `set_outlet_alias`, `sync_time`, `scan_network`).
- `custom_components/tplink_powerstrips_ctp/switch.py` — Master "All Outlets" switch, per-outlet `OUTLET` switches, and all native `Feature.Type.Switch` entities (`led`, `auto_off_enabled`, `auto_update_enabled`, etc.).
- `custom_components/tplink_powerstrips_ctp/sensor.py` — Energy Dashboard-compatible power/voltage/current/kWh sensors (parent & per-outlet), active outlets counter, aggregate power fallback, and all native diagnostic/timestamp sensors.
- `custom_components/tplink_powerstrips_ctp/binary_sensor.py` — Native binary sensors (`overheated`, `overloaded`, `cloud_connection`, `update_available`).
- `custom_components/tplink_powerstrips_ctp/light.py` — Native dimmable `LightEntity` for strips with built-in night lights (e.g., Tapo P306 Child 4).
- `custom_components/tplink_powerstrips_ctp/number.py` — Native numeric controls (`auto_off_minutes`, thresholds, etc., skipping `brightness` on light children to avoid duplication).
- `custom_components/tplink_powerstrips_ctp/select.py` — Native `Choice` feature selects.
- `custom_components/tplink_powerstrips_ctp/button.py` — Per-outlet one-click Power Cycle button, Sync Time button, and native Action buttons (`reboot`, `check_latest_firmware`).
- `custom_components/tplink_powerstrips_ctp/services.yaml` — Home Assistant UI service definitions and selectors.
- `custom_components/tplink_powerstrips_ctp/strings.json` & `translations/en.json` — English UI translations.
- `tests/test_plugin.py` — Unit tests for model registry, brand detection, MAC normalization, Tapo `alias=None` fallback naming, and strip/night-light classification.
- `README.md` — Full user and developer documentation.

---

### Bugs Caught & Fixed During Live Testing
1. **Python 3.10–3.11 Compatibility (`coordinator.py`)**: Replaced Python 3.12+ `type TPLinkStripConfigEntry = ...` syntax with `TypeAlias` so the component passes syntax checks on both macOS system Python and Home Assistant's Python 3.14.
2. **`SensorEntity` Device Class Check (`sensor.py`)**: Live testing against `Tapo P400M` caught an `AttributeError` when reading `self._attr_device_class` on unmapped metadata sensors (like `device_id`). Updated `native_value` to check `self.device_class` instead.

---

### Deployment & Verification Results on `max-ubuntu-server`
- Deployed to `/mnt/HDD/var/lib/docker/volumes/ha-config/_data/custom_components/tplink_powerstrips_ctp`.
- Verified Home Assistant's native integration loader (`homeassistant.loader.async_get_integration`) loads `tplink_powerstrips_ctp`, `config_flow`, and all 7 platforms (`switch`, `sensor`, `binary_sensor`, `light`, `number`, `select`, `button`) cleanly.
- All 5 unit tests in `tests/test_plugin.py` passed inside the `home-assistant` container.
- Live read-only hardware verification passed across all 3 strip families on `192.168.14.0/24`:
  - **Tapo P400M (`192.168.14.62`)**: Recognized as `Tapo P400M (919F)` — 2 outlets, **36 entities** verified (`7 switch, 16 sensor, 4 binary_sensor, 2 number, 7 button`).
  - **Kasa HS300 (`192.168.14.171`)**: Recognized as `TP-LINK_Power Strip_2E3C` — 6 outlets, **68 entities** verified (`8 switch, 51 sensor, 1 binary_sensor, 8 button`), live aggregate power **137.431 W**, active outlets **2/6**.
  - **Tapo P306 (`192.168.14.86`)**: Recognized as `Tapo P306 (B288)` — 4 outlets + **1 dimmable Night Light**, **58 entities** verified (`11 switch, 23 sensor, 7 binary_sensor, 1 light, 4 number, 12 button`).
