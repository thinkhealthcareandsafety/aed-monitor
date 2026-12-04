# Cabinet temperature and humidity sensor

Status: **software built (4.9.0 to 4.9.3). The DHT22 is wired and reads on the real Pi (2026-12-04); the SHT40 is not yet wired.** Still to do: wire the GY-SHT40, `sudo ./install-pi.sh --climate` and reboot, `i2cdetect -y 1` (expect 44), switch it on in Settings, compare with a reference thermometer and set the offsets, add the climate values to the report and CSV. Designed on 2026-11-25. Goal: know the air temperature and humidity around the AED and alert before they leave the AED's allowed range.

## Hardware
- Sensor: **SHT31 or SHT40 (I2C)** recommended (about ±0.3 °C, ±2 % RH). BME280 or AHT20 are possible. Avoid DHT22 (timing-sensitive, unreliable on Linux).
- Wiring on the 40-pin header (physical pins; 3.3 V only, never 5 V): VIN to pin 17 (3.3 V, pin 1 is the microphone's), GND to pin 20, SDA to pin 3 (GPIO2), SCL to pin 5 (GPIO3). No clash with the INMP441 microphone (pins 12, 35, 38, 40), the door sensor (pins 9, 11), the call button (pins 13, 14) or the speaker amplifier plan.
- Wire it with the Pi properly shut down (with someone at the Pi; if the power guard is on, unmask `poweroff.target` first, see COMMANDS.md).
- Placement: in the cabinet near the AED, away from the Pi and any vent (the Pi heats its surroundings). Cable 30 to 50 cm (I2C at 100 kHz). The monitor's existing "Temperature" tile is the Pi's own CPU temperature: relabel it "Pi temperature".

## Pi set-up (one step at a time for the owner)
`dtparam=i2c_arm=on` in `/boot/firmware/config.txt` (next to the existing I2S lines), reboot (`sudo reboot`, never poweroff remotely), `sudo apt install -y i2c-tools`, then `i2cdetect -y 1` should show the sensor (SHT31 usually 0x44 or 0x45, SHT40 0x44, BME280 0x76 or 0x77). `install-pi.sh` should get a `--climate` option later.

## DHT22 (added 4.9.1, 2026-12-04)
The owner also has a DHT22 module (3 pins). Wiring: `+` to pin 17 (3.3 V), `OUT` to pin 15 (GPIO22), `-` to pin 20 (GND), see `img/dht22-wiring.png`. In Settings, Climate sensor: sensor type `dht22`, data pin 22, tick "Sensor fitted". It is read with the kernel GPIO character device (no package to install); the monitor's user must be in the `gpio` group (the default `pi`-style user is). Less reliable than the SHT40 (timing based), so the reader tries up to 4 times and checks the checksum and range.

Bench test: stop the monitor (`sudo systemctl stop aed-monitor`), run `python3 climatetest.py dht22 --count 10`, start it again. History of the first runs on the real Pi 3B+ (2026-12-04):
- 4.9.1: 3 of 5 and 1 of 5 readings worked; the rest failed with "only 37 to 39 bits". Cause: the kernel edge listener was armed after the pin was released, so the first bits were lost.
- 4.9.2 (listener armed first, start signal sent with `pinctrl`): 4 of 5. The one failure lost a single bit; the Pi's interrupt sometimes merges the 27 us pulses.
- 4.9.3 (the same signal decoded by high-pulse widths, falling-edge periods and rising-edge periods, first correct checksum wins): to be re-checked on the Pi.
Readings looked right (30.4 to 31.1 C, 62 to 84 % in a warm room); a reading of 34.5 C and 100 % was the owner breathing on the sensor. The dashboard monitor has not yet been switched to the DHT22 (Settings, Climate sensor). Known limits: a DHT22 can only be read every 2 s; keep GPIO22 (pin 15) free for it.

## Chosen module (2026-11-30)
Owner is buying the **GY-SHT40** (Probots SKU PRO6340, about Rs 299): SHT40 chip, I2C address fixed at 0x44, pins printed VIN, GND, SCL, SDA (note the order). Power it from 3.3 V. The code must support the SHT4x protocol as well as SHT3x: SHT4x measure command is the single byte 0xFD (high precision), wait about 10 ms, read 6 bytes (temperature 2 bytes + CRC, humidity 2 bytes + CRC, same CRC-8 as SHT3x); T = -45 + 175 * raw / 65535; RH = -6 + 125 * raw / 65535 (clamp 0 to 100). Do not use the internal heater in normal operation (it warms the reading). Readings of exactly 125 C and 100 % mean a wiring or address fault: treat as a failed read.

## Software plan
- Setting group `climate`: `enabled`, `sensor` (`sht3x`, later `bme280`, `aht20`), `bus` 1, `address` 0x44, `interval` 30 s, temperature offset and humidity offset (calibration), thresholds `temp_warn_low` 5, `temp_crit_low` 0, `temp_warn_high` 45, `temp_crit_high` 50 (°C), `hum_warn_high` 90 %, `hum_crit_high` 95 %, and a delay (about 10 min) before an alert so a short spike does not alarm; hysteresis to clear. Defaults come from the Defibtech DDU-2000 manual (operating and storage 0 to 50 °C, 5 to 95 % RH non-condensing, p. 53); they must become part of the AED profile (`docs/aed-profiles.md`) because other models differ.
- A reader thread like the door sensor, standard library only (open `/dev/i2c-1`, `I2C_SLAVE` ioctl, no extra Python packages). SHT3x single shot: write 0x24 0x00, wait about 15 ms, read 6 bytes (temperature 2 bytes + CRC, humidity 2 bytes + CRC); T = -45 + 175 * raw / 65535, RH = 100 * raw / 65535; check the CRC-8 (polynomial 0x31, init 0xFF) and reject bad readings. Notice `climateerr` after several failed reads.
- Also compute the dew point and warn when the cabinet temperature is within about 2 °C of it (condensation risk).
- Storage: a per-minute table (average, minimum, maximum of both values) next to `sysmin`, same retention.
- Dashboard: Overview "Cabinet" check card shows the climate (replace "door ... Wi-Fi" line or add a second line); Trends charts for temperature and humidity; events for threshold crossings; the Settings section "Climate"; the report and CSV get the values; `/api/state` gets a `climate` object.
- Alert text must say what to do (move the AED, check the air conditioning or the sun on the cabinet, silica gel or a heater for humidity).
- Tests: a fake I2C device (CRC, conversion, error handling), threshold and hysteresis logic with a fake clock, the dashboard through `tests/ui_check.js`.

## Questions for the owner
Which sensor is available, how long a cable is needed, whether cabinets are in the sun or air-conditioned (sets the thresholds), and whether a heater or fan should ever be switched by the monitor (not planned).
