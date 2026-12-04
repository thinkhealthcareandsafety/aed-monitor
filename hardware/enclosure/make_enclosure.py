#!/usr/bin/env python3
"""Parametric enclosure v2 for the AED Monitor box: Raspberry Pi 3B+, amplifier, speaker on the side wall and a 40 x 40 x 10 mm fan inside;
the microphone and the camera sit OUTSIDE in small pods on cables; the DHT22 sits in a vented pocket on the outside of the back wall;
the door reed switch is outside on a cable. Makes base.stl, lid.stl, micpod.stl, micpod_back.stl, campod.stl, campod_back.stl, assembled.stl.

All sizes are millimetres and are the parameters below: change one, run again, print.  Needs: pip install trimesh manifold3d numpy
Coordinates of the assembled box: x to the right (0..150), y from the FRONT wall (y = 0) to the BACK wall (y = 96), z up (floor 0, lid on top at 46..49).
Sizes marked "nominal" are from the web or a datasheet and not yet checked with a caliper on your boards (see docs/enclosure.md).
"""
import sys

import numpy as np
import trimesh
from trimesh import transformations as T

# ---- box ----
W, D, H = 150.0, 96.0, 46.0
WALL, FLOOR, R = 2.5, 2.5, 4.0
LID_T, LIP_H, LIP_W, FIT = 3.0, 2.0, 2.0, 0.3
# ---- Raspberry Pi 3B+ (85 x 56, holes 58 x 49 mm, 3.5 mm from the edges, M2.5) ----
PI_X, PI_Y, STAND_H = 14.0, 12.0, 5.0
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
# ---- fan 40 x 40 x 10 on the back wall, blowing OUT (air comes in through the floor slots): holes 32 x 32 mm, M3 screws from outside ----
FAN = dict(cx=75.0, cz=23.5, size=40.0, thick=10.0, hole=32.0, hole_d=3.4, vent_d=35.0)
# ---- speaker on the RIGHT side wall (grille through the wall, cone faces outward). 2440 = 4 ohm 2 W, 40 x 20 x 5.8, holes 36 x 16; 4070 = 4 ohm 3 W, 70 x 40 ----
SPEAKERS = {
    "2440": dict(cy=47.0, cz=24.0, l=40.0, w=20.0, t=5.8, hole_l=36.0, hole_w=16.0,
                 grille_y=[-15.75 + 4.5 * j for j in range(8)], grille_z=[-6.0, -2.0, 2.0, 6.0]),
    "4070": dict(cy=47.0, cz=24.0, l=70.0, w=40.0, t=16.0, hole_l=0.0, hole_w=0.0,
                 grille_y=[-32.5 + 5.0 * j for j in range(14)], grille_z=[-17.5 + 5.0 * i for i in range(8)]),
}
SPK = dict(SPEAKERS["2440"])
SPK_POST = 4.0
# ---- connectors on the back wall: GX12 panel sockets (12 mm thread, hole nominal 12.4) for the microphone (6 pins) and the door switch (2 or 3 pins) ----
GX12 = dict(d=12.4, pos=[(18.0, 24.0), (36.0, 24.0)])
# ---- DHT22 module in a vented pocket on the outside of the back wall (module body 15.1 x 25 x 7.7, nominal) ----
NOSE = dict(x0=108.0, x1=142.0, z0=8.0, z1=40.0, depth=16.0, wall=2.0)
# ---- other ----
CAM_SLOT = dict(cx=PI_X + 45.0, w=20.0, z0=10.0, z1=13.0)     # slot in the front wall for the camera ribbon cable
BUTTON_D = 12.0                                                # optional call-button hole in the front wall
# ---- pods (separate printed parts) ----
PODS = {
    "mic": dict(inner=(16.4, 16.4, 6.0), hole_d=2.5, notch=6.0, board=(14.0, 14.0, 1.6)),         # INMP441 board 14 x 14 (nominal)
    "cam": dict(inner=(26.2, 25.2, 10.0), hole_d=9.0, notch=18.0, board=(25.0, 24.0, 1.0)),       # Pi Camera v1 board 25 x 24, lens 9 mm high
}
POD_FRONT, POD_WALL, POD_EAR, POD_EAR_T = 2.0, 2.0, 9.0, 2.4


