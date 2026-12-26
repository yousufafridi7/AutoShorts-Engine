"""Tailored On-Demand Three.js Studio-3D & Toon-3D Scene Builders for V3 Engine.

Strict zero-slop rules:
  1. NO generic filler props (no Harrier jet for non-jet topics, no brown cubes).
  2. For CLIPD / SNARK / MAPIT on-demand 3D beats, Gemini synthesizes bespoke Three.js
     geometry strictly depicting the script's exact subject (verified via Playwright QA;
     any invalid/static output cleanly falls back to verified real subject photos).
  3. For MatchMystery stadium engineering reels, all 6 beats share one continuous
     parametric Oopsie-Style 3D Toon stadium diorama across 4 architectures:
     bowl_sliding | container_modular | hover_rotate_dome | arch_cantilever.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from app.config import get_gemini_api_keys


def _js_const(obj: dict[str, Any]) -> str:
    return "const P = " + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + ";"


def infer_stadium_variant(text: str) -> str:
    """Pick parametric 3D stadium build matching the verified football fact."""
    low = (text or "").lower()
    if any(k in low for k in ("container", "974", "qatar", "dismantle", "modular", "cargo")):
        return "container_modular"
    if any(k in low for k in ("sapporo", "hover", "rotate", "cushion", "air-cushion", "veldins", "veltins", "slide out")):
        return "hover_rotate_dome"
    if any(k in low for k in ("arch", "wembley", "maracana", "allianz", "azteca", "camp nou", "world cup", "1966", "1950", "1958", "trophy")):
        return "arch_cantilever"
    return "bowl_sliding"


def is_stadium_engineering_fact(text: str) -> bool:
    low = (text or "").lower()
    return any(
        k in low
        for k in (
            "stadium", "arena", "dome", "roof", "retractable", "container",
            "tottenham", "bernabeu", "bernabéu", "veltins", "sapporo", "974",
            "wembley", "allianz", "camp nou", "maracana", "turf", "subterranean",
        )
    )


def sky_backdrop_2d_js(mode: str = "day") -> str:
    """Clean daylight/moody sky canvas draw (for WebGL Toon 3D beats with hide_vignette=True)."""
    if mode == "twilight":
        top_c, bot_c = "#1e1b4b", "#fda4af"
    elif mode == "cave":
        top_c, bot_c = "#3b0764", "#701a75"
    elif mode == "sky":
        top_c, bot_c = "#7dd3fc", "#e0f2fe"
    else:
        top_c, bot_c = "#fef3c7", "#e7e0d3"
    return f"""
const _g = ctx.createLinearGradient(0, 0, 0, H);
_g.addColorStop(0, {json.dumps(top_c)});
_g.addColorStop(1, {json.dumps(bot_c)});
ctx.fillStyle = _g;
ctx.fillRect(0, 0, W, H);
ctx.save();
ctx.fillStyle = "#ffffff"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 4;
const drift = (t * 14) % 900;
[[150 + drift * 0.16, 175, 1.0], [770 - drift * 0.12, 215, 0.84]].forEach(([cx, cy, s]) => {{
  ctx.beginPath();
  ctx.arc(cx, cy, 32 * s, Math.PI * 0.5, Math.PI * 1.5);
  ctx.arc(cx + 36 * s, cy - 20 * s, 30 * s, Math.PI, Math.PI * 2);
  ctx.arc(cx + 76 * s, cy - 5 * s, 26 * s, Math.PI * 1.4, Math.PI * 0.5);
  ctx.closePath(); ctx.fill(); ctx.stroke();
}});
ctx.restore();
"""


def build_matchmystery_gl(beat: dict[str, Any], idx: int, variant: str) -> str:
    """Return Three.js Toon-3D GL code for `football` (`MatchMystery`) across all 6 stages."""
    st = str(beat.get("scene_type") or "stadium_scale_drop_3d")
    cfg = _js_const({
        "scene_type": st,
        "variant": variant,
        "metric_big": str(beat.get("metric_big") or "STADIUM")[:18],
        "metric_label": str(beat.get("metric_label") or beat.get("anchor") or "")[:22],
        "headline": str(beat.get("headline") or beat.get("anchor") or "")[:22],
        "stamp": str(beat.get("stamp_text") or "")[:18],
        "idx": idx,
    })

    if st == "hawkeye_cams_3d":
        return cfg + r"""
const turf = HLP.glAdd(group, new THREE.BoxGeometry(16, 0.45, 12), HLP.glToon(0x16a34a), { outline: true });
turf.position.y = -0.22;
const gLine = HLP.glAdd(group, new THREE.BoxGeometry(14, 0.08, 0.42), HLP.glToon(0xf8fafc), { outline: false });
gLine.position.set(0, 0.04, 0);
const postMat = HLP.glToon(0xf8fafc);
[-4.2, 4.2].forEach(px => {
  const p = HLP.glAdd(group, new THREE.CylinderGeometry(0.18, 0.18, 4.0, 12), postMat, { outline: true });
  p.position.set(px, 2.0, 0);
});
const bar = HLP.glAdd(group, new THREE.CylinderGeometry(0.18, 0.18, 8.6, 12), postMat, { outline: true });
bar.rotation.z = Math.PI / 2; bar.position.set(0, 4.0, 0);
const truss = HLP.glAdd(group, new THREE.BoxGeometry(11.4, 0.34, 0.55), HLP.glToon(0x334155), { outline: true });
truss.position.set(0, 6.4, 1.8);
const rayMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.42 });
const rays = [];
for (let i = -3; i <= 3; i++) {
  const camBox = HLP.glAdd(group, new THREE.BoxGeometry(0.48, 0.36, 0.62), HLP.glToon(0x0f172a), { outline: true });
  camBox.position.set(i * 1.45, 6.08, 1.8);
  camBox.lookAt(0, 0.6, 0);
  const ray = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.14, 6.2, 8), rayMat);
  ray.position.set(i * 0.72, 3.2, 0.9);
  ray.lookAt(0, 0.6, 0); ray.rotateX(Math.PI / 2);
  group.add(ray); rays.push(ray);
}
const planeMat = new THREE.MeshBasicMaterial({ color: 0x22c55e, transparent: true, opacity: 0.30, side: THREE.DoubleSide });
const laserWall = new THREE.Mesh(new THREE.PlaneGeometry(9.2, 3.8), planeMat);
laserWall.position.set(0, 1.9, -0.22); group.add(laserWall);
const ball = HLP.glAdd(group, new THREE.IcosahedronGeometry(0.75, 1), HLP.glToon(0xffffff), { outline: true });
ball.position.set(0, 0.8, 2.6);

