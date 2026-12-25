"""Render 5 On-Demand Curated & Tailored Studio-3D + Editorial 2D Samples to Desktop.

Leaves ALL production files (app/engines/*, app/worker.py) 100% untouched.
Demonstrates per-channel On-Demand 3D triggering:
  - MatchMystery (football): Hybrid broadcast 2D + On-Demand Studio 3D (Hawk-Eye Goal Array & 1.12mm Goal Plane)
  - MAPIT (geopolitics_jh): Cartographic 2D + On-Demand Studio 3D (Panama Terrain Cut & Stepped Water Locks)
  - CLIPD (internet_drama): SunnyV2 Newsroom 2D + On-Demand Studio 3D (Trevor Jacob Canyon Crash & Wing Camera Array)
  - SNARK. (sarcastic_cartoon): Bold-ink 2D Cartoon (75%) + On-Demand Toon 3D ONLY where absurd prop fits (Harrier Jet)
  - ARCVO (dark_anime): Manga 2D Recap (75%) + Subtle Optional 3D Climax Centerpiece ONLY (Malevolent Shrine Torii)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from app.channels import CHANNELS
from app.renderer import _launch_browser, capture_frame_jpeg, prepare_stage, render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments

STAGE_HTML = ROOT / "app" / "render_templates" / "ondemand_studio3d_stage.html"
WORK_ROOT = ROOT / "output" / "ondemand_3d_5ch"
DESKTOP = Path(r"C:\Users\myous\Desktop")


# ---------------------------------------------------------------------------
# Reusable 2D Editorial Drawers + Tailored On-Demand 3D Scene JS Modules
# ---------------------------------------------------------------------------

FOOTBALL_HAWKEYE_3D = r"""
const turf = HLP.add(group, new THREE.BoxGeometry(16, 0.4, 12), HLP.std(0x16a34a, 0.8, 0.05));
turf.position.y = -0.2;
const line = HLP.add(group, new THREE.BoxGeometry(14, 0.06, 0.35), HLP.std(0xf8fafc, 0.5, 0), { shadow: false });
line.position.set(0, 0.04, 0);
// White goalpost frame + crossbar
const postMat = HLP.std(0xf8fafc, 0.28, 0.4);
[-4.2, 4.2].forEach(px => {
  const p = HLP.add(group, new THREE.CylinderGeometry(0.16, 0.16, 4.0, 16), postMat);
  p.position.set(px, 2.0, 0);
});
const bar = HLP.add(group, new THREE.CylinderGeometry(0.16, 0.16, 8.6, 16), postMat);
bar.rotation.z = Math.PI / 2; bar.position.set(0, 4.0, 0);
// Overhead catwalk truss + 7 Hawk-Eye high-speed cameras
const truss = HLP.add(group, new THREE.BoxGeometry(11, 0.28, 0.5), HLP.std(0x334155, 0.35, 0.8));
truss.position.set(0, 6.4, 1.8);
const cams = [];
const rayMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.42 });
const rays = [];
for (let i = -3; i <= 3; i++) {
  const camBox = HLP.add(group, new THREE.BoxGeometry(0.45, 0.35, 0.6), HLP.std(0x0f172a, 0.2, 0.85));
  camBox.position.set(i * 1.45, 6.1, 1.8);
  camBox.lookAt(0, 0.5, 0);
  cams.push(camBox);
  const ray = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.14, 6.2, 8), rayMat);
  ray.position.set(i * 0.72, 3.2, 0.9);
  ray.lookAt(0, 0.5, 0);
  ray.rotateX(Math.PI / 2);
  group.add(ray);
  rays.push(ray);
}
// 3D Football moving across the goal line
const ball = HLP.add(group, new THREE.IcosahedronGeometry(0.68, 2), HLP.std(0xffffff, 0.32, 0.15), { outline: true });
ball.position.set(0, 0.72, 2.5);

return {
  update(localP, t) {
    const z = HLP.lerp(2.8, -0.42, HLP.easeInOut(Math.min(1, localP * 1.25)));
    ball.position.set(0, 0.72 + Math.abs(Math.sin(t * 6)) * 0.12, z);
    ball.rotation.x -= 0.08;
    rays.forEach((r, idx) => { r.visible = (Math.sin(t * 10 + idx) > -0.4); });
    const p = HLP.easeInOut(localP);
    camera.position.set(HLP.lerp(11, -8, p), HLP.lerp(8.2, 6.5, p), HLP.lerp(13, 12, p));
    camera.lookAt(0, 1.4, 0.2);
  },
  drawHud(ctx, localP) {
    const p = HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1));
    HLP.pill(ctx, 300, 290, "7 HIGH-SPEED CAMS", "#38bdf8", "#0b1120", -2, p);
    const pt = HLP.project(0, 6.1, 1.8);
    HLP.callout(ctx, pt, 750, 405, "500 FPS TRACKING", "#ffffff", "#0b1120", HLP.clamp((localP - 0.18) * 3, 0, 1));
  }
};
"""

FOOTBALL_MILLIMETER_3D = r"""
const slab = HLP.add(group, new THREE.BoxGeometry(14, 0.5, 10), HLP.std(0x15803d, 0.85, 0.05));
slab.position.y = -0.25;
const line = HLP.add(group, new THREE.BoxGeometry(14, 0.06, 0.55), HLP.std(0xf8fafc, 0.4, 0));
line.position.set(0, 0.03, 0);
// Translucent glowing laser vertical plane along back edge of goal line (z = -0.28)
const planeGeo = new THREE.PlaneGeometry(10, 4.5);
const planeMat = new THREE.MeshBasicMaterial({ color: 0x22c55e, transparent: true, opacity: 0.34, side: THREE.DoubleSide });
const plane = new THREE.Mesh(planeGeo, planeMat);
plane.position.set(0, 2.25, -0.28);
group.add(plane);
// Macro 3D Football hovering just 1.12mm past the laser wall!
const ball = HLP.add(group, new THREE.IcosahedronGeometry(1.45, 2), HLP.std(0xffffff, 0.25, 0.12), { outline: true });
ball.position.set(0, 1.55, 0.9);
// Glowing red measurement ring at the exact back edge
const ring = new THREE.Mesh(new THREE.TorusGeometry(1.48, 0.05, 12, 48), new THREE.MeshBasicMaterial({ color: 0xfacc15 }));
ring.rotation.y = Math.PI / 2; ring.position.set(0, 1.55, 0);
group.add(ring);

