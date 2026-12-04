#!/usr/bin/env python3
"""Parametric enclosure for the AED Monitor box (Raspberry Pi 3B+, camera, I2S microphone, amplifier, speaker).

Makes base.stl and lid.stl (and prints a short report). All sizes are in millimetres and are the parameters below:
change them, run the script again, print. Needs:  pip install trimesh manifold3d numpy

Coordinates of the assembled box: x to the right (0..150), y from the FRONT wall (y = 0, the camera side) to the back
(y = 96), z up from the floor (0..46) with the lid on top (46..49).
The sizes of the small boards (microphone, amplifier, camera, sensor) are nominal: check them against the real boards.
"""
import sys

import numpy as np
import trimesh
from trimesh import transformations as T

# ---- box ----
W, D, H = 150.0, 96.0, 46.0       # outside size of the base (width, depth, height)
WALL, FLOOR, R = 2.5, 2.5, 4.0    # wall, floor, outside corner radius
LID_T, LIP_H, LIP_W, FIT = 3.0, 2.0, 2.0, 0.3   # lid thickness, lip height and width, clearance
# ---- Raspberry Pi 3B+ (85 x 56, holes 58 x 49 mm, 3.5 mm from the board edges, M2.5) ----
PI_X, PI_Y, STAND_H = 14.0, 12.0, 5.0
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
# ---- other parts ----
CAM = dict(cx=PI_X + 45.0, cz=26.0, w=25.0, h=24.0, lens_d=9.0)         # camera board on the front wall
# speaker under the lid. 2440 = 4 ohm 2 W slim speaker, 40 x 20 x 5.8 mm, mounting holes 36 x 16 mm (from its drawing);
# 4070 = 4 ohm 3 W, 70 x 40 mm (the thickness is not known: 16 mm assumed).
SPEAKERS = {
    "2440": dict(cx=124.0, cy=47.0, w=20.0, l=40.0, t=5.8, hole_dx=16.0, hole_dy=36.0, grille_cols=[-6, -2, 2, 6],
                 grille_rows=[-15.75 + 4.5 * j for j in range(8)]),
    "4070": dict(cx=124.0, cy=47.0, w=40.0, l=70.0, t=16.0, hole_dx=0.0, hole_dy=0.0, grille_cols=[-17.5 + 5.0 * i for i in range(8)],
                 grille_rows=[-32.5 + 5.0 * j for j in range(14)]),
}
SPK = dict(SPEAKERS["2440"])
SPK_POST_H = 4.0                                                          # posts that hold the 2440 under the lid


def set_speaker(name):
    SPK.clear()
    SPK.update(SPEAKERS[name])
    SPK["name"] = name
MIC = dict(x=20.0, y=82.0)                                               # microphone sound hole in the lid
BUTTON_D, CABLE_D = 12.0, 8.0                                            # optional button hole, cable pass-throughs


def box(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box(extents=(x1 - x0, y1 - y0, z1 - z0))
    b.apply_translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    return b


def cyl(x, y, z0, z1, r, axis="z", sections=48):
    """Cylinder: axis z from z0 to z1 at (x, y); axis y: from y0=z0 to y1=z1 at (x, z=y)."""
    c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=sections)
    if axis == "z":
        c.apply_translation((x, y, (z0 + z1) / 2))
    elif axis == "y":
        c.apply_transform(T.rotation_matrix(np.pi / 2, (1, 0, 0)))
        c.apply_translation((x, (z0 + z1) / 2, y))
    else:
        c.apply_transform(T.rotation_matrix(np.pi / 2, (0, 1, 0)))
        c.apply_translation(((z0 + z1) / 2, x, y))
    return c


def union(parts):
    return trimesh.boolean.union(parts, engine="manifold")


def diff(a, tools):
    return trimesh.boolean.difference([a] + list(tools), engine="manifold")


