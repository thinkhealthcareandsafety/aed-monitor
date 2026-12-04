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
    fig, ax = plt.subplots(figsize=(10, 6.9), dpi=150)
    W, D = M.W, M.D
    ax.add_patch(Rectangle((0, 0), W, D, fc="#eef1f4", ec="#222", lw=2.5))
    ax.add_patch(Rectangle((M.WALL, M.WALL), W - 2 * M.WALL, D - 2 * M.WALL, fc="white", ec="#888", lw=1))
    for ex in (-14, W - 2):
        ax.add_patch(Rectangle((ex, 38), 16, 20, fc="#dde3e9", ec="#555"))
        ax.add_patch(Circle((ex + 7 if ex < 0 else ex + 7, 48), 2.25, fc="white", ec="#555"))
    ax.add_patch(Rectangle((M.PI_X, M.PI_Y), 85, 56, fc="#cfe8d5", ec="#1b5e20", lw=2))
    ax.text(M.PI_X + 42.5, M.PI_Y + 28, "Raspberry Pi 3B+\n85 x 56 mm", ha="center", va="center", fontsize=9, color="#1b5e20")
    for hx, hy in M.PI_HOLES:
        ax.add_patch(Circle((M.PI_X + hx, M.PI_Y + hy), 3.0, fc="#ffe0b2", ec="#e65100"))
    for px, py in ((5, 5), (W - 5, 5), (5, D - 5), (W - 5, D - 5)):
        ax.add_patch(Circle((px, py), 3.5, fc="#ffe0b2", ec="#e65100"))
    s = M.SPK
    ax.add_patch(Rectangle((s["cx"] - s["w"] / 2, s["cy"] - s["l"] / 2), s["w"], s["l"], fc="#d6e4ff", ec="#1a4fb4", lw=2))
    if s["hole_dx"]:
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                ax.add_patch(Circle((s["cx"] + sx * s["hole_dx"], s["cy"] + sy * s["hole_dy"]), 1.6, fc="#ffe0b2", ec="#e65100"))
    for gx in s["grille_cols"]:
        for gy in s["grille_rows"]:
            ax.add_patch(Circle((s["cx"] + gx, s["cy"] + gy), 1.2, fc="white", ec="#1a4fb4", lw=0.5))
    small = s["w"] < 30
    ax.text(s["cx"], s["cy"] + s["l"] / 2 + 3 if small else s["cy"] - 4,
            "Speaker %s, %g x %g mm\nunder the lid (grille above)" % (s["name"], s["l"], s["w"]) if small else
            "Speaker %s\n%g x %g mm\nunder the lid\n(grille above)" % (s["name"], s["l"], s["w"]),
            ha="center", va="top" if small else "center", fontsize=8, color="#1a4fb4")
    ax.add_patch(Circle((M.MIC["x"], M.MIC["y"]), 5, fc="#fff3c4", ec="#b8860b", lw=2))
    ax.text(M.MIC["x"], M.MIC["y"] - 8, "Microphone\n(hole in the lid)", ha="center", va="top", fontsize=7, color="#7a5b00")
    ax.add_patch(Rectangle((60, 72), 24, 16, fc="#fde2e4", ec="#b3261e", lw=1.5))
    ax.text(72, 80, "Amplifier\nzone", ha="center", va="center", fontsize=7, color="#b3261e")
    c = M.CAM
    ax.add_patch(Rectangle((c["cx"] - 13, M.WALL), 26, 5, fc="#e6d9f7", ec="#6a1b9a", lw=1.5))
    ax.text(c["cx"] + 16, M.WALL + 3, "Camera on the front wall,\nlooks out at the AED light", ha="left", va="center", fontsize=7, color="#6a1b9a")
    ax.add_patch(Rectangle((M.PI_X + 5.6, 0), 10, M.WALL, fc="#333"))
    ax.text(M.PI_X + 10.6, -2.5, "power (micro-USB)", ha="center", va="bottom", fontsize=7)
    ax.add_patch(Circle((125, 1.2), 6, fc="white", ec="#333", lw=1.5))
    ax.text(125, -8.5, "button hole (optional)", ha="center", va="top", fontsize=7)
    for x in (45, 95):
        ax.add_patch(Circle((x, D - 1.2), 4, fc="white", ec="#333", lw=1.5))
    ax.text(70, D + 8, "two cable pass-throughs: climate sensor, door switch, button", ha="center", va="bottom", fontsize=7)
    ax.add_patch(Rectangle((0, M.PI_Y + 20), M.WALL, 16, fc="#333"))
    ax.text(-3, M.PI_Y + 28, "SD card\nopening", ha="right", va="center", fontsize=7)
    for i in range(8):
        x = 28 + 8 * i
        ax.add_patch(Rectangle((x - 1.5, 30), 3, 20, fc="#bbb", ec="none"))
    ax.text(58, 55, "floor vents", ha="center", fontsize=6, color="#555")
    ax.add_patch(Rectangle((30, 30), 60, 18, fc="none", ec="#777", ls="--"))
    ax.text(60, 33.5, "sticker recess in the lid (ID / QR)", ha="center", va="center", fontsize=6, color="#777")
    ax.set_xlim(-26, W + 26)
    ax.set_ylim(-12, D + 12)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xlabel("x (mm), left to right")
    ax.set_ylabel("y (mm), front wall at the top")
    ax.set_title("Top view, lid removed: 150 x 96 x 46 mm base (49 mm with the lid)", fontsize=11, fontweight="bold")
    ax.grid(alpha=0.2)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    M.set_speaker(sys.argv[sys.argv.index("--speaker") + 1] if "--speaker" in sys.argv else "2440")
    base, lid = M.make_base(), M.make_lid()
    comp = {n: (m, c) for n, m, c in M.parts()}
    sp_name = [n for n in comp if n.startswith("Speaker")][0]
    inside = [comp[n] for n in comp if n not in (sp_name, "Microphone")]
    view([base] + [m for m, c in inside], [(0.62, 0.68, 0.76)] + [c for m, c in inside], out + "/enclosure_parts_inside.png", elev=48, azim=-62,
         title="Parts inside the base (lid removed): Pi, camera, amplifier")
    below = [lid, comp[sp_name][0], comp["Microphone"][0]]
    view(below, [(0.82, 0.84, 0.88), comp[sp_name][1], comp["Microphone"][1]], out + "/enclosure_lid_underside.png", elev=-52, azim=-60,
         title="Lid from below: %s, microphone and seal ring" % sp_name.lower())
    lifted = lid.copy()
    lifted.apply_translation((0, 0, 30))
    view([base, lifted], [(0.30, 0.52, 0.80), (0.85, 0.87, 0.90)], out + "/enclosure_open.png", title="Enclosure with the lid lifted")
    view([base, lid], [(0.30, 0.52, 0.80), (0.85, 0.87, 0.90)], out + "/enclosure_closed.png", elev=32, azim=-35, title="Enclosure closed")
    view([base], [(0.30, 0.52, 0.80)], out + "/enclosure_base_front.png", elev=18, azim=-80, title="Front wall: camera window, power opening, button hole")
    plan(out + "/enclosure_plan.png")
    print("pictures written in", out)
