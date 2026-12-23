"""Channel 2/6 Engine — MatchMystery V3 (Hybrid Football Explainer).

Unified Hybrid Architecture (zero fake 3D POV/sprint slop):
  - Real purity-gated Wikimedia archival football photography
  - Broadcast documentary motion graphics (match clock bugs, scoreboards,
    traffic-light -> card morphs, language/stat splits, headline slams)
  - Integrated 3/4 tactical pitch + clean player markers & glowing path arcs
    whenever explaining on-pitch positioning or match incidents

Sample output: C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\02_MatchMystery_V3.mp4 (24fps)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.media_gen import fetch_wikimedia_photo_uri
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\02_MatchMystery_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_matchmystery_v3"
WORK_DIR = ROOT_DIR / "output" / "work_matchmystery_v3"

# ---------------------------------------------------------------------------
# Reusable 3/4 Tactical Pitch + Broadcast Explainer Helpers
# ---------------------------------------------------------------------------

MM_HYBRID_PREAMBLE = r"""
function makeCam(pos, target, fovDeg = 50) {
  const fx = target[0] - pos[0], fy = target[1] - pos[1], fz = target[2] - pos[2];
  const fLen = Math.hypot(fx, fy, fz) || 1;
  const F = [fx / fLen, fy / fLen, fz / fLen];
  let rx = -F[2], ry = 0, rz = F[0];
  const rLen = Math.hypot(rx, ry, rz) || 1;
  const R = [rx / rLen, ry / rLen, rz / rLen];
  const U = [
    R[1] * F[2] - R[2] * F[1],
    R[2] * F[0] - R[0] * F[2],
    R[0] * F[1] - R[1] * F[0],
  ];
  const scale = (W * 0.5) / Math.tan((fovDeg * Math.PI) / 360);
  return { pos, F, R, U, scale };
}

function proj(cam, x, y, z) {
  const dx = x - cam.pos[0], dy = y - cam.pos[1], dz = z - cam.pos[2];
  const zc = dx * cam.F[0] + dy * cam.F[1] + dz * cam.F[2];
  if (zc < 0.25) return null;
  const xc = dx * cam.R[0] + dy * cam.R[1] + dz * cam.R[2];
  const yc = dx * cam.U[0] + dy * cam.U[1] + dz * cam.U[2];
  const s = cam.scale / zc;
  return { x: W * 0.5 + xc * s, y: H * 0.49 - yc * s, z: zc, s };
}

function drawQuad3D(c, cam, pts3, fill) {
  const ps = pts3.map(p => proj(cam, p[0], p[1], p[2]));
  if (ps.some(p => !p)) return;
  c.beginPath();
  c.moveTo(ps[0].x, ps[0].y);
  for (let i = 1; i < ps.length; i++) c.lineTo(ps[i].x, ps[i].y);
  c.closePath();
  c.fillStyle = fill;
  c.fill();
}

function drawSeg3D(c, cam, a, b, color, lw = 3, dash = []) {
  const pa = proj(cam, a[0], a[1], a[2]), pb = proj(cam, b[0], b[1], b[2]);
  if (!pa || !pb) return;
  c.save();
  if (dash.length) c.setLineDash(dash);
  c.strokeStyle = color; c.lineWidth = lw; c.lineCap = "round";
  c.beginPath(); c.moveTo(pa.x, pa.y); c.lineTo(pb.x, pb.y); c.stroke();
  c.restore();
}