def rrect(x0, x1, y0, y1, z0, z1, r):
    parts = [box(x0 + r, x1 - r, y0, y1, z0, z1), box(x0, x1, y0 + r, y1 - r, z0, z1)]
    for cx in (x0 + r, x1 - r):
        for cy in (y0 + r, y1 - r):
            parts.append(cyl(cx, cy, z0, z1, r))
    return union(parts)


def make_base():
    body = diff(rrect(0, W, 0, D, 0, H, R), [rrect(WALL, W - WALL, WALL, D - WALL, FLOOR, H + 1, max(R - WALL, 1.0))])
    add = []
    # corner posts for the lid screws (M3 self-tapping, 2.6 mm pilot hole)
    posts = [(5.0, 5.0), (W - 5.0, 5.0), (5.0, D - 5.0), (W - 5.0, D - 5.0)]
    for px, py in posts:
        add.append(cyl(px, py, FLOOR - 0.1, H, 3.5))
    # standoffs for the Pi (M2.5 self-tapping, 2.2 mm pilot hole)
    for hx, hy in PI_HOLES:
        add.append(cyl(PI_X + hx, PI_Y + hy, FLOOR - 0.1, FLOOR + STAND_H, 3.0))
    # camera pocket on the inside of the front wall: top and side walls, bottom wall with a gap for the ribbon cable
    cw, ch, t, dep = CAM["w"] + 0.6, CAM["h"] + 0.6, 1.6, 5.0
    cx, cz = CAM["cx"], CAM["cz"]
    y0 = WALL - 0.1
    add.append(box(cx - cw / 2 - t, cx - cw / 2, y0, WALL + dep, cz - ch / 2 - t, cz + ch / 2 + t))      # left
    add.append(box(cx + cw / 2, cx + cw / 2 + t, y0, WALL + dep, cz - ch / 2 - t, cz + ch / 2 + t))      # right
    add.append(box(cx - cw / 2, cx + cw / 2, y0, WALL + dep, cz + ch / 2, cz + ch / 2 + t))              # top
    add.append(box(cx - cw / 2, cx - 10.0, y0, WALL + dep, cz - ch / 2 - t, cz - ch / 2))                # bottom, left part
    add.append(box(cx + 10.0, cx + cw / 2, y0, WALL + dep, cz - ch / 2 - t, cz - ch / 2))                # bottom, right part
    # ears with screw holes for fixing the box in the cabinet
    for x0, x1 in ((-14.0, 2.0), (W - 2.0, W + 14.0)):
        add.append(box(x0, x1, 38.0, 58.0, 0.0, 3.0))
    body = union([body] + add)

    cut = []
    for px, py in posts:
        cut.append(cyl(px, py, H - 12.0, H + 1, 1.3))
    for hx, hy in PI_HOLES:
        cut.append(cyl(PI_X + hx, PI_Y + hy, FLOOR + 1.0, FLOOR + STAND_H + 1, 1.1))
    for ex in (-7.0, W + 7.0):
        cut.append(cyl(ex, 48.0, -1.0, 4.0, 2.25))
    # front wall: camera window, micro-USB (power) opening, optional button hole
    cut.append(cyl(cx, cz, -1.0, WALL + 1.0, CAM["lens_d"] / 2, axis="y"))
    cut.append(box(PI_X + 10.6 - 5.0, PI_X + 10.6 + 5.0, -1.0, WALL + 1.0, FLOOR + STAND_H + 0.5, FLOOR + STAND_H + 6.5))
    cut.append(cyl(125.0, 22.0, -1.0, WALL + 1.0, BUTTON_D / 2, axis="y"))
    # back wall: two cable pass-throughs (climate sensor, door switch, call button)
    for x in (45.0, 95.0):
        cut.append(cyl(x, 25.0, D - WALL - 1.0, D + 1.0, CABLE_D / 2, axis="y"))
    # left wall: opening for the SD card
    cut.append(box(-1.0, WALL + 1.0, PI_Y + 28.0 - 8.0, PI_Y + 28.0 + 8.0, FLOOR + 1.0, FLOOR + STAND_H + 5.0))
    # vents: floor slots under the Pi, slots high on the side and back walls (cool air in low, warm air out high)
    for i in range(8):
        cut.append(box(28.0 + 8.0 * i - 1.5, 28.0 + 8.0 * i + 1.5, 30.0, 50.0, -1.0, FLOOR + 1.0))
    for j in range(5):
        y = 20.0 + 14.0 * j
        cut.append(box(-1.0, WALL + 1.0, y - 6.0, y + 6.0, 34.0, 38.0))
        cut.append(box(W - WALL - 1.0, W + 1.0, y - 6.0, y + 6.0, 34.0, 38.0))
    for i in range(4):
        x = 30.0 + 26.0 * i
        cut.append(box(x - 6.0, x + 6.0, D - WALL - 1.0, D + 1.0, 36.0, 40.0))
    return diff(body, cut)