return {
  update(localP, t) {
    const k = HLP.easeInOut(Math.min(1, localP * 1.4));
    const z = HLP.lerp(1.45, -1.78, k); // crosses fully past z=-0.28 - 1.45!
    ball.position.z = z;
    ball.rotation.x -= 0.04;
    ring.position.z = z;
    planeMat.color.setHex(z < -1.72 ? 0x22c55e : 0xff5252);
    camera.position.set(HLP.lerp(7.5, 9.2, localP), HLP.lerp(3.2, 4.4, localP), HLP.lerp(5.8, -5.2, localP));
    camera.lookAt(0, 0.8, -0.6);
  },
  drawHud(ctx, localP) {
    const mm = (HLP.lerp(0.0, 1.12, HLP.easeInOut(Math.min(1, localP * 1.6)))).toFixed(2);
    HLP.pill(ctx, 320, 290, `${mm} MM OVER`, "#22c55e", "#090d16", -2, HLP.easeOutBack(HLP.clamp(localP * 3, 0, 1)));
    const pt = HLP.project(0, 1.8, -1.2);
    HLP.callout(ctx, pt, 740, 410, "100% PAST LINE", "#facc15", "#090d16", HLP.clamp((localP - 0.25) * 3, 0, 1));
  }
};
"""

MAPIT_PANAMA_TERRAIN_3D = r"""
// 3D Isthmus landmass separating blue Atlantic (left) and turquoise Pacific (right)
const oceanL = HLP.add(group, new THREE.BoxGeometry(10, 0.6, 12), HLP.std(0x0284c7, 0.25, 0.3));
oceanL.position.set(-7.2, -0.6, 0);
const oceanR = HLP.add(group, new THREE.BoxGeometry(10, 0.6, 12), HLP.std(0x0ea5e9, 0.25, 0.3));
oceanR.position.set(7.2, -0.6, 0);
// Continental spine ridge (stepped green/earth elevation blocks!)
const ridgeColors = [0x15803d, 0x166534, 0x78350f, 0x15803d];
[-3.2, -1.0, 1.2, 3.4].forEach((rz, idx) => {
  const h = idx === 1 || idx === 2 ? 2.8 : 1.7;
  const blockL = HLP.add(group, new THREE.BoxGeometry(5.8, h, 2.0), HLP.std(ridgeColors[idx], 0.85, 0.05));
  blockL.position.set(-0.2, h * 0.5 - 0.4, rz);
});
// Glowing Johnny Harris orange route incision cutting across the ridge
const cutMat = new THREE.MeshBasicMaterial({ color: 0xf97316 });
const cutBar = new THREE.Mesh(new THREE.BoxGeometry(10, 0.22, 0.42), cutMat);
cutBar.position.set(0, 2.48, 0.1);
group.add(cutBar);

return {
  update(localP) {
    const p = HLP.easeInOut(localP);
    cutBar.scale.x = HLP.clamp(localP * 1.8, 0.05, 1);
    camera.position.set(HLP.lerp(13, -11, p), HLP.lerp(9.5, 11.0, p), HLP.lerp(14, 15, p));
    camera.lookAt(0, 0.4, 0);
  },
  drawHud(ctx, localP) {
    HLP.pill(ctx, 320, 285, "85 FT MOUNTAIN RIDGE", "#F97316", "#091512", -2, HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1)));
    const pt = HLP.project(0, 2.5, 0.1);
    HLP.callout(ctx, pt, 735, 410, "50-MILE CUT LINE", "#E9DFC8", "#0F2421", HLP.clamp((localP - 0.22) * 3, 0, 1));
  }
};
"""

MAPIT_PANAMA_LOCKS_3D = r"""
// 3 stepped concrete lock chambers + rising cyan water blocks + 3D container ship!
const concrete = HLP.std(0x94a3b8, 0.75, 0.1);
const waterMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.15, metalness: 0.2, transparent: true, opacity: 0.78 });
const wallL = HLP.add(group, new THREE.BoxGeometry(14, 4.2, 0.7), concrete); wallL.position.set(0, 1.4, -2.4);
const wallR = HLP.add(group, new THREE.BoxGeometry(14, 4.2, 0.7), concrete); wallR.position.set(0, 1.4, 2.4);