return {
  update(lp, t) {
    const z = HLP.lerp(2.8, -0.95, HLP.easeInOutQuart(Math.min(1, lp * 1.25)));
    ball.position.set(0, 0.8 + Math.abs(Math.sin(t * 6)) * 0.14, z);
    ball.rotation.x -= 0.08;
    planeMat.color.setHex(z < -0.25 ? 0x22c55e : 0xff5252);
    rays.forEach((r, k) => { r.visible = Math.sin(t * 9 + k) > -0.45; });
    const p = HLP.easeInOutQuart(lp);
    camera.position.set(HLP.lerp(13.5, -13.5, p), HLP.lerp(10.5, 4.8, p), HLP.lerp(15.5, 8.5, p));
    camera.lookAt(0, HLP.lerp(1.5, 0.7, p), HLP.lerp(1.0, -0.5, p));
  },
  drawHud(ctx, lp) {
    const pop = HLP.easeOutBack(Math.min(1, lp * 3.8));
    HLP.glPill(ctx, 325, 295, P.metric_big, "#38bdf8", "#111111", -2.5, pop, 0);
    if (P.headline) {
      const pt = HLP.glProject(0, 6.1, 1.8);
      HLP.glCallout(ctx, pt, 735, 420, P.headline, "#facc15", "#111111", HLP.clamp((lp - 0.18) * 3.2, 0, 1));
    }
  }
};
"""

    # Persistent Oopsie-Style Pastel Neighborhood + Parametric Multi-Stage Stadium Sequence
    return cfg + r"""
const earthM = HLP.glToon(0xc88d58), roadM = HLP.glToon(0x64748b);
const standCream = HLP.glToon(0xe6dfd3), standNavy = HLP.glToon(0x1e3a8a), roofM = HLP.glToon(0xd5dde6), trimM = HLP.glToon(0x38bdf8);

const baseL = HLP.glAdd(group, new THREE.BoxGeometry(26, 5.5, 68), earthM, { outline: true }); baseL.position.set(-23.5, -2.75, 4);
const baseR = HLP.glAdd(group, new THREE.BoxGeometry(26, 5.5, 68), earthM, { outline: true }); baseR.position.set(23.5, -2.75, 4);
const baseN = HLP.glAdd(group, new THREE.BoxGeometry(21, 5.5, 20), earthM, { outline: true }); baseN.position.set(0, -2.75, -21);
const baseSub = HLP.glAdd(group, new THREE.BoxGeometry(21, 1.6, 40), earthM, { outline: true }); baseSub.position.set(0, -4.8, 9);
const baseS = HLP.glAdd(group, new THREE.BoxGeometry(21, 5.5, 9), earthM, { outline: true }); baseS.position.set(0, -2.75, 33.5);
[[-13.2, 0.04, 4, 3.0, 66], [13.2, 0.04, 4, 3.0, 66], [0, 0.04, -14, 70, 3.2], [0, 0.04, 30.5, 70, 3.0]].forEach(([x,y,z,w,d]) => {
  const rd = HLP.glAdd(group, new THREE.BoxGeometry(w, 0.14, d), roadM, { outline: true }); rd.position.set(x, y, z);
});
const hCols = [0xf4a261, 0xe76f51, 0xf6bd60, 0x90be6d, 0x8ecae6];
[[-20,-16,4.2,5.0,4.8],[-20,-2,4.0,4.5,5.0],[-20,12,4.4,5.8,4.6],[20,-15,4.4,5.4,4.6],[20,0,4.2,5.8,4.8],[20,15,4.5,4.8,5.0],[0,-22,5.2,6.4,4.6]].forEach(([x,z,w,h,d], k) => {
  const b = HLP.glAdd(group, new THREE.BoxGeometry(w, h, d), HLP.glToon(hCols[k % hCols.length]), { outline: true }); b.position.set(x, h*0.5+0.05, z);
  const c = HLP.glAdd(group, new THREE.BoxGeometry(w+0.3, 0.5, d+0.3), HLP.glToon(0x7c2d12), { outline: true }); c.position.set(x, h+0.3, z);
});
[[-16,-10],[-16,7],[16,-9],[16,9],[-16,22],[16,22]].forEach(([tx,tz], k) => {
  const tr = HLP.glAdd(group, new THREE.CylinderGeometry(0.24, 0.3, 1.5, 8), HLP.glToon(0x78350f)); tr.position.set(tx, 0.8, tz);
  const cr = HLP.glAdd(group, new THREE.IcosahedronGeometry(1.1, 1), HLP.glToon(k%2?0x4ade80:0x22c55e), { outline: true }); cr.position.set(tx, 2.05, tz);
});

[-6.6, -2.2, 2.2, 6.6].forEach(rx => {
  const rl = HLP.glAdd(group, new THREE.BoxGeometry(0.26, 0.24, 40), HLP.glToon(0x475569)); rl.position.set(rx, -0.45, 9);
});
const nflBase = HLP.glAdd(group, new THREE.BoxGeometry(16.2, 0.32, 21.8), HLP.glToon(0x15803d), { outline: true }); nflBase.position.set(0, -1.55, 0);
for (let z=-8; z<=8; z+=2.2) {
  const yd = HLP.glAdd(group, new THREE.BoxGeometry(15.2, 0.04, 0.14), HLP.glToon(0xf8fafc)); yd.position.set(0, -1.36, z);
}

// 3 Sliced Emerald Grass Trays (also acts as rotating/hovering turf disk when hover_rotate_dome)
const pitchDisk = new THREE.Group(); group.add(pitchDisk);
const trays = [];
[-5.5, 0, 5.5].forEach((tx, ti) => {
  const tg = new THREE.Group();
  const base = HLP.glAdd(tg, new THREE.BoxGeometry(5.3, 0.6, 21.6), HLP.glToon(0x334155), { outline: true }); base.position.y = -0.3;
  for (let s=0; s<8; s++) {
    const gr = HLP.glAdd(tg, new THREE.BoxGeometry(5.2, 0.18, 2.68), HLP.glToon(s%2?0x16a34a:0x22c55e)); gr.position.set(0, 0.08, -9.4 + s*2.68);
  }
  if (ti === 1) {
    const cr = new THREE.Mesh(new THREE.RingGeometry(2.0, 2.24, 28), new THREE.MeshBasicMaterial({ color: 0xf8fafc }));
    cr.rotation.x = -Math.PI/2; cr.position.y = 0.2; tg.add(cr);
  }
  tg.position.set(tx, 0.46, 0);
  tg.userData = { bx: tx };
  pitchDisk.add(tg); trays.push(tg);
});