def set_speaker(name):
    SPK.clear()
    SPK.update(SPEAKERS[name])
    SPK["name"] = name


def box(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box(extents=(x1 - x0, y1 - y0, z1 - z0))
    b.apply_translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    return b


def cyl(x, y, z0, z1, r, sections=48):
    """Cylinder along z from z0 to z1 at (x, y)."""
    c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=sections)
    c.apply_translation((x, y, (z0 + z1) / 2))
    return c


def cyly(x, z, y0, y1, r, sections=48):
    """Cylinder along y from y0 to y1 at (x, z)."""
    c = trimesh.creation.cylinder(radius=r, height=y1 - y0, sections=sections)
    c.apply_transform(T.rotation_matrix(np.pi / 2, (1, 0, 0)))
    c.apply_translation((x, (y0 + y1) / 2, z))
    return c


def cylx(y, z, x0, x1, r, sections=48):
    """Cylinder along x from x0 to x1 at (y, z)."""
    c = trimesh.creation.cylinder(radius=r, height=x1 - x0, sections=sections)
    c.apply_transform(T.rotation_matrix(np.pi / 2, (0, 1, 0)))
    c.apply_translation(((x0 + x1) / 2, y, z))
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


POSTS = [(5.0, 5.0), (W - 5.0, 5.0), (5.0, D - 5.0), (W - 5.0, D - 5.0)]