const steps = [
  { x: -4.2, baseH: 0.8 },
  { x: 0.0,  baseH: 1.9 },
  { x: 4.2,  baseH: 3.1 },
];
const waters = [];
steps.forEach((st) => {
  const floor = HLP.add(group, new THREE.BoxGeometry(4.0, st.baseH, 4.1), concrete);
  floor.position.set(st.x, st.baseH * 0.5 - 0.5, 0);
  const w = new THREE.Mesh(new THREE.BoxGeometry(3.9, 1.1, 4.0), waterMat);
  w.position.set(st.x, st.baseH + 0.05, 0);
  group.add(w);
  waters.push(w);
});
// Mitre steel lock gates
[-2.1, 2.1].forEach((gx, gi) => {
  const g = HLP.add(group, new THREE.BoxGeometry(0.24, 3.6, 4.0), HLP.std(0x334155, 0.35, 0.8));
  g.position.set(gx, 1.2 + gi * 0.7, 0);
});
// 3D Container Ship rising lock-by-lock!
const ship = new THREE.Group();
const hull = HLP.add(ship, new THREE.BoxGeometry(2.6, 0.7, 1.4), HLP.std(0xdc2626, 0.4, 0.2)); hull.position.y = 0.35;
const deck = HLP.add(ship, new THREE.BoxGeometry(1.4, 0.5, 1.1), HLP.std(0xf8fafc, 0.4, 0.1)); deck.position.set(-0.3, 0.9, 0);
[0xf97316, 0x22c55e, 0xeab308].forEach((c, ci) => {
  const box = HLP.add(ship, new THREE.BoxGeometry(0.5, 0.4, 0.9), HLP.std(c, 0.5, 0.1));
  box.position.set(0.45 + (ci % 2) * 0.52, 0.85 + Math.floor(ci / 2) * 0.4, 0);
});
group.add(ship);

return {
  update(localP) {
    const p = HLP.easeInOut(localP);
    const sx = HLP.lerp(-4.2, 4.2, p);
    const sy = HLP.lerp(1.2, 3.55, p);
    ship.position.set(sx, sy, 0);
    waters[1].scale.y = HLP.lerp(0.6, 1.2, HLP.clamp(localP * 1.5, 0, 1));
    waters[2].scale.y = HLP.lerp(0.5, 1.15, HLP.clamp((localP - 0.3) * 1.5, 0, 1));
    camera.position.set(HLP.lerp(-9, 10, p), HLP.lerp(11.5, 13.0, p), 18.0);
    camera.lookAt(0, 1.2, 0);
  },
  drawHud(ctx, localP) {
    const ft = Math.round(HLP.lerp(0, 85, HLP.easeInOut(Math.min(1, localP * 1.5))));
    HLP.pill(ctx, 310, 290, `+${ft} FT ELEVATION`, "#38bdf8", "#091512", 2, HLP.easeOutBack(HLP.clamp(localP * 3, 0, 1)));
    const pt = HLP.project(ship.position.x, ship.position.y + 0.8, 0);
    HLP.callout(ctx, pt, 740, 415, "GRAVITY WATER LOCKS", "#E9DFC8", "#0F2421", HLP.clamp((localP - 0.2) * 3, 0, 1));
  }
};
"""

CLIPD_PLANE_CANYON_3D = r"""
// Dark moody California mountain canyon blocks + red crash trajectory + Taylorcraft single-engine prop plane
const rockMat = HLP.std(0x1e293b, 0.9, 0.05);
[
  [-6, 1.5, -3, 5, 4.5, 6], [-2, 0.8, -4, 4, 3.2, 5], [4, 2.2, -2, 6, 5.8, 6],
  [-5, 2.0, 3, 5, 4.2, 5], [5, 1.2, 4, 5, 3.6, 5], [0, 0.5, 0, 4, 1.4, 4]
].forEach(([x, y, z, w, h, d]) => {
  const m = HLP.add(group, new THREE.ConeGeometry(w * 0.65, h, 5), rockMat);
  m.position.set(x, y * 0.5 - 1.5, z);
});
// 3D Single-Engine White & Red Plane
const plane = new THREE.Group();
const fuse = HLP.add(plane, new THREE.BoxGeometry(0.7, 0.7, 3.2), HLP.std(0xf8fafc, 0.35, 0.2));
const stripe = HLP.add(plane, new THREE.BoxGeometry(0.74, 0.2, 2.8), HLP.std(0xff2e43, 0.35, 0.2));
const wing = HLP.add(plane, new THREE.BoxGeometry(4.8, 0.14, 1.0), HLP.std(0xf8fafc, 0.35, 0.2));
wing.position.set(0, 0.42, 0.3);
const tail = HLP.add(plane, new THREE.BoxGeometry(0.14, 0.9, 0.8), HLP.std(0xff2e43, 0.35, 0.2));
tail.position.set(0, 0.65, -1.35);
const prop = HLP.add(plane, new THREE.BoxGeometry(1.4, 0.12, 0.08), HLP.std(0x111827, 0.2, 0.8));
prop.position.set(0, 0, 1.7);
group.add(plane);