const uvGrp = new THREE.Group(); group.add(uvGrp);
[14.5, 20.5, 26.5].forEach(bz => {
  const bm = HLP.glAdd(uvGrp, new THREE.BoxGeometry(17.2, 0.3, 0.7), HLP.glToon(0x1e293b), { outline: true }); bm.position.set(0, 2.5, bz);
  const gl = new THREE.Mesh(new THREE.BoxGeometry(16.2, 0.22, 0.78), new THREE.MeshBasicMaterial({ color: 0xe879f9 })); gl.position.set(0, 2.45, bz); uvGrp.add(gl);
});
uvGrp.visible = (P.scene_type === "stadium_uv_cave_3d" || P.scene_type === "stadium_cutaway_vault_3d");

// Concert twilight spotlights (for stadium_twilight_loop_3d)
const beamsGrp = new THREE.Group(); group.add(beamsGrp);
const beamMat = new THREE.MeshBasicMaterial({ color: 0xfde047, transparent: true, opacity: 0.26, depthWrite: false });
[[-5,-5],[5,-5],[-5,5],[5,5]].forEach(([bx,bz], bi) => {
  const cone = new THREE.Mesh(new THREE.ConeGeometry(2.8, 16, 14, 1, true), beamMat);
  cone.position.set(bx, 8, bz); cone.rotation.z = (bi % 2 ? -1 : 1) * 0.25; beamsGrp.add(cone);
});
beamsGrp.visible = (P.scene_type === "stadium_twilight_loop_3d");

const stad = new THREE.Group(); group.add(stad);
const southStand = new THREE.Group(); stad.add(southStand);
const roofGrp = new THREE.Group(); stad.add(roofGrp);
const containers = [];

if (P.variant === "container_modular") {
  const cCols = [0xef4444, 0x3b82f6, 0xfacc15, 0x22c55e, 0xf97316];
  [[-10.6, -8], [-10.6, 0], [-10.6, 8], [10.6, -8], [10.6, 0], [10.6, 8]].forEach(([cx, cz], k) => {
    for (let lv=0; lv<3; lv++) {
      const box = HLP.glAdd(stad, new THREE.BoxGeometry(3.6, 2.0, 6.8), HLP.glToon(cCols[(k+lv)%cCols.length]), { outline: true });
      box.position.set(cx, 1.05 + lv * 2.1, cz); box.userData = { by: box.position.y, k: k + lv }; containers.push(box);
    }
  });
  [[-5, -13.0], [5, -13.0], [-5, 13.0], [5, 13.0]].forEach(([cx, cz], k) => {
    for (let lv=0; lv<3; lv++) {
      const parent = cz > 0 ? southStand : stad;
      const box = HLP.glAdd(parent, new THREE.BoxGeometry(8.5, 2.0, 3.6), HLP.glToon(cCols[(k+lv+2)%cCols.length]), { outline: true });
      box.position.set(cx, 1.05 + lv * 2.1, cz); box.userData = { by: box.position.y, k: k + lv }; containers.push(box);
    }
  });
} else {
  function mkStand(parent, w, d, ry, px, pz) {
    const g = new THREE.Group();
    const o = HLP.glAdd(g, new THREE.BoxGeometry(w, 6.0, d*0.55), standCream, { outline: true }); o.position.set(0, 3.0, d*0.2);
    const s = HLP.glAdd(g, new THREE.BoxGeometry(w-0.4, 3.4, d*0.42), standNavy, { outline: true }); s.position.set(0, 1.7, -d*0.18);
    const tr = HLP.glAdd(g, new THREE.BoxGeometry(w+0.15, 0.45, d+0.15), trimM, { outline: true }); tr.position.y = 6.2;
    g.rotation.y = ry; g.position.set(px, 0.05, pz); parent.add(g);
  }
  mkStand(stad, 21.4, 4.2, 0, 0, -13.0);
  mkStand(stad, 24.0, 4.2, Math.PI/2, -10.6, 0);
  mkStand(stad, 24.0, 4.2, -Math.PI/2, 10.6, 0);
  mkStand(southStand, 21.4, 4.2, Math.PI, 0, 13.0);
  [[0,7.0,-13,25.6,0.75,5.0],[0,7.0,13,25.6,0.75,5.0],[-10.3,7.0,0,5.0,0.75,21],[10.3,7.0,0,5.0,0.75,21]].forEach(([x,y,z,w,h,d]) => {
    const rf = HLP.glAdd(roofGrp, new THREE.BoxGeometry(w, h, d), roofM, { outline: true }); rf.position.set(x, y, z);
  });
  if (P.variant === "arch_cantilever") {
    const arch = new THREE.Mesh(new THREE.TorusGeometry(13.5, 0.42, 10, 36, Math.PI), HLP.glToon(0xfacc15));
    arch.position.set(0, 7.2, 0); roofGrp.add(arch);
  }
}