function drawTacticalPitch3D(c, cam, t) {
  // Clean mowed emerald turf + crisp white tactical lines (subtle dark stadium vignette)
  drawQuad3D(c, cam, [[-32, -0.02, -32], [44, -0.02, -32], [44, -0.02, 82], [-32, -0.02, 82]], "rgba(9, 36, 22, 0.88)");
  const stripeLen = 6;
  for (let z = -24; z < 78; z += stripeLen) {
    const col = ((Math.floor(z / stripeLen)) % 2 === 0) ? "rgba(21, 128, 61, 0.86)" : "rgba(22, 101, 52, 0.86)";
    drawQuad3D(c, cam, [[-14, 0, z], [38, 0, z], [38, 0, z + stripeLen], [-14, 0, z + stripeLen]], col);
  }
  drawSeg3D(c, cam, [0, 0.03, -24], [0, 0.03, 72], "rgba(255,255,255,0.92)", 5);
  drawSeg3D(c, cam, [0, 0.03, 0], [26, 0.03, 0], "rgba(255,255,255,0.68)", 3.5);
  drawSeg3D(c, cam, [0, 0.03, 62], [26, 0.03, 62], "rgba(255,255,255,0.88)", 4);
  drawSeg3D(c, cam, [4, 0.03, 46], [26, 0.03, 46], "rgba(255,255,255,0.72)", 3.5);
  drawSeg3D(c, cam, [4, 0.03, 46], [4, 0.03, 62], "rgba(255,255,255,0.72)", 3.5);
  drawSeg3D(c, cam, [14, 0, 62], [14, 2.8, 62], "#f8fafc", 4.5);
  drawSeg3D(c, cam, [22, 0, 62], [22, 2.8, 62], "#f8fafc", 4.5);
  drawSeg3D(c, cam, [14, 2.8, 62], [22, 2.8, 62], "#f8fafc", 4.5);
}

function drawPitchLine3D(c, cam, pts, color, lw = 7, progress = 1) {
  const maxIdx = Math.max(2, Math.ceil(pts.length * HLP.clamp(progress, 0, 1)));
  c.save();
  c.lineCap = "round"; c.lineJoin = "round";
  c.strokeStyle = color; c.globalAlpha = 0.34; c.lineWidth = lw * 2.6;
  c.beginPath();
  let started = false;
  for (let i = 0; i < maxIdx && i < pts.length; i++) {
    const p = proj(cam, pts[i][0], 0.08, pts[i][1]);
    if (!p) continue;
    if (!started) { c.moveTo(p.x, p.y); started = true; } else c.lineTo(p.x, p.y);
  }
  c.stroke();
  c.globalAlpha = 0.96; c.lineWidth = lw; c.stroke();
  c.restore();
}

function drawTargetRing3D(c, cam, x, z, r, t, color = "#facc15") {
  const pulseR = r * (0.92 + 0.14 * Math.sin(t * 7));
  c.save(); c.strokeStyle = color; c.lineWidth = 6; c.beginPath();
  let ok = false;
  for (let i = 0; i <= 28; i++) {
    const a = (i / 28) * Math.PI * 2;
    const p = proj(cam, x + Math.cos(a) * pulseR, 0.1, z + Math.sin(a) * pulseR);
    if (!p) continue;
    if (!ok) { c.moveTo(p.x, p.y); ok = true; } else c.lineTo(p.x, p.y);
  }
  c.stroke(); c.restore();
}

