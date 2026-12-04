# Enclosure for the AED Monitor box (version 2, 2026-12-04)

Status: **second design, not yet printed or fitted.** Made in code (parametric): change a size at the top of `hardware/enclosure/make_enclosure.py`, run it, and all files are made again. Files in `hardware/enclosure/`:

| File | What it is |
|---|---|
| `base.stl`, `lid.stl` | The box and its lid (the lid is already turned over: print it outer face down) |
| `micpod.stl`, `micpod_back.stl` | Microphone pod and its back plate (print with the front plate on the bed, open side up) |
| `campod.stl`, `campod_back.stl` | Camera pod and its back plate |
| `assembled.stl` | Everything together, for a viewer |
| `make_enclosure.py` | The model. `pip install trimesh manifold3d numpy`, `python3 make_enclosure.py .` (slim 2440 speaker, the default) or `... . --speaker 4070` |
| `render_preview.py`, `make_viewer.py` | The pictures below and the interactive 3D viewer page (`python3 make_viewer.py viewer.html`) |

![plan](../hardware/enclosure/enclosure_plan.png)
![open](../hardware/enclosure/enclosure_open.png)
![inside](../hardware/enclosure/enclosure_parts_inside.png)
![back](../hardware/enclosure/enclosure_back.png)
![right](../hardware/enclosure/enclosure_right.png)
![pods](../hardware/enclosure/enclosure_pods.png)

## Design (the owner's layout)
Box **150 x 96 x 49 mm** with the lid (112 mm deep with the DHT22 pocket, 178 mm wide with the fixing ears). Walls 2.5 mm, lid on four M3 self-tapping screws into corner posts.

| Part | Where and how it is fitted |
|---|---|
| Raspberry Pi 3B+ | Inside, on four 5 mm standoffs (holes 58 x 49 mm, M2.5 self-tapping screws). Micro-USB (power) opening in the front wall, SD card opening in the left wall. |
| Fan 40 x 40 x 10 mm | Inside the **back wall**, blowing air **out** through a 35 mm vent (cross ribs); four M3 screws from outside through holes 32 x 32 mm apart. The fan comes **without screws**: buy four M3 screws about 16 mm long (wall 2.5 + fan 10 + thread) and nuts, or use them self-tapping into the fan frame. Air comes in through slots in the floor and the left wall. |
| Speaker (default the slim 2440, 40 x 20 x 5.8 mm) | On the **right side wall**: grille holes through the wall, four posts with M2 pilot holes for the speaker's own screws (holes 36 x 16 mm). The 4070 (70 x 40 mm, thickness assumed 16 mm) is the alternative: a bigger grille, glued or foam-taped. |
| Amplifier (MAX98357A) | Inside next to the speaker, stuck down with foam tape. |
| **Microphone (INMP441), outside** | In a **pod** (20.4 x 20.4 x 8 mm, 2.5 mm sound hole) on a cable to a **GX12 6-pin socket** on the back wall. The pod screws to the cabinet through two ears (M3). Put foam or a rubber ring between the board and the sound hole. |
| **Camera, outside** | In a **pod** (30.2 x 29.2 x 12 mm, 9 mm lens window) next to the AED, on the 15-pin ribbon cable, which enters the box through a slot in the front wall (20 x 3 mm). The camera pod faces the AED status light. |
| **DHT22, slightly outside** | In a vented pocket on the **outside of the back wall** (pocket 22 x 12 mm, air slots on three sides, open at the top to push the module in, three wires through a hole into the box). |
| **Door reed switch, outside** | On its own cable to a **GX12 2 or 3-pin socket** on the back wall; the switch and magnet are screwed to the cabinet door and frame. |
| Call button | Optional 12 mm hole in the front wall, or a button on a cable. |
| Fixing | Two ears with 4.5 mm holes. |
| Label | A 60 x 18 mm recess in the lid for a sticker (cabinet ID or QR code). |

**How things are held:** by screw where there is a screw (Pi, lid, fan, speaker posts, pods on the cabinet); by push or press fit for the pod back plates and the DHT22 pocket (a dab of hot glue or foam if loose); and **GX12 panel sockets** (screw-ring sockets) for the cables that must come apart. If you want other sockets (for example JST or push-lock), tell me the part and its hole size and I will change the holes.

## Sizes used, and where they came from
| Part | Size used | Source and confidence |
|---|---|---|
| Raspberry Pi 3B+ | 85 x 56 mm, holes 58 x 49 mm, 3.5 mm from the edges | The official board drawing. Sure. |
| Fan 4010 | 40 x 40 x 10, holes 32 x 32 mm | [Noctua NF-A4x10 specification](https://noctua.at/en/products/fan/nf-a4x10-5v/specification) and a [generic 4010 listing](https://www.newegg.com/p/13K-00EM-00B55). **One cheaper 4010 lists 31 mm between neighbouring holes**, so measure your fan and change `FAN["hole"]`. |
| DHT22 sensor body | 15.1 x 25 x 7.7 mm | [Adafruit DHT guide](https://learn.adafruit.com/dht?view=all) (body size). Your module's circuit board may be bigger (the web shows 28 x 13 up to 40 x 15 mm for different modules): measure it. |
| INMP441 board | 14 x 14 mm, thickness 1.6 mm | Only an unclear match ([Open Electronics lists 14 mm](https://oe2.open-electronics.org/?p=46708)). **Not confirmed: measure your board.** |
| Pi camera (OV5647) board | 25 x 24 mm, lens about 9 mm high | [Adafruit](https://www.adafruit.com/products/1367) and [Arducam](https://www.arducam.com/blog/product/arducam-mini-ov5647-wide-angle-b0370/) (25 x 24 mm, 2 mm screws). **Hole spacing not confirmed**, so the pod holds the board by its outline, with no screws. |
| Speaker 2440 | 40 x 20 x 5.8 mm, holes 36 x 16 mm | The seller's drawing (tolerance 0.3 mm). |
| Speaker 4070 | 70 x 40 mm | The product name; thickness and holes **not known**. |
| GX12 panel socket | 12.4 mm hole | The name means a 12 mm thread; **a drawing of the cut-out was not found online**. Check the socket you buy. |
| MAX98357A board | about 20 x 18 mm | Photo of the product page, nominal. |

## To do before printing
1. **Measure the real parts with a caliper** (microphone board, camera board, DHT22 module, fan hole spacing, speaker, GX12 socket) and tell me; I update the numbers and make new files.
2. Decide the position of the pods on the cabinet: the camera must see the AED status light.
3. Print one set, test-fit everything, then print more.

## Printing
PETG or ASA (not PLA: it softens near warm electronics), 0.2 mm layers, 3 walls, 20 % infill, no supports. Box about 120 g and lid 55 g at full infill (less at 20 %), pods a few grams each.

## Not in this design
- An outdoor, dust-proof version (gasket, IP65 box, heat plan).
- A tamper switch on the lid, a battery pack or UPS.
- A speed control for the fan (it runs all the time when plugged in; the fan adds noise, which is why the microphone is outside the box).