return {
  update(lp, t) {
    const p = HLP.easeInOutQuart(lp);
    const st = P.scene_type;
    if (st === "stadium_scale_drop_3d") {
      const dropY = lp < 0.35 ? HLP.lerp(28, 0, Math.pow(lp / 0.35, 2)) : Math.abs(Math.sin((lp - 0.35) * 10)) * 0.4;
      stad.position.y = dropY;
      stad.rotation.y = HLP.lerp(-0.35, 0.42, p);
      camera.position.set(HLP.lerp(44, -22, p), HLP.lerp(36, 17, p), HLP.lerp(46, 26, p));
      camera.lookAt(0, HLP.lerp(3.5, 0.5, p), 0);
    } else if (st === "stadium_slice_3d") {
      // Zoom inside open bowl while 3 grass trays separate cleanly along seams!
      trays.forEach((tg, i) => {
        tg.position.x = tg.userData.bx + (i - 1) * p * 1.1;
        tg.position.y = 0.46 + (i === 1 ? p * 0.75 : 0);
      });
      camera.position.set(HLP.lerp(28, -14, p), HLP.lerp(28, 22, p), HLP.lerp(28, 18, p));
      camera.lookAt(0, 0.4, 0);
    } else if (st === "stadium_uv_cave_3d") {
      roofGrp.position.y = 15.0; southStand.position.y = 11.5;
      trays.forEach((tg, i) => { tg.position.z = 21.0 * (i === 1 ? 1.0 : 0.92); });
      camera.position.set(HLP.lerp(-22, 22, p), HLP.lerp(18, 11, p), HLP.lerp(26, 38, p));
      camera.lookAt(0, -1.2, HLP.lerp(14, 23, p));
    } else if (st === "stadium_twilight_loop_3d") {
      beamsGrp.children.forEach((b, k) => { b.rotation.z = Math.sin(t * 2.4 + k) * 0.35; });
      camera.position.set(HLP.lerp(-30, 42, p), HLP.lerp(24, 34, p), HLP.lerp(30, 44, p));
      camera.lookAt(0, HLP.lerp(1.5, 3.2, p), 0);
    } else {
      // stadium_cutaway_vault_3d or stadium_swap_reveal_3d
      const lift = st === "stadium_swap_reveal_3d" ? 1.0 : HLP.easeInOutQuart(Math.min(1, lp * 1.15));
      roofGrp.position.y = lift * 16.5;
      southStand.position.y = lift * 12.5;
      if (P.variant === "container_modular") {
        containers.forEach((c) => { c.position.y = c.userData.by + lift * (4.5 + (c.userData.k % 4) * 3.0); });
      } else if (P.variant === "hover_rotate_dome") {
        pitchDisk.position.z = lift * 16.0;
        pitchDisk.rotation.y = lift * Math.PI * 0.45;
      } else {
        const slideZ = lift * 22.0;
        trays.forEach((tg, i) => { tg.position.z = slideZ * (i === 1 ? 1.0 : 0.92); });
      }
      camera.position.set(HLP.lerp(34, -24, p), HLP.lerp(28, 12, p), HLP.lerp(22, 40, p));
      camera.lookAt(0, HLP.lerp(2.5, -1.0, p), HLP.lerp(-2, 16, p));
    }
  },
  drawHud(ctx, lp) {
    const pop = HLP.easeOutBack(Math.min(1, lp * 4.0));
    if (P.metric_big) HLP.glPill(ctx, 320, 295, P.metric_big, "#facc15", "#111111", -2.5, pop, 0);
    if (P.scene_type === "stadium_scale_drop_3d" && P.stamp) {
      HLP.glPill(ctx, 730, 410, P.stamp, "#ff6b6b", "#111111", 2.2, HLP.easeOutBack(HLP.clamp((lp - 0.14) * 3.5, 0, 1)), HLP.clamp((lp - 0.35) * 2.5, 0, 1));
    } else if (P.headline) {
      const pt = HLP.glProject(0, 0.8, P.scene_type === "stadium_uv_cave_3d" ? 21 : 0);
      HLP.glCallout(ctx, pt, 735, 420, P.headline, "#34d399", "#111111", HLP.clamp((lp - 0.18) * 3.2, 0, 1));
    }
  }
};
"""


def generate_tailored_threejs_code(
    niche: str,
    beat: dict[str, Any],
    story_title: str = "",
) -> str:
    """
    Ask Gemini (`gemini-3.5-flash`) to author bespoke Three.js 3D code depicting the EXACT
    physical subject in `beat['narration']` (no generic jet or 3-brown-boxes!).
    Returns empty string cleanly when offline or on refusal so caller falls back to verified real photos.
    """
    keys = get_gemini_api_keys()
    if not keys:
        return ""
    narration = str(beat.get("narration") or "").strip()
    if not narration:
        return ""

    from google import genai
    from google.genai import types

    style_note = (
        "Use `HLP.glToon(colorHex)` + `{ outline: true }` bright cel-shaded cartoon colors!"
        if niche == "sarcastic_cartoon"
        else "Use `HLP.glStd(colorHex, rough, metal)` moody studio colors with glowing accents!"
    )
    pill_bg = "#F43F5E" if niche == "sarcastic_cartoon" else ("#F97316" if niche == "geopolitics_jh" else "#ff2e43")
    pill_fg = "#FFFDF5" if niche == "sarcastic_cartoon" else "#ffffff"
    metric = str(beat.get("metric_big") or beat.get("anchor") or "")[:18]
    headline = str(beat.get("headline") or beat.get("anchor") or "")[:22]

    prompt = f"""Write ONLY the JavaScript body of a Three.js 3D scene function for a 1080x1920 vertical YouTube Short.
Parameters already in scope: `THREE`, `group`, `camera`, `HLP`, `W`, `H`.
Helpers available on `HLP`:
- `HLP.glToon(hex)` / `HLP.glStd(hex, rough, metal)`
- `HLP.glAdd(parent, geometry, material, {{ outline: true/false }})`
- `HLP.lerp(a, b, t)`, `HLP.clamp(v, a, b)`, `HLP.easeInOutQuart(t)`, `HLP.easeOutBack(t)`
- `HLP.glProject(wx, wy, wz)` -> {{x, y}} | null
- `HLP.glPill(ctx, x, y, text, bg, fg, angleDeg, scale, 0)`
- `HLP.glCallout(ctx, pt, labelX, labelY, text, bg, fg, prog)`

STORY TITLE: {story_title}
SPOKEN BEAT: "{narration}"
ANCHOR: {beat.get('anchor', '')}

