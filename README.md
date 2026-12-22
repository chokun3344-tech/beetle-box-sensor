# Beetle Box Sensor 🪲 — open hardware for rearing rhinoceros & stag beetles

Battery-powered, one-per-box environment monitor for beetle rearing boxes (larvae / egg-laying substrate).
It measures **air temperature & humidity, substrate temperature and substrate moisture** every 10 minutes,
sleeps at ~20 µA on a single 18650 cell, and posts batches to a Google Sheet via Apps Script — with alerts for
heat, cold, a **re-fermenting substrate** (substrate warmer than air) and drying / waterlogging.

> ภาษาไทย: เครื่องวัดกล่องเลี้ยงด้วง 1 กล่อง 1 เครื่อง — วัดอุณหภูมิ/ความชื้นอากาศ, อุณหภูมิและความชื้นแมท ทุก 10 นาที
> ส่งเข้า Google Sheets · แจ้งเตือนแมทหมักซ้ำ/ร้อน/เย็น/แห้ง/แฉะ · แบต 18650 ก้อนเดียวอยู่ ~1 ปี · เอกสารภาษาไทยใน `docs/`

| LUX capsule (Ø30 × 110 mm) | Inside | Mounted on a 38×28×20 cm box |
|---|---|---|
| ![](docs/images/lux_hero.jpg) | ![](docs/images/lux_cutaway.jpg) | ![](docs/images/lux_on_box.jpg) |

## What's here
| Path | What |
|---|---|
| `firmware/box_sensor/` | Arduino firmware for **Seeed XIAO ESP32-C6** — no external libraries (own DS18B20/1-Wire driver `ds18.h`), TLS certificate check against Google roots (`google_roots.h`), RTC ring buffer (24 h offline), boot-id + sequence dedupe, serial setup/calibration commands |
| `server/apps_script.gs` | Google Apps Script web app: validates a shared secret, de-duplicates, writes the sensor tab |
| `sim/` | Host simulator running the real firmware + real Apps Script — 17 fault scenarios, all passing |
| `hardware/lux/` | **LUX** capsule design (current): parametric CAD (Python + manifold3d) → STL, mesh clash checks (0 collisions), 13×7 perfboard wiring plan with automatic netlist check against `config.h`, Blender render scene, battery/BMS wiring guide (Thai, `guide/คู่มือต่อแบต_LUX.html`), CAD of the 38×28×20 cm rearing box |
| `hardware/v1.1/` | First design (rectangular enclosure, SolidWorks CAD via COM API — needs a SolidWorks helper lib not included), 16×8 perfboard plan, assembly guide (Thai) |
| `docs/` | Design plan, test report, BOM with real prices (Thai) |

## Hardware (~1,100 THB / unit)
XIAO ESP32-C6 · SHT40 · DS18B20 probe · capacitive soil-moisture v2.0 (TLC555 version) · 18650 cell + 1S BMS · AO3401 P-FET to cut sensor power in sleep · 6×6 tact switch · magnets (mount through the box wall, one Ø6 hole for the cable).

## Build
1. Firmware: Arduino core `esp32` ≥ 3.3, board `XIAO_ESP32C6`. Copy `secrets.example.h` → `secrets.h` (Wi-Fi, Apps Script URL, secret). **Never commit `secrets.h`.**
2. Server: paste `server/apps_script.gs` into a Google Sheet's Apps Script, set `SECRET`, deploy as web app.
3. CAD: `cd hardware/lux && pip install manifold3d numpy matplotlib && python make_lux.py stl` → STL + `stl/lux_check.json` (clash report).
4. Wiring: `python perfboard_lux.py ../../firmware/box_sensor/config.h guide` → top/bottom wiring images + netlist check.
5. Battery: follow `hardware/lux/guide/คู่มือต่อแบต_LUX.html` step by step (XIAO ESP32-C6 only). Do not solder with the cell inserted.
6. Serial setup (115200): `id T02`, `cal air`, `cal water`, `cal ok`, `bat 3.95`, `status`, `sleep`.

## Status
Designed and verified in simulation / CAD; first physical prototype is being built (Dec 2026). Issues and PRs welcome —
especially real-world sleep-current and Wi-Fi measurements, and adaptations for other insect-rearing setups.

## License
Code: MIT (`LICENSE`). Hardware & docs: CC BY 4.0 (`LICENSE-HARDWARE.md`).
