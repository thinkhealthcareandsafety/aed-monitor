#!/usr/bin/env python3
"""Pictures of the enclosure: shaded 3D views and a top-view layout plan.  Needs: pip install trimesh matplotlib numpy"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from matplotlib.patches import Circle, Rectangle
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import make_enclosure as M


def raster(meshes, colours, width=1000, height=720, elev=28, azim=-58, ss=2):
    """A small z-buffer renderer (orthographic, Lambert light, hidden faces culled): no OpenGL needed."""
    W, H = width * ss, height * ss
    az, el = np.radians(azim), np.radians(elev)
    # c = direction from the object to the camera; screen x = right, screen y = up, depth = along c
    c = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    right = np.array([-np.sin(az), np.cos(az), 0.0])
    up = np.cross(c, right)
    allv = np.vstack([m.vertices for m in meshes])
    ctr = (allv.min(0) + allv.max(0)) / 2
    ext = max(np.ptp(allv @ right), np.ptp(allv @ up)) * 1.08
    scale = min(W, H * 1.0) / ext
    zbuf = np.full((H, W), -1e18)
    img = np.full((H, W, 3), 1.0)
    light = np.array([0.5, -0.4, 0.8]); light /= np.linalg.norm(light)
    for m, col in zip(meshes, colours):
        v = m.vertices - ctr
        sx = W / 2 + (v @ right) * scale
        sy = H / 2 - (v @ up) * scale
        sz = v @ c                                      # larger = closer to the viewer
        for f, n in zip(m.faces, m.face_normals):
            if n @ c <= 0.02:
                continue                                # facing away
            xs, ys, zs = sx[f], sy[f], sz[f]
            x0, x1 = int(max(np.floor(xs.min()), 0)), int(min(np.ceil(xs.max()), W - 1))
            y0, y1 = int(max(np.floor(ys.min()), 0)), int(min(np.ceil(ys.max()), H - 1))
            if x1 < x0 or y1 < y0:
                continue
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l1 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
            l2 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
            l3 = 1 - l1 - l2
            inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
            if not inside.any():
                continue
            depth = l1 * zs[0] + l2 * zs[1] + l3 * zs[2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            take = inside & (depth > sub)
            if not take.any():
                continue
            k = 0.40 + 0.60 * max(0.0, float(n @ light)) * 0.8 + 0.25 * max(0.0, float(n @ c))
            sub[take] = depth[take]
            img[y0:y1 + 1, x0:x1 + 1][take] = np.clip(np.array(col) * min(k, 1.15), 0, 1)
    img = img.reshape(height, ss, width, ss, 3).mean(axis=(1, 3))
    return img


def view(meshes, colours, path, elev=28, azim=-58, title=""):
    img = raster(meshes, colours, elev=elev, azim=azim)
    fig = plt.figure(figsize=(9, 6.5), dpi=150)
    ax = fig.add_axes([0, 0, 1, 0.94])
    ax.imshow(img)
    ax.set_axis_off()
    if title:
        fig.suptitle(title, fontsize=13, fontweight="bold", y=0.985)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def plan(path):
    fig, ax = plt.subplots(figsize=(11, 7.4), dpi=150)
    W, D = M.W, M.D
    ax.add_patch(Rectangle((0, 0), W, D, fc="#eef1f4", ec="#222", lw=2.5))
    ax.add_patch(Rectangle((M.WALL, M.WALL), W - 2 * M.WALL, D - 2 * M.WALL, fc="white", ec="#888", lw=1))
    for ex, ya, yb in ((-14, 12, 32), (W - 2, 38, 58)):
        ax.add_patch(Rectangle((ex, ya), 16, yb - ya, fc="#dde3e9", ec="#555"))
        ax.add_patch(Circle((ex + 7, (ya + yb) / 2), 2.25, fc="white", ec="#555"))
    for bx, by in M.BOSS:
        ax.add_patch(Circle((bx, by), M.BOSS_R, fc="#ffe0b2", ec="#e65100"))
    # the Pi with its ports
    ax.add_patch(Rectangle((M.PI_X, M.PI_Y), 85, 56, fc="#cfe8d5", ec="#1b5e20", lw=2))
    ax.text(M.PI_X + 68, M.PI_Y + 56.5, "Raspberry Pi 3B+", ha="center", va="center", fontsize=9, color="#1b5e20")
    for hx, hy in M.PI_HOLES:
        ax.add_patch(Circle((M.PI_X + hx, M.PI_Y + hy), 2.75, fc="#ffe0b2", ec="#e65100"))
    x1 = M.PI_X + 85
    for y0, y1, lab in ((2.25, 18.25, "Ethernet"), (22.45, 35.55, "USB"), (40.45, 53.55, "USB")):
        ax.add_patch(Rectangle((x1 - 17, M.PI_Y + y0), 19, y1 - y0, fc="#9bd0a8", ec="#1b5e20"))
        ax.add_patch(Rectangle((M.W - M.WALL, M.PI_Y + y0 - 0.5), M.WALL, y1 - y0 + 1.0, fc="white", ec="none"))
        ax.text(x1 + 10, M.PI_Y + (y0 + y1) / 2, lab, ha="left", va="center", fontsize=7, color="#1b5e20")
    for cx, w, lab in ((M.PI_X + 10.6, 11, "power"), (M.PI_X + 32, 22, "HDMI"), (M.PI_X + 53.5, 10, "audio")):
        ax.add_patch(Rectangle((cx - w / 2, 0), w, M.WALL, fc="white", ec="#333"))
        ax.text(cx, -2.2, lab, ha="center", va="bottom", fontsize=7)
    cs = M.CAM_SLOT
    ax.add_patch(Rectangle((cs["cx"] - cs["w"] / 2, cs["cy"] - cs["d"] / 2), cs["w"], cs["d"], fc="#6a1b9a", ec="#6a1b9a"))
    ax.text(cs["cx"] + 12, -8.5, "camera ribbon: slot in the LID, above the Pi's camera connector", ha="left", va="bottom", fontsize=7, color="#6a1b9a")
    ax.plot([cs["cx"] + 12, cs["cx"] + 6], [-8, cs["cy"] - 2], color="#6a1b9a", lw=0.8)
    ax.add_patch(Rectangle((0, M.PI_Y + 20), M.WALL, 16, fc="white", ec="#333"))
    ax.text(M.PI_X + 1, M.PI_Y + 28, "SD", ha="left", va="center", fontsize=6.5, color="#1b5e20")
    for i in range(8):
        ax.add_patch(Rectangle((20 + 8 * i - 1.5, 20), 3, 25, fc="#bbb", ec="none"))
    # the fan above, on the lid
    f = M.FAN
    ax.add_patch(Rectangle((f["cx"] - 20, f["cy"] - 20), 40, 40, fc="none", ec="#444", lw=1.5, ls="--"))
    ax.add_patch(Circle((f["cx"], f["cy"]), f["vent_d"] / 2, fc="none", ec="#444", lw=1, ls="--"))
    ax.text(f["cx"], f["cy"] + 22.5, "dashed: fan 40 x 40 x 10 under the lid, blows out through the lid\ngrey bars in the floor: air slots in", ha="center", va="top", fontsize=6, color="#444")
    # back wall: GX12 and speaker
    for (gx, gz), lab in zip(M.GX12["pos"], ("microphone\nGX12, 6 pin", "door switch + button\nGX12, 4 pin")):
        ax.add_patch(Circle((gx, D - 1.2), 6.2, fc="white", ec="#333", lw=1.5))
        ax.text(gx - (4 if gx < 20 else -2), D + 9 + (0 if gx < 20 else 9), lab, ha="right" if gx < 20 else "left", va="top", fontsize=6.5)
    ys1 = D - M.WALL - M.SPK_POST
    ax.add_patch(Rectangle((M.SPK["cx"] - 20, ys1 - M.SPK["t"]), 40, M.SPK["t"] + M.SPK_POST, fc="#d6e4ff", ec="#1a4fb4", lw=2))
    ax.text(M.SPK["cx"], D + 4, "Speaker 2440, grille in the back wall", ha="center", va="top", fontsize=7, color="#1a4fb4")
    ax.add_patch(Rectangle((M.AMP["x0"], M.AMP["y0"]), M.AMP["x1"] - M.AMP["x0"], M.AMP["y1"] - M.AMP["y0"], fc="#fde2e4", ec="#b3261e", lw=1.5))
    ax.text((M.AMP["x0"] + M.AMP["x1"]) / 2, (M.AMP["y0"] + M.AMP["y1"]) / 2, "Amplifier", ha="center", va="center", fontsize=7, color="#b3261e")
    # DHT22 pocket outside the left wall
    n = M.NOSE
    ax.add_patch(Rectangle((-n["depth"], n["y0"]), n["depth"], n["y1"] - n["y0"], fc="#fff3c4", ec="#b8860b", lw=2))
    ax.add_patch(Rectangle((-n["depth"] + n["wall"], n["y0"] + n["wall"]), n["depth"] - n["wall"], n["y1"] - n["y0"] - 2 * n["wall"], fc="white", ec="#b8860b"))
    ax.text(-n["depth"] / 2, n["y0"] - 2, "DHT22 pocket,\noutside the left wall", ha="center", va="bottom", fontsize=7, color="#7a5b00")
    # pods beside the box
    for kind, label in (("mic", "Microphone pod\n(outside, on a cable)"), ("cam", "Camera pod\n(outside, on the ribbon)")):
        px, py = M.pod_offsets()[kind]
        ix, iy, iz = M.PODS[kind]["inner"]
        ox, oy = ix + 4, iy + 4
        ax.add_patch(Rectangle((px - ox / 2 - 9, py - 4), ox + 18, 8, fc="#e3dcc4" if kind == "mic" else "#e6d9f7", ec="#555"))
        ax.add_patch(Rectangle((px - ox / 2, py - oy / 2), ox, oy, fc="#f5efd6" if kind == "mic" else "#efe5fb", ec="#333", lw=1.5))
        ax.text(px, py + oy / 2 + 3, label, ha="center", va="top", fontsize=7)
    ax.add_patch(Rectangle((-83, 12), 56, 78, fc="none", ec="#999", ls=":"))
    ax.text(-55, 8, "pods go on the cabinet, beside the AED", ha="center", va="bottom", fontsize=6.5, color="#777")
    ax.set_xlim(-92, W + 34)
    ax.set_ylim(-14, D + 26)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xlabel("x (mm), left to right")
    ax.set_ylabel("y (mm), front wall at the top")
    ax.set_title("Top view, lid removed: box 96 x 96 mm, 29 mm high (32 with the lid)", fontsize=10.5, fontweight="bold")
    ax.grid(alpha=0.2)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    M.set_speaker("2440")
    base, lid = M.make_base(), M.make_lid()
    pods = M.pod_parts()
    comp = {n: (m, c) for n, m, c in M.parts()}
    BASE_C, LID_C = (0.62, 0.68, 0.76), (0.85, 0.87, 0.90)
    fan_m, fan_c = comp["Fan 40 x 40 x 10"]
    lifted_lid, lifted_fan = lid.copy(), fan_m.copy()
    lifted_lid.apply_translation((0, 0, 34))
    lifted_fan.apply_translation((0, 0, 34))
    view([base, lifted_lid, lifted_fan] + [p[1] for p in pods], [BASE_C, LID_C, fan_c] + [p[2] for p in pods], out + "/enclosure_open.png", azim=-55, elev=32,
         title="Lid lifted with the fan under it, and the two pods beside the box")
    pi_m, pi_c = comp["Raspberry Pi 3B+"]
    view([base, lid, pi_m], [BASE_C, LID_C, pi_c], out + "/enclosure_closed.png", elev=12, azim=-28,
         title="Front and right wall: Pi ports (power, HDMI, audio, 2 USB, Ethernet) reach outside")
    inside = [comp[n] for n in comp if n != "Fan 40 x 40 x 10"]
    view([base] + [m for m, c in inside], [BASE_C] + [c for m, c in inside], out + "/enclosure_parts_inside.png", elev=52, azim=-62,
         title="Parts inside (lid and fan removed): Pi, amplifier, speaker, DHT22")
    view([base, lid], [BASE_C, LID_C], out + "/enclosure_back.png", elev=14, azim=75, title="Back wall: two GX12 sockets and the speaker grille")
    view([base, lid], [BASE_C, LID_C], out + "/enclosure_left.png", elev=14, azim=200, title="Left wall: SD card opening, air slots, DHT22 pocket")
    view([p[1] for p in pods] + [p[3] for p in pods], [p[2] for p in pods] + [p[4] for p in pods], out + "/enclosure_pods.png", elev=40, azim=-60,
         title="The two pods: microphone and camera (back plates lifted)")
    plan(out + "/enclosure_plan.png")
    print("pictures written in", out)