TASK: Build recognizable stylized 3D objects using Three.js primitives (BoxGeometry, CylinderGeometry, SphereGeometry, ConeGeometry, TorusGeometry, PlaneGeometry) depicting the EXACT physical subject of this spoken beat (for example: retro CRT TV with static glow & antenna for TV hijack, green island or jungle ridge + compound for Myanmar jungle, medieval town square + stage for 1518 dance, Bitcoin coins + open ledger vault for crypto wallets, server rack with red flashing port for backdoor hack — NEVER generic empty cubes!).
{style_note}
MUST return `{{ update(lp, t) {{ ... }}, drawHud(ctx, lp) {{ ... }} }}`.
Inside `update(lp, t)`: animate objects smoothly AND move `camera.position` across at least 14+ world units from `lp=0` to `lp=1` while calling `camera.lookAt(0, 1.5, 0)` so frames have high motion.
Inside `drawHud(ctx, lp)`: draw 1 tilted `HLP.glPill` at `(325, 290)` using `{metric}` (bg `{pill_bg}`, fg `{pill_fg}`) and optionally 1 `HLP.glCallout` pointing at `HLP.glProject(...)` using `{headline}` — ONLY if non-empty! Never write literal 'CLAIM A' or placeholder strings.
Output raw JS only (no markdown fences, no prose)."""

    model_name = os.environ.get("GEMINI_PLANNER_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash"
    for key in keys:
        try:
            client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta", timeout=35000))
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.35),
            )
            code = (resp.text or "").strip()
            code = re.sub(r"^```(?:javascript|js)?\s*", "", code, flags=re.IGNORECASE)
            code = re.sub(r"\s*```$", "", code).strip()
            if "return" in code and "update(" in code and "camera.lookAt" in code and len(code) > 160:
                return code
        except Exception:
            continue
    return ""


def build_mapit_gl(beat: dict[str, Any], idx: int, story_title: str = "") -> str:
    """Tailored 3D War Theater Diorama / terrain / canal / chokepoint for MAPIT (Gemini bespoke first)."""
    custom = str(beat.get("custom_gl_code") or "").strip() or generate_tailored_threejs_code("geopolitics_jh", beat, story_title)
    if custom:
        return custom
    hay = f"{beat.get('anchor','')} {beat.get('narration','')} {beat.get('headline','')} {story_title}".lower()
    st_type = str(beat.get("scene_type") or "")
    variant = (
        "war_theater" if (st_type == "war_campaign_3d" or any(k in hay for k in ("war", "battle", "invasion", "siege", "troop", "army", "tank", "fleet", "missile", "airstrike", "attack", "frontline", "conflict"))) else (
            "canal_locks" if any(k in hay for k in ("canal", "lock", "panama", "suez", "ship", "water")) else (
                "chokepoint" if any(k in hay for k in ("strait", "sea", "hormuz", "malacca", "island", "ocean", "shipping")) else "mountain_cut"
            )
        )
    )
    cfg = _js_const({
        "variant": variant,
        "metric_big": str(beat.get("metric_big") or beat.get("anchor") or "")[:18],
        "headline": str(beat.get("headline") or beat.get("anchor") or "")[:22],
    })
    return cfg + r"""