return {
  update(localP, t) {
    const p = HLP.easeInOut(localP);
    prop.rotation.z = t * 18;
    plane.position.set(HLP.lerp(-2.5, 1.2, p), HLP.lerp(4.6, 1.0, p), HLP.lerp(-3.5, 1.8, p));
    plane.rotation.set(0.32, 0.45, Math.sin(t * 4) * 0.22);
    camera.position.set(HLP.lerp(8.5, 5.5, p), HLP.lerp(6.5, 4.2, p), HLP.lerp(9.5, 11.5, p));
    camera.lookAt(plane.position.x, plane.position.y, plane.position.z);
  },
  drawHud(ctx, localP) {
    HLP.pill(ctx, 320, 290, "EMPTY COCKPIT", "#FF2E43", "#ffffff", -2.5, HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1)));
    const pt = HLP.project(plane.position.x, plane.position.y + 0.4, plane.position.z);
    HLP.callout(ctx, pt, 740, 415, "3 SELFIE CAMERAS", "#ffffff", "#090B10", HLP.clamp((localP - 0.2) * 3, 0, 1));
  }
};
"""

CLIPD_EVIDENCE_VAULT_3D = r"""
// 3D Dark Studio Pedestal + Helicopter Wreckage Spotlight + 3 Red Forensic Lens Cones!
const ped = HLP.add(group, new THREE.CylinderGeometry(5.5, 6.2, 0.6, 24), HLP.std(0x111827, 0.3, 0.6));
ped.position.y = -0.3;
const heli = HLP.add(group, new THREE.BoxGeometry(2.2, 1.1, 3.0), HLP.std(0x334155, 0.4, 0.7));
heli.position.set(0, 4.8, 0);
const rotor = HLP.add(group, new THREE.BoxGeometry(5.5, 0.08, 0.25), HLP.std(0xf8fafc, 0.2, 0.9));
rotor.position.set(0, 5.55, 0);
const coneMat = new THREE.MeshBasicMaterial({ color: 0xff2e43, transparent: true, opacity: 0.24, depthWrite: false });
const spot = new THREE.Mesh(new THREE.ConeGeometry(3.4, 5.5, 20, 1, true), coneMat);
spot.position.set(0, 2.3, 0);
group.add(spot);
// Wreckage Wing + 3 mounted forensic cubes
const wreck = HLP.add(group, new THREE.BoxGeometry(3.4, 0.45, 1.3), HLP.std(0xe2e8f0, 0.4, 0.3));
wreck.position.set(0, 0.25, 0); wreck.rotation.set(0.08, 0.35, -0.14);
[-1.0, 0, 1.0].forEach(cx => {
  const c = HLP.add(group, new THREE.BoxGeometry(0.45, 0.45, 0.45), HLP.std(0xff2e43, 0.2, 0.6));
  c.position.set(cx, 0.65, 0.3);
});

return {
  update(localP, t) {
    rotor.rotation.y = t * 24;
    const p = HLP.easeInOut(localP);
    camera.position.set(HLP.lerp(-9, 8.5, p), HLP.lerp(4.8, 6.2, p), HLP.lerp(11, 10, p));
    camera.lookAt(0, 1.6, 0);
  },
  drawHud(ctx, localP) {
    HLP.pill(ctx, 330, 290, "CAUGHT ON SD CARD", "#FF2E43", "#ffffff", 2, HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1)));
    const pt = HLP.project(0, 0.65, 0.3);
    HLP.callout(ctx, pt, 735, 420, "STAGED WRECKAGE", "#ffffff", "#090B10", HLP.clamp((localP - 0.2) * 3, 0, 1));
  }
};
"""

SNARK_HARRIER_TOON_3D = r"""
// 100% Toon-Outlined 3D Harrier VTOL Fighter Jet hovering over a tiny grass school quad!
const lawn = HLP.add(group, new THREE.CylinderGeometry(5.5, 5.8, 0.7, 24), HLP.toon(0x16a34a), { outline: true });
lawn.position.y = -0.35;
const jet = new THREE.Group();
const body = HLP.add(jet, new THREE.BoxGeometry(1.1, 0.9, 5.2), HLP.toon(0x64748b), { outline: true });
const nose = HLP.add(jet, new THREE.ConeGeometry(0.65, 1.6, 8), HLP.toon(0xef4444), { outline: true });
nose.rotation.x = Math.PI / 2; nose.position.z = 3.3;
const canopy = HLP.add(jet, new THREE.BoxGeometry(0.7, 0.55, 1.5), HLP.toon(0x38bdf8), { outline: true });
canopy.position.set(0, 0.65, 1.2);
const wings = HLP.add(jet, new THREE.BoxGeometry(5.6, 0.18, 1.6), HLP.toon(0x94a3b8), { outline: true });
wings.position.set(0, 0.1, -0.2);
const tailFin = HLP.add(jet, new THREE.BoxGeometry(0.22, 1.4, 1.2), HLP.toon(0xfacc15), { outline: true });
tailFin.position.set(0, 1.0, -2.0);
// Glowing yellow Pepsi-style VTOL thrust cones
[-1.1, 1.1].forEach(tx => {
  const fl = new THREE.Mesh(new THREE.ConeGeometry(0.32, 1.3, 10), new THREE.MeshBasicMaterial({ color: 0xf97316 }));
  fl.rotation.x = Math.PI; fl.position.set(tx, -0.75, 0);
  jet.add(fl);
});
group.add(jet);

