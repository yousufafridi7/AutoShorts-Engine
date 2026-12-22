"""Scene-as-Code + Vision QA proof-of-concept renderer for ORBX (space)."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from playwright.sync_api import sync_playwright

from app.media_gen import fetch_nasa_space_photo_uri
from app.renderer import HEIGHT, WIDTH, _launch_browser, capture_frame_jpeg, prepare_stage, render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import get_ffmpeg_exe, synthesize_text_segments

ROOT_DIR = Path(__file__).resolve().parent.parent
SCENE_STAGE_HTML = Path(__file__).resolve().parent / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\ORBX_SceneAsCode_POC.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_orbx_poc"
WORK_DIR = ROOT_DIR / "output" / "work_orbx_poc"


def build_orbx_neutron_star_beats() -> list[dict[str, str]]:
    """
    8 punchy bespoke ORBX micro-beats (~30-34s total).
    Rules enforced:
      - 0.0s immediate bespoke animation (NO text-only hook slide!)
      - Max 2-4 words visual anchor (NO 4-field info-dump cards!)
      - Zero repeated hook line
      - Every beat animates the exact spoken sentence over real NASA photography
    """
    return [
        {
            "anchor": "6 BILLION TONS",
            "narration": "One teaspoon of a dead neutron star weighs six billion tons.",
            "nasa_query": "carina nebula webb",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const dropP = HLP.clamp(t / 0.62, 0, 1);
const impactT = Math.max(0, t - 0.56);
const warpStrength = impactT > 0
  ? HLP.easeOutBack(HLP.clamp(impactT / 0.55, 0, 1)) * 185 + Math.sin(impactT * 10) * Math.exp(-impactT * 2.1) * 28
  : 14 * Math.sin(t * 2.2);

// 3D perspective spacetime gravity mesh warped into a deep funnel
const cx = W * 0.5, cy = 915;
const rows = 15, cols = 15;
const gridW = 900, gridH = 560;
ctx.save();
ctx.lineWidth = 2.4;
for (let r = 0; r <= rows; r++) {
  ctx.beginPath();
  for (let c = 0; c <= cols; c++) {
    const u = (c / cols - 0.5) * 2;
    const v = (r / rows - 0.5) * 2;
    const x0 = u * (gridW * 0.5);
    const y0 = v * (gridH * 0.5);
    const persp = 1 + v * 0.24;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warpStrength * Math.exp(-dist * dist * 3.1);
    const sx = cx + x0 * persp;
    const sy = cy + y0 * 0.60 + well;
    if (c === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  const glowA = 0.22 + (r / rows) * 0.36;
  ctx.strokeStyle = `rgba(56, 189, 248, ${glowA})`;
  ctx.stroke();
}
for (let c = 0; c <= cols; c++) {
  ctx.beginPath();
  for (let r = 0; r <= rows; r++) {
    const u = (c / cols - 0.5) * 2;
    const v = (r / rows - 0.5) * 2;
    const x0 = u * (gridW * 0.5);
    const y0 = v * (gridH * 0.5);
    const persp = 1 + v * 0.24;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warpStrength * Math.exp(-dist * dist * 3.1);
    const sx = cx + x0 * persp;
    const sy = cy + y0 * 0.60 + well;
    if (r === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = "rgba(14, 165, 233, 0.34)";
  ctx.stroke();
}

// Expanding gravity ripples after droplet lands
if (impactT > 0) {
  for (let k = 0; k < 3; k++) {
    const rp = ((impactT * 0.85 + k * 0.33) % 1);
    const rx = 55 + rp * 390;
    const ry = rx * 0.36;
    ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - rp) * 0.72})`;
    ctx.lineWidth = 3.5 * (1 - rp * 0.5);
    ctx.beginPath();
    ctx.ellipse(cx, cy + warpStrength * 0.26, rx, ry, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
}

// Metallic glowing teaspoon descending slightly under crushing mass
const spoonSink = impactT > 0 ? HLP.easeOutCubic(HLP.clamp(impactT / 0.5, 0, 1)) * 78 : Math.sin(t * 2.5) * 6;
const syBase = 795 + spoonSink;
// Spoon handle
const hGrad = ctx.createLinearGradient(cx + 68, syBase - 82, cx + 325, syBase - 145);
hGrad.addColorStop(0, "#cbd5e1");
hGrad.addColorStop(0.5, "#64748b");
hGrad.addColorStop(1, "#e2e8f0");
ctx.strokeStyle = hGrad;
ctx.lineWidth = 22;
ctx.lineCap = "round";
ctx.beginPath();
ctx.moveTo(cx + 78, syBase - 16);
ctx.quadraticCurveTo(cx + 195, syBase - 62, cx + 322, syBase - 108);
ctx.stroke();
ctx.strokeStyle = "rgba(248, 250, 252, 0.65)";
ctx.lineWidth = 6;
ctx.beginPath();
ctx.moveTo(cx + 88, syBase - 22);
ctx.quadraticCurveTo(cx + 195, syBase - 68, cx + 318, syBase - 113);
ctx.stroke();

// Spoon bowl (metallic shell)
const bGrad = ctx.createLinearGradient(cx - 98, syBase - 40, cx + 98, syBase + 60);
bGrad.addColorStop(0, "#e2e8f0");
bGrad.addColorStop(0.45, "#475569");
bGrad.addColorStop(1, "#94a3b8");
ctx.fillStyle = bGrad;
ctx.beginPath();
ctx.ellipse(cx, syBase + 6, 98, 44, -0.05, 0, Math.PI * 2);
ctx.fill();
ctx.strokeStyle = "#38bdf8";
ctx.lineWidth = 3;
ctx.stroke();

// Glowing inner liquid rim of spoon
ctx.fillStyle = "rgba(5, 14, 34, 0.85)";
ctx.beginPath();
ctx.ellipse(cx, syBase + 1, 78, 27, -0.05, 0, Math.PI * 2);
ctx.fill();

// Blinding neutron droplet falling at t=0.0..0.56s then resting heavily inside bowl
const orbY = dropP < 1 ? HLP.lerp(420, syBase - 2, HLP.easeInCubic(dropP)) : syBase - 2;
if (dropP < 1) {
  const tg = ctx.createLinearGradient(cx, orbY - 190, cx, orbY);
  tg.addColorStop(0, "rgba(56, 189, 248, 0)");
  tg.addColorStop(1, "rgba(186, 230, 253, 0.92)");
  ctx.strokeStyle = tg;
  ctx.lineWidth = 10;
  ctx.beginPath();
  ctx.moveTo(cx, orbY - 190);
  ctx.lineTo(cx, orbY);
  ctx.stroke();
}
const pulse = 1 + 0.08 * Math.sin(t * 14);
HLP.drawGlowCircle(ctx, cx, orbY, 26 * pulse, "#ffffff", "#38bdf8", 1);
ctx.restore();

// Crisp live weight counter in SVG (max 1 crisp stat line below grid)
const weightVal = impactT > 0
  ? 6000000000 * HLP.easeOutCubic(HLP.clamp(impactT / 1.35, 0, 1))
  : 0;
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
            "narration": "It forms when a giant star collapses into a sphere twelve miles wide.",
            "nasa_query": "crab nebula supernova",
            "code": r"""