if (P.variant === "war_theater") {
  const board = HLP.glAdd(group, new THREE.BoxGeometry(16, 0.7, 14), HLP.glStd(0x1e293b, 0.7, 0.2)); board.position.set(0, -0.35, 0);
  // Topographic tactical ridge & coastal river strip
  const sea = HLP.glAdd(group, new THREE.BoxGeometry(15.6, 0.22, 4.4), HLP.glStd(0x0369a1, 0.2, 0.3)); sea.position.set(0, 0.08, 4.2);
  [[-4.2, 1.5, -2.5, 4.5, 1.6, 4.5], [-1.0, 2.4, -3.2, 3.2, 2.6, 3.6], [3.6, 1.3, -1.8, 5.0, 1.4, 4.8]].forEach(([x,y,z,w,h,d]) => {
    const hill = HLP.glAdd(group, new THREE.BoxGeometry(w, h, d), HLP.glStd(0x3f6212, 0.85, 0.05)); hill.position.set(x, h*0.5, z);
  });
  // Crimson attacking brigade blocks + Sapphire defending forces
  const redUnits = [], blueUnits = [];
  [[-5.2, 1.0], [-3.8, 2.2], [-2.4, 0.6]].forEach(([ux, uz], k) => {
    const u = HLP.glAdd(group, new THREE.BoxGeometry(1.1, 0.7, 1.5), HLP.glStd(0xef4444, 0.35, 0.4, { emissive: 0x7f1d1d, emissiveIntensity: 0.4 }));
    u.position.set(ux, 0.45, uz); u.userData = { sx: ux, sz: uz }; redUnits.push(u);
  });
  [[3.2, -1.0], [4.4, 0.4], [2.8, 1.6]].forEach(([ux, uz]) => {
    const u = HLP.glAdd(group, new THREE.BoxGeometry(1.1, 0.7, 1.5), HLP.glStd(0x38bdf8, 0.35, 0.4));
    u.position.set(ux, 0.45, uz); blueUnits.push(u);
  });
  // 3D glowing advance arrow bar + strike pulse ring
  const adv = new THREE.Mesh(new THREE.BoxGeometry(6.8, 0.24, 0.48), new THREE.MeshBasicMaterial({ color: 0xf97316 }));
  adv.position.set(-0.5, 1.4, 0.6); group.add(adv);
  const pulse = new THREE.Mesh(new THREE.RingGeometry(0.9, 1.35, 28), new THREE.MeshBasicMaterial({ color: 0xef4444, side: THREE.DoubleSide }));
  pulse.rotation.x = -Math.PI/2; pulse.position.set(3.4, 0.9, 0.2); group.add(pulse);
  return {
    update(lp, t) {
      const p = HLP.easeInOutQuart(lp);
      redUnits.forEach((u, k) => { u.position.x = u.userData.sx + p * 5.2; u.position.z = u.userData.sz + Math.sin(t * 2 + k) * 0.25; });
      adv.scale.x = HLP.clamp(lp * 1.45, 0.08, 1.1);
      const sc = 0.8 + ((t * 1.8) % 1.4); pulse.scale.set(sc, sc, 1);
      camera.position.set(HLP.lerp(-14.5, 13.5, p), HLP.lerp(13.0, 9.5, p), HLP.lerp(16.0, 13.5, p));
      camera.lookAt(0, 0.8, 0);
    },
    drawHud(ctx, lp) {
      if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#ef4444", "#ffffff", -2, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
      if (P.headline) { const pt = HLP.glProject(3.4, 1.2, 0.2); HLP.glCallout(ctx, pt, 735, 420, P.headline, "#E9DFC8", "#0F2421", HLP.clamp((lp - 0.2) * 3, 0, 1)); }
    }
  };
}
if (P.variant === "canal_locks") {
  const conc = HLP.glStd(0x94a3b8, 0.72, 0.1), wMat = new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.15, transparent: true, opacity: 0.78 });
  const wL = HLP.glAdd(group, new THREE.BoxGeometry(14, 4.2, 0.7), conc); wL.position.set(0, 1.4, -2.4);
  const wR = HLP.glAdd(group, new THREE.BoxGeometry(14, 4.2, 0.7), conc); wR.position.set(0, 1.4, 2.4);
  const waters = [];
  [[-4.2, 0.8], [0, 1.9], [4.2, 3.1]].forEach(([sx, bh]) => {
    const fl = HLP.glAdd(group, new THREE.BoxGeometry(4.0, bh, 4.1), conc); fl.position.set(sx, bh*0.5-0.5, 0);
    const w = new THREE.Mesh(new THREE.BoxGeometry(3.9, 1.1, 4.0), wMat); w.position.set(sx, bh + 0.05, 0); group.add(w); waters.push(w);
  });
  const ship = new THREE.Group();
  const h = HLP.glAdd(ship, new THREE.BoxGeometry(2.6, 0.7, 1.4), HLP.glStd(0xdc2626, 0.4, 0.2)); h.position.y = 0.35;
  const d = HLP.glAdd(ship, new THREE.BoxGeometry(1.3, 0.5, 1.1), HLP.glStd(0xf8fafc)); d.position.set(-0.3, 0.9, 0);
  group.add(ship);
  return {
    update(lp) {
      const p = HLP.easeInOutQuart(lp);
      ship.position.set(HLP.lerp(-4.2, 4.2, p), HLP.lerp(1.2, 3.55, p), 0);
      waters[1].scale.y = HLP.lerp(0.6, 1.2, HLP.clamp(lp * 1.5, 0, 1));
      camera.position.set(HLP.lerp(-11, 12, p), HLP.lerp(11.5, 13.0, p), 18.0);
      camera.lookAt(0, 1.2, 0);
    },
    drawHud(ctx, lp) {
      if (P.metric_big) HLP.glPill(ctx, 320, 290, P.metric_big, "#F97316", "#091512", -2, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
      if (P.headline) {
        const pt = HLP.glProject(ship.position.x, ship.position.y + 0.7, 0);
        HLP.glCallout(ctx, pt, 735, 420, P.headline, "#E9DFC8", "#0F2421", HLP.clamp((lp - 0.2) * 3, 0, 1));
      }
    }
  };
}
const seaCol = P.variant === "chokepoint" ? 0x0369a1 : 0x0284c7;
const oL = HLP.glAdd(group, new THREE.BoxGeometry(12, 0.6, 14), HLP.glStd(seaCol, 0.3, 0.2)); oL.position.set(-7.5, -0.6, 0);
const oR = HLP.glAdd(group, new THREE.BoxGeometry(12, 0.6, 14), HLP.glStd(seaCol, 0.3, 0.2)); oR.position.set(7.5, -0.6, 0);
[-3.2, -1.0, 1.2, 3.4].forEach((rz, k) => {
  const h = (P.variant === "chokepoint" && k === 1) ? 0.2 : ((k === 1 || k === 2) ? 2.8 : 1.8);
  const blk = HLP.glAdd(group, new THREE.BoxGeometry(5.6, h, 2.0), HLP.glStd(k%2?0x78350f:0x15803d, 0.85, 0.05));
  blk.position.set(P.variant === "chokepoint" ? (k-1.5)*2.4 : -0.1, h*0.5-0.4, rz);
});
const cut = new THREE.Mesh(new THREE.BoxGeometry(11, 0.24, 0.44), new THREE.MeshBasicMaterial({ color: 0xf97316 }));
cut.position.set(0, P.variant === "chokepoint" ? 0.4 : 2.5, 0.1); group.add(cut);
return {
  update(lp) {
    const p = HLP.easeInOutQuart(lp);
    cut.scale.x = HLP.clamp(lp * 1.8, 0.05, 1);
    camera.position.set(HLP.lerp(14, -12, p), HLP.lerp(10.5, 12.0, p), 16.5);
    camera.lookAt(0, 0.5, 0);
  },
  drawHud(ctx, lp) {
    if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#F97316", "#091512", -2, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
    if (P.headline) {
      const pt = HLP.glProject(0, 2.2, 0.1);
      HLP.glCallout(ctx, pt, 735, 420, P.headline, "#E9DFC8", "#0F2421", HLP.clamp((lp - 0.2) * 3, 0, 1));
    }
  }
};
"""


def build_clipd_gl(beat: dict[str, Any], idx: int, story_title: str = "") -> str:
    """Internet Anarchist 3D Dark Evidence Web / bespoke drama scene via Gemini, with 3D evidence web or photo fallback."""
    custom = str(beat.get("custom_gl_code") or "").strip() or generate_tailored_threejs_code("internet_drama", beat, story_title)
    if custom:
        return custom
    st_type = str(beat.get("scene_type") or "")
    hay = f"{beat.get('anchor','')} {beat.get('narration','')} {beat.get('headline','')}".lower()
    if any(k in hay for k in ("plane", "crash", "flight", "pilot", "aviation")):
        cfg = _js_const({"metric_big": str(beat.get("metric_big") or beat.get("anchor") or "")[:18], "headline": str(beat.get("headline") or "")[:22]})
        return cfg + r"""