return {
  update(localP, t) {
    jet.position.y = 2.4 + Math.sin(t * 4) * 0.25;
    jet.rotation.y = Math.sin(localP * Math.PI) * 0.65 - 0.35;
    jet.rotation.z = Math.cos(t * 3) * 0.08;
    const p = HLP.easeInOut(localP);
    camera.position.set(HLP.lerp(10.5, -8.5, p), HLP.lerp(5.2, 4.4, p), 11.5);
    camera.lookAt(0, 1.8, 0);
  },
  drawHud(ctx, localP) {
    HLP.pill(ctx, 320, 290, "$23M FIGHTER JET", "#F43F5E", "#FFFDF5", -3, HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1)));
    const pt = HLP.project(0, 2.5, 0);
    HLP.callout(ctx, pt, 745, 420, "BOUGHT FOR $700K?!", "#FFFDF5", "#111111", HLP.clamp((localP - 0.2) * 3, 0, 1));
  }
};
"""

ARCVO_SHRINE_3D = r"""
// Moody 3D Dark Obsidian Shrine Torii Gate + Glowing Violet/Crimson Curse Rings!
const base = HLP.add(group, new THREE.CylinderGeometry(6.2, 6.8, 0.5, 24), HLP.std(0x2e1065, 0.35, 0.6));
base.position.y = -0.25;
const gateMat = HLP.std(0x4c1d95, 0.25, 0.5, { emissive: 0x3b0764, emissiveIntensity: 0.7 });
[-2.4, 2.4].forEach(px => {
  const col = HLP.add(group, new THREE.CylinderGeometry(0.32, 0.38, 4.8, 12), gateMat);
  col.position.set(px, 2.4, 0);
});
const top1 = HLP.add(group, new THREE.BoxGeometry(7.2, 0.52, 0.85), HLP.std(0xdc2626, 0.25, 0.4, { emissive: 0x991b1b, emissiveIntensity: 0.6 })); top1.position.set(0, 4.7, 0);
const top2 = HLP.add(group, new THREE.BoxGeometry(5.8, 0.35, 0.6), HLP.std(0xa855f7, 0.2, 0.7, { emissive: 0x9333ea, emissiveIntensity: 0.8 })); top2.position.set(0, 3.85, 0);
// Glowing central curse orb inside the Torii gate
const orb = new THREE.Mesh(new THREE.OctahedronGeometry(0.85, 0), new THREE.MeshBasicMaterial({ color: 0xf43f5e }));
orb.position.set(0, 2.1, 0);
group.add(orb);
// Glowing rotating slash rings
const ringMat1 = new THREE.MeshBasicMaterial({ color: 0xa855f7 });
const ringMat2 = new THREE.MeshBasicMaterial({ color: 0xff2e43 });
const r1 = new THREE.Mesh(new THREE.TorusGeometry(4.4, 0.08, 10, 48), ringMat1); r1.rotation.x = Math.PI / 2; r1.position.y = 2.2;
const r2 = new THREE.Mesh(new THREE.TorusGeometry(3.2, 0.06, 10, 48), ringMat2); r2.position.set(0, 2.4, -0.4);
group.add(r1, r2);

return {
  update(localP, t) {
    orb.rotation.y = t * 2.5;
    r1.rotation.z = t * 1.4;
    r2.rotation.z = -t * 2.1; r2.rotation.y = Math.sin(t) * 0.45;
    const p = HLP.easeInOut(localP);
    camera.position.set(HLP.lerp(-10.5, 10.5, p), HLP.lerp(6.2, 7.8, p), HLP.lerp(17.0, 15.0, p));
    camera.lookAt(0, 2.0, 0);
  },
  drawHud(ctx, localP) {
    HLP.pill(ctx, 540, 285, "200M DOMAIN RADIUS", "#A855F7", "#0A0614", -1.5, HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1)), "#F1F5F9");
  }
};
"""


# ---------------------------------------------------------------------------
# Crisp 2D Editorial Drawers (Non-3D beats)
# ---------------------------------------------------------------------------

def make_editorial_card_js(kicker: str, headline: str, stat_big: str, sub: str, badge_bg: str = "#ffffff", badge_fg: str = "#111111") -> str:
    return f"""
const k = HLP.easeOutBack(HLP.clamp(localP * 3.2, 0, 1));
const x = 110, y = 340, w = 860, h = 760;
ctx.save();
ctx.translate(W/2, y + h/2);
ctx.scale(k, k);
ctx.translate(-W/2, -(y + h/2));
HLP.card(ctx, x, y, w, h, "rgba(15,23,42,0.92)", STAGE.accent || "#38bdf8", 30);

HLP.pill(ctx, x + 230, y + 70, {json.dumps(kicker)}, {json.dumps(badge_bg)}, {json.dumps(badge_fg)}, -2, 1);

ctx.fillStyle = "#f8fafc";
ctx.font = "900 120px 'Arial Black', sans-serif";
ctx.textAlign = "center";
ctx.fillText({json.dumps(stat_big)}, W/2, y + 315);

ctx.fillStyle = STAGE.accent || "#38bdf8";
ctx.font = "900 46px 'Arial Black', sans-serif";
ctx.fillText({json.dumps(headline)}, W/2, y + 440);

ctx.fillStyle = "#cbd5e1";
ctx.font = "700 32px 'Segoe UI', sans-serif";
ctx.fillText({json.dumps(sub)}, W/2, y + 540);