const cx = W * 0.5, cy = 835;
const collapseP = HLP.easeInOutQuart(HLP.clamp((t - 0.15) / (dur * 0.58), 0, 1));
const starR = HLP.lerp(285, 36, collapseP);

// Background radial shockwave burst as star implodes
if (collapseP > 0.25) {
  for (let k = 0; k < 3; k++) {
    const sp = HLP.clamp((collapseP - 0.25 - k * 0.14) / 0.65, 0, 1);
    if (sp > 0 && sp < 1) {
      const sr = 60 + sp * 460;
      ctx.save();
      ctx.strokeStyle = k % 2 === 0
        ? `rgba(56, 189, 248, ${(1 - sp) * 0.85})`
        : `rgba(251, 191, 36, ${(1 - sp) * 0.72})`;
      ctx.lineWidth = 10 * (1 - sp * 0.7);
      ctx.beginPath();
      ctx.arc(cx, cy, sr, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  }
}

// Inward rushing stardust streaks
ctx.save();
for (let i = 0; i < 42; i++) {
  const ang = (i / 42) * Math.PI * 2 + t * 0.18;
  const speed = 0.65 + HLP.rand(i * 11) * 0.7;
  const dist = (1 - ((t * speed + HLP.rand(i * 7)) % 1)) * 420 + starR;
  const x1 = cx + Math.cos(ang) * dist;
  const y1 = cy + Math.sin(ang) * dist;
  const x2 = cx + Math.cos(ang) * (dist + 46);
  const y2 = cy + Math.sin(ang) * (dist + 46);
  ctx.strokeStyle = collapseP > 0.65 ? "rgba(125,211,252,0.55)" : "rgba(253,224,71,0.48)";
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}
ctx.restore();

// Blazing giant star outer corona -> shifts from golden amber to electric cyan neutron star
ctx.save();
const coronaGrad = ctx.createRadialGradient(cx, cy, starR * 0.25, cx, cy, starR * 1.9);
if (collapseP < 0.72) {
  coronaGrad.addColorStop(0.0, "#fffbeb");
  coronaGrad.addColorStop(0.32, "#f59e0b");
  coronaGrad.addColorStop(0.62, "rgba(234, 88, 12, 0.36)");
  coronaGrad.addColorStop(1.0, "rgba(0, 0, 0, 0)");
} else {
  coronaGrad.addColorStop(0.0, "#ffffff");
  coronaGrad.addColorStop(0.28, "#38bdf8");
  coronaGrad.addColorStop(0.64, "rgba(56, 189, 248, 0.26)");
  coronaGrad.addColorStop(1.0, "rgba(0, 0, 0, 0)");
}
ctx.fillStyle = coronaGrad;
ctx.beginPath();
ctx.arc(cx, cy, starR * 1.9, 0, Math.PI * 2);
ctx.fill();

// Core body
const bodyGrad = ctx.createRadialGradient(cx - starR * 0.22, cy - starR * 0.22, starR * 0.08, cx, cy, starR);
if (collapseP < 0.72) {
  bodyGrad.addColorStop(0.0, "#ffffff");
  bodyGrad.addColorStop(0.38, "#fde047");
  bodyGrad.addColorStop(0.80, "#ea580c");
  bodyGrad.addColorStop(1.0, "#7c2d12");
} else {
  bodyGrad.addColorStop(0.0, "#ffffff");
  bodyGrad.addColorStop(0.45, "#7dd3fc");
  bodyGrad.addColorStop(1.0, "#0284c7");
}
ctx.fillStyle = bodyGrad;
ctx.beginPath();
ctx.arc(cx, cy, starR, 0, Math.PI * 2);
ctx.fill();
ctx.restore();

// Animated SVG caliper brackets measuring diameter live
const bracketSpan = Math.max(58, starR * 2 + 12);
const bxL = cx - bracketSpan / 2;
const bxR = cx + bracketSpan / 2;
const by = 1205;
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by, x2: bxR, y2: by, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by - 22, x2: bxL, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxR, y1: by - 22, x2: bxR, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: cy + 20, x2: bxL, y2: by - 26, stroke: "rgba(56,189,248,0.34)", "stroke-width": 2, "stroke-dasharray": "8 8" }));
svg.appendChild(HLP.svgEl("line", { x1: bxR, y1: cy + 20, x2: bxR, y2: by - 26, stroke: "rgba(56,189,248,0.34)", "stroke-width": 2, "stroke-dasharray": "8 8" }));

