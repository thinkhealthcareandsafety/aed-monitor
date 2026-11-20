# Hardware

## Parts
| Part | Notes |
|---|---|
| Raspberry Pi 3B+ | Main board |
| Camera | ov5647 now; Camera Module 3 Wide recommended (check the 15-pin cable) |
| Microphone | USB mic now; INMP441 I2S modules (2 bought) to be bench-tested |
| Push button R13-507 | Call button (planned): GPIO27 (pin 13) and GND (pin 14) |
| Door sensor | Wired NC magnetic reed switch: GPIO17 (pin 11) and GND (pin 9) |
| Speaker + MAX98357A amplifier | Planned, for the call feature |
| Power supply | 5 V, 2.5 A or better |
| SD card, acrylic case, jumper wires, breadboard | Have already; use soldered connections in the real cabinet |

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
