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
    fig, ax = plt.subplots(figsize=(11, 7.6), dpi=150)
    W, D = M.W, M.D
    ax.add_patch(Rectangle((0, 0), W, D, fc="#eef1f4", ec="#222", lw=2.5))
    ax.add_patch(Rectangle((M.WALL, M.WALL), W - 2 * M.WALL, D - 2 * M.WALL, fc="white", ec="#888", lw=1))
    for ex in (-14, W - 2):
        ax.add_patch(Rectangle((ex, 38), 16, 20, fc="#dde3e9", ec="#555"))
        ax.add_patch(Circle((ex + 7, 48), 2.25, fc="white", ec="#555"))
    ax.add_patch(Rectangle((M.PI_X, M.PI_Y), 85, 56, fc="#cfe8d5", ec="#1b5e20", lw=2))
    ax.text(M.PI_X + 42.5, M.PI_Y + 30, "Raspberry Pi 3B+\n85 x 56 mm", ha="center", va="center", fontsize=9, color="#1b5e20")
    for hx, hy in M.PI_HOLES:
        ax.add_patch(Circle((M.PI_X + hx, M.PI_Y + hy), 3.0, fc="#ffe0b2", ec="#e65100"))
    for px, py in M.POSTS:
        ax.add_patch(Circle((px, py), 3.5, fc="#ffe0b2", ec="#e65100"))
    # floor vents (air in) and the sticker in the lid
    for i in range(8):
        ax.add_patch(Rectangle((28 + 8 * i - 1.5, 30), 3, 20, fc="#bbb", ec="none"))
    ax.add_patch(Rectangle((30, 30), 60, 18, fc="none", ec="#777", ls="--"))
    ax.text(60, 33.5, "sticker recess in the lid (ID / QR)", ha="center", va="center", fontsize=6, color="#777")
    ax.text(58, 55, "floor slots: air in", ha="center", fontsize=6, color="#555")
    # fan on the back wall
    f = M.FAN
    ax.add_patch(Rectangle((f["cx"] - 20, D - M.WALL - f["thick"]), 40, f["thick"], fc="#d9d9de", ec="#444", lw=1.5))
    ax.text(f["cx"], D - M.WALL - f["thick"] - 2, "Fan 40 x 40 x 10, blows air OUT (M3 screws from outside)", ha="center", va="bottom", fontsize=7, color="#444")
    # GX12 sockets on the back wall
    for (gx, gz), lab in zip(M.GX12["pos"], ("microphone\n(GX12, 6 pin)", "door switch\n(GX12, 2 or 3 pin)")):
        ax.add_patch(Circle((gx, D - 1.2), 6.2, fc="white", ec="#333", lw=1.5))
        ax.text(gx - (4 if gx < 30 else -4), D + 9 + (0 if gx < 30 else 9), lab, ha="right" if gx < 30 else "left", va="top", fontsize=6.5)
    # DHT22 pocket outside the back wall
    n = M.NOSE
    ax.add_patch(Rectangle((n["x0"], D), n["x1"] - n["x0"], n["depth"], fc="#fff3c4", ec="#b8860b", lw=2))
    ax.add_patch(Rectangle((n["x0"] + 6, D + 1), 22, 12, fc="white", ec="#b8860b"))
    ax.text((n["x0"] + n["x1"]) / 2, D + n["depth"] + 2, "DHT22 pocket, outside the wall (air slots)", ha="center", va="top", fontsize=7, color="#7a5b00")
    # speaker on the right wall
    s = M.SPK
    x0 = W - M.WALL - (M.SPK_POST if s["hole_l"] else 0) - s["t"]
    ax.add_patch(Rectangle((x0, s["cy"] - s["l"] / 2), s["t"] + (M.SPK_POST if s["hole_l"] else 0), s["l"], fc="#d6e4ff", ec="#1a4fb4", lw=2))
    ax.text(x0 - 3, s["cy"], "Speaker %s on the\nright side wall, grille\nthrough the wall" % s["name"], ha="right", va="center", fontsize=7.5, color="#1a4fb4")
    # amplifier
    ax.add_patch(Rectangle((106, 56), 20, 18, fc="#fde2e4", ec="#b3261e", lw=1.5))
    ax.text(116, 65, "Amplifier", ha="center", va="center", fontsize=7, color="#b3261e")
    # front wall: power, ribbon slot, button
    ax.add_patch(Rectangle((M.PI_X + 5.6, 0), 10, M.WALL, fc="#333"))
    ax.text(M.PI_X + 15.6, -2.5, "power (micro-USB)", ha="right", va="bottom", fontsize=7)
    cs = M.CAM_SLOT
    ax.add_patch(Rectangle((cs["cx"] - cs["w"] / 2, 0), cs["w"], M.WALL, fc="#6a1b9a"))
    ax.text(cs["cx"] - 8, -2.5, "ribbon slot to the camera pod", ha="left", va="bottom", fontsize=7, color="#6a1b9a")
    ax.add_patch(Circle((125, 1.2), 6, fc="white", ec="#333", lw=1.5))
    ax.text(125, -8.5, "call button hole (optional)", ha="center", va="top", fontsize=7)
    ax.add_patch(Rectangle((0, M.PI_Y + 20), M.WALL, 16, fc="#333"))
    ax.text(M.PI_X + 1, M.PI_Y + 28, "SD", ha="left", va="center", fontsize=6.5, color="#fff")
    # the pods, drawn beside the box
    for kind, label in (("mic", "Microphone pod\n(outside, on a cable)"), ("cam", "Camera pod\n(outside, on the ribbon)")):
        px, py = M.pod_offsets()[kind]
        ix, iy, iz = M.PODS[kind]["inner"]
        ox, oy = ix + 4, iy + 4
        ax.add_patch(Rectangle((px - ox / 2 - 9, py - 4), ox + 18, 8, fc="#e3dcc4" if kind == "mic" else "#e6d9f7", ec="#555"))
        ax.add_patch(Rectangle((px - ox / 2, py - oy / 2), ox, oy, fc="#f5efd6" if kind == "mic" else "#efe5fb", ec="#333", lw=1.5))
        ax.text(px, py + oy / 2 + 3, label, ha="center", va="top", fontsize=7)
    ax.add_patch(Rectangle((-81, 12), 52, 78, fc="none", ec="#999", ls=":"))
    ax.text(-55, 8, "pods go on the cabinet, beside the AED", ha="center", va="bottom", fontsize=6.5, color="#777")
    ax.set_xlim(-90, W + 26)
    ax.set_ylim(-12, D + 30)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xlabel("x (mm), left to right")
    ax.set_ylabel("y (mm), front wall at the top")
    ax.set_title("Top view, lid removed: box 150 x 96 x 46 mm (49 with the lid), DHT22 pocket 16 mm more at the back", fontsize=10.5, fontweight="bold")
    ax.grid(alpha=0.2)
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    M.set_speaker(sys.argv[sys.argv.index("--speaker") + 1] if "--speaker" in sys.argv else "2440")
    base, lid = M.make_base(), M.make_lid()
    pods = M.pod_parts()
    comp = {n: (m, c) for n, m, c in M.parts()}
    BASE_C, LID_C = (0.62, 0.68, 0.76), (0.85, 0.87, 0.90)
    lifted = lid.copy()
    lifted.apply_translation((0, 0, 32))
    view([base, lifted] + [p[1] for p in pods], [BASE_C, LID_C] + [p[2] for p in pods], out + "/enclosure_open.png", azim=-55,
         title="Box with the lid lifted, and the two pods beside it")
    view([base, lid], [BASE_C, LID_C], out + "/enclosure_closed.png", elev=30, azim=-35, title="Box closed, from the front")
    inside = list(comp.values())
    view([base] + [m for m, c in inside], [BASE_C] + [c for m, c in inside], out + "/enclosure_parts_inside.png", elev=50, azim=-62,
         title="Parts inside (lid removed): Pi, amplifier, fan, speaker, DHT22")
    view([base, lid], [BASE_C, LID_C], out + "/enclosure_back.png", elev=14, azim=75,
         title="Back wall: fan vent, two GX12 sockets, DHT22 pocket")
    view([base, lid], [BASE_C, LID_C], out + "/enclosure_right.png", elev=14, azim=12,
         title="Right wall: speaker grille")
    view([p[1] for p in pods] + [p[3] for p in pods], [p[2] for p in pods] + [p[4] for p in pods], out + "/enclosure_pods.png", elev=40, azim=-60,
         title="The two pods: microphone and camera (back plates lifted)")
    plan(out + "/enclosure_plan.png")
    print("pictures written in", out)
