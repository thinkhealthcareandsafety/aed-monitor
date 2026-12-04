#!/usr/bin/env python3
"""Parametric enclosure v3 for the AED Monitor box: SLIM (96 x 96 x 32 mm), the fan on the lid, every Raspberry Pi 3B+ port reachable from outside
(USB x4 and Ethernet on the right wall, power / HDMI / audio on the front wall, SD card on the left wall, the camera ribbon through a slot in the lid), the speaker grille on the back wall.
The microphone and the camera sit OUTSIDE in small pods on cables, the DHT22 in a vented pocket on the outside of the left wall, the door switch outside.
Makes base.stl, lid.stl, micpod.stl, micpod_back.stl, campod.stl, campod_back.stl, assembled.stl.

All sizes are millimetres and are the parameters below: change one, run again, print.  Needs: pip install trimesh manifold3d numpy
Coordinates of the assembled box: x to the right (0..96), y from the FRONT wall (y = 0) to the BACK wall (y = 96), z up (floor 0, lid on top at 29..32).
Sizes marked "nominal" come from the web or a datasheet and are not yet checked with a caliper on your boards (see docs/enclosure.md).
"""
import sys

import numpy as np
import trimesh
from trimesh import transformations as T

# ---- box: slim ----
W, D, H = 96.0, 96.0, 29.0              # H = height of the walls; the lid adds 3 mm
WALL, FLOOR, R = 2.5, 2.5, 4.0
LID_T, LIP_H, LIP_W, FIT = 3.0, 2.0, 2.0, 0.3
# ---- Raspberry Pi 3B+ (85 x 56, holes 58 x 49 mm, 3.5 mm from the edges, M2.5). Its ports face the walls: right end USB x2 + Ethernet, front edge power + HDMI + audio jack ----
PI_X, PI_Y, STAND_H, PI_T = 5.5, 4.5, 3.5, 1.4
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
Z_TOP = FLOOR + STAND_H + PI_T          # top of the Pi board
PORT_FACE = PI_X + 87.0                 # x of the USB / Ethernet faces (they stick out 2 mm beyond the board end)
# ---- fan 40 x 40 x 10 under the lid, blowing OUT through a vent in the lid; four M3 screws (about 16 mm) go from the top through the lid into the fan; holes 32 x 32 mm ----
FAN = dict(cx=PI_X + 30.0, cy=PI_Y + 28.0, size=40.0, thick=10.0, hole=32.0, hole_d=3.4, vent_d=35.0)
# ---- speaker 2440 (4 ohm 2 W, 40 x 20 x 5.8, holes 36 x 16) on the BACK wall: grille through the wall, four posts for its own screws ----
SPK = dict(name="2440", cx=70.0, cz=14.0, l=40.0, w=20.0, t=5.8, hole_l=36.0, hole_w=16.0,
           grille_x=[-15.75 + 4.5 * j for j in range(8)], grille_z=[-6.0, -2.0, 2.0, 6.0])
