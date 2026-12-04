# Enclosure for the AED Monitor box (version 3, slim, 2026-12-04)

Status: **third design, not yet printed or fitted.** Slim: **96 x 96 x 32 mm** (124 mm wide with the DHT22 pocket and the fixing ears). Made in code: change a size at the top of `hardware/enclosure/make_enclosure.py`, run it, and all files are made again. Files in `hardware/enclosure/`:

| File | What it is |
|---|---|
| `base.stl`, `lid.stl` | The box and its lid with the fan vent (the lid is already turned over: print it outer face down) |
| `micpod.stl`, `micpod_back.stl` | Microphone pod and its back plate (print with the front plate on the bed, open side up) |
| `campod.stl`, `campod_back.stl` | Camera pod and its back plate |
| `assembled.stl` | Everything together, for a viewer |
| `make_enclosure.py` | The model. `pip install trimesh manifold3d numpy`, then `python3 make_enclosure.py .` |
| `render_preview.py`, `make_viewer.py` | The pictures below and the interactive 3D viewer page (`python3 make_viewer.py viewer.html`) |

![plan](../hardware/enclosure/enclosure_plan.png)
![open](../hardware/enclosure/enclosure_open.png)
![ports](../hardware/enclosure/enclosure_closed.png)
![inside](../hardware/enclosure/enclosure_parts_inside.png)
![back](../hardware/enclosure/enclosure_back.png)
![left](../hardware/enclosure/enclosure_left.png)
![pods](../hardware/enclosure/enclosure_pods.png)

## What changed from version 2 (the owner's requests)
- **Slimmer:** 32 mm high instead of 49. The fan no longer stands behind the Pi; it hangs under the lid over the low part of the board, so the box only has to be as tall as the Pi's USB ports plus a little air.
- **Fan at the top:** 40 x 40 x 10 mm under the lid, blowing **out** through a 35 mm vent (with cross ribs) in the lid. Four M3 screws go from the top through the lid into the fan; the fan comes **without screws**, so buy four M3 screws about 16 mm long. Air comes in through slots in the floor and the left wall, and leaves through the lid (warm air rises).
- **Camera cable opening on the top:** a 20 x 3 mm slot in the lid, just in front of the fan vent, above the Pi's camera (CSI) connector. The ribbon rises straight up and out. The slot position is nominal: check it on a real Pi (the connector is between the HDMI and audio jacks, near the front edge).
- **All Pi ports reach the outside, with room for Ethernet later:** right wall: **Ethernet and two USB** (the other two USB ports are on the same board stack); front wall: **power (micro-USB), HDMI, audio jack**; left wall: **SD card**. The Pi sits so that the USB and Ethernet faces are about 1 mm behind the wall opening. The openings have 0.8 mm clearance.
- **Speaker grille on the back wall** (the right wall now carries the ports). Only the slim 2440 (40 x 20 x 5.8 mm) fits there; the 4070 does not fit on a 96 mm wall.

