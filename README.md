# 🌱 Auk Mini 2 for Home Assistant

[![GitHub Release](https://img.shields.io/github/v/release/andersliland/ha-auk-mini-2?style=flat-square)](https://github.com/andersliland/ha-auk-mini-2/releases)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=flat-square)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/github/license/andersliland/ha-auk-mini-2?style=flat-square)](LICENSE)

Local Bluetooth LE integration for the **Auk Mini 2** indoor garden in Home Assistant. Uses Home Assistant's native Bluetooth stack, so it works with both local Bluetooth adapters and [ESPHome Bluetooth proxies](https://esphome.io/components/bluetooth_proxy.html) — no cloud required.

## ✨ Features

- 💡 **Light control** — Toggle the grow light on/off and switch between **Schedule**, **On**, **Dimmed**, and **Off** modes
- 🌿 **Growth modes** — Switch between **Herbs & salads**, **Fruits & veggies**, and **Slow**
- ⏰ **Schedule & clock sync** — Configure the daily lights-on time, see when the light will turn off, and keep the device clock synced automatically (including DST)
- 📡 **100% local Bluetooth LE** — Automatic discovery via Home Assistant Bluetooth and ESPHome Bluetooth proxies
- 🩺 **Diagnostics** — Firmware version and clock drift sensors

## 📦 Installation

### Option 1: HACS (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=andersliland&repository=ha-auk-mini-2&category=integration)

Or add it manually in HACS:
1. Open **HACS** → **Integrations**
2. Click the **⋮** menu in the top right → **Custom repositories**
3. Add `https://github.com/andersliland/ha-auk-mini-2` with category **Integration**
4. Search for **Auk Mini 2** and click **Download**
5. Restart Home Assistant

### Option 2: Manual Installation

1. Download the latest release from the [Releases page](https://github.com/andersliland/ha-auk-mini-2/releases)
2. Copy the `custom_components/auk` directory into your Home Assistant `<config>/custom_components/` directory
3. Restart Home Assistant

## ⚙️ Setup & Pairing

> [!IMPORTANT]
> The Auk Mini 2 only accepts **one Bluetooth connection at a time**. If it is paired with the Auk phone app, remove it there first (**Settings → Remove Device**) so Home Assistant can connect.

1. Make sure your Auk Mini 2 is within Bluetooth range of Home Assistant or an ESPHome Bluetooth proxy.
2. Go to **Settings → Devices & services**. Your garden should be discovered automatically as **Auk Mini 2**.
3. If it isn't discovered automatically, click **Add integration** and search for **Auk Mini 2**.

## 🧩 Entities

| Platform | Entity | Description |
| --- | --- | --- |
| 💡 `light` | **Light** | Turns the grow light on or off (restores the last intensity: On or Dimmed). Reflects whether the light is currently lit, including during the daily schedule. |
| 🔆 `select` | **Light mode** | `Schedule`, `On`, `Dimmed`, or `Off` |
| 🌿 `select` | **Growth mode** | `Herbs & salads`, `Fruits & veggies`, or `Slow` *(unavailable on older firmware that doesn't support `MODE`)* |
| ⏰ `time` | **Lights on at** | Daily lights-on time in local time |
| 🌙 `sensor` | **Lights off at** | Time of day the daily cycle ends (start + 16 h, or + 20 h in Fruits & veggies) |
| ⏳ `sensor` | **Next lights off** | Timestamp of the next scheduled lights-off event |
| 🏷️ `sensor` | **Firmware** | Device firmware version *(diagnostic)* |
| 🕰️ `sensor` | **Clock drift** | Difference between the device clock and local time in seconds *(diagnostic)* |

## ℹ️ Notes & Behavior

- **Daily cycle:** Runs 16 hours on / 8 hours off in *Herbs & salads* and *Slow* modes, and 20 hours on / 4 hours off in *Fruits & veggies* mode.
- **Polling & physical button:** Modes are polled every 30 seconds and full state every 5 minutes, so changes made via the physical light button on the garden are picked up automatically.
- **Clock sync:** The device clock is synced hourly to minimize drift and handle daylight saving time changes.
- **Connection resilience:** Reconnects automatically with backoff (5 s to 5 min) and tolerates brief drops up to 2 minutes before marking entities unavailable.

## 🛠️ Development

Run the test suite locally:

```bash
python3 -m pytest -q tests
```

## 🙏 Credits & License

The BLE protocol implementation is based on Ole Markus With's open-source Homey app [olemarkus/auk.barelysufficient.org](https://github.com/olemarkus/auk.barelysufficient.org), which in turn builds on [xraysight/aukctl](https://github.com/xraysight/aukctl).

Licensed under the [MIT License](LICENSE).