def make_base():
    body = diff(rrect(0, W, 0, D, 0, H, R), [rrect(WALL, W - WALL, WALL, D - WALL, FLOOR, H + 1, max(R - WALL, 1.0))])
    add = []
    for px, py in POSTS:                                                   # lid screw posts (M3 self-tapping)
        add.append(cyl(px, py, FLOOR - 0.1, H, 3.5))
    for hx, hy in PI_HOLES:                                                # Pi standoffs (M2.5 self-tapping)
        add.append(cyl(PI_X + hx, PI_Y + hy, FLOOR - 0.1, FLOOR + STAND_H, 3.0))
    for x0, x1 in ((-14.0, 2.0), (W - 2.0, W + 14.0)):                     # fixing ears
        add.append(box(x0, x1, 38.0, 58.0, 0.0, 3.0))
    if SPK["hole_l"]:                                                      # posts that hold the slim speaker against the side wall
        for sy in (-0.5, 0.5):
            for sz in (-0.5, 0.5):
                add.append(cylx(SPK["cy"] + sy * SPK["hole_l"], SPK["cz"] + sz * SPK["hole_w"], W - WALL - SPK_POST, W - WALL + 0.1, 2.5))
    n = NOSE                                                               # the DHT22 pocket on the outside of the back wall
    add.append(box(n["x0"], n["x1"], D - 0.1, D + n["depth"], n["z0"], n["z1"]))
    body = union([body] + add)

    cut = []
    for px, py in POSTS:
        cut.append(cut_post := cyl(px, py, H - 12.0, H + 1, 1.3))
    for hx, hy in PI_HOLES:
        cut.append(cyl(PI_X + hx, PI_Y + hy, FLOOR + 1.0, FLOOR + STAND_H + 1, 1.1))
    for ex in (-7.0, W + 7.0):
        cut.append(cyl(ex, 48.0, -1.0, 4.0, 2.25))
    # front wall: micro-USB (power) opening, ribbon slot for the camera, optional button hole
    cut.append(box(PI_X + 10.6 - 5.0, PI_X + 10.6 + 5.0, -1.0, WALL + 1.0, FLOOR + STAND_H + 0.5, FLOOR + STAND_H + 6.5))
    cut.append(box(CAM_SLOT["cx"] - CAM_SLOT["w"] / 2, CAM_SLOT["cx"] + CAM_SLOT["w"] / 2, -1.0, WALL + 1.0, CAM_SLOT["z0"], CAM_SLOT["z1"]))
    cut.append(cyly(125.0, 22.0, -1.0, WALL + 1.0, BUTTON_D / 2))
    # left wall: SD card opening and air slots
    cut.append(box(-1.0, WALL + 1.0, PI_Y + 28.0 - 8.0, PI_Y + 28.0 + 8.0, FLOOR + 1.0, FLOOR + STAND_H + 5.0))
    for j in range(5):
        y = 20.0 + 14.0 * j
        cut.append(box(-1.0, WALL + 1.0, y - 6.0, y + 6.0, 34.0, 38.0))
    # floor slots under the Pi: cool air comes in here
    for i in range(8):
        cut.append(box(28.0 + 8.0 * i - 1.5, 28.0 + 8.0 * i + 1.5, 30.0, 50.0, -1.0, FLOOR + 1.0))
    # back wall: fan vent and screw holes, GX12 sockets
    f = FAN
    cut.append(cyly(f["cx"], f["cz"], D - WALL - 1.0, D + 1.0, f["vent_d"] / 2))
    for sx in (-0.5, 0.5):
        for sz in (-0.5, 0.5):
            cut.append(cyly(f["cx"] + sx * f["hole"], f["cz"] + sz * f["hole"], D - WALL - 1.0, D + 1.0, f["hole_d"] / 2, sections=24))
    for gx, gz in GX12["pos"]:
        cut.append(cyly(gx, gz, D - WALL - 1.0, D + 1.0, GX12["d"] / 2))
    # DHT22 pocket: open at the top, air slots on three sides, a hole for the three wires into the box
    n = NOSE
    ix0, ix1 = n["x0"] + n["wall"] + 4.0, n["x1"] - n["wall"] - 4.0                  # pocket 22 wide
    cut.append(box(ix0, ix1, D - 0.01, D + n["depth"] - n["wall"], n["z0"] + n["wall"], n["z1"] + 1.0))
    for z in (14.0, 20.0, 26.0, 32.0):
        cut.append(box(n["x0"] - 1.0, n["x0"] + n["wall"] + 5.0, D + 3.0, D + 11.0, z, z + 3.0))
        cut.append(box(n["x1"] - n["wall"] - 5.0, n["x1"] + 1.0, D + 3.0, D + 11.0, z, z + 3.0))
    for z in (14.0, 22.0, 30.0):
        cut.append(box(ix0 + 1.0, ix1 - 1.0, D + n["depth"] - n["wall"] - 1.0, D + n["depth"] + 1.0, z, z + 3.0))
    cut.append(box(120.0, 130.0, D - WALL - 1.0, D + 1.0, 20.0, 28.0))
    # right wall: speaker grille (holes through the wall)
    for gy in SPK["grille_y"]:
        for gz in SPK["grille_z"]:
            cut.append(cylx(SPK["cy"] + gy, SPK["cz"] + gz, W - WALL - 1.0, W + 1.0, 1.2, sections=16))
    if SPK["hole_l"]:                                                      # M2 pilot holes in the speaker posts
        for sy in (-0.5, 0.5):
            for sz in (-0.5, 0.5):
                cut.append(cylx(SPK["cy"] + sy * SPK["hole_l"], SPK["cz"] + sz * SPK["hole_w"], W - WALL - SPK_POST - 0.1, W - WALL + 1.9, 0.85, sections=16))
    base = diff(body, cut)
    # ribs and hub across the fan vent (so the grille is not an open hole)
    r = f["vent_d"] / 2
    ribs = [box(f["cx"] - r, f["cx"] + r, D - WALL, D, f["cz"] - 1.0, f["cz"] + 1.0),
            box(f["cx"] - 1.0, f["cx"] + 1.0, D - WALL, D, f["cz"] - r, f["cz"] + r),
            cyly(f["cx"], f["cz"], D - WALL, D, 4.5)]
    holes = [cyly(f["cx"] + sx * f["hole"], f["cz"] + sz * f["hole"], D - WALL - 1.0, D + 1.0, f["hole_d"] / 2, sections=24)
             for sx in (-0.5, 0.5) for sz in (-0.5, 0.5)]
    return diff(union([base] + ribs), holes)