SPK_POST = 4.0
# ---- GX12 panel sockets on the back wall (12 mm thread, hole nominal 12.4): microphone (6 pins) and door switch + call button (4 pins) ----
GX12 = dict(d=12.4, pos=[(14.0, 14.0), (32.0, 14.0)])
# ---- DHT22 module: the white sensor body (15.1 x 25 x 7.7, Adafruit) sits on a small black board with 3 pins ("+", "out", "-"). From the photos the whole module
# is about 42 long (body, board and pins), 16 wide and 10 thick: NOMINAL, measure yours and change DHT. It lies flat, pins towards the back, in a vented pocket
# on the outside of the LEFT wall, open at the top, with a hole for the three wires into the box. ----
DHT = dict(L=42.0, Wd=16.0, T=10.0)
_NW = 2.0
NOSE = dict(y1=94.0, y0=94.0 - (DHT["L"] + 2 * _NW + 1.0), z0=4.0, z1=4.0 + _NW + DHT["Wd"] + 4.0, depth=DHT["T"] + 1.5 + _NW, wall=_NW)
AMP = dict(x0=62.0, x1=82.0, y0=62.0, y1=80.0)                 # amplifier board zone (about 20 x 18, nominal)
# ---- camera ribbon slot in the LID, above the Pi's camera (CSI) connector (position nominal: check on a real Pi); the ribbon rises straight up and out ----
CAM_SLOT = dict(cx=PI_X + 45.0, cy=PI_Y + 5.0, w=20.0, d=3.0)
# ---- pods (separate printed parts) ----
PODS = {
    "mic": dict(inner=(16.4, 16.4, 6.0), hole_d=2.5, notch=6.0, board=(14.0, 14.0, 1.6)),
    "cam": dict(inner=(26.2, 25.2, 10.0), hole_d=9.0, notch=18.0, board=(25.0, 24.0, 1.0)),
}
POD_FRONT, POD_WALL, POD_EAR, POD_EAR_T = 2.0, 2.0, 9.0, 2.4
# lid screws: M2.5 self-tapping into small bosses in the four corners (clear of the rounded corners of the Pi)
BOSS_R, BOSS = 2.7, [(3.8, 3.7), (W - 3.8, 3.7), (3.8, D - 3.8), (W - 3.8, D - 3.8)]


def set_speaker(name):
    if name != "2440":
        raise SystemExit("version 3 only has room for the slim 2440 speaker (the 4070 does not fit on the 96 mm back wall)")
    SPK["name"] = name