def make_lid():
    z0 = H
    plate = rrect(0, W, 0, D, z0, z0 + LID_T, R)
    ring = diff(rrect(WALL + FIT, W - WALL - FIT, WALL + FIT, D - WALL - FIT, z0 - LIP_H, z0 + 0.1, max(R - WALL, 1.0)),
                [rrect(WALL + FIT + LIP_W, W - WALL - FIT - LIP_W, WALL + FIT + LIP_W, D - WALL - FIT - LIP_W,
                       z0 - LIP_H - 1, z0 + 1, 1.0)])
    for px, py in ((5.0, 5.0), (W - 5.0, 5.0), (5.0, D - 5.0), (W - 5.0, D - 5.0)):      # notches so the lip clears the posts
        ring = diff(ring, [cyl(px, py, z0 - LIP_H - 1, z0 + 1, 5.0)])
    parts = [plate, ring, cyl(MIC["x"], MIC["y"], z0 - 4.0, z0 + 0.1, 5.0)]               # seal ring for the microphone
    if SPK["hole_dx"]:                                                                      # four posts for the slim speaker's screws
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                parts.append(cyl(SPK["cx"] + sx * SPK["hole_dx"], SPK["cy"] + sy * SPK["hole_dy"], z0 - SPK_POST_H, z0 + 0.1, 2.5))
    lid = union(parts)
    cut = []
    for px, py in ((5.0, 5.0), (W - 5.0, 5.0), (5.0, D - 5.0), (W - 5.0, D - 5.0)):
        cut.append(cyl(px, py, z0 - 5.0, z0 + LID_T + 1, 1.7))
        cut.append(cyl(px, py, z0 + LID_T - 1.5, z0 + LID_T + 1, 3.25))                    # screw head recess
    cut.append(cyl(MIC["x"], MIC["y"], z0 - 5.0, z0 + LID_T + 1, 1.25))                    # microphone sound hole
    if SPK["hole_dx"]:                                                                      # pilot holes for M2 self-tapping screws
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                cut.append(cyl(SPK["cx"] + sx * SPK["hole_dx"], SPK["cy"] + sy * SPK["hole_dy"], z0 - SPK_POST_H - 0.1, z0 + 1.9, 0.85, sections=16))
    for gx in SPK["grille_cols"]:                                                           # speaker grille
        for gy in SPK["grille_rows"]:
            cut.append(cyl(SPK["cx"] + gx, SPK["cy"] + gy, z0 - 1.0, z0 + LID_T + 1, 1.2, sections=16))
    cut.append(box(30.0, 90.0, 30.0, 48.0, z0 + LID_T - 0.6, z0 + LID_T + 1))             # sticker recess (cabinet ID or QR code), over the Pi
    return diff(lid, cut)


