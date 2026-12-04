# Enclosure for the AED Monitor box

Status: **first design, 2026-12-04, not yet printed or fitted.** Made in code (parametric), so every size can be changed and the files made again. Files are in `hardware/enclosure/`:

| File | What it is |
|---|---|
| `base.stl`, `lid.stl` | The two parts to 3D print (the lid is already turned over: print it outer face down) |
| `assembled.stl` | Both parts in place, for looking at in a viewer or CAD tool |
| `make_enclosure.py` | The parametric model (sizes at the top). `pip install trimesh manifold3d numpy`, then `python3 make_enclosure.py .` (slim 2440 speaker, the default) or `python3 make_enclosure.py . --speaker 4070` (the bigger speaker) |
| `render_preview.py` | Makes the pictures below |
| `make_viewer.py` | Makes an interactive 3D viewer page (one HTML file): `python3 make_viewer.py viewer.html`. Rotate, zoom, lift the lid, show or hide each part |
| `enclosure_plan.png`, `enclosure_open.png`, `enclosure_closed.png`, `enclosure_base_front.png`, `enclosure_parts_inside.png`, `enclosure_lid_underside.png` | Layout plan and 3D views, including the parts in place |

![plan](../hardware/enclosure/enclosure_plan.png)
![open](../hardware/enclosure/enclosure_open.png)
![parts inside](../hardware/enclosure/enclosure_parts_inside.png)
![lid underside](../hardware/enclosure/enclosure_lid_underside.png)

## Design
Outside **150 x 96 x 49 mm** with the lid (178 mm wide with the two fixing ears). Walls 2.5 mm, rounded corners, lid held by four M3 self-tapping screws into corner posts.

| Part | Where and how |
|---|---|
| Raspberry Pi 3B+ | On four 5 mm standoffs (hole pattern 58 x 49 mm, M2.5 self-tapping). Micro-USB (power) opening in the front wall, SD card opening in the left wall. |
| Camera | Pocket on the inside of the **front wall** with a 9 mm window; open gap at the bottom for the ribbon cable. The front wall must face the AED's status light. |
| Microphone (INMP441) | 2.5 mm sound hole in the lid at the back left, with a seal ring underneath (press the board's sound hole against it, with a ring of foam). Far from the speaker (about 85 mm). |
| Speaker | **Default: the slim 4 ohm 2 W 2440** (40 x 20 x 5.8 mm, mounting holes 36 x 16 mm, from its drawing): four posts under the lid with M2 pilot holes, and a grille of 32 holes above the cone. The 4070 (70 x 40 mm) is the alternative (`--speaker 4070`): a grille of 112 holes, glued or foam-taped (its holes and thickness are not known; 16 mm assumed). The 2440 is quieter: cap the amplifier volume (2 W rating, the amplifier can give about 3 W into 4 ohm). |
| Amplifier (MAX98357A) | Zone behind the Pi, stuck down with foam tape; short wires to the speaker. |
| Call button | Optional 12 mm hole in the front wall (or take the button out on a cable). |
| Climate sensor, door switch | **On cables, outside the box**: two 8 mm pass-throughs in the back wall. The sensor must sit away from the Pi's heat. |
| Cooling | Floor slots under the Pi (cool air in), slots high on both side walls and the back wall (warm air out). Room for a heat sink; no fan in this design (a fan would add noise next to the microphone). |
| Fixing | Two ears with 4.5 mm holes. |
| Label | A 60 x 18 mm recess in the lid for a sticker (cabinet ID or QR code). |

## To check before printing (nominal sizes)
1. The **real sizes** of the microphone board, the amplifier board and the camera board (the pocket is 25.6 x 24.6 mm, for a Pi Camera v1 / OV5647). The 2440 speaker size is from its drawing (40 x 20 x 5.8 mm, holes 36 x 16, tolerance 0.3 mm); check that the real one has the same mounting holes and where its terminals are.
2. **Which way the front wall faces**: the camera must look at the status light, and the lens height (26 mm above the floor) must match.
3. The **call button** type: the hole is 12 mm.
4. Where the box goes: inside the cabinet next to the AED, or outside. This design is for a protected, dry, indoor spot (not weatherproof).
5. Whether the Pi 3B+ ports on the right (USB, Ethernet) need access: they do not here, because the lid comes off for service.

## Printing
PETG or ASA (not PLA, it softens near warm electronics). 0.2 mm layers, 3 walls, 20 % infill. Base open side up, lid outer face down. No supports needed. About 115 g and 53 g at full infill, less at 20 %. Print one, test-fit the Pi and the other parts before printing more.

## Not in this design (next steps)
- Outdoor or dust-proof version (gasket, IP65 box, a heat plan).
- A tamper switch on the lid, a battery pack or UPS, a clear window for the camera.
- A version for injection moulding after the pilot batch.