def box(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box(extents=(x1 - x0, y1 - y0, z1 - z0))
    b.apply_translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    return b


def cyl(x, y, z0, z1, r, sections=48):
    c = trimesh.creation.cylinder(radius=r, height=z1 - z0, sections=sections)
    c.apply_translation((x, y, (z0 + z1) / 2))
    return c


def cyly(x, z, y0, y1, r, sections=48):
    c = trimesh.creation.cylinder(radius=r, height=y1 - y0, sections=sections)
    c.apply_transform(T.rotation_matrix(np.pi / 2, (1, 0, 0)))
    c.apply_translation((x, (y0 + y1) / 2, z))
    return c


def cylx(y, z, x0, x1, r, sections=48):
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


def make_base():
    body = diff(rrect(0, W, 0, D, 0, H, R), [rrect(WALL, W - WALL, WALL, D - WALL, FLOOR, H + 1, max(R - WALL, 1.0))])
    add = []
    for bx, by in BOSS:                                                    # lid screw bosses
        add.append(cyl(bx, by, FLOOR - 0.1, H, BOSS_R))
    for hx, hy in PI_HOLES:                                                # Pi standoffs (M2.5 self-tapping)
        add.append(cyl(PI_X + hx, PI_Y + hy, FLOOR - 0.1, FLOOR + STAND_H, 2.75))
    for x0, x1, ya, yb in ((-14.0, 2.0, 12.0, 32.0), (W - 2.0, W + 14.0, 38.0, 58.0)):     # fixing ears (the left one is in front of the DHT22 pocket)
        add.append(box(x0, x1, ya, yb, 0.0, 3.0))
    for sx in (-0.5, 0.5):                                                 # posts for the speaker's own screws, on the back wall
        for sz in (-0.5, 0.5):
            add.append(cyly(SPK["cx"] + sx * SPK["hole_l"], SPK["cz"] + sz * SPK["hole_w"], D - WALL - SPK_POST, D - WALL + 0.1, 2.5))
    n = NOSE                                                               # DHT22 pocket outside the left wall
    add.append(box(-n["depth"], 0.1, n["y0"], n["y1"], n["z0"], n["z1"]))
    body = union([body] + add)

    cut = []
    for bx, by in BOSS:
        cut.append(cyl(bx, by, H - 10.0, H + 1, 1.05))
    for hx, hy in PI_HOLES:
        cut.append(cyl(PI_X + hx, PI_Y + hy, FLOOR + 1.0, FLOOR + STAND_H + 1, 1.1))
    for ex, ey in ((-7.0, 22.0), (W + 7.0, 48.0)):
        cut.append(cyl(ex, ey, -1.0, 4.0, 2.25))
    # RIGHT wall: the Pi's USB (x2) and Ethernet ports, with 0.8 mm clearance (Ethernet 16 x 13.5, USB stacks 13.1 x 15.6)
    xr0, xr1 = W - WALL - 1.0, W + 1.0
    cut.append(box(xr0, xr1, PI_Y + 2.25 - 0.3, PI_Y + 18.25 + 0.8, Z_TOP - 0.5, Z_TOP + 13.5 + 0.8))
    cut.append(box(xr0, xr1, PI_Y + 22.45 - 0.8, PI_Y + 35.55 + 0.8, Z_TOP - 0.5, Z_TOP + 15.6 + 0.9))
    cut.append(box(xr0, xr1, PI_Y + 40.45 - 0.8, PI_Y + 53.55 + 0.8, Z_TOP - 0.5, Z_TOP + 15.6 + 0.9))
    # FRONT wall: micro-USB power, HDMI, audio jack (roomy, so plugs with their covers fit)
    cut.append(box(PI_X + 10.6 - 5.5, PI_X + 10.6 + 5.5, -1.0, WALL + 1.0, Z_TOP - 1.2, Z_TOP + 5.3))
    cut.append(box(PI_X + 32.0 - 11.0, PI_X + 32.0 + 11.0, -1.0, WALL + 1.0, Z_TOP - 0.8, Z_TOP + 10.2))
    cut.append(cyly(PI_X + 53.5, Z_TOP + 3.2, -1.0, WALL + 1.0, 5.0))
    # LEFT wall: SD card opening, air slots, wire hole into the DHT22 pocket
    cut.append(box(-1.0, WALL + 1.0, PI_Y + 28.0 - 8.0, PI_Y + 28.0 + 8.0, FLOOR + 0.7, FLOOR + STAND_H + 1.0))
    for y in (12.0, 24.0, 36.0):
        cut.append(box(-1.0, WALL + 1.0, y - 3.0, y + 3.0, 16.0, 20.0))
    cut.append(box(-1.0, WALL + 1.0, NOSE["y1"] - 12.0, NOSE["y1"] - 4.0, 14.0, 20.0))        # the three wires go through here
    # floor slots under the Pi: cool air comes in here
    for i in range(8):
        cut.append(box(20.0 + 8.0 * i - 1.5, 20.0 + 8.0 * i + 1.5, 20.0, 45.0, -1.0, FLOOR + 1.0))
    # BACK wall: GX12 sockets and the speaker grille
    for gx, gz in GX12["pos"]:
        cut.append(cyly(gx, gz, D - WALL - 1.0, D + 1.0, GX12["d"] / 2))
    for gx in SPK["grille_x"]:
        for gz in SPK["grille_z"]:
            cut.append(cyly(SPK["cx"] + gx, SPK["cz"] + gz, D - WALL - 1.0, D + 1.0, 1.2, sections=16))
    for sx in (-0.5, 0.5):                                                 # M2 pilot holes in the speaker posts
        for sz in (-0.5, 0.5):
            cut.append(cyly(SPK["cx"] + sx * SPK["hole_l"], SPK["cz"] + sz * SPK["hole_w"], D - WALL - SPK_POST - 0.1, D - WALL + 1.9, 0.85, sections=16))
    # DHT22 pocket: open at the top, air slots on three sides
    ix = -n["depth"] + n["wall"]
    cut.append(box(ix, 0.01, n["y0"] + n["wall"], n["y1"] - n["wall"], n["z0"] + n["wall"], n["z1"] + 1.0))
    for z in (10.0, 15.0, 20.0):
        for ya in (n["y0"] + 6.0, n["y0"] + 22.0):
            cut.append(box(-n["depth"] - 1.0, ix + 1.0, ya, ya + 12.0, z, z + 2.5))
        cut.append(box(ix + 1.0, -1.0, n["y0"] - 1.0, n["y0"] + n["wall"] + 1.0, z, z + 2.5))
        cut.append(box(ix + 1.0, -1.0, n["y1"] - n["wall"] - 1.0, n["y1"] + 1.0, z, z + 2.5))
    return diff(body, cut)


def make_lid():
    z0 = H
    plate = rrect(0, W, 0, D, z0, z0 + LID_T, R)
    ring = diff(rrect(WALL + FIT, W - WALL - FIT, WALL + FIT, D - WALL - FIT, z0 - LIP_H, z0 + 0.1, max(R - WALL, 1.0)),
                [rrect(WALL + FIT + LIP_W, W - WALL - FIT - LIP_W, WALL + FIT + LIP_W, D - WALL - FIT - LIP_W, z0 - LIP_H - 1, z0 + 1, 1.0)])
    for bx, by in BOSS:
        ring = diff(ring, [cyl(bx, by, z0 - LIP_H - 1, z0 + 1, BOSS_R + 1.7)])
    r = FAN["vent_d"] / 2
    ribs = [box(FAN["cx"] - r, FAN["cx"] + r, FAN["cy"] - 1.0, FAN["cy"] + 1.0, z0, z0 + LID_T),
            box(FAN["cx"] - 1.0, FAN["cx"] + 1.0, FAN["cy"] - r, FAN["cy"] + r, z0, z0 + LID_T),
            cyl(FAN["cx"], FAN["cy"], z0, z0 + LID_T, 4.5)]
    lid = union([plate, ring])
    vent = [cyl(FAN["cx"], FAN["cy"], z0 - 1.0, z0 + LID_T + 1, r)]
    lid = union([diff(lid, vent)] + ribs)
    cut = []
    for bx, by in BOSS:
        cut.append(cyl(bx, by, z0 - 5.0, z0 + LID_T + 1, 1.4))
        cut.append(cyl(bx, by, z0 + LID_T - 1.4, z0 + LID_T + 1, 2.6))
    for sx in (-0.5, 0.5):                                                 # M3 screws into the fan
        for sy in (-0.5, 0.5):
            hx, hy = FAN["cx"] + sx * FAN["hole"], FAN["cy"] + sy * FAN["hole"]
            cut.append(cyl(hx, hy, z0 - 1.0, z0 + LID_T + 1, FAN["hole_d"] / 2, sections=24))
            cut.append(cyl(hx, hy, z0 + LID_T - 1.4, z0 + LID_T + 1, 3.1, sections=24))
    cs = CAM_SLOT                                                                         # ribbon slot for the camera cable
    cut.append(box(cs["cx"] - cs["w"] / 2, cs["cx"] + cs["w"] / 2, cs["cy"] - cs["d"] / 2, cs["cy"] + cs["d"] / 2, z0 - 1.0, z0 + LID_T + 1))
    cut.append(box(58.0, 90.0, 12.0, 40.0, z0 + LID_T - 0.6, z0 + LID_T + 1))             # sticker recess (cabinet ID or QR code)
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
    cut.append(cyl(0, 0, -1, POD_FRONT + 1, p["hole_d"] / 2))
    cut.append(box(-p["notch"] / 2, p["notch"] / 2, -oy / 2 - 1, -iy / 2 + 0.5, oz - 4.0, oz + 1))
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
    return {"mic": (-55.0, 25.0), "cam": (-55.0, 70.0)}


def parts():
    """Stand-ins for the real parts (nominal sizes): list of (name, mesh, colour)."""
    z = Z_TOP
    pi = [rrect(PI_X, PI_X + 85, PI_Y, PI_Y + 56, z - PI_T, z, 3.0),                      # the real board has 3 mm rounded corners
          box(PI_X + 85 - 17, PORT_FACE, PI_Y + 22.45, PI_Y + 35.55, z, z + 15.6),          # USB
          box(PI_X + 85 - 17, PORT_FACE, PI_Y + 40.45, PI_Y + 53.55, z, z + 15.6),          # USB
          box(PI_X + 85 - 21, PORT_FACE, PI_Y + 2.25, PI_Y + 18.25, z, z + 13.5),           # Ethernet
          box(PI_X + 7, PI_X + 58, PI_Y + 50.0, PI_Y + 55.0, z, z + 8.5),                   # 40-pin header
          box(PI_X + 10.6 - 4, PI_X + 10.6 + 4, PI_Y - 1.5, PI_Y + 5, z, z + 2.7),          # micro-USB power
          box(PI_X + 32 - 7.5, PI_X + 32 + 7.5, PI_Y - 1.0, PI_Y + 11.5, z, z + 6.5),       # HDMI
          box(PI_X + 53.5 - 3.5, PI_X + 53.5 + 3.5, PI_Y - 1.5, PI_Y + 11.0, z, z + 6.0)]   # audio jack
    amp = [box(AMP["x0"], AMP["x1"], AMP["y0"], AMP["y1"], FLOOR + 1.0, FLOOR + 2.6), box(AMP["x1"] - 10, AMP["x1"], AMP["y0"] + 1, AMP["y0"] + 10, FLOOR + 2.6, FLOOR + 11.6)]
    f = FAN
    fan = [box(f["cx"] - 20, f["cx"] + 20, f["cy"] - 20, f["cy"] + 20, H - f["thick"], H)]
    ys1 = D - WALL - SPK_POST
    spk = [box(SPK["cx"] - SPK["l"] / 2, SPK["cx"] + SPK["l"] / 2, ys1 - SPK["t"], ys1, SPK["cz"] - SPK["w"] / 2, SPK["cz"] + SPK["w"] / 2)]
    n = NOSE
    dht = [box(-n["depth"] + n["wall"] + 0.5, -n["depth"] + n["wall"] + 0.5 + DHT["T"], n["y0"] + n["wall"] + 0.5, n["y0"] + n["wall"] + 0.5 + DHT["L"], 8.0, 8.0 + DHT["Wd"])]
    return [("Raspberry Pi 3B+", trimesh.util.concatenate(pi), (0.20, 0.62, 0.30)),
            ("Amplifier", trimesh.util.concatenate(amp), (0.85, 0.28, 0.28)),
            ("Fan 40 x 40 x 10", trimesh.util.concatenate(fan), (0.35, 0.35, 0.40)),
            ("Speaker 2440", trimesh.util.concatenate(spk), (0.20, 0.45, 0.95)),
            ("DHT22", trimesh.util.concatenate(dht), (0.90, 0.90, 0.92))]


def pod_parts():
    res = []
    for kind, label, col, bcol in (("mic", "Microphone pod", (0.78, 0.68, 0.38), (0.90, 0.72, 0.15)),
                                   ("cam", "Camera pod", (0.60, 0.48, 0.78), (0.55, 0.30, 0.75))):
        body, back, stand = make_pod(kind)
        ox, oy = pod_offsets()[kind]
        for m in (body, back, stand):
            m.apply_translation((ox, oy, 0.0))
        back.apply_translation((0, 0, 14.0 if kind == "cam" else 10.0))
        res.append((label, trimesh.util.concatenate([body, back]), col, stand, bcol))
    return res


def report(name, m):
    lo, hi = m.bounds
    print("%s: %d triangles, watertight=%s, size %.1f x %.1f x %.1f mm, volume %.0f cm3 (about %.0f g at 100%% infill)" %
          (name, len(m.faces), m.is_watertight, *(hi - lo), m.volume / 1000.0, m.volume / 1000.0 * 1.25))


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    set_speaker(sys.argv[sys.argv.index("--speaker") + 1] if "--speaker" in sys.argv else "2440")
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
    trimesh.util.concatenate([base, lid] + [m for _, m, _, _, _ in pod_parts()]).export(out + "/assembled.stl")
    print("wrote the STL files in", out)