def parts():
    """Simple stand-ins for the real parts (nominal sizes), to check the fit: list of (name, mesh, colour)."""
    z_pi = FLOOR + STAND_H
    pi = [box(PI_X, PI_X + 85, PI_Y, PI_Y + 56, z_pi, z_pi + 1.4),
          box(PI_X + 85 - 17, PI_X + 87, PI_Y + 22, PI_Y + 36, z_pi + 1.4, z_pi + 17.4),      # USB
          box(PI_X + 85 - 17, PI_X + 87, PI_Y + 38, PI_Y + 52, z_pi + 1.4, z_pi + 17.4),      # USB
          box(PI_X + 85 - 21, PI_X + 86, PI_Y + 3, PI_Y + 19, z_pi + 1.4, z_pi + 15.9),       # Ethernet
          box(PI_X + 7, PI_X + 58, PI_Y + 51, PI_Y + 55, z_pi + 1.4, z_pi + 10.4),            # 40-pin header
          box(PI_X + 10.6 - 4, PI_X + 10.6 + 4, PI_Y - 1.5, PI_Y + 5, z_pi + 1.4, z_pi + 4.9)]  # micro-USB power
    cam_y = WALL + 0.3
    cam = [box(CAM["cx"] - CAM["w"] / 2, CAM["cx"] + CAM["w"] / 2, cam_y, cam_y + 1.2, CAM["cz"] - CAM["h"] / 2, CAM["cz"] + CAM["h"] / 2),
           cyl(CAM["cx"], CAM["cz"], cam_y - 0.2, cam_y + 5.5, 4.0, axis="y")]
    amp = [box(62, 82, 70, 88, FLOOR + 1.0, FLOOR + 2.6), box(72, 82, 71, 80, FLOOR + 2.6, FLOOR + 11.6)]
    mic = [box(MIC["x"] - 7, MIC["x"] + 7, MIC["y"] - 7, MIC["y"] + 7, H - 6.0, H - 4.4)]
    ztop = H - (SPK_POST_H if SPK["hole_dx"] else 0)
    spk = [box(SPK["cx"] - SPK["w"] / 2, SPK["cx"] + SPK["w"] / 2, SPK["cy"] - SPK["l"] / 2, SPK["cy"] + SPK["l"] / 2, ztop - 1.2, ztop),
           box(SPK["cx"] - SPK["w"] / 2 + 2, SPK["cx"] + SPK["w"] / 2 - 2, SPK["cy"] - SPK["l"] / 2 + 2, SPK["cy"] + SPK["l"] / 2 - 2,
               ztop - SPK["t"], ztop - 1.2)]
    return [("Raspberry Pi 3B+", trimesh.util.concatenate(pi), (0.20, 0.62, 0.30)),
            ("Camera", trimesh.util.concatenate(cam), (0.55, 0.30, 0.75)),
            ("Amplifier", trimesh.util.concatenate(amp), (0.85, 0.28, 0.28)),
            ("Microphone", trimesh.util.concatenate(mic), (0.90, 0.72, 0.15)),
            ("Speaker " + SPK.get("name", "2440"), trimesh.util.concatenate(spk), (0.20, 0.45, 0.95))]


def report(name, m):
    lo, hi = m.bounds
    print("%s: %d triangles, watertight=%s, size %.1f x %.1f x %.1f mm, volume %.0f cm3 (about %.0f g of plastic at 100%%)" %
          (name, len(m.faces), m.is_watertight, *(hi - lo), m.volume / 1000.0, m.volume / 1000.0 * 1.25))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    if "--speaker" in sys.argv:
        set_speaker(sys.argv[sys.argv.index("--speaker") + 1])
    else:
        set_speaker("2440")
    print("speaker:", SPK["name"])
    base, lid = make_base(), make_lid()
    report("base", base)
    report("lid", lid)
    base.export(out + "/base.stl")
    flipped = lid.copy()                       # print the lid with its outer face on the bed
    flipped.apply_transform(T.rotation_matrix(np.pi, (1, 0, 0)))
    flipped.apply_translation((0, 0, -flipped.bounds[0][2]))
    flipped.export(out + "/lid.stl")
    trimesh.util.concatenate([base, lid]).export(out + "/assembled.stl")
    print("wrote base.stl, lid.stl (print orientation) and assembled.stl in", out)
