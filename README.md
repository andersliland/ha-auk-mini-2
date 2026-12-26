# Auk Mini 2 for Home Assistant

Repository: [andersliland/ha-auk-mini-2](https://github.com/andersliland/ha-auk-mini-2)

Custom Home Assistant integration for the **Auk Mini 2** indoor garden. It talks to the garden locally over Bluetooth LE, using Home Assistant's Bluetooth stack, so it works with a local Bluetooth adapter and with ESPHome Bluetooth proxies.

The BLE protocol is ported from Ole Markus With's open-source Homey app [olemarkus/auk.barelysufficient.org](https://github.com/olemarkus/auk.barelysufficient.org) (app id `org.barelysufficient.auk`). That app credits [xraysight/aukctl](https://github.com/xraysight/aukctl) (MIT) for the original reverse engineering. Every UUID, command and byte format used here comes from that Homey source. Nothing was guessed.

## Entities

| Platform | Entity | Notes |
| --- | --- | --- |
| `light` | Light | On/off. On means the light is physically lit: a manual mode, or the daily cycle while the mode is Schedule. Turning on restores the last intensity (On or Dimmed, default On). Turning off sets Off. The device only has full and dimmed, no continuous brightness. |
| `select` | Light mode | Schedule (`auto`), On (`full`), Dimmed (`dim`), Off (`off`) |
| `select` | Growth mode | Herbs & salads, Fruits & veggies, Slow. Unavailable on older firmware that answers `ERR` to `MODE`. |
| `time` | Lights on at | Daily lights-on time, local time |
| `sensor` | Lights off at | Time of day the daily cycle ends: start + 16 h, or + 20 h in Fruits & veggies |
| `sensor` | Next lights off | Timestamp of the next end of the daily cycle |
| `sensor` | Firmware | Diagnostic |
| `sensor` | Clock drift | Diagnostic, seconds. Device clock minus local clock, from the last clock read |

## Protocol summary

- Discovery: the advertised local name is exactly `Auk Mini 2`. The Homey source names no service UUID, manufacturer data or service data, so discovery matches on the name only.
- GATT characteristics (the Homey app finds them across all services; no service UUID is documented):
  - Write: `3a916589-a0b1-4d38-4d38-8f8ecc94ff01`
  - Notify: `3a916589-a0b1-4d38-4d38-8f8ecc94ff02`
- Transport: newline-terminated ASCII lines. Notifications can split a line across fragments, and lines are reassembled up to 4096 bytes.
  - Read: `<VERB> READ`, answered by `<VERB> <operand>`
  - Write: `<VERB> WRITE <operand>`, confirmed by the echo `<VERB> <operand>`
  - Rejection: `ERR xx`
  - Operands are space-separated uppercase hex bytes.
- Verbs:
  - `LC_STATE`: light mode. `00` Schedule, `01` On, `02` Dimmed, `03` Off
  - `MODE`: growth mode. `00` Herbs & salads, `01` Fruits & veggies, `02` Slow
  - `LIGHT_CYCLE_ON_TIME`: daily cycle anchor, a 4-byte big-endian wall-clock timestamp. The time of day is that value modulo 86400.
  - `TIME`: device clock. A read returns 12 bytes, and only the first 4 carry the time.
  - `FW_VERSION`: firmware bytes, shown as a dotted version (`01 00 0A` means `1.0.10`)
- Time: timestamps are local wall-clock seconds counted as if they were UTC. The device has no time zone. Setting the lights-on time first syncs `TIME`, then writes `LIGHT_CYCLE_ON_TIME` as the next occurrence of that time, strictly after now.
- Daily cycle: 16 h on and 8 h off. Fruits & veggies runs 20 h on and 4 h off.
- Connection behaviour, copied from the Homey app:
  - The garden accepts **one Bluetooth client at a time**. If it is registered in the Auk phone app, remove it there (Settings, then Remove Device), because the app takes the only slot.
  - Changes made in the Auk app are not announced, so the integration polls. It reads the light and growth modes every 30 s and everything every 5 min.
  - The clock is synced hourly, which keeps daylight-saving shifts short.
  - The integration reconnects with backoff from 5 s up to 5 min. Brief drops are tolerated for 2 min before entities go unavailable.
  - About 30 s after each cycle boundary it re-reads the device, because the device clears manual overrides around then.
  - The light button on the garden moves the lights-on time without announcing it. The 5 min full poll picks that up.

## Installation on Anders's alto setup

In `andersliland/alto`, Home Assistant is a **container install** (no Supervisor, so no add-ons), pinned to `2026.12.2` in `services/home_assistant/versions.py`. It runs as a pod on k3s `black-beauty`. **HACS is not used.** Custom components such as `auth_oidc`, `easee`, `frigate`, `fluvy`, `navimower` and `extended_openai_conversation` are installed declaratively by init containers in `services/home_assistant/main.py`, which copy them into `/config/custom_components/<domain>`.

Bluetooth is already available to that pod. It uses `hostNetwork`, mounts the host `/run/dbus` read-only so it can reach the host BlueZ on `hci0`, and runs unconfined. Bermuda is already in use for BLE presence. The ESPHome configs in the repo (`services/esp32/esphome/`) do not enable `bluetooth_proxy`, so today the garden has to be in range of black-beauty's own adapter. An ESPHome Bluetooth proxy would also work with this integration if one is added later.

### Recommended: declarative init container (matches the repo, no HACS)

1. This repository is published at [andersliland/ha-auk-mini-2](https://github.com/andersliland/ha-auk-mini-2), tagged `v0.1.0`.
2. Add an init container modelled on `install-navimower-integration` that downloads the `v0.1.0` tag source archive (`https://github.com/andersliland/ha-auk-mini-2/archive/refs/tags/v0.1.0.zip`), verifies its sha256, and places `custom_components/auk/` into `/config/custom_components/auk` with `chown 1000:1000`. `bleak` and `bleak-retry-connector` already ship with Home Assistant, so no extra deps volume is needed.
3. Roll out the Home Assistant pod, then go to **Settings → Devices & services**. The Auk Mini 2 should appear as discovered. Otherwise choose **Add integration → Auk Mini 2**.

Before pairing, remove the Auk Mini 2 from the Auk phone app, because the garden accepts only one Bluetooth client at a time.

### Manual copy

Copy `custom_components/auk` into the Home Assistant config directory as `/config/custom_components/auk`. For the alto pod, `/config` is on the PVC, for example:

    kubectl cp custom_components/auk home-assistant-prod-0:/config/custom_components/auk -c home-assistant

Then restart Home Assistant. A manual copy survives restarts, but it is outside the declarative setup and is not tracked in git.

### HACS (other installs)

HACS → Integrations → ⋮ → Custom repositories → add `https://github.com/andersliland/ha-auk-mini-2` as an *Integration* → install **Auk Mini 2** → restart.

## Development / tests

    python3 -m pytest -q tests

The tests cover protocol encoding and decoding, line framing, wall-clock and daily-cycle maths, state transitions, and the request/response session against a simulated device ported from the Homey app's `test/fakeAuk.ts`. The integration has **not** been run against a real Auk Mini 2.

## License

MIT. See [LICENSE](LICENSE), which also credits the upstream protocol sources.