const ped = HLP.glAdd(group, new THREE.CylinderGeometry(5.6, 6.2, 0.6, 24), HLP.glStd(0x111827, 0.3, 0.6)); ped.position.y = -0.3;
const pl = new THREE.Group();
HLP.glAdd(pl, new THREE.BoxGeometry(0.7, 0.7, 3.2), HLP.glStd(0xf8fafc));
const w = HLP.glAdd(pl, new THREE.BoxGeometry(4.8, 0.14, 1.0), HLP.glStd(0xf8fafc)); w.position.set(0, 0.42, 0.3);
const tl = HLP.glAdd(pl, new THREE.BoxGeometry(0.14, 0.9, 0.8), HLP.glStd(0xff2e43)); tl.position.set(0, 0.65, -1.35);
const prop = HLP.glAdd(pl, new THREE.BoxGeometry(1.4, 0.12, 0.08), HLP.glStd(0x111827)); prop.position.set(0, 0, 1.7);
group.add(pl);
return {
  update(lp, t) {
    prop.rotation.z = t * 18;
    pl.position.set(HLP.lerp(-2.2, 1.0, lp), HLP.lerp(4.4, 1.1, lp), HLP.lerp(-2.8, 1.5, lp));
    camera.position.set(HLP.lerp(13.5, -13.5, lp), HLP.lerp(7.5, 4.2, lp), HLP.lerp(14.5, 9.5, lp));
    camera.lookAt(0, 1.5, 0);
  },
  drawHud(ctx, lp) {
    if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#ff2e43", "#ffffff", -2.5, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
    if (P.headline) { const pt = HLP.glProject(0, 2.4, 0); HLP.glCallout(ctx, pt, 735, 420, P.headline, "#ffffff", "#090B10", HLP.clamp((lp - 0.2) * 3, 0, 1)); }
  }
};
"""
    if st_type == "drama_web_3d":
        cfg = _js_const({"metric_big": str(beat.get("metric_big") or "EXPOSED")[:18], "headline": str(beat.get("headline") or beat.get("anchor") or "")[:22]})
        return cfg + r"""
// Dark 3D Evidence Investigation Web (Internet Anarchist style)
const desk = HLP.glAdd(group, new THREE.BoxGeometry(16, 0.4, 12), HLP.glStd(0x090b10, 0.6, 0.3)); desk.position.y = -0.2;
const cards = [];
const nodes = [[-4.2, 2.8, -1.8], [0, 3.6, 0.2], [4.2, 2.4, -1.4], [-2.0, 1.4, 2.4], [2.4, 1.6, 2.2]];
nodes.forEach(([nx, ny, nz], k) => {
  const slab = HLP.glAdd(group, new THREE.BoxGeometry(2.6, 1.9, 0.22), HLP.glStd(k === 1 ? 0x1e293b : 0x111827, 0.4, 0.4), { outline: true });
  slab.position.set(nx, ny, nz); slab.lookAt(0, ny, 8); cards.push(slab);
  const hdr = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.22, 0.06), new THREE.MeshBasicMaterial({ color: k === 1 ? 0xfacc15 : 0xff2e43 }));
  hdr.position.set(0, 0.62, 0.14); slab.add(hdr);
  const line = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.12, 0.05), new THREE.MeshBasicMaterial({ color: 0xe2e8f0 }));
  line.position.set(0, 0.12, 0.14); slab.add(line);
  const pin = new THREE.Mesh(new THREE.SphereGeometry(0.22, 12, 12), new THREE.MeshBasicMaterial({ color: 0xff2e43 }));
  pin.position.set(nx, ny + 0.85, nz + 0.16); group.add(pin);
});
for (let i = 0; i < nodes.length - 1; i++) {
  const a = nodes[i], b = nodes[i + 1];
  const dist = Math.hypot(b[0]-a[0], b[1]-a[1], b[2]-a[2]);
  const thr = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, dist, 8), new THREE.MeshBasicMaterial({ color: 0xff2e43 }));
  thr.position.set((a[0]+b[0])*0.5, (a[1]+b[1])*0.5, (a[2]+b[2])*0.5);
  thr.lookAt(b[0], b[1], b[2]); thr.rotateX(Math.PI/2); group.add(thr);
}
return {
  update(lp, t) {
    cards.forEach((c, k) => { c.position.y = nodes[k][1] + Math.sin(t * 2.2 + k) * 0.18; });
    const p = HLP.easeInOutQuart(lp);
    camera.position.set(HLP.lerp(-11.5, 11.5, p), HLP.lerp(6.8, 3.8, p), HLP.lerp(13.5, 10.5, p));
    camera.lookAt(0, 2.2, 0);
  },
  drawHud(ctx, lp) {
    if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#ff2e43", "#ffffff", -2.5, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
    if (P.headline) { const pt = HLP.glProject(0, 3.6, 0.2); HLP.glCallout(ctx, pt, 735, 420, P.headline, "#facc15", "#090B10", HLP.clamp((lp - 0.2) * 3, 0, 1)); }
  }
};
"""
    return ""


def build_arcvo_gl(beat: dict[str, Any], series_name: str) -> str:
    """Return subtle obsidian Shrine Torii + spinning domain rings for peak dark_anime climax."""
    cfg = _js_const({
        "series_name": series_name[:22],
        "metric_big": str(beat.get("metric_big") or "DOMAIN OPEN")[:20],
    })
    return cfg + r"""