def make_lid():
    z0 = H
    plate = rrect(0, W, 0, D, z0, z0 + LID_T, R)
    ring = diff(rrect(WALL + FIT, W - WALL - FIT, WALL + FIT, D - WALL - FIT, z0 - LIP_H, z0 + 0.1, max(R - WALL, 1.0)),
                [rrect(WALL + FIT + LIP_W, W - WALL - FIT - LIP_W, WALL + FIT + LIP_W, D - WALL - FIT - LIP_W, z0 - LIP_H - 1, z0 + 1, 1.0)])
    for px, py in POSTS:
        ring = diff(ring, [cyl(px, py, z0 - LIP_H - 1, z0 + 1, 5.0)])
    lid = union([plate, ring])
    cut = []
    for px, py in POSTS:
        cut.append(cyl(px, py, z0 - 5.0, z0 + LID_T + 1, 1.7))
        cut.append(cyl(px, py, z0 + LID_T - 1.5, z0 + LID_T + 1, 3.25))
    cut.append(box(30.0, 90.0, 30.0, 48.0, z0 + LID_T - 0.6, z0 + LID_T + 1))             # sticker recess (cabinet ID or QR code)
    return diff(lid, cut)


def make_pod(kind):
    """A small pod for the microphone or the camera, in print orientation (front plate on the bed, open back up).
    Returns (body, back plate, board stand-in). The pod screws to the wall through two ears; the back plate pushes in."""
    p = PODS[kind]
    ix, iy, iz = p["inner"]
    ox, oy, oz = ix + 2 * POD_WALL, iy + 2 * POD_WALL, iz + POD_FRONT
    outer = rrect(-ox / 2, ox / 2, -oy / 2, oy / 2, 0, oz, 2.0)
    body = diff(outer, [box(-ix / 2, ix / 2, -iy / 2, iy / 2, POD_FRONT, oz + 1)])
    ears = [box(sx * (ox / 2 - 0.1) if sx > 0 else -(ox / 2 + POD_EAR), (ox / 2 + POD_EAR) if sx > 0 else -(ox / 2 - 0.1), -4.0, 4.0, oz - POD_EAR_T, oz)
            for sx in (-1, 1)]
    body = union([body] + ears)
    cut = [cyl(sx * (ox / 2 + POD_EAR / 2 + 0.5), 0, oz - POD_EAR_T - 1, oz + 1, 1.6, sections=24) for sx in (-1, 1)]
    cut.append(cyl(0, 0, -1, POD_FRONT + 1, p["hole_d"] / 2))                                  # sound hole or lens window
    cut.append(box(-p["notch"] / 2, p["notch"] / 2, -oy / 2 - 1, -iy / 2 + 0.5, oz - 4.0, oz + 1))   # cable or ribbon exit
    body = diff(body, cut)
    plate = rrect(-ox / 2, ox / 2, -oy / 2, oy / 2, 0, 2.0, 2.0)
    lip = box(-(ix - 0.4) / 2, (ix - 0.4) / 2, -(iy - 0.4) / 2, (iy - 0.4) / 2, 2.0, 3.5)
    back = diff(union([plate, lip]), [box(-p["notch"] / 2, p["notch"] / 2, -oy / 2 - 1, -iy / 2 + 0.5, -1, 4.0)])
    bx, by, bz = p["board"]
    stand = box(-bx / 2, bx / 2, -by / 2, by / 2, POD_FRONT + 0.2, POD_FRONT + 0.2 + bz)
    if kind == "cam":
        stand = union([stand, cyl(0, 0, POD_FRONT - 1.0, POD_FRONT + 0.2, 4.0)])
    return body, back, stand


def pod_offsets():
    """Where the pods are drawn in the assembled picture (they really go on the cabinet, next to the AED)."""
    return {"mic": (-55.0, 25.0), "cam": (-55.0, 70.0)}


