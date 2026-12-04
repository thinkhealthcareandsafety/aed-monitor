# Hardware

## Parts (updated 2026-12-04)
Status: **Working** = fitted and tested on the Pi. **Chosen** = decided, not yet wired or tested. **Option** = not decided.

| Part | Status | Pins and notes |
|---|---|---|
| Raspberry Pi 3B+ (Raspberry Pi OS, Debian 13) | Working | Main board. Wi-Fi on board. |
| microSD card | Working | A high-endurance card is recommended for the real cabinets. |
| Power supply 5 V, 2.5 A or better | Working | Short, good cable (a weak supply causes random failures). |
| Camera (OV5647, Pi Camera v1 type) and 15-pin ribbon cable | Working | Watches the AED status light. Camera Module 3 Wide is a recommended upgrade. |
| INMP441 I2S microphone | Working | VDD pin 1 (3.3 V), GND pin 34, SCK pin 12, WS pin 35, SD pin 38, L/R to GND. Sound hole kept clear. |
| Door reed switch (normally closed) | Working (bench) | Pin 11 (GPIO17) and pin 9 (GND). |
| Call button R13-507 | Wired, not yet tested | Pin 13 (GPIO27) and pin 14 (GND). Hold 3 s. |
| DHT22 / AM2302 module (3 pins) | Working (bench test) | `+` pin 17 (3.3 V), `OUT` pin 15 (GPIO22), `-` pin 20 (GND). Diagram: `img/dht22-wiring.png`. |
| GY-SHT40 temperature and humidity sensor (Probots PRO6340, about Rs 299) | Chosen | I2C: VIN pin 17, GND pin 20, SDA pin 3, SCL pin 5. The better sensor than the DHT22. |
| MAX98357A I2S amplifier | Chosen | VIN 5 V (pin 2), GND, BCLK pin 12 and LRC pin 35 (shared with the microphone), DIN pin 40 (GPIO21). |
| Speaker: 4070, 4 ohm 3 W (40 x 70 mm, about Rs 249), or slim 2440, 4 ohm 2 W (40 x 20 x 5.8 mm) | Chosen (pick one) | On the amplifier's screw terminal. Cap the volume. |
| Fan 5 V 4010 (2-pin plug, 40 x 40 x 10) | Option | Pins 4 (5 V) and 6 (GND). Mounted on the lid in enclosure version 3 (M3 screws, not included). Only if the Pi runs hot. A heat sink is silent. |
| Enclosure: slim 3D-printed box (96 x 96 x 32 mm) with the fan on the lid, lid and two outside pods (microphone, camera), PETG or ASA | Designed (version 3), not printed | `hardware/enclosure/`, see `enclosure.md`. The old acrylic case is for the bench only. |
| GX12 panel sockets (6-pin for the microphone, 2 or 3-pin for the door switch) and M3 screws for the fan (4010 fans come without screws) | Needed | See `enclosure.md`. |
| Wires and small parts | Needed | Dupont jumpers, Wago 221 connectors (3.3 V block and GND block), 2-core cable for the button and switch, heat-shrink, M3 and M2.5 screws, foam tape. |

Not used (decided against or only an idea): USB microphone, 4G module (not for now), AHT20 or BME280 sensors, HX711 weight sensor (idea), battery pack or UPS (option).

Software parts: Tailscale (remote access), baresip (calls), Python standard library for the monitor.

Soldering: header pins on the INMP441 and the amplifier; wires to the button lugs.

## Pictures
- Cabinet layout: ![cabinet](img/cabinet_layout.png)
- Door sensor wiring: ![door sensor](img/door_sensor_wiring.png)
- Speaker amplifier wiring: ![amplifier](img/max98357a_wiring_pi3bplus.png)
- INMP441 microphone wiring (VDD pin 1, GND pin 34, SCK pin 12, WS pin 35, SD pin 38, L/R to GND): ![microphone](img/inmp441_wiring_pi3bplus.png)
  The pins on the module must be soldered; keep the small sound hole on the back clear.
- Call button wiring (GPIO27 = pin 13, GND = pin 14): ![button](img/button_wiring.png)

Microphone status (2026-11): the INMP441 works on the Pi 3B+ (overlay `googlevoicehat-soundcard`, card `sndrpigooglevoi`, left channel). Its solder joints must be separate (no bridges). The monitor uses `audio.device = plughw:CARD=sndrpigooglevoi,DEV=0`; the detector needs recalibration for this microphone (`beepcal.py`).

The door sensor is working (hardware tested 2026-11-20, software in 4.4.0). The call button and the speaker are planned and not yet in the code.