## Design
| Part | Where and how it is fitted |
|---|---|
| Raspberry Pi 3B+ | Inside, on four 3.5 mm standoffs (holes 58 x 49 mm, M2.5 self-tapping). Ports as above. |
| Fan | Under the lid, see above. |
| Speaker 2440 | Back wall: grille holes through the wall, four posts for the speaker's own M2 screws (holes 36 x 16 mm). |
| Amplifier (MAX98357A) | Inside behind the Pi, stuck down with foam tape. |
| **Microphone (INMP441), outside** | In a pod (20.4 x 20.4 x 8 mm, 2.5 mm sound hole) on a cable to a **GX12 6-pin socket** on the back wall. The pod screws to the cabinet through two ears (M3). Foam or a rubber ring between the board and the sound hole. |
| **Camera, outside** | In a pod (30.2 x 29.2 x 12 mm, 9 mm lens window) next to the AED, on the 15-pin ribbon cable, which leaves the box **through a slot in the lid** (20 x 3 mm, above the Pi's camera connector, in front of the fan). The camera pod faces the AED status light. |
| **DHT22, slightly outside** | The module is the white sensor body on a small black board with three pins (`+`, `out`, `-`): about **42 long, 16 wide, 10 thick** in all (from the photos: nominal, measure yours and change `DHT` in `make_enclosure.py`). It lies flat in a vented pocket (47 mm long) on the outside of the **left wall**, pins towards the back, open at the top to push it in, air slots on three sides; the three wires (Dupont plugs on the pins) go through a hole in the left wall into the box. |
| **Door reed switch and call button, outside** | On cables to a **GX12 4-pin socket** (door switch 2 wires, button 2 wires) on the back wall. The switch and magnet are screwed to the cabinet door and frame. |
| Lid | Four M2.5 self-tapping screws into small bosses in the corners (the Pi's rounded corners leave room), plus a 28 x 32 mm recess for a sticker (cabinet ID or QR code). |
| Fixing | Two ears with 4.5 mm holes (the left one is in front of the DHT22 pocket, the right one beside the ports). |

**How things are held:** by screw where there is a screw (Pi, lid, fan, speaker posts, pods on the cabinet); by press fit for the pod back plates and the DHT22 pocket (a dab of hot glue or foam if loose); GX12 screw-ring sockets for the cables that must come apart. For other sockets (JST, push-lock, 3.5 mm jack) tell me the part and its hole size.

## Checks done in code (not on a real Pi)
Every part and every opening was checked by computer: none of the stand-ins for the Pi, amplifier, fan, speaker and DHT22 overlaps the box or the lid or one another; all port openings, the SD opening, the ribbon slot in the lid, the GX12 holes, the grille holes and the fan vent are open, and the walls between them are solid. All printed parts are watertight. This proves the model is consistent, **not** that the real parts fit: the sizes below are partly nominal.

## Sizes used, and where they came from
| Part | Size used | Source and confidence |
|---|---|---|
| Raspberry Pi 3B+ board and holes | 85 x 56 mm, holes 58 x 49 mm, 3.5 mm from the edges, 3 mm corner radius | The official board drawing. Sure. |
| Pi port positions and heights (Ethernet 16 x 13.5 mm at 10.25 mm from the front edge; two USB stacks 13.1 x 15.6 mm at 29 and 47 mm; power at 10.6, HDMI at 32, audio at 53.5 mm from the left end) | as listed | The official mechanical drawing **from memory, not looked up in this session**: test-fit a real Pi, or check the drawing on the Raspberry Pi site, before printing. |
| Fan 4010 | 40 x 40 x 10, holes 32 x 32 mm | [Noctua NF-A4x10 specification](https://noctua.at/en/products/fan/nf-a4x10-5v/specification) and a [generic 4010 listing](https://www.newegg.com/p/13K-00EM-00B55). **One cheaper 4010 lists 31 mm between neighbouring holes**: measure your fan and change `FAN["hole"]`. |
| DHT22 sensor body | 15.1 x 25 x 7.7 mm | [Adafruit DHT guide](https://learn.adafruit.com/dht?view=all). |
| DHT22 module (body + board + pins) | about 42 x 16 x 10 mm | **Estimated from the owner's photos, not measured.** The board is wider than the body's footprint suggests; the web shows 28 x 13 up to 40 x 15 mm boards. Measure yours. |
| INMP441 board | 14 x 14 mm, 1.6 mm thick | Only an unclear match ([Open Electronics](https://oe2.open-electronics.org/?p=46708)). **Not confirmed: measure your board.** |
| Pi camera (OV5647) board | 25 x 24 mm, lens about 9 mm high | [Adafruit](https://www.adafruit.com/products/1367) and [Arducam](https://www.arducam.com/blog/product/arducam-mini-ov5647-wide-angle-b0370/). Hole spacing not confirmed, so the pod holds the board by its outline, with no screws. |
| Speaker 2440 | 40 x 20 x 5.8 mm, holes 36 x 16 mm | The seller's drawing (tolerance 0.3 mm). |
| GX12 panel socket | 12.4 mm hole | The name means a 12 mm thread; a drawing of the cut-out was not found online. Check the socket you buy. The rear of a GX12 is about 17 mm deep, which the layout allows. |
| MAX98357A board | about 20 x 18 mm | Photo of the product page, nominal. |

## To do before printing
1. **Print the base alone first** (about 1.5 hours) and push a real Pi into it: check that every plug goes in (USB, Ethernet, power, HDMI, audio) and the SD card comes out.
2. **Measure the other parts with a caliper** (microphone board, camera board, DHT22 module, fan hole spacing, GX12 socket) and tell me; I update the numbers and make new files.
3. Decide where the pods go on the cabinet: the camera must see the AED status light.

## Printing
PETG or ASA (not PLA: it softens near warm electronics), 0.2 mm layers, 3 walls, 20 % infill, no supports. Box about 59 g and lid 32 g at full infill (less at 20 %), pods a few grams each.

## Not in this design
- An outdoor, dust-proof version (gasket, IP65 box, heat plan). The open port holes let in dust and insects.
- A tamper switch on the lid, a battery pack or UPS.
- A speed control for the fan (it runs all the time when plugged in; the microphone is outside the box so it hears less of it).
