"""Channel 1/6 Engine — ORBX V3 (Space).

Upgrades over POC:
  - Real 3D orthographic rotating Earth globe (Natural Earth continents, oceans,
    desert/polar shading, swirling clouds, Rayleigh blue atmosphere) via
    HLP.drawEarthGlobe() and HLP.drawEarthHorizon() — ZERO flat orange bullseyes!
  - Pre-render binary NASA image purity gate (0 Cloudflare neurons)
  - Per-segment silence trimming (tight ~30-34s retention pacing, zero drift)
  - All 5 Halal procedural SFX (thud, whoosh, pop_click, air_riser, tension_drop)
  - Deterministic Motion + DOM Collision QA + 2x2 Binary Vision QA gate
  - Fast 24fps H.264 High render -> C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\01_ORBX_V3.mp4
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.media_gen import fetch_nasa_space_photo_uri
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments
from app.worker import _load_lean_geo_countries

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\01_ORBX_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_orbx_v3"
WORK_DIR = ROOT_DIR / "output" / "work_orbx_v3"


def build_orbx_v3_beats() -> list[dict[str, str]]:
    """8 tight, high-retention ORBX V3 beats using real orthographic Earth + NASA backdrops."""
    return [
        {
            "anchor": "6 BILLION TONS",
            "narration": "One teaspoon of a neutron star weighs six billion tons.",
            "nasa_query": "carina nebula webb",
            "code": r"""
const dropP = HLP.clamp(t / 0.56, 0, 1);
const impactT = Math.max(0, t - 0.50);
const warpStrength = impactT > 0
  ? HLP.easeOutBack(HLP.clamp(impactT / 0.50, 0, 1)) * 188 + Math.sin(impactT * 10) * Math.exp(-impactT * 2.2) * 28
  : 14 * Math.sin(t * 2.2);

