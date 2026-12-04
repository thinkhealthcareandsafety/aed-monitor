#!/usr/bin/env python3
"""Interactive 3D viewer page for the enclosure (one HTML file, three.js from a CDN).

  python3 make_viewer.py viewer.html [--speaker 2440|4070]

Needs: pip install trimesh manifold3d numpy. The page rotates with the mouse or a finger, zooms with the wheel or a pinch, lifts the lid
with a slider and shows or hides every part."""
import base64
import json
import sys

import numpy as np

import make_enclosure as M

PAGE = r'''<title>AED Box Enclosure</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap">
<style>
/* layout: a large 3D stage with a narrow control column; the column drops under the stage on a phone */
:root{--bg:#f2f5f8;--panel:#ffffff;--fg:#13202c;--muted:#566677;--line:#d3dbe3;--accent:#1d6fd6;--stage:#e6ecf2;--chip:#eef2f6}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0d141b;--panel:#141d26;--fg:#e5ecf3;--muted:#94a5b6;--line:#283543;--accent:#5aa2ff;--stage:#09100f;--chip:#1b2631;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0d141b;--panel:#141d26;--fg:#e5ecf3;--muted:#94a5b6;--line:#283543;--accent:#5aa2ff;--stage:#09100f;--chip:#1b2631;color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--fg);font:14px/1.45 Inter,system-ui,sans-serif;padding-inline:max(16px,env(safe-area-inset-left,0px)) max(16px,env(safe-area-inset-right,0px));padding-block:16px;max-width:1280px;margin:0 auto}
h1{font:700 22px/1.2 "Space Grotesk",Inter,sans-serif;margin:0 0 2px;text-wrap:balance}
.sub{color:var(--muted);margin:0 0 14px}
.wrap{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:14px}
@media(max-width:860px){.wrap{grid-template-columns:minmax(0,1fr)}}
.stage{position:relative;background:var(--stage);border:1px solid var(--line);border-radius:10px;overflow:hidden;min-height:340px;height:min(68vh,640px);touch-action:none;cursor:grab}
.stage:active{cursor:grabbing}
canvas{display:block;width:100%;height:100%}
.hint{position:absolute;left:12px;bottom:10px;font-size:12px;color:var(--muted);pointer-events:none}
.dim{position:absolute;right:12px;top:10px;font:500 12px "Space Grotesk",sans-serif;color:var(--muted);pointer-events:none;text-align:right}
.panel{display:flex;flex-direction:column;gap:12px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.card h2{font:700 12px "Space Grotesk",sans-serif;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 8px}
.views{display:flex;gap:6px;flex-wrap:wrap}
button{font:500 13px Inter,sans-serif;color:var(--fg);background:var(--chip);border:1px solid var(--line);border-radius:7px;padding:6px 11px;cursor:pointer}
button:hover{border-color:var(--accent)}
button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-block:6px}
.row label{display:flex;align-items:center;gap:8px;min-width:0}
.sw{width:11px;height:11px;border-radius:3px;flex:none}
input[type=range]{width:100%;accent-color:var(--accent)}
.rl{display:flex;justify-content:space-between;font-size:13px}
.rl b{font-variant-numeric:tabular-nums}
.facts{margin:0;padding:0;list-style:none;display:grid;gap:5px;font-size:13px}
.facts li{display:flex;justify-content:space-between;gap:10px}
.facts span{color:var(--muted)}
.note{font-size:12.5px;color:var(--muted);margin:0}
</style>

<h1>AED Box Enclosure</h1>
<p class="sub">Version 3, slim: Pi 3B+ with all its ports reachable, the fan on the lid, the __SPEAKER_NAME__ speaker grille on the back wall, microphone and camera in outside pods, DHT22 in a pocket on the left wall. Sizes of the small boards are nominal.</p>
<div class="wrap">
  <div class="stage" id="stage"><canvas id="cv" role="img" aria-label="3D model of the enclosure, drag to rotate"></canvas>
    <div class="dim" id="dimtxt">96 x 96 x 32 mm</div>
    <div class="hint">Drag to rotate. Scroll or pinch to zoom.</div></div>
  <div class="panel">
    <div class="card"><h2>View</h2><div class="views">
      <button data-v="iso">Isometric</button><button data-v="front">Front</button><button data-v="top">Top</button><button data-v="side">Side</button></div></div>
    <div class="card"><h2>Lid and walls</h2>
      <div class="rl"><label for="lift">Lid lift</label><b id="liftv">30 mm</b></div><input id="lift" type="range" min="0" max="70" value="30">
      <div class="rl" style="margin-top:8px"><label for="baseop">Box opacity</label><b id="baseopv">100 %</b></div><input id="baseop" type="range" min="15" max="100" value="100"></div>
    <div class="card"><h2>Parts</h2><div id="toggles"></div></div>
    <div class="card"><h2>Facts</h2><ul class="facts">
      <li><span>Box</span><b>96 x 96 x 32 mm</b></li><li><span>Fan</span><b>on the lid, blows out</b></li>
      <li><span>Right wall</span><b>2 USB and Ethernet</b></li><li><span>Front wall</span><b>power, HDMI, audio</b></li>
      <li><span>Left wall</span><b>SD card, DHT22 pocket</b></li><li><span>Back wall</span><b>speaker grille, 2 GX12</b></li>
      <li><span>Print</span><b>PETG or ASA, no supports</b></li></ul>
      <p class="note" style="margin-top:8px">The pods are drawn beside the box, as printed. They go on the cabinet next to the AED, the camera pod facing the status light. Check the real board sizes with a caliper before printing.</p></div>
  </div>
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const DATA = __DATA__;
(function(){
const stage = document.getElementById('stage'), cv = document.getElementById('cv');
if (!window.THREE) { stage.insertAdjacentHTML('beforeend', '<div style="padding:24px">The 3D library could not be loaded.</div>'); return; }
const renderer = new THREE.WebGLRenderer({canvas: cv, antialias: true, alpha: true});
renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
const scene = new THREE.Scene();
scene.add(new THREE.AmbientLight(0xffffff, 0.62));
const l1 = new THREE.DirectionalLight(0xffffff, 0.75); l1.position.set(120, 200, 160); scene.add(l1);
const l2 = new THREE.DirectionalLight(0xffffff, 0.30); l2.position.set(-160, 60, -120); scene.add(l2);
const camera = new THREE.PerspectiveCamera(32, 1, 5, 3000);
const root = new THREE.Group(); root.rotation.x = -Math.PI / 2; root.position.set(-DATA.center[0], -DATA.center[2], DATA.center[1]); scene.add(root);   // model z is up
const lidGroup = new THREE.Group(); root.add(lidGroup);
const groups = {};
function decode(b64){ const bin = atob(b64), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return new Float32Array(u.buffer); }
const mats = {};
DATA.parts.forEach(p => {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(decode(p.b64), 3));
  g.computeVertexNormals();                                     // not indexed: flat shading
  const m = new THREE.MeshLambertMaterial({color: p.color, transparent: false});
  const mesh = new THREE.Mesh(g, m);
  const holder = new THREE.Group(); holder.add(mesh);
  if (p.edges) { const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 35), new THREE.LineBasicMaterial({color: 0x7f8b99, transparent: true, opacity: 0.5})); holder.add(e); mats[p.id + '_e'] = e.material; }
  (p.onlid ? lidGroup : root).add(holder);
  groups[p.id] = holder; mats[p.id] = m;
});
// orbit state
let az = -0.95, el = 0.55, dist = DATA.dist, dirty = true, zoomed = false;
const VIEWS = {iso: [-0.95, 0.55], front: [0, 0.02], top: [0, 1.5], side: [-1.5708, 0.02]};
function place(){ const ce = Math.cos(el); camera.position.set(dist * ce * Math.sin(az), dist * Math.sin(el), dist * ce * Math.cos(az)); camera.lookAt(0, 0, 0); dirty = true; }
function size(){ const w = stage.clientWidth, h = stage.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); if (!zoomed) { dist = DATA.dist * Math.max(1, 1.5 / camera.aspect); place(); } dirty = true; }
new ResizeObserver(size).observe(stage); size(); place();
// pointers: one finger or the mouse rotates, two fingers pinch
const pts = new Map(); let pinch = 0;
stage.addEventListener('pointerdown', e => { stage.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); } });
stage.addEventListener('pointermove', e => {
  if (!pts.has(e.pointerId)) return;
  const p = pts.get(e.pointerId);
  if (pts.size === 1) { az -= (e.clientX - p[0]) * 0.008; el = Math.max(-1.5, Math.min(1.5, el + (e.clientY - p[1]) * 0.008)); }
  pts.set(e.pointerId, [e.clientX, e.clientY]);
  if (pts.size === 2) { const [a, b] = [...pts.values()]; const d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) { dist = Math.max(120, Math.min(1400, dist * pinch / d)); zoomed = true; } pinch = d; }
  place();
});
const up = e => { pts.delete(e.pointerId); pinch = 0; };
stage.addEventListener('pointerup', up); stage.addEventListener('pointercancel', up);
stage.addEventListener('wheel', e => { e.preventDefault(); dist = Math.max(120, Math.min(1400, dist * (1 + Math.sign(e.deltaY) * 0.08))); zoomed = true; place(); }, {passive: false});
// controls
document.querySelectorAll('[data-v]').forEach(b => b.addEventListener('click', () => { [az, el] = VIEWS[b.dataset.v]; zoomed = false; size(); }));
const lift = document.getElementById('lift'), liftv = document.getElementById('liftv');
function setLift(){ lidGroup.position.z = +lift.value; liftv.textContent = lift.value + ' mm'; document.getElementById('dimtxt').textContent = '96 x 96 x ' + (32 + (+lift.value)) + ' mm with the lid lifted'; if (+lift.value === 0) document.getElementById('dimtxt').textContent = '96 x 96 x 32 mm'; dirty = true; }
lift.addEventListener('input', setLift); setLift();
const bo = document.getElementById('baseop'), bov = document.getElementById('baseopv');
function setOp(){ const o = bo.value / 100; mats.base.transparent = o < 1; mats.base.opacity = o; mats.base.depthWrite = o >= 1; mats.base.needsUpdate = true; mats.base_e.opacity = 0.5 * o; bov.textContent = bo.value + ' %'; dirty = true; }
bo.addEventListener('input', setOp); setOp();
const box = document.getElementById('toggles');
DATA.parts.forEach(p => {
  const row = document.createElement('div'); row.className = 'row';
  row.innerHTML = '<label for="t_' + p.id + '"><span class="sw" style="background:' + p.color + '"></span>' + p.name + '</label><input type="checkbox" id="t_' + p.id + '" checked>';
  box.appendChild(row);
  row.querySelector('input').addEventListener('change', e => { groups[p.id].visible = e.target.checked; dirty = true; });
});
(function loop(){ if (dirty) { renderer.render(scene, camera); dirty = false; } requestAnimationFrame(loop); })();
})();
</script>'''


