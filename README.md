# TP-Link Tapo & Kasa Power Strips (CTP) for Home Assistant

A dedicated Home Assistant custom integration (`tplink_powerstrips_ctp`) built specifically for **TP-Link Kasa and Tapo smart power strips & multi-outlet devices**, providing full local control, individual outlet switching, real-time power & energy monitoring, built-in night light control, and all native Kasa/Tapo hardware features alongside Home Assistant power-user actions.

---

## Supported Devices

This integration recognizes **all TP-Link Kasa and Tapo multi-outlet power strips** — both via a built-in model registry and dynamically for any device reporting `DeviceType.Strip` or child sockets via `python-kasa`:

| Brand | Model | Form Factor | Energy Monitoring | Extra Hardware Features |
| :--- | :--- | :--- | :---: | :--- |
| **Kasa** | **HS300** | 6-Outlet Strip + USB | Yes (per-outlet + total) | XOR & KLAP v2 firmware |
| **Kasa** | **KP303** | 3-Outlet Strip + USB | No | Individual relays, LED |
| **Kasa** | **KP400 / EP40 / EP40A / EP40M** | 2-Outlet Outdoor Plug | No | Weatherproof dual relays |
| **Kasa** | **KP200 / HS107** | 2-Outlet In-Wall / Plug | No | Dual relays |
| **Tapo** | **P300** | 3-Outlet Strip + USB | Model/FW dependent | Auto-Off, Overheat Protection |
| **Tapo** | **P304 / P304M** | 4-Outlet Strip (Matter) | Yes (`P304M`) | Matter codes, Auto-Off, Overheat |
| **Tapo** | **P306** | 3-Outlet + USB + Night Light | No | **Dimmable Night Light (`light`)**, HomeKit, Auto-Off, Overheat |
| **Tapo** | **P316 / P316M** | 6-Outlet Strip (Matter) | Yes (`P316M`) | Matter codes, Auto-Off, Overheat |
| **Tapo** | **P400M** | 2-Outlet Outdoor Plug (Matter) | No | Matter codes, Auto-Off, Overheat |
| **Tapo** | **P210M** | 2-Outlet In-Wall (Matter) | No | Matter codes, Auto-Off |

*Any future or regional TP-Link Kasa/Tapo strip variant (`(US)`, `(EU)`, `(UK)`, etc.) is automatically recognized.*

---

## Features