function drawTacticalPlayer(c, cam, cfg) {
  const { x, z, t = 0, phase = 0, speed = 0.8, jersey = "10", label = "", kit = "#f8fafc", stripe = null, shorts = "#0f172a", boot = "#facc15", skin = "#eab696", hair = "#1e293b" } = cfg;
  const foot = proj(cam, x, 0.04, z);
  if (!foot) return;
  const sc = foot.s;
  const stride = Math.sin(t * 10 * speed + phase);
  const pHip = proj(cam, x, 1.05, z), pSh = proj(cam, x, 1.82, z), pHd = proj(cam, x, 2.16, z);
  if (!pHip || !pSh || !pHd) return;

  c.fillStyle = "rgba(0,0,0,0.45)";
  c.beginPath(); c.ellipse(foot.x, foot.y, Math.max(8, sc * 0.60), Math.max(3, sc * 0.20), 0, 0, Math.PI * 2); c.fill();

  const legSwing = stride * 0.42 * speed;
  const drawLimb = (a, b, col, w) => {
    const pa = proj(cam, a[0], a[1], a[2]), pb = proj(cam, b[0], b[1], b[2]);
    if (!pa || !pb) return;
    c.strokeStyle = col; c.lineWidth = Math.max(2, w); c.lineCap = "round";
    c.beginPath(); c.moveTo(pa.x, pa.y); c.lineTo(pb.x, pb.y); c.stroke();
  };
  drawLimb([x - 0.18, 1.05, z], [x - 0.20, 0.12, z - legSwing], skin, sc * 0.20);
  drawLimb([x + 0.18, 1.05, z], [x + 0.20, 0.12, z + legSwing], skin, sc * 0.20);
  const bL = proj(cam, x - 0.20, 0.08, z - legSwing), bR = proj(cam, x + 0.20, 0.08, z + legSwing);
  if (bL) { c.fillStyle = boot; c.beginPath(); c.ellipse(bL.x, bL.y, Math.max(3, sc * 0.20), Math.max(2, sc * 0.10), 0, 0, Math.PI * 2); c.fill(); }
  if (bR) { c.fillStyle = boot; c.beginPath(); c.ellipse(bR.x, bR.y, Math.max(3, sc * 0.20), Math.max(2, sc * 0.10), 0, 0, Math.PI * 2); c.fill(); }

  const shW = Math.max(8, sc * 0.52), shH = Math.max(5, sc * 0.34);
  c.fillStyle = shorts; c.beginPath(); c.roundRect(pHip.x - shW / 2, pHip.y - shH * 0.4, shW, shH, 6); c.fill();
  drawLimb([x - 0.34, 1.77, z], [x - 0.46, 1.10, z + legSwing * 0.8], skin, sc * 0.15);
  drawLimb([x + 0.34, 1.77, z], [x + 0.46, 1.10, z - legSwing * 0.8], skin, sc * 0.15);

  const tW = Math.max(12, sc * 0.72), tH = Math.max(14, Math.abs(pHip.y - pSh.y) * 1.15);
  const tTop = Math.min(pSh.y, pHip.y) - tH * 0.10;
  c.fillStyle = kit; c.strokeStyle = "rgba(15,23,42,0.55)"; c.lineWidth = 2;
  c.beginPath(); c.roundRect(pSh.x - tW / 2, tTop, tW, tH, Math.max(4, sc * 0.12)); c.fill(); c.stroke();
  if (stripe) {
    c.save(); c.beginPath(); c.roundRect(pSh.x - tW / 2, tTop, tW, tH, Math.max(4, sc * 0.12)); c.clip();
    c.fillStyle = stripe;
    for (let sx = -tW * 0.35; sx < tW * 0.5; sx += tW * 0.28) c.fillRect(pSh.x + sx, tTop, tW * 0.13, tH);
    c.restore();
  }
  if (tW > 20) {
    c.fillStyle = jersey === "REF" ? "#f8fafc" : (stripe ? "#facc15" : "#0f172a");
    c.font = `900 ${Math.round(Math.max(10, tW * 0.42))}px "Segoe UI", sans-serif`;
    c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(jersey, pSh.x, tTop + tH * 0.50);
  }
  const hR = Math.max(5, sc * 0.26);
  c.fillStyle = skin; c.beginPath(); c.arc(pHd.x, pHd.y, hR, 0, Math.PI * 2); c.fill();
  c.fillStyle = hair; c.beginPath(); c.arc(pHd.x, pHd.y - hR * 0.18, hR * 0.96, Math.PI * 1.05, Math.PI * 1.95); c.fill();

  if (label && tW > 18) {
    const ly = pHd.y - hR - 22;
    c.fillStyle = "rgba(2,6,23,0.82)"; c.beginPath(); c.roundRect(pHd.x - 58, ly - 15, 116, 28, 999); c.fill();
    c.strokeStyle = "#22c55e"; c.lineWidth = 2; c.stroke();
    c.fillStyle = "#f8fafc"; c.font = '800 14px "Segoe UI", sans-serif';
    c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(label, pHd.x, ly);
  }
}