const base = HLP.glAdd(group, new THREE.CylinderGeometry(6.2, 6.8, 0.5, 24), HLP.glStd(0x2e1065, 0.35, 0.6)); base.position.y = -0.25;
const gateMat = HLP.glStd(0x4c1d95, 0.25, 0.5, { emissive: 0x3b0764, emissiveIntensity: 0.7 });
[-2.4, 2.4].forEach(px => {
  const c = HLP.glAdd(group, new THREE.CylinderGeometry(0.32, 0.38, 4.8, 12), gateMat); c.position.set(px, 2.4, 0);
});
const top1 = HLP.glAdd(group, new THREE.BoxGeometry(7.2, 0.52, 0.85), HLP.glStd(0xdc2626, 0.25, 0.4, { emissive: 0x991b1b, emissiveIntensity: 0.6 })); top1.position.set(0, 4.7, 0);
const top2 = HLP.glAdd(group, new THREE.BoxGeometry(5.8, 0.35, 0.6), HLP.glStd(0xa855f7, 0.2, 0.7, { emissive: 0x9333ea, emissiveIntensity: 0.8 })); top2.position.set(0, 3.85, 0);
const orb = new THREE.Mesh(new THREE.OctahedronGeometry(0.85, 0), new THREE.MeshBasicMaterial({ color: 0xf43f5e })); orb.position.set(0, 2.1, 0); group.add(orb);
const r1 = new THREE.Mesh(new THREE.TorusGeometry(4.4, 0.08, 10, 48), new THREE.MeshBasicMaterial({ color: 0xa855f7 })); r1.rotation.x = Math.PI/2; r1.position.y = 2.2;
const r2 = new THREE.Mesh(new THREE.TorusGeometry(3.2, 0.06, 10, 48), new THREE.MeshBasicMaterial({ color: 0xff2e43 })); r2.position.set(0, 2.4, -0.4);
group.add(r1, r2);
return {
  update(lp, t) {
    orb.rotation.y = t * 2.5; r1.rotation.z = t * 1.4; r2.rotation.z = -t * 2.1;
    const p = HLP.easeInOutQuart(lp);
    camera.position.set(HLP.lerp(-10.5, 10.5, p), HLP.lerp(6.2, 7.8, p), HLP.lerp(17.0, 15.0, p));
    camera.lookAt(0, 2.0, 0);
  },
  drawHud(ctx, lp) {
    HLP.glPill(ctx, 540, 290, P.metric_big, "#A855F7", "#0A0614", -1.5, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
  }
};
"""


def build_orbx_gl(beat: dict[str, Any], idx: int, story_title: str = "") -> str:
    """Tailored Three.js space astrophysics scene via Gemini with deterministic orbital physics fallback."""
    custom = str(beat.get("custom_gl_code") or "").strip() or generate_tailored_threejs_code("space", beat, story_title)
    if custom:
        return custom
    cfg = _js_const({
        "metric_big": str(beat.get("metric_big") or "DEEP SPACE")[:18],
        "headline": str(beat.get("headline") or beat.get("anchor") or "")[:22],
        "idx": idx,
    })
    return cfg + r"""
const core = HLP.glAdd(group, new THREE.SphereGeometry(2.3, 28, 28), HLP.glStd(0x0ea5e9, 0.25, 0.7, { emissive: 0x0369a1, emissiveIntensity: 0.55 }));
core.position.set(0, 1.5, 0);
const ring1 = new THREE.Mesh(new THREE.TorusGeometry(4.2, 0.08, 12, 64), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
ring1.position.set(0, 1.5, 0); ring1.rotation.set(1.15, 0.2, 0); group.add(ring1);
const ring2 = new THREE.Mesh(new THREE.TorusGeometry(5.6, 0.06, 12, 64), new THREE.MeshBasicMaterial({ color: 0xfacc15 }));
ring2.position.set(0, 1.5, 0); ring2.rotation.set(1.4, -0.35, 0); group.add(ring2);
const sat = HLP.glAdd(group, new THREE.SphereGeometry(0.45, 16, 16), HLP.glStd(0xfef08a, 0.2, 0.3, { emissive: 0xfacc15, emissiveIntensity: 0.8 }));
group.add(sat);
return {
  update(lp, t) {
    core.rotation.y = t * 0.8;
    ring1.rotation.z = t * 0.9;
    ring2.rotation.z = -t * 0.6;
    sat.position.set(Math.cos(t * 2.1) * 4.2, 1.5 + Math.sin(t * 2.1) * 1.4, Math.sin(t * 2.1) * 4.0);
    const p = HLP.easeInOutQuart(lp);
    camera.position.set(HLP.lerp(-14.0, 14.0, p), HLP.lerp(7.0, 3.5, p), HLP.lerp(13.5, 11.0, p));
    camera.lookAt(0, 1.5, 0);
  },
  drawHud(ctx, lp) {
    if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#38bdf8", "#030712", -2, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
    if (P.headline) { const pt = HLP.glProject(0, 3.6, 0); HLP.glCallout(ctx, pt, 735, 420, P.headline, "#030712", "#38bdf8", HLP.clamp((lp - 0.2) * 3, 0, 1)); }
  }
};
"""


def build_snark_gl(beat: dict[str, Any], story_title: str = "") -> str:
    """Tailored Toon-3D prop via Gemini for SNARK; returns '' if not tailored (uses 2D cartoon + subject photo!)."""
    custom = str(beat.get("custom_gl_code") or "").strip() or generate_tailored_threejs_code("sarcastic_cartoon", beat, story_title)
    if custom:
        return custom
    hay = f"{beat.get('anchor','')} {beat.get('narration','')} {beat.get('headline','')}".lower()
    if any(k in hay for k in ("harrier", "fighter jet", "pepsi jet", "7 million")):
        cfg = _js_const({"metric_big": str(beat.get("metric_big") or "$23M JET")[:18], "headline": str(beat.get("headline") or "")[:22]})
        return cfg + r"""
const lawn = HLP.glAdd(group, new THREE.CylinderGeometry(5.5, 5.8, 0.7, 24), HLP.glToon(0x16a34a), { outline: true }); lawn.position.y = -0.35;
const jet = new THREE.Group();
HLP.glAdd(jet, new THREE.BoxGeometry(1.1, 0.9, 5.2), HLP.glToon(0x64748b), { outline: true });
const nose = HLP.glAdd(jet, new THREE.ConeGeometry(0.65, 1.6, 8), HLP.glToon(0xef4444), { outline: true }); nose.rotation.x = Math.PI/2; nose.position.z = 3.3;
const can = HLP.glAdd(jet, new THREE.BoxGeometry(0.7, 0.55, 1.5), HLP.glToon(0x38bdf8), { outline: true }); can.position.set(0, 0.65, 1.2);
const wng = HLP.glAdd(jet, new THREE.BoxGeometry(5.6, 0.18, 1.6), HLP.glToon(0x94a3b8), { outline: true }); wng.position.set(0, 0.1, -0.2);
const fin = HLP.glAdd(jet, new THREE.BoxGeometry(0.22, 1.4, 1.2), HLP.glToon(0xfacc15), { outline: true }); fin.position.set(0, 1.0, -2.0);
group.add(jet);
return {
  update(lp, t) {
    jet.position.y = 2.4 + Math.sin(t * 4) * 0.35; jet.rotation.y = HLP.lerp(-0.9, 0.9, lp);
    const p = HLP.easeInOutQuart(lp);
    camera.position.set(HLP.lerp(13.5, -12.5, p), HLP.lerp(6.8, 3.8, p), HLP.lerp(13.5, 9.5, p));
    camera.lookAt(0, 1.8, 0);
  },
  drawHud(ctx, lp) {
    if (P.metric_big) HLP.glPill(ctx, 325, 290, P.metric_big, "#F43F5E", "#FFFDF5", -3, HLP.easeOutBack(Math.min(1, lp * 3.5)), 0);
    if (P.headline) { const pt = HLP.glProject(0, 2.5, 0); HLP.glCallout(ctx, pt, 735, 420, P.headline, "#FFFDF5", "#111111", HLP.clamp((lp - 0.2) * 3, 0, 1)); }
  }
};
"""
    return ""