// Animated bottom scan bar
const barP = HLP.clamp(localP * 1.4, 0, 1);
ctx.fillStyle = "rgba(255,255,255,0.12)";
ctx.beginPath(); ctx.roundRect(x + 80, y + 630, w - 160, 22, 11); ctx.fill();
ctx.fillStyle = STAGE.accent || "#38bdf8";
ctx.beginPath(); ctx.roundRect(x + 80, y + 630, (w - 160) * barP, 22, 11); ctx.fill();
ctx.restore();
"""


SNARK_CARTOON_2D_EXEC = r"""
const k = HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1));
const bob = Math.sin(t * 7) * 14;
ctx.save();
// Comic executive shrugging on pop-art pedestal!
ctx.fillStyle = "#FFFDF5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 7;
ctx.beginPath(); ctx.roundRect(140, 320, 800, 780, 34); ctx.fill(); ctx.stroke();

// Character body + suit
ctx.fillStyle = "#1e293b";
ctx.beginPath(); ctx.roundRect(410, 680 + bob, 260, 320, 40); ctx.fill(); ctx.stroke();
// Red tie
ctx.fillStyle = "#F43F5E";
ctx.beginPath(); ctx.moveTo(540, 710+bob); ctx.lineTo(570, 860+bob); ctx.lineTo(540, 910+bob); ctx.lineTo(510, 860+bob); ctx.closePath(); ctx.fill(); ctx.stroke();
// Cartoon head
ctx.fillStyle = "#fde68a";
ctx.beginPath(); ctx.arc(540, 560 + bob, 115, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
// Smug eyes + grin
ctx.fillStyle = "#111111";
ctx.beginPath(); ctx.arc(500, 540 + bob, 13, 0, Math.PI * 2); ctx.arc(580, 540 + bob, 13, 0, Math.PI * 2); ctx.fill();
ctx.beginPath(); ctx.arc(540, 595 + bob, 44, 0.1 * Math.PI, 0.9 * Math.PI); ctx.stroke();

// Speech bubble
HLP.pill(ctx, 540, 395, "\"JUST A JOKE, BRO!\"", "#FACC15", "#111111", -2, k);
ctx.restore();
"""

SNARK_CARTOON_2D_RECEIPT = r"""
const k = HLP.easeOutBack(HLP.clamp(localP * 3.5, 0, 1));
ctx.save();
ctx.fillStyle = "#FFFDF5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 7;
ctx.beginPath(); ctx.roundRect(150, 330, 780, 760, 26); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#111111";
ctx.font = "900 44px 'Arial Black', sans-serif";
ctx.textAlign = "center";
ctx.fillText("PEPSI STUFF CATALOG", W/2, 430);
ctx.font = "900 66px 'Arial Black', sans-serif";
ctx.fillText("7,000,000 PTS", W/2, 570);
ctx.fillStyle = "#16a34a";
ctx.fillText("= $700,000 CHECK", W/2, 675);
if (localP > 0.35) {
  const s = HLP.easeOutBack(HLP.clamp((localP - 0.35) * 4, 0, 1));
  HLP.pill(ctx, W/2, 875, "PAID IN FULL!", "#F43F5E", "#FFFDF5", -6, s);
}
ctx.restore();
"""

SNARK_CARTOON_2D_OUTRO = r"""
const s = HLP.easeOutBack(HLP.clamp(localP * 3.2, 0, 1));
ctx.save();
ctx.fillStyle = "#111111";
ctx.fillRect(120, 380, 840, 620);
ctx.strokeStyle = "#FFFDF5"; ctx.lineWidth = 8;
ctx.strokeRect(135, 395, 810, 590);
HLP.pill(ctx, W/2, 560, "JUDGE VERDICT:", "#FACC15", "#111111", -2, s);
HLP.pill(ctx, W/2, 740, "OBVIOUSLY A JOKE!", "#F43F5E", "#FFFDF5", 2.5, HLP.easeOutBack(HLP.clamp((localP - 0.25)*3.5, 0, 1)));
ctx.restore();
"""

ARCVO_MANGA_2D_1 = make_editorial_card_js("PART 2 / 4", "SHIBUYA MELTDOWN", "0.002 SEC", "CURSE ENERGY SPIKING", "#A855F7", "#0A0614")
ARCVO_MANGA_2D_2 = make_editorial_card_js("COUNTDOWN LOCKED", "ONE WRONG MOVE", "140 METERS", "EVERY BUILDING AT RISK", "#FF2E43", "#ffffff")
ARCVO_MANGA_2D_CTA = make_editorial_card_js("CLIFFHANGER", "FOLLOW FOR PART 3", "PART 3", "NEXT: THE REVERSE TECHNIQUE", "#A855F7", "#0A0614")


SAMPLES: list[dict[str, Any]] = [
    {
        "niche": "football",
        "filename": "02_MatchMystery_OnDemand3D_Sample.mp4",
        "brand": "MATCHMYSTERY",
        "accent": "#22c55e",
        "bgTop": "#06151c",
        "bgBot": "#02070c",
        "hotWords": ["millimeter", "seven", "disappeared", "crossed", "verdict", "real"],
        "beats": [
            {
                "mode": "editorial_2d",
                "mode_tag": "BROADCAST 2D",
                "text": "One millimeter decided a World Cup match because nobody could tell if the ball actually crossed.",
                "draw_2d_js": make_editorial_card_js("MATCHMYSTERY // 67:14", "PHANTOM GOAL DISPUTE", "1.12 MM", "REFEREE VISION BLIND SPOT", "#22c55e", "#06131c"),
            },
            {
                "mode": "studio_3d",
                "text": "Instead of guessing, stadiums installed seven overhead high-speed cameras tracking every rotation five hundred times a second.",
                "studio_3d_js": FOOTBALL_HAWKEYE_3D,
            },
            {
                "mode": "studio_3d",
                "text": "Watch closely: even a one-millimeter laser breach sends an encrypted vibration straight to the referee's wrist.",
                "studio_3d_js": FOOTBALL_MILLIMETER_3D,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "TELEMETRY VERDICT",
                "text": "That tiny buzz changed football forever, especially when a championship hangs on...",
                "draw_2d_js": make_editorial_card_js("WRIST ALERT TRIGGERED", "100% BALL OVER LINE", "VERDICT: GOAL", "OPEN LOOP // BACK TO SHOT", "#facc15", "#090d16"),
            },
        ],
    },
    {
        "niche": "geopolitics_jh",
        "filename": "03_MAPIT_OnDemand3D_Sample.mp4",
        "brand": "MAPIT",
        "accent": "#F97316",
        "bgTop": "#0F2421",
        "bgBot": "#071210",
        "hotWords": ["mountain", "eighty-five", "ocean", "gravity", "canal"],
        "beats": [
            {
                "mode": "editorial_2d",
                "mode_tag": "MAP BRIEFING",
                "text": "To connect two oceans, engineers realized ships couldn't just sail straight across Panama.",
                "draw_2d_js": make_editorial_card_js("CENTRAL AMERICA", "8,000 MILE DETOUR", "50 MILES", "ONE MOUNTAIN STANDS IN THE WAY", "#F97316", "#0F2421"),
            },
            {
                "mode": "studio_3d",
                "text": "A solid spine of jungle mountains separates the Atlantic and Pacific by eighty-five vertical feet.",
                "studio_3d_js": MAPIT_PANAMA_TERRAIN_3D,
            },
            {
                "mode": "studio_3d",
                "text": "So they built three giant concrete water elevators that flood gravity locks to lift cargo ships over the ridge.",
                "studio_3d_js": MAPIT_PANAMA_LOCKS_3D,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "ARCHIVAL FACT",
                "text": "Every single ship drains twenty-seven million gallons of freshwater, which is why engineers had...",
                "draw_2d_js": make_editorial_card_js("WATER COST PER SHIP", "FRESHWATER DRAINED DAILY", "27M GAL", "OPEN LOOP // BACK TO OCEANS", "#E9DFC8", "#0F2421"),
            },
        ],
    },
    {
        "niche": "internet_drama",
        "filename": "04_CLIPD_OnDemand3D_Sample.mp4",
        "brand": "CLIPD",
        "accent": "#FF2E43",
        "bgTop": "#0B0E16",
        "bgBot": "#040508",
        "hotWords": ["faked", "empty", "caught", "prison", "views"],
        "beats": [
            {
                "mode": "editorial_2d",
                "mode_tag": "NEWSROOM RECEIPT",
                "text": "A YouTuber filmed himself jumping out of a dying airplane for three million views—and investigators proved it was staged.",
                "draw_2d_js": make_editorial_card_js("DOJ INDICTMENT", "PLANE CRASH STUNT", "3.4M VIEWS", "THEN THE FEDS WATCHED IT", "#FF2E43", "#ffffff"),
            },
            {
                "mode": "studio_3d",
                "text": "His engine hadn't seized by accident; he leaped out with a fire extinguisher and let the aircraft slam into the canyon.",
                "studio_3d_js": CLIPD_PLANE_CANYON_3D,
            },
            {
                "mode": "studio_3d",
                "text": "Weeks later he secretly hired a helicopter to haul away the wreckage and hide the memory cards mounted on the wing.",
                "studio_3d_js": CLIPD_EVIDENCE_VAULT_3D,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "COURT VERDICT",
                "text": "Those deleted clips turned into six months in federal prison, showing what happens when...",
                "draw_2d_js": make_editorial_card_js("FEDERAL VERDICT", "OBSTRUCTION OF JUSTICE", "GUILTY", "6 MONTHS FEDERAL PRISON", "#FF2E43", "#ffffff"),
            },
        ],
    },
    {
        "niche": "sarcastic_cartoon",
        "filename": "05_SNARK_OnDemand3D_Sample.mp4",
        "brand": "SNARK.",
        "accent": "#F43F5E",
        "bgTop": "#FACC15",
        "bgBot": "#EAB308",
        "hotWords": ["seven", "fighter", "check", "joke", "pepsi"],
        "beats": [
            {
                "mode": "editorial_2d",
                "mode_tag": "CARTOON 2D (DEFAULT)",
                "text": "Pepsi joked you could trade seven million reward points for a military fighter jet—until one guy actually did the math.",
                "draw_2d_js": SNARK_CARTOON_2D_EXEC,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "CARTOON 2D",
                "text": "Instead of drinking cans, he spotted a loophole allowing points for ten cents each and mailed a seven-hundred-thousand-dollar check.",
                "draw_2d_js": SNARK_CARTOON_2D_RECEIPT,
            },
            {
                "mode": "studio_3d",
                "text": "Naturally he demanded Pepsi deliver one actual twenty-three-million-dollar Harrier jump jet straight to his front yard.",
                "studio_3d_js": SNARK_HARRIER_TOON_3D,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "CARTOON 2D",
                "text": "Even though a federal judge dismissed the claim as an obvious joke, it still proved why...",
                "draw_2d_js": SNARK_CARTOON_2D_OUTRO,
            },
        ],
    },
    {
        "niche": "dark_anime",
        "filename": "06_ARCVO_OnDemand3D_Sample.mp4",
        "brand": "ARCVO",
        "accent": "#A855F7",
        "bgTop": "#140926",
        "bgBot": "#07030F",
        "hotWords": ["shibuya", "barrier", "radius", "slashed", "part"],
        "beats": [
            {
                "mode": "editorial_2d",
                "mode_tag": "MANGA 2D (NO 3D NEEDED)",
                "text": "When Sukuna stepped into Shibuya, he skipped the invisible barrier every sorcerer depends on.",
                "draw_2d_js": ARCVO_MANGA_2D_1,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "MANGA 2D",
                "text": "By giving victims an escape route, his technique expanded its deadly reach across one hundred forty meters.",
                "draw_2d_js": ARCVO_MANGA_2D_2,
            },
            {
                "mode": "studio_3d",
                "text": "Right in the center of the crater rose Malevolent Shrine, turning concrete and bone into ash within seconds.",
                "studio_3d_js": ARCVO_SHRINE_3D,
            },
            {
                "mode": "editorial_2d",
                "mode_tag": "SERIALIZED CTA",
                "text": "Next up is the one reverse trick nobody saw coming—follow for Part Three.",
                "draw_2d_js": ARCVO_MANGA_2D_CTA,
            },
        ],
    },
]


def render_one(sample: dict[str, Any], *, stills_only: bool) -> None:
    niche = sample["niche"]
    cfg = CHANNELS[niche]
    work = WORK_ROOT / niche
    stills = work / "stills"
    work.mkdir(parents=True, exist_ok=True)
    stills.mkdir(parents=True, exist_ok=True)

    payload_path = work / "payload.json"
    audio_path = work / "sound_final_norm.wav"
    out_mp4 = DESKTOP / sample["filename"]

    texts = [b["text"] for b in sample["beats"]]
    if not payload_path.exists() or not audio_path.exists():
        print(f"[{cfg['label']}] Synthesizing {cfg['voice_preset']} @ {cfg['voice_speed']}x ...", flush=True)
        voice = synthesize_text_segments(
            texts,
            work,
            voice_preset=cfg["voice_preset"],
            speed=float(cfg["voice_speed"]),
        )
        duration = round(float(voice["duration_sec"]) + 0.12, 3)
        beats_payload = []
        for idx, b in enumerate(sample["beats"]):
            st = voice["segment_timings"][idx]["start"]
            beats_payload.append({
                "start": st,
                "mode": b["mode"],
                "mode_tag": b.get("mode_tag", ""),
                "studio_3d_js": b.get("studio_3d_js", ""),
                "draw_2d_js": b.get("draw_2d_js", ""),
            })
        payload = {
            "niche": niche,
            "brand": sample["brand"],
            "accent": sample["accent"],
            "bgTop": sample["bgTop"],
            "bgBot": sample["bgBot"],
            "hotWords": sample["hotWords"],
            "duration": duration,
            "beats": beats_payload,
            "words": voice["words"],
        }
        payload_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print(f"[{cfg['label']}] Mixing Halal soundscape (-14 LUFS)...", flush=True)
        mix_halal_soundtrack(
            voice["mastered_wav"],
            work,
            niche=niche,
            duration=duration,
            scene_starts=[b["start"] for b in beats_payload],
        )
    else:
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        # Always sync latest JS visual code onto cached audio timings
        for idx, b in enumerate(sample["beats"]):
            payload["beats"][idx]["mode"] = b["mode"]
            payload["beats"][idx]["mode_tag"] = b.get("mode_tag", "")
            payload["beats"][idx]["studio_3d_js"] = b.get("studio_3d_js", "")
            payload["beats"][idx]["draw_2d_js"] = b.get("draw_2d_js", "")

    # Capture mid-beat stills & assert zero browser/WebGL errors
    errors: list[str] = []
    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.on("pageerror", lambda err: errors.append(f"PAGEERROR: {err}"))
        page.on("console", lambda msg: errors.append(f"CONSOLE_{msg.type}: {msg.text}") if msg.type == "error" else None)
        cdp = page.context.new_cdp_session(page)
        prepare_stage(page, payload, stage_html=STAGE_HTML)
        dur = float(payload["duration"])
        for i, b in enumerate(payload["beats"]):
            end = payload["beats"][i + 1]["start"] if i + 1 < len(payload["beats"]) else dur
            mid = float(b["start"]) + (end - float(b["start"])) * 0.58
            (stills / f"beat_{i:02d}_mid.jpg").write_bytes(capture_frame_jpeg(page, cdp, mid))
        browser.close()

    print(f"[{cfg['label']}] Stills captured ({len(payload['beats'])} beats, {payload['duration']:.2f}s) | Errors: {errors}", flush=True)
    if errors:
        raise RuntimeError(f"[{cfg['label']}] JS/WebGL errors: {errors}")

    if not stills_only:
        print(f"[{cfg['label']}] Rendering 24fps MP4 -> {out_mp4} ...", flush=True)
        render_video_mp4(payload, audio_path, out_mp4, fps=24, stage_html=STAGE_HTML)
        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(f"[{cfg['label']}] DONE: {out_mp4.name} ({mb:.2f} MB, {payload['duration']:.2f}s)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills-only", action="store_true")
    args = parser.parse_args()
    for s in SAMPLES:
        render_one(s, stills_only=args.stills_only)


if __name__ == "__main__":
    main()