const cx = W * 0.5, cy = 920;
const rows = 15, cols = 15, gridW = 900, gridH = 560;
ctx.save();
ctx.lineWidth = 2.4;
for (let r = 0; r <= rows; r++) {
  ctx.beginPath();
  for (let c = 0; c <= cols; c++) {
    const u = (c / cols - 0.5) * 2;
    const v = (r / rows - 0.5) * 2;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warpStrength * Math.exp(-dist * dist * 3.1);
    const sx = cx + u * (gridW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gridH * 0.5) * 0.60 + well;
    if (c === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.22 + (r / rows) * 0.36})`;
  ctx.stroke();
}
for (let c = 0; c <= cols; c++) {
  ctx.beginPath();
  for (let r = 0; r <= rows; r++) {
    const u = (c / cols - 0.5) * 2;
    const v = (r / rows - 0.5) * 2;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warpStrength * Math.exp(-dist * dist * 3.1);
    const sx = cx + u * (gridW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gridH * 0.5) * 0.60 + well;
    if (r === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = "rgba(14, 165, 233, 0.34)";
  ctx.stroke();
}

if (impactT > 0) {
  for (let k = 0; k < 3; k++) {
    const rp = ((impactT * 0.88 + k * 0.33) % 1);
    const rx = 55 + rp * 390;
    ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - rp) * 0.72})`;
    ctx.lineWidth = 3.5 * (1 - rp * 0.5);
    ctx.beginPath();
    ctx.ellipse(cx, cy + warpStrength * 0.26, rx, rx * 0.36, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
}

const spoonSink = impactT > 0 ? HLP.easeOutCubic(HLP.clamp(impactT / 0.48, 0, 1)) * 78 : Math.sin(t * 2.6) * 6;
const syBase = 795 + spoonSink;
const hGrad = ctx.createLinearGradient(cx + 68, syBase - 82, cx + 325, syBase - 145);
hGrad.addColorStop(0, "#cbd5e1"); hGrad.addColorStop(0.5, "#64748b"); hGrad.addColorStop(1, "#e2e8f0");
ctx.strokeStyle = hGrad; ctx.lineWidth = 22; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(cx + 78, syBase - 16); ctx.quadraticCurveTo(cx + 195, syBase - 62, cx + 322, syBase - 108); ctx.stroke();

const bGrad = ctx.createLinearGradient(cx - 98, syBase - 40, cx + 98, syBase + 60);
bGrad.addColorStop(0, "#e2e8f0"); bGrad.addColorStop(0.45, "#475569"); bGrad.addColorStop(1, "#94a3b8");
ctx.fillStyle = bGrad; ctx.beginPath(); ctx.ellipse(cx, syBase + 6, 98, 44, -0.05, 0, Math.PI * 2); ctx.fill();
ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 3; ctx.stroke();
ctx.fillStyle = "rgba(5, 14, 34, 0.86)"; ctx.beginPath(); ctx.ellipse(cx, syBase + 1, 78, 27, -0.05, 0, Math.PI * 2); ctx.fill();

const orbY = dropP < 1 ? HLP.lerp(420, syBase - 2, HLP.easeInCubic(dropP)) : syBase - 2;
if (dropP < 1) {
  const tg = ctx.createLinearGradient(cx, orbY - 190, cx, orbY);
  tg.addColorStop(0, "rgba(56, 189, 248, 0)"); tg.addColorStop(1, "rgba(186, 230, 253, 0.94)");
  ctx.strokeStyle = tg; ctx.lineWidth = 10;
  ctx.beginPath(); ctx.moveTo(cx, orbY - 190); ctx.lineTo(cx, orbY); ctx.stroke();
}
HLP.drawGlowCircle(ctx, cx, orbY, 26 * (1 + 0.08 * Math.sin(t * 14)), "#ffffff", "#38bdf8", 1);
ctx.restore();

const weightVal = impactT > 0 ? 6000000000 * HLP.easeOutCubic(HLP.clamp(impactT / 1.2, 0, 1)) : 0;
svg.appendChild(HLP.svgEl("text", {
  x: 540, y: 1295, "text-anchor": "middle",
  fill: "#7dd3fc", "font-size": 46, "font-weight": 900, "letter-spacing": "0.06em"
}, `${HLP.fmtInt(weightVal)} TONS`));
svg.appendChild(HLP.svgEl("text", {
  x: 540, y: 1340, "text-anchor": "middle",
  fill: "rgba(226,232,240,0.72)", "font-size": 24, "font-weight": 700, "letter-spacing": "0.18em"
}, "GRAVITY WELL DEPTH"));
"""
        },
        {
            "anchor": "12 MILES WIDE",
            "narration": "A giant star collapses into a sphere just twelve miles wide.",
            "nasa_query": "crab nebula supernova",
            "code": r"""
const cx = W * 0.5, cy = 835;
const collapseP = HLP.easeInOutQuart(HLP.clamp((t - 0.10) / (dur * 0.58), 0, 1));
const starR = HLP.lerp(285, 38, collapseP);

if (collapseP > 0.25) {
  for (let k = 0; k < 3; k++) {
    const sp = HLP.clamp((collapseP - 0.25 - k * 0.14) / 0.65, 0, 1);
    if (sp > 0 && sp < 1) {
      ctx.save();
      ctx.strokeStyle = k % 2 === 0 ? `rgba(56, 189, 248, ${(1 - sp) * 0.85})` : `rgba(251, 191, 36, ${(1 - sp) * 0.72})`;
      ctx.lineWidth = 10 * (1 - sp * 0.7);
      ctx.beginPath(); ctx.arc(cx, cy, 60 + sp * 460, 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }
  }
}

ctx.save();
for (let i = 0; i < 42; i++) {
  const ang = (i / 42) * Math.PI * 2 + t * 0.2;
  const dist = (1 - ((t * (0.65 + HLP.rand(i * 11) * 0.7) + HLP.rand(i * 7)) % 1)) * 420 + starR;
  ctx.strokeStyle = collapseP > 0.65 ? "rgba(125,211,252,0.55)" : "rgba(253,224,71,0.48)";
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(cx + Math.cos(ang) * dist, cy + Math.sin(ang) * dist);
  ctx.lineTo(cx + Math.cos(ang) * (dist + 46), cy + Math.sin(ang) * (dist + 46));
  ctx.stroke();
}

const cg = ctx.createRadialGradient(cx, cy, starR * 0.25, cx, cy, starR * 1.9);
if (collapseP < 0.72) {
  cg.addColorStop(0, "#fffbeb"); cg.addColorStop(0.32, "#f59e0b"); cg.addColorStop(0.62, "rgba(234,88,12,0.36)"); cg.addColorStop(1, "rgba(0,0,0,0)");
} else {
  cg.addColorStop(0, "#ffffff"); cg.addColorStop(0.28, "#38bdf8"); cg.addColorStop(0.64, "rgba(56,189,248,0.26)"); cg.addColorStop(1, "rgba(0,0,0,0)");
}
ctx.fillStyle = cg; ctx.beginPath(); ctx.arc(cx, cy, starR * 1.9, 0, Math.PI * 2); ctx.fill();

const bg = ctx.createRadialGradient(cx - starR * 0.22, cy - starR * 0.22, starR * 0.08, cx, cy, starR);
if (collapseP < 0.72) {
  bg.addColorStop(0, "#ffffff"); bg.addColorStop(0.38, "#fde047"); bg.addColorStop(0.80, "#ea580c"); bg.addColorStop(1, "#7c2d12");
} else {
  bg.addColorStop(0, "#ffffff"); bg.addColorStop(0.45, "#7dd3fc"); bg.addColorStop(1, "#0284c7");
}
ctx.fillStyle = bg; ctx.beginPath(); ctx.arc(cx, cy, starR, 0, Math.PI * 2); ctx.fill();
ctx.restore();

const span = Math.max(64, starR * 2 + 12);
const bxL = cx - span / 2, bxR = cx + span / 2, by = 1205;
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by, x2: bxR, y2: by, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by - 22, x2: bxL, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxR, y1: by - 22, x2: bxR, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
const milesVal = HLP.lerp(865000, 12, collapseP);
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1290, "text-anchor": "middle",
  fill: collapseP > 0.72 ? "#7dd3fc" : "#fde047", "font-size": 52, "font-weight": 900
}, `${HLP.fmtInt(milesVal)} MILES`));
"""
        },
        {
            "anchor": "ZERO EMPTY SPACE",
            "narration": "Gravity crushes its atoms until almost all empty space disappears.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.5, cy = 830;
const crushP = HLP.easeInOutQuart(HLP.clamp((t - 0.08) / (dur * 0.62), 0, 1));
const orbitScale = HLP.lerp(1.0, 0.16, crushP);

for (let i = 0; i < 8; i++) {
  const ang = (i / 8) * Math.PI * 2;
  const outer = HLP.lerp(425, 225, crushP) + Math.sin(t * 9) * 8;
  const inner = outer - 76;
  const x1 = cx + Math.cos(ang) * outer, y1 = cy + Math.sin(ang) * outer;
  const x2 = cx + Math.cos(ang) * inner, y2 = cy + Math.sin(ang) * inner;
  svg.appendChild(HLP.svgEl("line", { x1, y1, x2, y2, stroke: "#f43f5e", "stroke-width": 7, "stroke-linecap": "round" }));
  svg.appendChild(HLP.svgEl("polygon", {
    points: `${x2},${y2} ${x2 + Math.cos(ang + 2.55) * 18},${y2 + Math.sin(ang + 2.55) * 18} ${x2 + Math.cos(ang - 2.55) * 18},${y2 + Math.sin(ang - 2.55) * 18}`,
    fill: "#f43f5e"
  }));
}

ctx.save();
const tilts = [0.22, -0.52, 1.05];
for (let k = 0; k < 3; k++) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(tilts[k] + t * (0.58 + k * 0.18));
  const rx = 290 * orbitScale, ry = 112 * orbitScale;
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.78 - crushP * 0.35})`;
  ctx.lineWidth = 4;
  ctx.beginPath(); ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); ctx.stroke();
  const eAng = t * (4.2 + k * 1.4) + k * 2.1;
  HLP.drawGlowCircle(ctx, Math.cos(eAng) * rx, Math.sin(eAng) * ry, 14, "#ffffff", "#38bdf8", 0.95);
  ctx.restore();
}
const offsets = [[0,0],[1,0],[-1,0],[0.5,0.87],[-0.5,0.87],[0.5,-0.87],[-0.5,-0.87]];
const spread = HLP.lerp(56, 46, crushP);
const vib = crushP > 0.6 ? Math.sin(t * 36) * 3.5 : 0;
for (let i = 0; i < offsets.length; i++) {
  const ox = cx + offsets[i][0] * spread + (i % 2 === 0 ? vib : -vib);
  const oy = cy + offsets[i][1] * spread + (i % 3 === 0 ? -vib : vib);
  const g = ctx.createRadialGradient(ox - 8, oy - 8, 4, ox, oy, 28);
  g.addColorStop(0, "#ffffff"); g.addColorStop(0.45, i % 2 === 0 ? "#38bdf8" : "#818cf8"); g.addColorStop(1, "#0f172a");
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(ox, oy, 27, 0, Math.PI * 2); ctx.fill();
}
ctx.restore();

const emptyPct = Math.max(0.01, HLP.lerp(99.9, 0.0, crushP));
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1295, "text-anchor": "middle",
  fill: "#fda4af", "font-size": 46, "font-weight": 900
}, `${emptyPct.toFixed(1)}% EMPTY SPACE`));
"""
        },
        {
            "anchor": "STRAIGHT THROUGH",
            "narration": "Drop one spoonful onto Earth, and it blasts straight into the ground.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.5;
const groundY = 995;
const impactT = dur * 0.34;
const fallP = HLP.clamp(t / impactT, 0, 1);
const postT = Math.max(0, t - impactT);

// REAL curved orbital Earth horizon with ocean, landmasses, clouds, city lights & blue Rayleigh limb
HLP.drawEarthHorizon(ctx, cx, groundY, 1260, -18 + t * 2.2);

ctx.save();
if (postT > 0) {
  const crackP = HLP.easeOutCubic(HLP.clamp(postT / 0.65, 0, 1));
  const crackPaths = [
    [[0, 6], [-56, 48], [-128, 72], [-210, 148], [-285, 192]],
    [[0, 6], [-28, 72], [-80, 126], [-122, 215]],
    [[0, 6], [52, 46], [122, 82], [186, 156], [260, 210]],
    [[0, 6], [26, 62], [68, 134], [108, 224]],
  ];
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  for (const pts of crackPaths) {
    const cnt = Math.max(2, Math.ceil(pts.length * crackP));
    ctx.strokeStyle = `rgba(249, 115, 22, ${0.52 * (1 - postT * 0.08)})`;
    ctx.lineWidth = 20;
    ctx.beginPath(); ctx.moveTo(cx + pts[0][0], groundY + pts[0][1]);
    for (let i = 1; i < cnt; i++) ctx.lineTo(cx + pts[i][0], groundY + pts[i][1]);
    ctx.stroke();
    ctx.strokeStyle = `rgba(254, 240, 138, ${0.98 * (1 - postT * 0.08)})`;
    ctx.lineWidth = 4.5;
    ctx.stroke();
  }
  for (let k = 0; k < 2; k++) {
    const sp = HLP.clamp((postT - k * 0.16) / 0.85, 0, 1);
    if (sp > 0 && sp < 1) {
      ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - sp) * 0.92})`;
      ctx.lineWidth = 8 * (1 - sp * 0.6);
      ctx.beginPath(); ctx.ellipse(cx, groundY, 45 + sp * 420, 16 + sp * 95, 0, 0, Math.PI * 2); ctx.stroke();
    }
  }
  for (let i = 0; i < 24; i++) {
    const ang = -Math.PI * (0.12 + HLP.rand(i * 19) * 0.76);
    const spd = 210 + HLP.rand(i * 7) * 320;
    const px = cx + Math.cos(ang) * spd * postT * 0.6;
    const py = groundY + Math.sin(ang) * spd * postT * 0.6 + 220 * postT * postT;
    if (py < 1380) HLP.drawGlowCircle(ctx, px, py, 6, "#fef08a", "#f97316", Math.max(0, 1 - postT * 0.55));
  }
}

const orbY = fallP < 1
  ? HLP.lerp(400, groundY, HLP.easeInCubic(fallP))
  : groundY + HLP.easeOutCubic(HLP.clamp(postT / 1.8, 0, 1)) * 280;
const tg = ctx.createLinearGradient(cx, Math.max(360, orbY - 240), cx, orbY);
tg.addColorStop(0, "rgba(56, 189, 248, 0)"); tg.addColorStop(1, "rgba(186, 230, 253, 0.95)");
ctx.strokeStyle = tg; ctx.lineWidth = 14;
ctx.beginPath(); ctx.moveTo(cx, Math.max(360, orbY - 240)); ctx.lineTo(cx, orbY); ctx.stroke();
HLP.drawGlowCircle(ctx, cx, orbY, 26, "#ffffff", "#38bdf8", 1);
ctx.restore();
"""
        },
        {
            "anchor": "TO THE CORE",
            "narration": "It slices through the crust, mantle, and molten iron core.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.46, cy = 860, R = 315;
const sliceP = HLP.easeInOutQuart(HLP.clamp(t / (dur * 0.82), 0, 1));
const orbY = HLP.lerp(cy - R - 80, cy + R + 45, sliceP);

// Real 3D rotating Earth globe (continents/oceans/clouds visible on left half!) + wedge cutaway on right half
HLP.drawEarthGlobe(ctx, cx, cy, R, 12 + t * 14, { tiltLat: 18, cutaway: true });

// Superheated vertical bore tunnel trailing behind orb
const boreTop = cy - R;
const boreBot = Math.min(cy + R, Math.max(boreTop, orbY));
if (boreBot > boreTop) {
  const bGrad = ctx.createLinearGradient(cx - 24, 0, cx + 24, 0);
  bGrad.addColorStop(0, "rgba(56, 189, 248, 0)");
  bGrad.addColorStop(0.5, "rgba(186, 230, 253, 0.92)");
  bGrad.addColorStop(1, "rgba(56, 189, 248, 0)");
  ctx.fillStyle = bGrad;
  ctx.fillRect(cx - 24, boreTop, 48, boreBot - boreTop);
}
HLP.drawGlowCircle(ctx, cx, orbY, 26, "#ffffff", "#38bdf8", 1);

const gx = 890, gyTop = cy - R, gyBot = cy + R;
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyBot, stroke: "rgba(148,163,184,0.35)", "stroke-width": 8, "stroke-linecap": "round" }));
const fillH = HLP.clamp((orbY - gyTop) / (gyBot - gyTop), 0, 1);
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyTop + (gyBot - gyTop) * fillH, stroke: "#38bdf8", "stroke-width": 8, "stroke-linecap": "round" }));
svg.appendChild(HLP.svgEl("text", { x: gx, y: gyTop - 26, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 28, "font-weight": 900 }, "DEPTH"));
svg.appendChild(HLP.svgEl("text", { x: gx, y: gyBot + 52, "text-anchor": "middle", fill: "#f8fafc", "font-size": 36, "font-weight": 900 }, `${HLP.fmtInt(fillH * 3959)} MI`));
svg.appendChild(HLP.svgEl("text", { x: cx + 22, y: cy - 238, fill: "#5eead4", "font-size": 22, "font-weight": 800 }, "CRUST"));
svg.appendChild(HLP.svgEl("text", { x: cx + 100, y: cy - 110, fill: "#fdba74", "font-size": 22, "font-weight": 800 }, "MANTLE"));
svg.appendChild(HLP.svgEl("text", { x: cx + 22, y: cy + 8, fill: "#1e293b", "font-size": 22, "font-weight": 900 }, "CORE"));
"""
        },
        {
            "anchor": "NON-STOP",
            "narration": "Earth's gravity whips it back, oscillating through the planet non-stop.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.5, cy = 855, R = 250;
const omega = 4.2;
const amp = 365 * (1 - 0.05 * (t / dur));
const orbY = cy + Math.cos(t * omega) * amp;

// Real 3D rotating Earth globe!
HLP.drawEarthGlobe(ctx, cx, cy, R, -45 + t * 22, { tiltLat: 16 });

// Luminous dashed vertical pendulum trajectory
ctx.save();
ctx.strokeStyle = "rgba(186, 230, 253, 0.56)";
ctx.lineWidth = 4;
ctx.setLineDash([12, 12]);
ctx.beginPath(); ctx.moveTo(cx, cy - 385); ctx.lineTo(cx, cy + 385); ctx.stroke();
ctx.setLineDash([]);

for (let k = 1; k <= 14; k++) {
  const tk = Math.max(0, t - k * 0.022);
  const yk = cy + Math.cos(tk * omega) * amp;
  ctx.fillStyle = `rgba(56, 189, 248, ${(1 - k / 15) * 0.58})`;
  ctx.beginPath(); ctx.arc(cx, yk, 22 * (1 - k / 18), 0, Math.PI * 2); ctx.fill();
}
HLP.drawGlowCircle(ctx, cx, orbY, 24, "#ffffff", "#38bdf8", 1);
ctx.restore();

const dirSign = orbY > cy ? -1 : 1;
const arrowY = orbY + dirSign * 64;
svg.appendChild(HLP.svgEl("line", { x1: cx + 78, y1: orbY, x2: cx + 78, y2: arrowY + dirSign * 30, stroke: "#38bdf8", "stroke-width": 7, "stroke-linecap": "round" }));
svg.appendChild(HLP.svgEl("polygon", { points: `${cx+78},${arrowY+dirSign*46} ${cx+62},${arrowY+dirSign*16} ${cx+94},${arrowY+dirSign*16}`, fill: "#38bdf8" }));
svg.appendChild(HLP.svgEl("text", { x: cx + 112, y: (orbY + arrowY) / 2 + 8, fill: "#7dd3fc", "font-size": 24, "font-weight": 800 }, "GRAVITY"));
"""
        },
        {
            "anchor": "716 / SEC",
            "narration": "Some spin seven hundred sixteen times every single second.",
            "nasa_query": "crab nebula supernova",
            "code": r"""
const cx = W * 0.5, cy = 835;
const spinAngle = -0.58 + t * 14.5;

ctx.save();
ctx.translate(cx, cy);
ctx.rotate(spinAngle);
for (const side of [-1, 1]) {
  for (let ring = 1; ring <= 3; ring++) {
    ctx.strokeStyle = `rgba(129, 140, 248, ${0.46 - ring * 0.10})`;
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.ellipse(side * (92 * ring), 0, 92 * ring, 155 * ring * 0.65, 0, 0, Math.PI * 2); ctx.stroke();
  }
}
ctx.globalCompositeOperation = "lighter";
for (const dir of [-1, 1]) {
  const grad = ctx.createLinearGradient(0, 0, 0, dir * 680);
  grad.addColorStop(0.0, "rgba(255,255,255,0.96)");
  grad.addColorStop(0.18, "rgba(56,189,248,0.85)");
  grad.addColorStop(0.55, "rgba(139,92,246,0.42)");
  grad.addColorStop(1.0, "rgba(56,189,248,0)");
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.moveTo(-18, 0); ctx.lineTo(-148, dir * 680); ctx.lineTo(148, dir * 680); ctx.lineTo(18, 0); ctx.closePath(); ctx.fill();
}
ctx.globalCompositeOperation = "source-over";
ctx.restore();
HLP.drawGlowCircle(ctx, cx, cy, 46, "#ffffff", "#38bdf8", 1);

const rpsVal = Math.round(HLP.lerp(42, 716, HLP.easeOutCubic(HLP.clamp(t / (dur * 0.55), 0, 1))));
svg.appendChild(HLP.svgEl("circle", { cx, cy: 1270, r: 82, fill: "rgba(3,7,18,0.62)", stroke: "rgba(148,163,184,0.28)", "stroke-width": 8 }));
svg.appendChild(HLP.svgEl("circle", {
  cx, cy: 1270, r: 82, fill: "none", stroke: "#38bdf8", "stroke-width": 8,
  "stroke-dasharray": `${515 * (rpsVal / 716)} 515`, "stroke-linecap": "round",
  transform: `rotate(-90 ${cx} 1270)`
}));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1278, "text-anchor": "middle", fill: "#ffffff", "font-size": 46, "font-weight": 900 }, `${rpsVal}`));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1312, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 20, "font-weight": 800, "letter-spacing": "0.14em" }, "ROT / SEC"));
"""
        },
        {
            "anchor": "ONE DROP",
            "narration": "A single drop of a dead star could wreck an entire world.",
            "nasa_query": "carina nebula webb",
            "code": r"""
const ex = 355, ey = 965, eR = 235;
const nx = 785, ny = 640;

// REAL 3D rotating Earth globe with glowing magma cracks being ripped apart!
HLP.drawEarthGlobe(ctx, ex, ey, eR, -18 + t * 18, {
  tiltLat: 16,
  cracks: [
    [[-0.50, -0.68], [-0.26, -0.36], [-0.04, -0.10], [0.16, 0.14], [0.34, 0.42], [0.58, 0.68]],
    [[-0.04, -0.10], [0.24, -0.24], [0.52, -0.32], [0.78, -0.52]],
    [[-0.26, -0.36], [-0.54, -0.08], [-0.76, 0.16]],
  ],
});

// Tidal debris stream pulled off Earth straight into the neutron star
ctx.save();
for (let i = 0; i < 42; i++) {
  const sp = ((t * 0.46 + HLP.rand(i * 17)) % 1);
  const spread = (HLP.rand(i * 29) - 0.5) * 90 * (1 - sp);
  const bx = HLP.lerp(ex + 135, nx, sp) + spread * 0.6;
  const by = HLP.lerp(ey - 135, ny, sp) - Math.sin(sp * Math.PI) * 58 + spread * 0.5;
  ctx.fillStyle = i % 3 === 0 ? "#7dd3fc" : (i % 2 === 0 ? "#fb923c" : "#fde047");
  ctx.globalAlpha = 0.85 * (1 - Math.abs(sp - 0.5) * 0.8);
  ctx.beginPath(); ctx.arc(bx, by, 3 + HLP.rand(i * 13) * 6, 0, Math.PI * 2); ctx.fill();
}
ctx.globalAlpha = 1;
ctx.globalCompositeOperation = "lighter";
const flare = ctx.createLinearGradient(nx - 220, ny, nx + 220, ny);
flare.addColorStop(0, "rgba(56,189,248,0)"); flare.addColorStop(0.5, "rgba(186,230,253,0.75)"); flare.addColorStop(1, "rgba(56,189,248,0)");
ctx.fillStyle = flare; ctx.fillRect(nx - 220, ny - 5, 440, 10);
ctx.globalCompositeOperation = "source-over";
HLP.drawGlowCircle(ctx, nx, ny, 28 * (1 + 0.08 * Math.sin(t * 10)), "#ffffff", "#38bdf8", 1);
ctx.restore();

svg.appendChild(HLP.svgEl("circle", { cx: nx, cy: ny, r: 58, fill: "none", stroke: "rgba(125,211,252,0.55)", "stroke-width": 2.5, "stroke-dasharray": "6 6" }));
svg.appendChild(HLP.svgEl("text", { x: nx, y: ny - 78, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 24, "font-weight": 800, "letter-spacing": "0.14em" }, "NEUTRON CORE"));
svg.appendChild(HLP.svgEl("text", { x: ex, y: ey + eR + 54, "text-anchor": "middle", fill: "#bae6fd", "font-size": 24, "font-weight": 800, "letter-spacing": "0.14em" }, "EARTH"));
"""
        },
    ]


def render_orbx_v3_sample(output_mp4: Path = DEFAULT_OUTPUT_MP4, *, use_vision_qa: bool = True) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    raw_beats = build_orbx_v3_beats()

    print("[ORBX V3] 1/4 Fetching purity-gated NASA JWST/Hubble backdrops (0 CF neurons)...", flush=True)
    for b in raw_beats:
        b["bg_uri"] = fetch_nasa_space_photo_uri(b["nasa_query"], verify_purity=True)
        print(f"  - NASA '{b['nasa_query']}': {'OK' if b['bg_uri'] else 'EMPTY'}", flush=True)

    print("[ORBX V3] 2/4 Synthesizing silence-trimmed Kokoro narration (am_michael)...", flush=True)
    tts = synthesize_text_segments(
        [b["narration"] for b in raw_beats],
        WORK_DIR / "tts",
        voice_preset="am_michael",
        speed=1.08,
        trim_silence=True,
    )
    seg_timings = tts["segment_timings"]
    duration = float(tts["duration_sec"]) + 0.30

    payload_beats: list[dict[str, Any]] = []
    beat_starts: list[float] = []
    for i, b in enumerate(raw_beats):
        st = float(seg_timings[i]["start"])
        en = float(seg_timings[i]["end"]) if i < len(raw_beats) - 1 else duration
        beat_starts.append(st)
        payload_beats.append({
            "start": round(st, 3),
            "end": round(en, 3),
            "anchor": b["anchor"],
            "narration": b["narration"],
            "bg_uri": b["bg_uri"],
            "code": b["code"],
        })

    print(f"[ORBX V3] 3/4 Mixing 5 Halal procedural SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="space",
        duration=duration,
        scene_starts=beat_starts,
    )

    payload = {
        "brand": "ORBX",
        "niche": "space",
        "duration": round(duration, 3),
        "words": tts["words"],
        "geo_countries": _load_lean_geo_countries(),
        "beats": payload_beats,
    }

    print("[ORBX V3] 3.5/4 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="space")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "space", QA_DIR, use_llm=use_vision_qa)
    qa_report = {
        "deterministic_passed": det_qa["passed"],
        "scene_errors": det_qa["scene_errors"],
        "failed_beats_det": det_qa["failed_beats"],
        "beat_reasons_det": det_qa["beat_reasons"],
        "vision_passed": vis_qa["passed"],
        "vision_skipped": vis_qa.get("skipped", False),
        "failed_beats_vision": vis_qa.get("failed_beats", []),
        "beat_fixes_vision": vis_qa.get("beat_fixes", {}),
    }
    (QA_DIR / "qa_report.json").write_text(json.dumps(qa_report, indent=2), encoding="utf-8")
    print(f"  - Deterministic QA: passed={det_qa['passed']} errors={len(det_qa['scene_errors'])} failed={det_qa['failed_beats']}", flush=True)
    print(f"  - Vision QA: passed={vis_qa['passed']} skipped={vis_qa.get('skipped', False)} failed={vis_qa.get('failed_beats', [])}", flush=True)

    print(f"[ORBX V3] 4/4 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[ORBX V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_orbx_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