const milesVal = HLP.lerp(865000, 12, collapseP);
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1290, "text-anchor": "middle",
  fill: collapseP > 0.72 ? "#7dd3fc" : "#fde047",
  "font-size": 52, "font-weight": 900, "letter-spacing": "0.05em"
}, `${HLP.fmtInt(milesVal)} MILES`));
"""
        },
        {
            "anchor": "ZERO EMPTY SPACE",
            "narration": "Gravity crushes its atoms so hard that almost all empty space disappears.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.5, cy = 830;
const crushP = HLP.easeInOutQuart(HLP.clamp((t - 0.1) / (dur * 0.62), 0, 1));
const orbitScale = HLP.lerp(1.0, 0.16, crushP);

// Inward crushing gravity arrows around atom
const arrowCount = 8;
for (let i = 0; i < arrowCount; i++) {
  const ang = (i / arrowCount) * Math.PI * 2;
  const outer = HLP.lerp(425, 225, crushP) + Math.sin(t * 9) * 8;
  const inner = outer - 76;
  const x1 = cx + Math.cos(ang) * outer;
  const y1 = cy + Math.sin(ang) * outer;
  const x2 = cx + Math.cos(ang) * inner;
  const y2 = cy + Math.sin(ang) * inner;
  svg.appendChild(HLP.svgEl("line", {
    x1, y1, x2, y2,
    stroke: "#f43f5e", "stroke-width": 7, "stroke-linecap": "round"
  }));
  const head = 18;
  const hx1 = x2 + Math.cos(ang + 2.55) * head;
  const hy1 = y2 + Math.sin(ang + 2.55) * head;
  const hx2 = x2 + Math.cos(ang - 2.55) * head;
  const hy2 = y2 + Math.sin(ang - 2.55) * head;
  svg.appendChild(HLP.svgEl("polygon", {
    points: `${x2},${y2} ${hx1},${hy1} ${hx2},${hy2}`,
    fill: "#f43f5e"
  }));
}

// 3 elliptical electron orbital shells rapidly collapsing inward
ctx.save();
const tilts = [0.22, -0.52, 1.05];
for (let k = 0; k < 3; k++) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(tilts[k] + t * (0.55 + k * 0.18));
  const rx = 290 * orbitScale;
  const ry = 112 * orbitScale;
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.78 - crushP * 0.35})`;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
  ctx.stroke();

  // Orbiting electron
  const eAng = t * (4.2 + k * 1.4) + k * 2.1;
  const ex = Math.cos(eAng) * rx;
  const ey = Math.sin(eAng) * ry;
  HLP.drawGlowCircle(ctx, ex, ey, 14, "#ffffff", "#38bdf8", 0.95);
  ctx.restore();
}

// Hexagonal tightly-packed vibrating neutron core spheres
const offsets = [
  [0, 0], [1, 0], [-1, 0], [0.5, 0.87], [-0.5, 0.87], [0.5, -0.87], [-0.5, -0.87]
];
const spread = HLP.lerp(56, 46, crushP);
const vib = crushP > 0.6 ? Math.sin(t * 36) * 3.5 : 0;
for (let i = 0; i < offsets.length; i++) {
  const ox = cx + offsets[i][0] * spread + (i % 2 === 0 ? vib : -vib);
  const oy = cy + offsets[i][1] * spread + (i % 3 === 0 ? -vib : vib);
  const g = ctx.createRadialGradient(ox - 8, oy - 8, 4, ox, oy, 28);
  g.addColorStop(0, "#ffffff");
  g.addColorStop(0.45, i % 2 === 0 ? "#38bdf8" : "#818cf8");
  g.addColorStop(1, "#0f172a");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(ox, oy, 27, 0, Math.PI * 2);
  ctx.fill();
}
ctx.restore();

// Empty space percentage readout
const emptyPct = Math.max(0.01, HLP.lerp(99.9, 0.0, crushP));
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1295, "text-anchor": "middle",
  fill: "#fda4af", "font-size": 46, "font-weight": 900, "letter-spacing": "0.05em"
}, `${emptyPct.toFixed(1)}% EMPTY SPACE`));
"""
        },
        {
            "anchor": "STRAIGHT THROUGH",
            "narration": "Drop one spoonful onto Earth, and it won't even sit on the ground.",
            "nasa_query": "earth horizon space",
            "code": r"""
const cx = W * 0.5;
const groundY = 1045;
const impactT = dur * 0.36;
const fallP = HLP.clamp(t / impactT, 0, 1);
const postT = Math.max(0, t - impactT);

// Curved Earth horizon & glowing blue atmosphere
ctx.save();
const atmo = ctx.createRadialGradient(cx, groundY + 1220, 1180, cx, groundY + 1220, 1340);
atmo.addColorStop(0, "rgba(56, 189, 248, 0.65)");
atmo.addColorStop(0.45, "rgba(14, 165, 233, 0.18)");
atmo.addColorStop(1, "rgba(0, 0, 0, 0)");
ctx.fillStyle = atmo;
ctx.beginPath();
ctx.arc(cx, groundY + 1220, 1340, Math.PI * 1.15, Math.PI * 1.85);
ctx.fill();

// Earth crust curved slice with rich ocean/mantle depth gradient & glowing rim
const crustGrad = ctx.createRadialGradient(cx - 180, groundY + 120, 40, cx, groundY + 1220, 1250);
crustGrad.addColorStop(0, "#0284c7");
crustGrad.addColorStop(0.06, "#0f766e");
crustGrad.addColorStop(0.14, "#1e293b");
crustGrad.addColorStop(0.28, "#7c2d12");
crustGrad.addColorStop(1, "#090d16");
ctx.fillStyle = crustGrad;
ctx.beginPath();
ctx.arc(cx, groundY + 1220, 1225, 0, Math.PI * 2);
ctx.fill();

// Thin bright cyan atmospheric horizon rim
ctx.strokeStyle = "rgba(125, 211, 252, 0.85)";
ctx.lineWidth = 6;
ctx.beginPath();
ctx.arc(cx, groundY + 1220, 1225, Math.PI * 1.33, Math.PI * 1.67);
ctx.stroke();

// Glowing jagged crust impact fracture cracks with fiery aura
if (postT > 0) {
  const crackP = HLP.easeOutCubic(HLP.clamp(postT / 0.72, 0, 1));
  const crackPaths = [
    [[0, 6], [-52, 44], [-118, 68], [-195, 138], [-265, 175]],
    [[0, 6], [-28, 65], [-74, 118], [-112, 205]],
    [[0, 6], [48, 42], [116, 76], [178, 148], [248, 198]],
    [[0, 6], [24, 58], [62, 125], [96, 214]],
  ];
  for (const pts of crackPaths) {
    const count = Math.max(2, Math.ceil(pts.length * crackP));
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = `rgba(249, 115, 22, ${0.42 * (1 - postT * 0.08)})`;
    ctx.lineWidth = 18;
    ctx.beginPath();
    ctx.moveTo(cx + pts[0][0], groundY + pts[0][1]);
    for (let i = 1; i < count; i++) ctx.lineTo(cx + pts[i][0], groundY + pts[i][1]);
    ctx.stroke();
    ctx.strokeStyle = `rgba(254, 240, 138, ${0.95 * (1 - postT * 0.08)})`;
    ctx.lineWidth = 4.5;
    ctx.stroke();
  }
  // Expanding surface shockwave ring
  for (let k = 0; k < 2; k++) {
    const sp = HLP.clamp((postT - k * 0.18) / 0.85, 0, 1);
    if (sp > 0 && sp < 1) {
      ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - sp) * 0.9})`;
      ctx.lineWidth = 8 * (1 - sp * 0.6);
      ctx.beginPath();
      ctx.ellipse(cx, groundY, 45 + sp * 420, 16 + sp * 95, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  // Flying molten debris sparks
  for (let i = 0; i < 24; i++) {
    const ang = -Math.PI * (0.12 + HLP.rand(i * 19) * 0.76);
    const spd = 210 + HLP.rand(i * 7) * 320;
    const px = cx + Math.cos(ang) * spd * postT * 0.6;
    const py = groundY + Math.sin(ang) * spd * postT * 0.6 + 220 * postT * postT;
    if (py < 1380) {
      HLP.drawGlowCircle(ctx, px, py, 6, "#fef08a", "#f97316", Math.max(0, 1 - postT * 0.55));
    }
  }
}

// Falling / piercing super-dense orb
const orbY = fallP < 1
  ? HLP.lerp(400, groundY, HLP.easeInCubic(fallP))
  : groundY + HLP.easeOutCubic(HLP.clamp(postT / 1.8, 0, 1)) * 285;
const trailTop = Math.max(360, orbY - 240);
const tg = ctx.createLinearGradient(cx, trailTop, cx, orbY);
tg.addColorStop(0, "rgba(56, 189, 248, 0)");
tg.addColorStop(1, "rgba(186, 230, 253, 0.95)");
ctx.strokeStyle = tg;
ctx.lineWidth = 14;
ctx.beginPath();
ctx.moveTo(cx, trailTop);
ctx.lineTo(cx, orbY);
ctx.stroke();
HLP.drawGlowCircle(ctx, cx, orbY, 26, "#ffffff", "#38bdf8", 1);
ctx.restore();
"""
        },
        {
            "anchor": "TO THE CORE",
            "narration": "It slices straight through the crust, the mantle, and the molten iron core.",
            "nasa_query": "hubble ultra deep field",
            "code": r"""
const cx = W * 0.46, cy = 860;
const R = 315;
const sliceP = HLP.easeInOutQuart(HLP.clamp(t / (dur * 0.82), 0, 1));
const orbY = HLP.lerp(cy - R - 80, cy + R + 45, sliceP);

// Earth cutaway atmosphere halo
ctx.save();
const halo = ctx.createRadialGradient(cx, cy, R * 0.9, cx, cy, R * 1.24);
halo.addColorStop(0, "rgba(56, 189, 248, 0.55)");
halo.addColorStop(1, "rgba(0, 0, 0, 0)");
ctx.fillStyle = halo;
ctx.beginPath();
ctx.arc(cx, cy, R * 1.24, 0, Math.PI * 2);
ctx.fill();

// Layered Earth cutaway
const layers = [
  { r: R, col: "#0f766e" },          // crust / ocean shell
  { r: R * 0.92, col: "#9a3412" },   // upper mantle
  { r: R * 0.72, col: "#c2410c" },   // lower mantle
  { r: R * 0.48, col: "#f59e0b" },   // outer molten core
  { r: R * 0.23, col: "#fef08a" },   // solid inner core
];
for (const lyr of layers) {
  ctx.fillStyle = lyr.col;
  ctx.beginPath();
  ctx.arc(cx, cy, lyr.r, 0, Math.PI * 2);
  ctx.fill();
}

// Thin crisp dark layer borders
for (const frac of [1.0, 0.92, 0.48, 0.23]) {
  ctx.strokeStyle = "rgba(15, 23, 42, 0.45)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(cx, cy, R * frac, 0, Math.PI * 2);
  ctx.stroke();
}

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

// Blazing cyan neutron orb slicing right down center
HLP.drawGlowCircle(ctx, cx, orbY, 26, "#ffffff", "#38bdf8", 1);
ctx.restore();

// Clean right-side SVG depth gauge (0 -> 3,959 MI)
const gx = 885;
const gyTop = cy - R;
const gyBot = cy + R;
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyBot, stroke: "rgba(148,163,184,0.35)", "stroke-width": 8, "stroke-linecap": "round" }));
const fillH = HLP.clamp((orbY - gyTop) / (gyBot - gyTop), 0, 1);
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyTop + (gyBot - gyTop) * fillH, stroke: "#38bdf8", "stroke-width": 8, "stroke-linecap": "round" }));
const depthMiles = Math.round(HLP.clamp(fillH, 0, 1) * 3959);
svg.appendChild(HLP.svgEl("text", {
  x: gx, y: gyTop - 26, "text-anchor": "middle",
  fill: "#7dd3fc", "font-size": 28, "font-weight": 900
}, "DEPTH"));
svg.appendChild(HLP.svgEl("text", {
  x: gx, y: gyBot + 52, "text-anchor": "middle",
  fill: "#f8fafc", "font-size": 36, "font-weight": 900
}, `${HLP.fmtInt(depthMiles)} MI`));

// Crisp layer markers
svg.appendChild(HLP.svgEl("text", { x: 112, y: cy - R + 18, fill: "#5eead4", "font-size": 24, "font-weight": 800 }, "CRUST"));
svg.appendChild(HLP.svgEl("text", { x: 112, y: cy - 115, fill: "#fdba74", "font-size": 24, "font-weight": 800 }, "MANTLE"));
svg.appendChild(HLP.svgEl("text", { x: 112, y: cy + 8, fill: "#fef08a", "font-size": 24, "font-weight": 800 }, "CORE"));
"""
        },
        {
            "anchor": "NON-STOP",
            "narration": "Then Earth's gravity drags it back, oscillating through the planet like a bullet.",
            "nasa_query": "earth night space",
            "code": r"""
const cx = W * 0.5, cy = 855;
const R = 248;
const omega = 4.1;
const amp = 355 * (1 - 0.06 * (t / dur));
const orbY = cy + Math.cos(t * omega) * amp;

// Earth globe cutaway with glowing vertical tunnel
ctx.save();
const halo = ctx.createRadialGradient(cx, cy, R * 0.85, cx, cy, R * 1.25);
halo.addColorStop(0, "rgba(56, 189, 248, 0.48)");
halo.addColorStop(1, "rgba(0, 0, 0, 0)");
ctx.fillStyle = halo;
ctx.beginPath();
ctx.arc(cx, cy, R * 1.25, 0, Math.PI * 2);
ctx.fill();

ctx.fillStyle = "#0b3b49";
ctx.beginPath();
ctx.arc(cx, cy, R, 0, Math.PI * 2);
ctx.fill();
ctx.fillStyle = "#9a3412";
ctx.beginPath();
ctx.arc(cx, cy, R * 0.86, 0, Math.PI * 2);
ctx.fill();
ctx.fillStyle = "#f59e0b";
ctx.beginPath();
ctx.arc(cx, cy, R * 0.46, 0, Math.PI * 2);
ctx.fill();
ctx.fillStyle = "#fef08a";
ctx.beginPath();
ctx.arc(cx, cy, R * 0.22, 0, Math.PI * 2);
ctx.fill();

// Luminous dashed vertical pendulum path
ctx.strokeStyle = "rgba(125, 211, 252, 0.42)";
ctx.lineWidth = 4;
ctx.setLineDash([12, 12]);
ctx.beginPath();
ctx.moveTo(cx, cy - 375);
ctx.lineTo(cx, cy + 375);
ctx.stroke();
ctx.setLineDash([]);

// Glowing motion ribbon trail behind orb
for (let k = 1; k <= 14; k++) {
  const tk = Math.max(0, t - k * 0.022);
  const yk = cy + Math.cos(tk * omega) * amp;
  ctx.fillStyle = `rgba(56, 189, 248, ${(1 - k / 15) * 0.55})`;
  ctx.beginPath();
  ctx.arc(cx, yk, 22 * (1 - k / 18), 0, Math.PI * 2);
  ctx.fill();
}

// Gravity pull-back arrows pointing toward center from whichever pole orb is near
const dirSign = orbY > cy ? -1 : 1;
const arrowY = orbY + dirSign * 64;
svg.appendChild(HLP.svgEl("line", {
  x1: cx + 78, y1: orbY, x2: cx + 78, y2: arrowY + dirSign * 30,
  stroke: "#38bdf8", "stroke-width": 7, "stroke-linecap": "round"
}));
svg.appendChild(HLP.svgEl("polygon", {
  points: `${cx+78},${arrowY+dirSign*46} ${cx+62},${arrowY+dirSign*16} ${cx+94},${arrowY+dirSign*16}`,
  fill: "#38bdf8"
}));
svg.appendChild(HLP.svgEl("text", {
  x: cx + 112, y: (orbY + arrowY) / 2 + 8,
  fill: "#7dd3fc", "font-size": 24, "font-weight": 800
}, "GRAVITY"));

HLP.drawGlowCircle(ctx, cx, orbY, 24, "#ffffff", "#38bdf8", 1);
ctx.restore();
"""
        },
        {
            "anchor": "716 / SEC",
            "narration": "And some of these dead stars spin seven hundred sixteen times every second.",
            "nasa_query": "crab nebula supernova",
            "code": r"""
const cx = W * 0.5, cy = 835;
const spinAngle = -0.58 + t * 14.5;

// Magnetic dipole field lines sweeping with core
ctx.save();
ctx.translate(cx, cy);
ctx.rotate(spinAngle);

for (let side of [-1, 1]) {
  for (let ring = 1; ring <= 3; ring++) {
    ctx.strokeStyle = `rgba(129, 140, 248, ${0.46 - ring * 0.10})`;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.ellipse(side * (92 * ring), 0, 92 * ring, 155 * ring * 0.65, 0, 0, Math.PI * 2);
    ctx.stroke();
  }
}

// Twin volumetric pulsar lighthouse plasma beams
ctx.globalCompositeOperation = "lighter";
for (let dir of [-1, 1]) {
  const bLen = 680;
  const grad = ctx.createLinearGradient(0, 0, 0, dir * bLen);
  grad.addColorStop(0.0, "rgba(255, 255, 255, 0.96)");
  grad.addColorStop(0.18, "rgba(56, 189, 248, 0.85)");
  grad.addColorStop(0.55, "rgba(139, 92, 246, 0.42)");
  grad.addColorStop(1.0, "rgba(56, 189, 248, 0)");
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.moveTo(-18, 0);
  ctx.lineTo(-148, dir * bLen);
  ctx.lineTo(148, dir * bLen);
  ctx.lineTo(18, 0);
  ctx.closePath();
  ctx.fill();
}
ctx.globalCompositeOperation = "source-over";
ctx.restore();

// Radiant spinning pulsar core
HLP.drawGlowCircle(ctx, cx, cy, 46, "#ffffff", "#38bdf8", 1);

// Spin-rate gauge ring at bottom center
const rpsVal = Math.round(HLP.lerp(42, 716, HLP.easeOutCubic(HLP.clamp(t / (dur * 0.55), 0, 1))));
svg.appendChild(HLP.svgEl("circle", {
  cx: cx, cy: 1270, r: 82,
  fill: "rgba(3,7,18,0.62)", stroke: "rgba(148,163,184,0.28)", "stroke-width": 8
}));
const dash = 515 * (rpsVal / 716);
svg.appendChild(HLP.svgEl("circle", {
  cx: cx, cy: 1270, r: 82,
  fill: "none", stroke: "#38bdf8", "stroke-width": 8,
  "stroke-dasharray": `${dash} 515`, "stroke-linecap": "round",
  transform: `rotate(-90 ${cx} 1270)`
}));
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1278, "text-anchor": "middle",
  fill: "#ffffff", "font-size": 46, "font-weight": 900
}, `${rpsVal}`));
svg.appendChild(HLP.svgEl("text", {
  x: cx, y: 1312, "text-anchor": "middle",
  fill: "#7dd3fc", "font-size": 20, "font-weight": 800, "letter-spacing": "0.14em"
}, "ROT / SEC"));
"""
        },
        {
            "anchor": "ONE DROP",
            "narration": "A single drop of a dead star could wreck an entire world.",
            "nasa_query": "carina nebula webb",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const ex = 365, ey = 965, eR = 235;
const nx = 780, ny = 640;

// Fractured Earth on lower-left with atmospheric glow & jagged magma tectonic seams
ctx.save();
const eAtmo = ctx.createRadialGradient(ex, ey, eR * 0.88, ex, ey, eR * 1.24);
eAtmo.addColorStop(0, "rgba(56, 189, 248, 0.45)");
eAtmo.addColorStop(1, "rgba(0, 0, 0, 0)");
ctx.fillStyle = eAtmo;
ctx.beginPath();
ctx.arc(ex, ey, eR * 1.24, 0, Math.PI * 2);
ctx.fill();

const earthGrad = ctx.createRadialGradient(ex - 75, ey - 80, 24, ex, ey, eR);
earthGrad.addColorStop(0.0, "#0ea5e9");
earthGrad.addColorStop(0.35, "#0c4a6e");
earthGrad.addColorStop(0.75, "#0f172a");
earthGrad.addColorStop(1.0, "#020617");
ctx.fillStyle = earthGrad;
ctx.beginPath();
ctx.arc(ex, ey, eR, 0, Math.PI * 2);
ctx.fill();

// Subtle dark continent silhouettes clipped inside globe
ctx.save();
ctx.beginPath();
ctx.arc(ex, ey, eR, 0, Math.PI * 2);
ctx.clip();
ctx.fillStyle = "rgba(16, 185, 129, 0.24)";
ctx.beginPath(); ctx.ellipse(ex - 70, ey - 35, 95, 62, -0.3, 0, Math.PI * 2); ctx.fill();
ctx.beginPath(); ctx.ellipse(ex + 65, ey + 68, 72, 48, 0.4, 0, Math.PI * 2); ctx.fill();

// Jagged glowing magma fracture networks with bloom
const cracks = [
  [[-120, -165], [-75, -108], [-42, -72], [-8, -28], [26, 20], [52, 85], [108, 138], [148, 178]],
  [[-8, -28], [46, -54], [98, -62], [162, -108]],
  [[-42, -72], [-108, -22], [-162, 18]],
  [[26, 20], [-22, 78], [-64, 148]],
];
ctx.lineCap = "round";
ctx.lineJoin = "round";
for (const pts of cracks) {
  ctx.strokeStyle = "rgba(249, 115, 22, 0.42)";
  ctx.lineWidth = 16;
  ctx.beginPath();
  ctx.moveTo(ex + pts[0][0], ey + pts[0][1]);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(ex + pts[i][0], ey + pts[i][1]);
  ctx.stroke();
  ctx.strokeStyle = "#fef08a";
  ctx.lineWidth = 3.5;
  ctx.stroke();
}
ctx.restore();

// Earth blue atmospheric crescent facing the neutron star
ctx.strokeStyle = "rgba(56, 189, 248, 0.72)";
ctx.lineWidth = 8;
ctx.beginPath();
ctx.arc(ex, ey, eR + 4, -Math.PI * 0.55, Math.PI * 0.15);
ctx.stroke();

// Tidal stream of glowing debris pulled from Earth straight toward the tiny neutron core
for (let i = 0; i < 38; i++) {
  const sp = ((t * 0.42 + HLP.rand(i * 17)) % 1);
  const spread = (HLP.rand(i * 29) - 0.5) * 90 * (1 - sp);
  const bx = HLP.lerp(ex + 135, nx, sp) + spread * 0.6;
  const by = HLP.lerp(ey - 135, ny, sp) - Math.sin(sp * Math.PI) * 58 + spread * 0.5;
  const col = i % 3 === 0 ? "#7dd3fc" : (i % 2 === 0 ? "#fb923c" : "#fde047");
  ctx.fillStyle = col;
  ctx.globalAlpha = 0.85 * (1 - Math.abs(sp - 0.5) * 0.8);
  ctx.beginPath();
  ctx.arc(bx, by, 3 + HLP.rand(i * 13) * 6, 0, Math.PI * 2);
  ctx.fill();
}
ctx.globalAlpha = 1;

// Tiny radiant sapphire-cyan neutron star hovering upper-right with volumetric lens flare
const pulse = 1 + 0.08 * Math.sin(t * 10);
ctx.globalCompositeOperation = "lighter";
const flare = ctx.createLinearGradient(nx - 220, ny, nx + 220, ny);
flare.addColorStop(0, "rgba(56,189,248,0)");
flare.addColorStop(0.5, "rgba(186,230,253,0.72)");
flare.addColorStop(1, "rgba(56,189,248,0)");
ctx.fillStyle = flare;
ctx.fillRect(nx - 220, ny - 5, 440, 10);
ctx.globalCompositeOperation = "source-over";
HLP.drawGlowCircle(ctx, nx, ny, 28 * pulse, "#ffffff", "#38bdf8", 1);

// Clean subtle comparison ring around neutron star
svg.appendChild(HLP.svgEl("circle", {
  cx: nx, cy: ny, r: 58, fill: "none",
  stroke: "rgba(125,211,252,0.55)", "stroke-width": 2.5, "stroke-dasharray": "6 6"
}));
svg.appendChild(HLP.svgEl("text", {
  x: nx, y: ny - 78, "text-anchor": "middle",
  fill: "#7dd3fc", "font-size": 24, "font-weight": 800, "letter-spacing": "0.14em"
}, "NEUTRON CORE"));
svg.appendChild(HLP.svgEl("text", {
  x: ex, y: ey + eR + 54, "text-anchor": "middle",
  fill: "#fdba74", "font-size": 24, "font-weight": 800, "letter-spacing": "0.14em"
}, "EARTH"));
ctx.restore();
"""
        },
    ]


def capture_and_validate_qa(payload: dict[str, Any], qa_dir: Path = QA_DIR) -> dict[str, Any]:
    """Render QA preview stills across EVERY beat and validate errors + pixel variance."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    beats = payload["beats"]
    checkpoints: list[tuple[str, float]] = [("beat_00_t0.jpg", 0.25)]
    for i, b in enumerate(beats):
        mid_t = float(b["start"]) + 0.58 * (float(b["end"]) - float(b["start"]))
        checkpoints.append((f"beat_{i:02d}_mid.jpg", mid_t))

    frame_stats: list[dict[str, Any]] = []
    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        cdp = page.context.new_cdp_session(page)
        prepare_stage(page, payload, stage_html=SCENE_STAGE_HTML)

        for fname, ts in checkpoints:
            jpeg_bytes = capture_frame_jpeg(page, cdp, ts)
            out_path = qa_dir / fname
            out_path.write_bytes(jpeg_bytes)
            ffmpeg = get_ffmpeg_exe()
            raw = subprocess.run(
                [ffmpeg, "-v", "error", "-i", str(out_path), "-vf", "scale=180:320", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                check=True,
                capture_output=True,
            ).stdout
            arr = np.frombuffer(raw, dtype=np.uint8).astype(np.float32)
            mean_v = float(arr.mean())
            std_v = float(arr.std())
            frame_stats.append({
                "file": fname,
                "t": round(ts, 2),
                "mean": round(mean_v, 1),
                "std": round(std_v, 1),
                "ok": bool(mean_v > 12.0 and std_v > 18.0),
            })

        scene_errors = page.evaluate("() => window.__SCENE_ERRORS || []")
        browser.close()

    passed = (len(scene_errors) == 0) and all(s["ok"] for s in frame_stats)
    report = {
        "passed": passed,
        "scene_errors": scene_errors,
        "frames": frame_stats,
    }
    (qa_dir / "qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def render_orbx_poc(output_mp4: Path = DEFAULT_OUTPUT_MP4) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    raw_beats = build_orbx_neutron_star_beats()

    print("[ORBX POC] 1/4 Fetching free NASA Hubble/JWST backgrounds (0 CF neurons)...", flush=True)
    for b in raw_beats:
        uri = fetch_nasa_space_photo_uri(b["nasa_query"])
        b["bg_uri"] = uri
        print(f"  - NASA '{b['nasa_query']}': {'OK' if uri else 'EMPTY'} ({len(uri)} chars)", flush=True)

    print("[ORBX POC] 2/4 Synthesizing Kokoro narration (am_michael)...", flush=True)
    segments = [b["narration"] for b in raw_beats]
    tts = synthesize_text_segments(
        segments,
        WORK_DIR / "tts",
        voice_preset="am_michael",
        speed=1.07,
    )
    seg_timings = tts["segment_timings"]
    duration = float(tts["duration_sec"]) + 0.35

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
            "bg_uri": b["bg_uri"],
            "code": b["code"],
        })

    print("[ORBX POC] 3/4 Mixing 100% Halal ambience + SFX (-14 LUFS)...", flush=True)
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
        "beats": payload_beats,
    }

    print("[ORBX POC] 3.5/4 Running deterministic Vision QA across every beat...", flush=True)
    qa = capture_and_validate_qa(payload, QA_DIR)
    print(f"  - QA passed={qa['passed']} errors={len(qa['scene_errors'])}", flush=True)
    if qa["scene_errors"]:
        print(f"  - Errors: {qa['scene_errors']}", flush=True)
    if not qa["passed"]:
        for fs in qa["frames"]:
            if not fs["ok"]:
                print(f"  - BAD FRAME: {fs}", flush=True)

    print(f"[ORBX POC] 4/4 Rendering 1080x1920 @ 30fps -> {output_mp4} ...", flush=True)
    render_video_mp4(
        payload,
        sound_wav,
        output_mp4,
        fps=30,
        stage_html=SCENE_STAGE_HTML,
    )
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[ORBX POC] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa,
    }


if __name__ == "__main__":
    result = render_orbx_poc()
    if not result["qa"]["passed"]:
        raise SystemExit(1)