### Individual & Master Power Control (`switch`)
- **Individual Outlet Switches**: Every socket gets its own sub-device (linked via `via_device` to the parent strip) with a dedicated `SwitchDeviceClass.OUTLET` switch so you can assign outlets to separate Home Assistant Areas and automations.
- **Master "All Outlets" Switch**: Available on **every** strip (including Tapo P306/P400M strips that don't natively expose a parent relay), controlling all relay outlets together without touching built-in night lights.
- **Native Hardware Switches**: Status LED (`led`), per-outlet Auto-Off enable (`auto_off_enabled`), Auto-Update (`auto_update_enabled`), Child Lock (`child_lock`), Power Protection (`power_protection_enabled`).

### Power & Energy Monitoring (`sensor`)
- **Real-Time Telemetry** (on metered strips like `HS300`, `P304M`, `P316M`):
  - Current Power (`W`, `SensorDeviceClass.POWER`, `MEASUREMENT`)
  - Voltage (`V`, `SensorDeviceClass.VOLTAGE`, `MEASUREMENT`)
  - Current (`A`, `SensorDeviceClass.CURRENT`, `MEASUREMENT`)
- **Home Assistant Energy Dashboard Ready**:
  - Today's Consumption (`kWh`, `SensorDeviceClass.ENERGY`, `TOTAL_INCREASING`)
  - This Month's Consumption (`kWh`, `TOTAL_INCREASING`)
  - Total Consumption Since Reboot (`kWh`, `TOTAL_INCREASING`)
- **Strip Summary & Diagnostics**:
  - Active Outlets count (with per-outlet status map in attributes)
  - Aggregated Strip Power (automatically summed from outlets when parent lacks a total meter)
  - Wi-Fi RSSI (`dBm`), Signal Level, SSID, On Since (`timestamp`), Device Time (`timestamp`), Auto-Off At (`timestamp`), Current & Available Firmware Versions, HomeKit & Matter Setup Codes.

### Built-In Night Light (`light`)
- Strips with built-in lighting (such as the **Tapo P306**) expose the night light as a native Home Assistant `LightEntity` with `ColorMode.BRIGHTNESS` dimming (0–255 scaled to 1–100%).

### Safety, Timers, & Native Controls (`binary_sensor`, `number`, `select`, `button`)
- **Binary Sensors**: Overheated (`HEAT`), Overloaded (`PROBLEM`), Cloud Connection (`CONNECTIVITY`), Firmware Update Available (`UPDATE`).
- **Numbers**: Per-outlet Auto-Off timer (`auto_off_minutes`), Power Protection thresholds, and any other native `Number` feature.
- **Selects**: Any native `Choice` feature exposed by firmware (e.g., power-on behavior / default state).
- **Buttons**:
  - One-click **Power Cycle** button on every individual outlet (off -> configurable delay -> on)
  - Native **Reboot** (`ButtonDeviceClass.RESTART`) on parent strip and children
  - **Check Latest Firmware** button
  - **Sync Time** button (syncs strip clock to Home Assistant local time)

### Clean Naming & Coexistence
- Gracefully handles Tapo's `alias: None` firmware quirk (names strips like `Tapo P306 (B288)` instead of `None P306`, or uses your custom name).
- Uses isolated `tplink_powerstrips_ctp` device identifiers so it can run cleanly alongside Home Assistant's built-in `tplink` integration during migration or testing.

---

## Installation

### Option 1: HACS (Custom Repository)
1. Open **HACS** -> **Integrations** -> three-dots menu -> **Custom repositories**.
2. Add this repository URL with category **Integration**.
3. Search for **TP-Link Tapo & Kasa Power Strips (CTP)** and click **Download**.
4. Restart Home Assistant.

### Option 2: Manual Installation
1. Copy `custom_components/tplink_powerstrips_ctp` into your Home Assistant `<config>/custom_components/` directory.
2. Restart Home Assistant.

---

## Configuration

1. Go to **Settings -> Devices & Services -> Add Integration**.
2. Search for **TP-Link Tapo & Kasa Power Strips (CTP)**.
3. Choose one of two onboarding methods:
   - **Direct IP / Hostname (Recommended for IoT VLANs)**: Enter the strip's IP (e.g., `192.168.14.86`) and optionally a custom name.
   - **Network Discovery**: Leave **Host** blank and enter a broadcast target (`255.255.255.255` for the local subnet, or e.g. `192.168.14.255` for a routed IoT VLAN) to scan and pick discovered strips.
4. **Credentials**:
   - Legacy Kasa XOR strips (older `HS300`, `KP303`, etc.) require **no credentials**.
   - Newer Tapo & Kasa KLAP/AES firmware strips will automatically prompt for your TP-Link/Tapo account email & password. Make sure **Third-Party Compatibility** is enabled in the Tapo/Kasa mobile app (`Me -> Third-Party Services -> Third-Party Compatibility`).

### Options
Click **Configure** on any strip entry to adjust:
- **Polling interval**: `5`–`300` seconds (default: `15`s)
- **Default power-cycle off delay**: `1`–`120` seconds (default: `5`s)

---

## Custom Home Assistant Services (Actions)

| Service | Description |
| :--- | :--- |
| `tplink_powerstrips_ctp.power_cycle_outlet` | Turn an outlet off, wait `delay` seconds, and turn it back on. |
| `tplink_powerstrips_ctp.all_outlets_on` | Turn on all relay outlets on a strip with optional `stagger_seconds` delay to reduce inrush current. |
| `tplink_powerstrips_ctp.all_outlets_off` | Turn off all relay outlets on a strip with optional `stagger_seconds` delay. |
| `tplink_powerstrips_ctp.set_outlet_alias` | Rename an individual outlet directly on the TP-Link hardware. |
| `tplink_powerstrips_ctp.sync_time` | Synchronize the power strip's internal clock with Home Assistant. |
| `tplink_powerstrips_ctp.scan_network` | Scan a broadcast subnet for TP-Link power strips and return discovered devices as a service response. |

### Example Automation: Staggered Rack Startup
```yaml
action: tplink_powerstrips_ctp.all_outlets_on
data:
  device_id: "<your_strip_device_id>"
  stagger_seconds: 2
```

### Example: Power Cycle a Router Outlet
```yaml
action: tplink_powerstrips_ctp.power_cycle_outlet
data:
  entity_id: switch.tp_link_power_strip_2e3c_edgerouter_6p_power
  delay: 10
```

---

## Tested Hardware & Environment

Verified live on **Home Assistant 2026.12.0** (Python 3.14, `python-kasa 0.13.0`) against:
- **Kasa HS300** (both XOR and KLAP v2 firmware) — 6 outlets, per-outlet & total energy monitoring (68 entities)
- **Tapo P306** (KLAP v2) — 4 outlets + dimmable Night Light + Auto-Off + Overheat Protection (58 entities)
- **Tapo P400M** (KLAP v2 / Matter) — 2 outdoor outlets + Matter codes + Auto-Off + Overheat Protection (36 entities)