function drawScoreBug(svg, minStr, scoreStr) {
  svg.appendChild(HLP.svgEl("rect", { x: 54, y: 128, width: 274, height: 48, rx: 10, fill: "rgba(2,6,23,0.86)", stroke: "rgba(34,197,94,0.7)", "stroke-width": 2 }));
  svg.appendChild(HLP.svgEl("text", { x: 118, y: 160, "text-anchor": "middle", fill: "#22c55e", "font-size": 22, "font-weight": 900 }, minStr));
  svg.appendChild(HLP.svgEl("text", { x: 242, y: 160, "text-anchor": "middle", fill: "#f8fafc", "font-size": 21, "font-weight": 900 }, scoreStr));
}
"""


def build_matchmystery_hybrid_beats() -> list[dict[str, str]]:
    """
    8 fast Hybrid Explainer beats:
      "How a London Traffic Light Invented the Red Card (1966 World Cup)"
      Blends real Wikimedia archival photos + animated broadcast explainers +
      our clean 3/4 tactical pitch + markers.
    """
    return [
        {
            "anchor": "1966 WORLD CUP",
            "narration": "Before nineteen seventy, football referees had no red cards at all.",
            "wiki_query": "Wembley Stadium 1966",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cx = W * 0.5, cy = 835;

// Animated archival year counter + bold crossed-out card icon over Wembley photo
const yr = Math.round(HLP.lerp(1950, 1970, HLP.easeOutCubic(Math.min(1, p * 1.1))));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 545, "text-anchor": "middle", fill: "rgba(248,250,252,0.22)", "font-size": 168, "font-weight": 900, "letter-spacing": "0.04em" }, `${yr}`));

// Glowing card silhouette with animated red slash ("NO CARDS")
const cardW = 240, cardH = 340;
const tilt = Math.sin(t * 2.4) * 0.05;
ctx.save();
ctx.translate(cx, cy + 25);
ctx.rotate(tilt);
ctx.fillStyle = "rgba(239, 68, 68, 0.18)";
ctx.strokeStyle = "#ef4444";
ctx.lineWidth = 6;
ctx.beginPath(); ctx.roundRect(-cardW / 2, -cardH / 2, cardW, cardH, 24); ctx.fill(); ctx.stroke();

ctx.fillStyle = "#f8fafc"; ctx.font = '900 42px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText("NO CARDS", 0, 0);

// Animated diagonal ban slash across card
const slashP = HLP.easeOutCubic(HLP.clamp((t - 0.12) / 0.45, 0, 1));
ctx.strokeStyle = "#facc15"; ctx.lineWidth = 14; ctx.lineCap = "round";
ctx.beginPath();
ctx.moveTo(-135, -185);
ctx.lineTo(HLP.lerp(-135, 135, slashP), HLP.lerp(-185, 185, slashP));
ctx.stroke();
ctx.restore();
drawScoreBug(svg, "1966", "NO CARDS");
"""
        },
        {
            "anchor": "PURE CHAOS",
            "narration": "Then England faced Argentina in a brutal quarterfinal at Wembley.",
            "wiki_query": "1966 FIFA World Cup",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cam = makeCam([16 - p * 3.5, 15 - p * 2.0, 2 + p * 6], [6, 0.5, 28], 50);
drawTacticalPitch3D(ctx, cam, t);

// Tactical chaos: Argentine #10 surrounded by English markers & referee in center
drawPitchLine3D(ctx, cam, [[4, 24], [8, 28], [10, 32]], "#ef4444", 8, 1);
drawTargetRing3D(ctx, cam, 9, 28, 4.2, t, "#ef4444");

drawTacticalPlayer(ctx, cam, { x: 6.2, z: 25, t, phase: 0.4, speed: 0.9, jersey: "6", label: "ENGLAND", kit: "#f8fafc", shorts: "#0f172a", boot: "#0f172a" });
drawTacticalPlayer(ctx, cam, { x: 9.0, z: 28, t, phase: 1.0, speed: 0.7, jersey: "10", label: "RATTÍN 10", kit: "#38bdf8", stripe: "#f8fafc", shorts: "#0f172a", boot: "#0f172a" });
drawTacticalPlayer(ctx, cam, { x: 11.8, z: 31, t, phase: 0.0, speed: 0.5, jersey: "REF", label: "REFEREE", kit: "#0f172a", shorts: "#0f172a", boot: "#0f172a" });
drawScoreBug(svg, "35'", "ENG 0-0 ARG");
"""
        },
        {
            "anchor": "8 MINUTE STANDOFF",
            "narration": "The referee sent off Argentina's captain, who refused to leave for eight minutes.",
            "wiki_query": "Antonio Rattín",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
// Split language barrier animation over archival photo
const sep = HLP.easeOutBack(HLP.clamp(p * 1.4, 0, 1));
const leftX = HLP.lerp(420, 290, sep), rightX = HLP.lerp(660, 790, sep);

ctx.save();
// Left bubble: Referee ("LEAVE!")
ctx.fillStyle = "rgba(15, 23, 42, 0.88)"; ctx.strokeStyle = "#ef4444"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.roundRect(leftX - 185, 650, 370, 165, 24); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#fca5a5"; ctx.font = '800 22px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("GERMAN REFEREE", leftX, 700);
ctx.fillStyle = "#ffffff"; ctx.font = '900 44px "Segoe UI", sans-serif';
ctx.fillText('"GET OFF!"', leftX, 765);

// Right bubble: Captain ("¿QUÉ?")
ctx.fillStyle = "rgba(15, 23, 42, 0.88)"; ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.roundRect(rightX - 185, 860, 370, 165, 24); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#7dd3fc"; ctx.font = '800 22px "Segoe UI", sans-serif';
ctx.fillText("ARGENTINA CAPTAIN", rightX, 910);
ctx.fillStyle = "#ffffff"; ctx.font = '900 44px "Segoe UI", sans-serif';
ctx.fillText('"NO ENGLISH?"', rightX, 975);
ctx.restore();

// Live 8-minute delay counter
const mins = (HLP.lerp(0, 8.0, p)).toFixed(1);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1280, "text-anchor": "middle", fill: "#facc15", "font-size": 68, "font-weight": 900 }, `${mins} MINS`));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1325, "text-anchor": "middle", fill: "#e2e8f0", "font-size": 24, "font-weight": 800, "letter-spacing": "0.16em" }, "MATCH STOPPED"));
"""
        },
        {
            "anchor": "LONDON TRAFFIC",
            "narration": "Stuck at a London traffic light, referee chief Ken Aston had an idea.",
            "wiki_query": "Traffic light London",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cx = W * 0.5, cy = 835;
const phaseIdx = p < 0.35 ? 0 : (p < 0.70 ? 1 : 2); // 0=green, 1=amber, 2=red

ctx.save();
// Sleek 3-lamp London traffic signal housing
ctx.fillStyle = "#0f172a"; ctx.strokeStyle = "#475569"; ctx.lineWidth = 6;
ctx.beginPath(); ctx.roundRect(cx - 125, cy - 280, 250, 560, 42); ctx.fill(); ctx.stroke();

const lamps = [
  { y: cy - 175, on: phaseIdx === 2, col: "#ef4444", glow: "rgba(239,68,68,0.85)" },
  { y: cy,       on: phaseIdx === 1, col: "#facc15", glow: "rgba(250,204,21,0.85)" },
  { y: cy + 175, on: phaseIdx === 0, col: "#22c55e", glow: "rgba(34,197,94,0.85)" },
];
for (const l of lamps) {
  if (l.on) {
    HLP.drawGlowCircle(ctx, cx, l.y, 68, l.col, l.glow, 1);
  } else {
    ctx.fillStyle = "#1e293b";
    ctx.beginPath(); ctx.arc(cx, l.y, 64, 0, Math.PI * 2); ctx.fill();
  }
}
ctx.restore();
drawScoreBug(svg, "1966", "KEN ASTON");
"""
        },
        {
            "anchor": "YELLOW & RED",
            "narration": "Amber meant caution. Red meant get off the pitch immediately.",
            "wiki_query": "Penalty card association football",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const pop = HLP.easeOutBack(HLP.clamp(p * 1.4, 0, 1));

// Dual glowing Yellow & Red cards rising cleanly side-by-side
ctx.save();
const yOff = HLP.lerp(180, 0, pop);
// Yellow Card (left)
ctx.save();
ctx.translate(365, 835 + yOff); ctx.rotate(-0.08);
ctx.shadowColor = "rgba(250, 204, 21, 0.55)"; ctx.shadowBlur = 45;
ctx.fillStyle = "#facc15";
ctx.beginPath(); ctx.roundRect(-120, -175, 240, 350, 22); ctx.fill();
ctx.shadowBlur = 0;
ctx.fillStyle = "#0f172a"; ctx.font = '900 34px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("CAUTION", 0, 12);
ctx.restore();

// Red Card (right)
ctx.save();
ctx.translate(715, 835 + yOff * 0.7); ctx.rotate(0.08);
ctx.shadowColor = "rgba(239, 68, 68, 0.65)"; ctx.shadowBlur = 45;
ctx.fillStyle = "#ef4444";
ctx.beginPath(); ctx.roundRect(-120, -175, 240, 350, 22); ctx.fill();
ctx.shadowBlur = 0;
ctx.fillStyle = "#ffffff"; ctx.font = '900 34px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("SEND OFF", 0, 12);
ctx.restore();
ctx.restore();
"""
        },
        {
            "anchor": "MEXICO 1970",
            "narration": "At the nineteen seventy World Cup, the very first yellow card was shown.",
            "wiki_query": "1970 FIFA World Cup",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cam = makeCam([14 - p * 3, 14 - p * 2, 4 + p * 6], [6, 0.8, 28], 50);
drawTacticalPitch3D(ctx, cam, t);
drawTargetRing3D(ctx, cam, 8.2, 27, 3.8, t, "#facc15");

drawTacticalPlayer(ctx, cam, { x: 6.0, z: 25, t, phase: 0.2, speed: 0.3, jersey: "REF", label: "REFEREE", kit: "#0f172a", shorts: "#0f172a", boot: "#0f172a" });
drawTacticalPlayer(ctx, cam, { x: 10.4, z: 29, t, phase: 0.7, speed: 0.3, jersey: "7", label: "FOUL", kit: "#22c55e", shorts: "#f8fafc", boot: "#0f172a" });

// Floating raised Yellow Card above referee
const refHead = proj(cam, 6.0, 2.75, 25);
if (refHead) {
  const cardLift = HLP.easeOutBack(HLP.clamp(p * 1.5, 0, 1));
  ctx.save();
  ctx.fillStyle = "#facc15"; ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.roundRect(refHead.x + 18, refHead.y - 68 * cardLift, 38, 54, 6); ctx.fill(); ctx.stroke();
  ctx.restore();
}
drawScoreBug(svg, "1970", "1ST CARD");
"""
        },
        {
            "anchor": "NO WORDS NEEDED",
            "narration": "Zero translation required. Every player and fan understood instantly.",
            "wiki_query": "Estadio Azteca",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cx = W * 0.5, cy = 835;
// Pulsing universal broadcast signal rings radiating out from center Red/Yellow emblem
ctx.save();
for (let k = 0; k < 3; k++) {
  const rp = ((t * 0.55 + k * 0.33) % 1);
  ctx.strokeStyle = `rgba(34, 197, 94, ${(1 - rp) * 0.78})`;
  ctx.lineWidth = 5;
  ctx.beginPath(); ctx.arc(cx, cy, 115 + rp * 310, 0, Math.PI * 2); ctx.stroke();
}
// Central dual card badge
ctx.fillStyle = "#facc15"; ctx.beginPath(); ctx.roundRect(cx - 108, cy - 110, 96, 148, 14); ctx.fill();
ctx.fillStyle = "#ef4444"; ctx.beginPath(); ctx.roundRect(cx + 12, cy - 82, 96, 148, 14); ctx.fill();
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1265, "text-anchor": "middle", fill: "#22c55e", "font-size": 44, "font-weight": 900, "letter-spacing": "0.08em" }, "UNIVERSAL LANGUAGE"));
"""
        },
        {
            "anchor": "EVERY MATCH",
            "narration": "A random traffic light changed every football match on Earth forever.",
            "wiki_query": "Football pitch",
            "code": MM_HYBRID_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
const cam = makeCam([24 - p * 4, 22 + p * 2, -4], [6, 0, 34], 52);
drawTacticalPitch3D(ctx, cam, t);

// Clean send-off tactical path exiting off the touchline
drawPitchLine3D(ctx, cam, [[8, 32], [4, 26], [0, 20], [-5, 16]], "#ef4444", 10, 0.3 + p * 0.7);
drawTargetRing3D(ctx, cam, 8, 32, 3.6, t, "#facc15");
drawTacticalPlayer(ctx, cam, { x: 8, z: 32, t, phase: 0.0, speed: 0.4, jersey: "REF", label: "REFEREE", kit: "#0f172a", shorts: "#0f172a", boot: "#0f172a" });
drawTacticalPlayer(ctx, cam, { x: HLP.lerp(4, -5, p), z: HLP.lerp(26, 16, p), t, phase: 0.5, speed: 0.9, jersey: "9", label: "SENT OFF", kit: "#ef4444", shorts: "#0f172a", boot: "#0f172a" });

drawScoreBug(svg, "1970→", "WORLDWIDE");
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1295, "text-anchor": "middle", fill: "#facc15", "font-size": 46, "font-weight": 900, "letter-spacing": "0.08em" }, "1 TRAFFIC LIGHT • FOREVER"));
"""
        },
    ]


def render_matchmystery_v3_sample(
    output_mp4: Path = DEFAULT_OUTPUT_MP4,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if output_mp4.exists():
        output_mp4.unlink()
    raw_beats = build_matchmystery_hybrid_beats()

    print("[MatchMystery V3] 1/4 Fetching purity-gated Wikimedia football photos (0 CF neurons)...", flush=True)
    for b in raw_beats:
        b["bg_uri"] = fetch_wikimedia_photo_uri(b["wiki_query"], verify_purity=True)
        print(f"  - Wiki '{b['wiki_query']}': {'OK' if b['bg_uri'] else 'EMPTY'}", flush=True)

    print("[MatchMystery V3] 2/4 Synthesizing silence-trimmed Kokoro narration (am_michael)...", flush=True)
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

    print(f"[MatchMystery V3] 3/4 Mixing 5 Halal stadium SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="football",
        duration=duration,
        scene_starts=beat_starts,
    )

    payload = {
        "brand": "MATCHMYSTERY",
        "niche": "football",
        "accent": "#22c55e",
        "accent_glow": "rgba(34, 197, 94, 0.58)",
        "duration": round(duration, 3),
        "words": tts["words"],
        "beats": payload_beats,
    }

    print("[MatchMystery V3] 3.5/4 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="football")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "football", QA_DIR, use_llm=use_vision_qa)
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

    print(f"[MatchMystery V3] 4/4 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[MatchMystery V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_matchmystery_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