def parts():
    """Stand-ins for the real parts (nominal sizes): list of (name, mesh, colour)."""
    z_pi = FLOOR + STAND_H
    pi = [box(PI_X, PI_X + 85, PI_Y, PI_Y + 56, z_pi, z_pi + 1.4),
          box(PI_X + 85 - 17, PI_X + 87, PI_Y + 22, PI_Y + 36, z_pi + 1.4, z_pi + 17.4),
          box(PI_X + 85 - 17, PI_X + 87, PI_Y + 38, PI_Y + 52, z_pi + 1.4, z_pi + 17.4),
          box(PI_X + 85 - 21, PI_X + 86, PI_Y + 3, PI_Y + 19, z_pi + 1.4, z_pi + 15.9),
          box(PI_X + 7, PI_X + 58, PI_Y + 51, PI_Y + 55, z_pi + 1.4, z_pi + 10.4),
          box(PI_X + 10.6 - 4, PI_X + 10.6 + 4, PI_Y - 1.5, PI_Y + 5, z_pi + 1.4, z_pi + 4.9)]
    amp = [box(106, 126, 56, 74, FLOOR + 1.0, FLOOR + 2.6), box(116, 126, 57, 66, FLOOR + 2.6, FLOOR + 11.6)]
    f = FAN
    fan = [box(f["cx"] - f["size"] / 2, f["cx"] + f["size"] / 2, D - WALL - f["thick"], D - WALL, f["cz"] - f["size"] / 2, f["cz"] + f["size"] / 2)]
    xs0 = W - WALL - (SPK_POST if SPK["hole_l"] else 0) - SPK["t"]
    xs1 = W - WALL - (SPK_POST if SPK["hole_l"] else 0)
    spk = [box(xs0, xs1, SPK["cy"] - SPK["l"] / 2, SPK["cy"] + SPK["l"] / 2, SPK["cz"] - SPK["w"] / 2, SPK["cz"] + SPK["w"] / 2)]
    dht = [box(117.0, 132.0, D + 3.0, D + 10.7, 12.0, 37.0)]
    out = [("Raspberry Pi 3B+", trimesh.util.concatenate(pi), (0.20, 0.62, 0.30)),
           ("Amplifier", trimesh.util.concatenate(amp), (0.85, 0.28, 0.28)),
           ("Fan 40 x 40 x 10", trimesh.util.concatenate(fan), (0.35, 0.35, 0.40)),
           ("Speaker " + SPK.get("name", "2440"), trimesh.util.concatenate(spk), (0.20, 0.45, 0.95)),
           ("DHT22", trimesh.util.concatenate(dht), (0.90, 0.90, 0.92))]
    return out


def pod_parts():
    """The two pods with their board stand-ins, moved to where they are drawn: list of (name, mesh, colour, board mesh, board colour)."""
    res = []
    for kind, label, col, bcol in (("mic", "Microphone pod", (0.78, 0.68, 0.38), (0.90, 0.72, 0.15)),
                                   ("cam", "Camera pod", (0.60, 0.48, 0.78), (0.55, 0.30, 0.75))):
        body, back, stand = make_pod(kind)
        ox, oy = pod_offsets()[kind]
        for m in (body, back, stand):
            m.apply_translation((ox, oy, 0.0))
        back.apply_translation((0, 0, 14.0 if kind == "cam" else 10.0))     # shown lifted above the body
        res.append((label, trimesh.util.concatenate([body, back]), col, stand, bcol))
    return res


def report(name, m):
    lo, hi = m.bounds
    print("%s: %d triangles, watertight=%s, size %.1f x %.1f x %.1f mm, volume %.0f cm3 (about %.0f g at 100%% infill)" %
          (name, len(m.faces), m.is_watertight, *(hi - lo), m.volume / 1000.0, m.volume / 1000.0 * 1.25))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    set_speaker(sys.argv[sys.argv.index("--speaker") + 1] if "--speaker" in sys.argv else "2440")
    print("speaker:", SPK["name"])
    base, lid = make_base(), make_lid()
    report("base", base)
    report("lid", lid)
    base.export(out + "/base.stl")
    flipped = lid.copy()
    flipped.apply_transform(T.rotation_matrix(np.pi, (1, 0, 0)))
    flipped.apply_translation((0, 0, -flipped.bounds[0][2]))
    flipped.export(out + "/lid.stl")
    for kind in ("mic", "cam"):
        body, back, _ = make_pod(kind)
        report(kind + "pod", body)
        report(kind + "pod back", back)
        body.export(out + "/%spod.stl" % kind)
        back.export(out + "/%spod_back.stl" % kind)
    allm = [base, lid] + [m for _, m, _, _, _ in pod_parts()]
    trimesh.util.concatenate(allm).export(out + "/assembled.stl")
    print("wrote the STL files in", out)