def pack(mesh):
    return base64.b64encode(mesh.triangles.astype("<f4").tobytes()).decode()


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "viewer.html"
    M.set_speaker(sys.argv[sys.argv.index("--speaker") + 1] if "--speaker" in sys.argv else "2440")
    base, lid = M.make_base(), M.make_lid()
    parts = [dict(id="base", name="Box (base)", color="#9db0c6", edges=True, onlid=False, b64=pack(base)),
             dict(id="lid", name="Lid", color="#d9e0e8", edges=True, onlid=True, b64=pack(lid))]
    keys = {"Raspberry Pi 3B+": "pi", "Amplifier": "amp", "Fan 40 x 40 x 10": "fan", "DHT22": "dht"}
    meshes = [base, lid]
    for name, mesh, col in M.parts():
        pid = keys.get(name, "spk")
        parts.append(dict(id=pid, name=name, color="#%02x%02x%02x" % tuple(int(255 * c) for c in col), edges=False, onlid=(pid == "fan"), b64=pack(mesh)))
        meshes.append(mesh)
    for label, mesh, col, board, bcol in M.pod_parts():
        pid = "mic" if label.startswith("Mic") else "cam"
        parts.append(dict(id=pid + "pod", name=label, color="#%02x%02x%02x" % tuple(int(255 * c) for c in col), edges=False, onlid=False, b64=pack(mesh)))
        parts.append(dict(id=pid + "board", name=label.replace("pod", "board"), color="#%02x%02x%02x" % tuple(int(255 * c) for c in bcol), edges=False, onlid=False, b64=pack(board)))
        meshes += [mesh, board]
    import trimesh
    allv = trimesh.util.concatenate(meshes).bounds
    center = [float((allv[0][i] + allv[1][i]) / 2) for i in range(3)]
    dist = float(max(allv[1] - allv[0]) * 1.9)
    html = PAGE.replace("__SPEAKER_NAME__", M.SPK["name"]).replace("__DATA__", json.dumps({"parts": parts, "center": center, "dist": dist}))
    open(out, "w").write(html)
    print("wrote", out, "%.0f KB" % (len(html) / 1024))
