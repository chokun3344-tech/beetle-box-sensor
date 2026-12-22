# Firmware simulator

Runs the **real** firmware (`../firmware/box_sensor/box_sensor.ino`) on a host-side HAL with simulated hardware
(bit-level 1-Wire DS18B20, SHT40/SCD41/BH1750 I2C models, battery OCV curve, Wi-Fi/HTTP faults, deep-sleep with
`RTC_DATA_ATTR` persistence) and replays every HTTP post through the **real** Google Apps Script (`../server/apps_script.gs`) in Node.

```
mkdir -p build && cp ../firmware/box_sensor/{config.h,ds18.h,google_roots.h,secrets.example.h} build/ && cp ../firmware/box_sensor/box_sensor.ino build/fw.cpp
g++ -std=c++17 -O2 -w -Ihal -Ibuild build/fw.cpp hal/simhal.cpp -o build/boxsim
python3 scenarios.py      # needs node; writes sim_report.json
```
Linux/WSL only (uses GNU ld `__start_rtcdata` section symbols). 17 scenarios: Wi-Fi outage 12 h, lost HTTP response
(dedupe by boot id + sequence), sensor hot-unplug, low battery cut-off, fermenting substrate alert, battery-life estimate, …
