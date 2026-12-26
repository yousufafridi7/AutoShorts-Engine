"""Channel 4/6 Engine — CLIPD V3 (Internet Drama & Receipts — SunnyV2 Kinetic Style).

Features:
  - High-contrast obsidian/crimson/highlighter-yellow newsroom aesthetic
  - Real purity-gated Wikimedia portraits of the actual people discussed
    (Elizabeth Holmes, WSJ reporter John Carreyrou) + animated motion cutouts
  - Dynamic animations in every beat: blood droplet + spark failure, centrifuge
    lab comparison, sliding whistleblower receipts, breaking headline slams with
    camera flashes, glowing crash chart, and steel prison bars + GUILTY stamp
  - Silence-trimmed Kokoro `verlo_deep` narration + 5 Halal SFX + Live 2x2 Vision QA

Sample output: C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\04_CLIPD_V3.mp4 (24fps)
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
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\04_CLIPD_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_clipd_v3"
WORK_DIR = ROOT_DIR / "output" / "work_clipd_v3"

CLIPD_PREAMBLE = r"""
function drawNewsroomBg(c, t) {
  c.fillStyle = "#080a0f";
  c.fillRect(0, 0, W, H);
  const gx = W * (0.3 + 0.4 * (0.5 + 0.5 * Math.sin(t * 0.7)));
  const gy = 840 + Math.cos(t * 0.6) * 80;
  const g = c.createRadialGradient(gx, gy, 20, gx, gy, 560);
  g.addColorStop(0.0, "rgba(255, 46, 67, 0.24)");
  g.addColorStop(0.55, "rgba(59, 130, 246, 0.08)");
  g.addColorStop(1.0, "rgba(0, 0, 0, 0)");
  c.fillStyle = g;
  c.fillRect(0, 0, W, H);

  c.fillStyle = "rgba(248, 250, 252, 0.08)";
  for (let x = 60; x < W; x += 64) {
    for (let y = 120; y < H - 120; y += 64) {
      c.fillRect(x, y, 3, 3);
    }
  }
}

function drawPortraitCutout(c, uri, cx, cy, w, h, tag, enterP = 1, initials = "EH", t = 0) {
  const sc = HLP.lerp(0.84, 1.0, HLP.easeOutBack(HLP.clamp(enterP, 0, 1)));
  const bobY = Math.sin(t * 2.2) * 5;
  c.save();
  c.translate(cx, cy + bobY);
  c.scale(sc, sc);

  // Offset crimson backplate shadow
  c.fillStyle = "#ff2e43";
  c.beginPath(); c.roundRect(-w / 2 + 14, -h / 2 + 14, w, h, 22); c.fill();

  // Main frame
  c.fillStyle = "#111827";
  c.beginPath(); c.roundRect(-w / 2, -h / 2, w, h, 22); c.fill();
  c.strokeStyle = "#f8fafc"; c.lineWidth = 4; c.stroke();

  const im = uri && HLP._imgCache ? HLP._imgCache[uri] : null;
  if (im && im.complete && im.naturalWidth) {
    c.save();
    c.beginPath(); c.roundRect(-w / 2 + 6, -h / 2 + 6, w - 12, h - 12, 18); c.clip();
    const zoom = 1.04 + 0.06 * Math.min(1, t / 3.5);
    const arImg = im.naturalWidth / im.naturalHeight;
    const arBox = (w - 12) / (h - 12);
    let dw = (w - 12) * zoom, dh = (h - 12) * zoom;
    if (arImg > arBox) dw = dh * arImg; else dh = dw / arImg;
    c.filter = "contrast(1.12) saturate(0.92)";
    c.drawImage(im, -dw / 2, -h / 2 + 6 - (dh - (h - 12)) * 0.15, dw, dh);
    c.filter = "none";
    // Subtle dark gradient at bottom for tag readability
    const fg = c.createLinearGradient(0, h / 2 - 120, 0, h / 2);
    fg.addColorStop(0, "rgba(0,0,0,0)"); fg.addColorStop(1, "rgba(0,0,0,0.68)");
    c.fillStyle = fg; c.fillRect(-w / 2, h / 2 - 120, w, 120);
    c.restore();
  } else {
    c.fillStyle = "#1f2937";
    c.beginPath(); c.arc(0, -18, 92, 0, Math.PI * 2); c.fill();
    c.fillStyle = "#f8fafc";
    c.font = '900 76px "Segoe UI", sans-serif';
    c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(initials, 0, -14);
  }

  if (tag) {
    const cleanTag = String(tag).trim().toUpperCase().slice(0, 18);
    c.fillStyle = "#ff2e43";
    const tw = Math.min(w - 32, Math.max(150, cleanTag.length * 14 + 34));
    c.beginPath(); c.roundRect(-w / 2 + 16, h / 2 - 58, tw, 42, 10); c.fill();
    c.fillStyle = "#ffffff";
    c.font = '900 19px "Segoe UI", sans-serif';
    c.textAlign = "left"; c.textBaseline = "middle";
    c.fillText(cleanTag, -w / 2 + 28, h / 2 - 36, tw - 24);
  }
  c.restore();
}

function drawHeadlineCard(c, cx, cy, w, outlet, headline, enterP = 1, rot = -0.04, hlP = 1) {
  const sc = HLP.lerp(0.75, 1.0, HLP.easeOutBack(HLP.clamp(enterP, 0, 1)));
  c.save();
  c.globalAlpha = HLP.clamp(enterP * 1.6, 0, 1);
  c.translate(cx, cy);
  c.rotate(rot);
  c.scale(sc, sc);

  const h = 148;
  c.fillStyle = "rgba(0,0,0,0.65)";
  c.beginPath(); c.roundRect(-w / 2 + 10, -h / 2 + 12, w, h, 16); c.fill();

  c.fillStyle = "#ffffff";
  c.beginPath(); c.roundRect(-w / 2, -h / 2, w, h, 16); c.fill();
  c.strokeStyle = "#111827"; c.lineWidth = 4; c.stroke();

  c.fillStyle = "#ff2e43";
  c.beginPath(); c.roundRect(-w / 2 + 22, -h / 2 + 18, Math.max(92, outlet.length * 15 + 24), 34, 8); c.fill();
  c.fillStyle = "#ffffff"; c.font = '900 18px "Segoe UI", sans-serif';
  c.textAlign = "left"; c.textBaseline = "middle";
  c.fillText(outlet.toUpperCase(), -w / 2 + 34, -h / 2 + 35);

  const hlW = (w - 44) * HLP.clamp(hlP, 0, 1);
  c.fillStyle = "rgba(250, 204, 21, 0.78)";
  c.fillRect(-w / 2 + 22, -4, hlW, 48);

  c.fillStyle = "#090b10";
  c.font = '900 32px "Segoe UI", sans-serif';
  c.fillText(headline, -w / 2 + 26, 22);
  c.restore();
}

function drawReceiptCard(c, cx, cy, w, sender, text, enterP = 1, accent = "#ff2e43") {
  const slideX = HLP.lerp(180, 0, HLP.easeOutCubic(HLP.clamp(enterP, 0, 1)));
  c.save();
  c.globalAlpha = HLP.clamp(enterP * 1.6, 0, 1);
  c.translate(cx + slideX, cy);
  const h = 122;
  c.fillStyle = "rgba(17, 24, 39, 0.96)";
  c.beginPath(); c.roundRect(-w / 2, -h / 2, w, h, 18); c.fill();
  c.strokeStyle = accent; c.lineWidth = 3.5; c.stroke();
  c.fillStyle = accent; c.fillRect(-w / 2, -h / 2 + 16, 10, h - 32);

  c.fillStyle = accent; c.font = '900 19px "Segoe UI", sans-serif';
  c.textAlign = "left"; c.textBaseline = "middle";
  c.fillText(sender.toUpperCase(), -w / 2 + 28, -24);

  c.fillStyle = "#f8fafc"; c.font = '800 30px "Segoe UI", sans-serif';
  c.fillText(text, -w / 2 + 28, 22);
  c.restore();
}
"""


def build_clipd_v3_beats() -> list[dict[str, str]]:
    """8 punchy SunnyV2-style internet drama beats with real faces & rich animations."""
    return [
        {
            "anchor": "$9 BILLION LIE",
            "narration": "She built a nine billion dollar empire on tech that never worked.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
// Animated rising gold/crimson light rays behind Elizabeth Holmes
ctx.save();
ctx.translate(W * 0.5, 760);
for (let i = 0; i < 8; i++) {
  ctx.rotate(Math.PI / 4);
  ctx.fillStyle = "rgba(255,46,67,0.06)";
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-40, -480); ctx.lineTo(40, -480); ctx.closePath(); ctx.fill();
}
ctx.restore();

drawPortraitCutout(ctx, HLP.assets.portrait_holmes, W * 0.5, 745, 430, 500, "ELIZABETH HOLMES", Math.min(1, p * 2.2), "EH", t);

const valB = HLP.lerp(0.1, 9.0, HLP.easeOutCubic(Math.min(1, p * 1.15)));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1175, "text-anchor": "middle", fill: "#ff2e43", "font-size": 84, "font-weight": 900 }, `$${valB.toFixed(1)}B`));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1225, "text-anchor": "middle", fill: "#e2e8f0", "font-size": 26, "font-weight": 800, "letter-spacing": "0.18em" }, "FAKE VALUATION"));
"""
        },
        {
            "anchor": "1 DROP OF BLOOD",
            "narration": "Elizabeth Holmes promised two hundred forty tests from one drop of blood.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
// Real portrait cutout on left + animated crimson droplet -> Edison box on right!
drawPortraitCutout(ctx, HLP.assets.portrait_holmes, 285, 790, 320, 410, "HOLMES", Math.min(1, p * 2.5), "EH", t);

const bx = 745, dropP = HLP.clamp(t / 0.58, 0, 1);
const dropY = HLP.lerp(470, 685, HLP.easeInCubic(dropP));
ctx.save();
if (dropP < 1) HLP.drawGlowCircle(ctx, bx, dropY, 22, "#ff2e43", "rgba(255,46,67,0.8)", 1);
// Spark burst on impact
const postT = Math.max(0, t - 0.58);
if (postT > 0 && postT < 1.0) {
  for (let i = 0; i < 12; i++) {
    const a = -Math.PI * (0.1 + HLP.rand(i * 11) * 0.8);
    const sp = 140 + HLP.rand(i * 7) * 180;
    HLP.drawGlowCircle(ctx, bx + Math.cos(a) * sp * postT, 690 + Math.sin(a) * sp * postT + 140 * postT * postT, 5, "#facc15", "#ff2e43", 1 - postT);
  }
}

ctx.fillStyle = "#111827"; ctx.strokeStyle = dropP >= 1 ? "#ff2e43" : "#475569"; ctx.lineWidth = 6;
ctx.beginPath(); ctx.roundRect(bx - 165, 695, 330, 290, 24); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#94a3b8"; ctx.font = '800 19px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("THERANOS", bx, 755);
ctx.fillStyle = "#f8fafc"; ctx.font = '900 48px "Segoe UI", sans-serif';
ctx.fillText("EDISON", bx, 822);

if (dropP >= 1) {
  const pulse = 0.65 + 0.35 * Math.sin(t * 14);
  ctx.fillStyle = `rgba(255, 46, 67, ${pulse})`;
  ctx.beginPath(); ctx.roundRect(bx - 120, 882, 240, 56, 12); ctx.fill();
  ctx.fillStyle = "#ffffff"; ctx.font = '900 26px "Segoe UI", sans-serif';
  ctx.fillText("TEST FAILED", bx, 918);
}
ctx.restore();

const tests = Math.round(HLP.lerp(1, 240, HLP.easeOutCubic(Math.min(1, p * 1.25))));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1210, "text-anchor": "middle", fill: "#facc15", "font-size": 70, "font-weight": 900 }, `${tests} TESTS`));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1255, "text-anchor": "middle", fill: "#cbd5e1", "font-size": 24, "font-weight": 800, "letter-spacing": "0.14em" }, "CLAIMED FROM 1 DROP"));
"""
        },
        {
            "anchor": "$700M HYPE",
            "narration": "Billionaires and generals poured seven hundred million dollars into Theranos.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
// Background dimmed portrait of Holmes flanked by animated dollar streams & magazine hype cards
ctx.save(); ctx.globalAlpha = 0.28;
drawPortraitCutout(ctx, HLP.assets.portrait_holmes, W * 0.5, 760, 480, 540, "", 1, "EH", t);
ctx.restore();

drawHeadlineCard(ctx, W * 0.5, 585, 780, "FORBES", "YOUNGEST SELF-MADE BILLIONAIRE", Math.min(1, p * 3.0), -0.04, p * 2.0);
drawHeadlineCard(ctx, W * 0.5, 795, 780, "FORTUNE", "A GAME-CHANGING REVOLUTION", Math.max(0, (p - 0.18) * 3.0), 0.03, Math.max(0, (p - 0.25) * 2.0));
drawHeadlineCard(ctx, W * 0.5, 1005, 780, "WALGREENS", "DEAL SIGNED ACROSS AMERICA", Math.max(0, (p - 0.36) * 3.0), -0.025, Math.max(0, (p - 0.42) * 2.0));

const raised = Math.round(HLP.lerp(0, 700, HLP.easeOutCubic(Math.min(1, p * 1.15))));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1265, "text-anchor": "middle", fill: "#22c55e", "font-size": 74, "font-weight": 900 }, `$${raised}M RAISED`));
"""
        },
        {
            "anchor": "SECRET LABS",
            "narration": "Her machine failed — so they secretly ran tests on Siemens machines.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
const cx = W * 0.5;

ctx.save();
// Top: Edison machine shaking & crossed out with crimson X
const shakeX = p > 0.2 && p < 0.5 ? Math.sin(t * 40) * 8 : 0;
ctx.fillStyle = "#111827"; ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.roundRect(140 + shakeX, 515, 800, 245, 24); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#94a3b8"; ctx.font = '800 22px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("WHAT INVESTORS SAW", cx + shakeX, 580);
ctx.fillStyle = "#ffffff"; ctx.font = '900 54px "Segoe UI", sans-serif';
ctx.fillText("EDISON BOX", cx + shakeX, 665);

const xP = HLP.easeOutCubic(HLP.clamp((p - 0.16) / 0.30, 0, 1));
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 18; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(270, 550); ctx.lineTo(HLP.lerp(270, 810, xP), HLP.lerp(550, 725, xP)); ctx.stroke();
ctx.beginPath(); ctx.moveTo(810, 550); ctx.lineTo(HLP.lerp(810, 270, xP), HLP.lerp(550, 725, xP)); ctx.stroke();

// Bottom: Real spinning Siemens Centrifuge graphic inside amber lab card
ctx.globalAlpha = HLP.clamp((p - 0.22) * 3, 0, 1);
ctx.fillStyle = "#0f172a"; ctx.strokeStyle = "#facc15"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.roundRect(140, 845, 800, 290, 24); ctx.fill(); ctx.stroke();

// Animated spinning centrifuge rotor on left side of bottom box
const rx = 275, ry = 990;
ctx.save(); ctx.translate(rx, ry); ctx.rotate(t * 7.5);
ctx.strokeStyle = "#facc15"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.arc(0, 0, 76, 0, Math.PI * 2); ctx.stroke();
for (let k = 0; k < 6; k++) {
  const a = (k / 6) * Math.PI * 2;
  ctx.fillStyle = k % 2 === 0 ? "#ff2e43" : "#38bdf8";
  ctx.beginPath(); ctx.arc(Math.cos(a) * 50, Math.sin(a) * 50, 14, 0, Math.PI * 2); ctx.fill();
}
ctx.restore();

ctx.fillStyle = "#facc15"; ctx.font = '800 22px "Segoe UI", sans-serif'; ctx.textAlign = "left";
ctx.fillText("WHAT ACTUALLY RAN THE TESTS", 405, 935);
ctx.fillStyle = "#ffffff"; ctx.font = '900 50px "Segoe UI", sans-serif';
ctx.fillText("SIEMENS LABS", 405, 1015);
ctx.restore();
"""
        },
        {
            "anchor": "WHISTLEBLOWER",
            "narration": "Then a young lab employee leaked everything to the Wall Street Journal.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
// Real WSJ journalist John Carreyrou portrait on left + sliding leaked receipts on right!
drawPortraitCutout(ctx, HLP.assets.portrait_carreyrou, 260, 785, 315, 420, "JOHN CARREYROU • WSJ", Math.min(1, p * 2.5), "JC", t);

drawReceiptCard(ctx, 735, 635, 540, "WHISTLEBLOWER LEAK #1", "“MACHINES DON'T WORK”", Math.min(1, p * 3.0), "#ff2e43");
drawReceiptCard(ctx, 735, 790, 540, "WHISTLEBLOWER LEAK #2", "“FAKE TEST REPORTS”", Math.max(0, (p - 0.22) * 3.0), "#facc15");
drawReceiptCard(ctx, 735, 945, 540, "WSJ EXPOSÉ", "STORY PUBLISHED LIVE", Math.max(0, (p - 0.44) * 3.0), "#38bdf8");

svg.appendChild(HLP.svgEl("text", { x: 540, y: 1230, "text-anchor": "middle", fill: "#facc15", "font-size": 38, "font-weight": 900, "letter-spacing": "0.14em" }, "RECEIPTS EXPOSED"));
"""
        },
        {
            "anchor": "EXPOSED",
            "narration": "Overnight, headlines shattered the illusion and regulators shut down her labs.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
// Real Elizabeth Holmes portrait faded in background + camera flash strobe bursts
ctx.save(); ctx.globalAlpha = 0.34;
drawPortraitCutout(ctx, HLP.assets.portrait_holmes, W * 0.5, 780, 480, 540, "", 1, "EH", t);
ctx.restore();

// Animated paparazzi flash flares on corners
const flash1 = Math.max(0, Math.sin(t * 11));
if (flash1 > 0.7) HLP.drawGlowCircle(ctx, 220, 510, 42, "#ffffff", "rgba(255,255,255,0.5)", (flash1 - 0.7) * 2.5);
const flash2 = Math.max(0, Math.cos(t * 13));
if (flash2 > 0.7) HLP.drawGlowCircle(ctx, 860, 1080, 42, "#ffffff", "rgba(255,255,255,0.5)", (flash2 - 0.7) * 2.5);

drawHeadlineCard(ctx, W * 0.5, 590, 800, "WALL STREET JOURNAL", "THERANOS STRUGGLES WITH TECH", Math.min(1, p * 3.0), -0.045, p * 2.2);
drawHeadlineCard(ctx, W * 0.5, 810, 800, "FEDERAL REGULATORS", "LAB LICENSE REVOKED", Math.max(0, (p - 0.2) * 3.0), 0.035, Math.max(0, (p - 0.25) * 2.2));
drawHeadlineCard(ctx, W * 0.5, 1030, 800, "SEC CHARGED", "MASSIVE $700M FRAUD", Math.max(0, (p - 0.4) * 3.0), -0.03, Math.max(0, (p - 0.45) * 2.2));
"""
        },
        {
            "anchor": "$9B TO ZERO",
            "narration": "In under two years, nine billion dollars crashed straight to zero.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
const gx = 120, gy = 540, gw = 840, gh = 540;

ctx.save();
ctx.strokeStyle = "rgba(148,163,184,0.22)"; ctx.lineWidth = 2;
for (let i = 0; i <= 4; i++) {
  const yy = gy + (gh / 4) * i;
  ctx.beginPath(); ctx.moveTo(gx, yy); ctx.lineTo(gx + gw, yy); ctx.stroke();
}

const pts = [
  [gx, gy + gh * 0.72],
  [gx + gw * 0.22, gy + gh * 0.14],
  [gx + gw * 0.42, gy + gh * 0.08],
  [gx + gw * 0.58, gy + gh * 0.36],
  [gx + gw * 0.76, gy + gh * 0.84],
  [gx + gw, gy + gh],
];
const drawP = HLP.easeInOutQuart(Math.min(1, p * 1.15));
const segFloat = drawP * (pts.length - 1);
const segIdx = Math.floor(segFloat), segFrac = segFloat - segIdx;
const curvePts = pts.slice(0, segIdx + 1);
if (segIdx < pts.length - 1) {
  curvePts.push([HLP.lerp(pts[segIdx][0], pts[segIdx + 1][0], segFrac), HLP.lerp(pts[segIdx][1], pts[segIdx + 1][1], segFrac)]);
}
const last = curvePts[curvePts.length - 1];

const ag = ctx.createLinearGradient(0, gy, 0, gy + gh);
ag.addColorStop(0, "rgba(255,46,67,0.44)"); ag.addColorStop(1, "rgba(255,46,67,0.02)");
ctx.fillStyle = ag;
ctx.beginPath(); ctx.moveTo(curvePts[0][0], gy + gh);
for (const pt of curvePts) ctx.lineTo(pt[0], pt[1]);
ctx.lineTo(last[0], gy + gh); ctx.closePath(); ctx.fill();

ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 10; ctx.lineCap = "round"; ctx.lineJoin = "round";
ctx.beginPath(); ctx.moveTo(curvePts[0][0], curvePts[0][1]);
for (let i = 1; i < curvePts.length; i++) ctx.lineTo(curvePts[i][0], curvePts[i][1]);
ctx.stroke();
HLP.drawGlowCircle(ctx, last[0], last[1], 18, "#ffffff", "#ff2e43", 1);
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: gx, y: gy + gh + 52, "text-anchor": "start", fill: "#cbd5e1", "font-size": 26, "font-weight": 800 }, "2014"));
svg.appendChild(HLP.svgEl("text", { x: gx + gw * 0.42, y: gy - 12, "text-anchor": "middle", fill: "#facc15", "font-size": 30, "font-weight": 900 }, "$9.0B PEAK"));
svg.appendChild(HLP.svgEl("text", { x: gx + gw, y: gy + gh + 52, "text-anchor": "end", fill: "#ff2e43", "font-size": 26, "font-weight": 900 }, "2018 • $0"));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1280, "text-anchor": "middle", fill: "#ff2e43", "font-size": 68, "font-weight": 900 }, "-100% WIPED OUT"));
"""
        },
        {
            "anchor": "11 YEARS PRISON",
            "narration": "Fake it till you make it ended with eleven years in federal prison.",
            "code": CLIPD_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawNewsroomBg(ctx, t);
drawPortraitCutout(ctx, HLP.assets.portrait_holmes, W * 0.5, 745, 420, 480, "THERANOS FOUNDER", 1, "EH", t);

// Animated vertical steel prison bars sliding down across her portrait!
const barDrop = HLP.easeOutCubic(HLP.clamp(p / 0.48, 0, 1));
ctx.save();
ctx.beginPath(); ctx.roundRect(W * 0.5 - 210, 505, 420, 480, 22); ctx.clip();
ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
for (let i = 0; i < 6; i++) {
  const bx = W * 0.5 - 175 + i * 70;
  const bh = 490 * barDrop;
  ctx.fillRect(bx - 7, 500, 14, bh);
  ctx.fillStyle = "rgba(148, 163, 184, 0.45)";
  ctx.fillRect(bx - 2, 500, 4, bh);
  ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
}
ctx.restore();

// Slamming crimson GUILTY stamp (opaque obsidian backplate so zero text bleed-through)
const stampP = HLP.easeOutBack(HLP.clamp((p - 0.25) / 0.30, 0, 1));
const sc = HLP.lerp(2.2, 1.0, stampP);
ctx.save();
ctx.globalAlpha = HLP.clamp((p - 0.22) * 5, 0, 1);
ctx.translate(W * 0.5, 765);
ctx.rotate(-0.16);
ctx.scale(sc, sc);
ctx.fillStyle = "rgba(9, 11, 16, 0.92)";
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 12;
ctx.beginPath(); ctx.roundRect(-240, -76, 480, 152, 18); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#ff2e43"; ctx.font = '900 90px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText("GUILTY", 0, 4);
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: 540, y: 1205, "text-anchor": "middle", fill: "#facc15", "font-size": 52, "font-weight": 900 }, "11.25 YEARS PRISON"));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1260, "text-anchor": "middle", fill: "#e2e8f0", "font-size": 28, "font-weight": 800, "letter-spacing": "0.14em" }, "$452M RESTITUTION"));
"""
        },
    ]


def render_clipd_v3_sample(
    output_mp4: Path = DEFAULT_OUTPUT_MP4,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if output_mp4.exists():
        output_mp4.unlink()
    raw_beats = build_clipd_v3_beats()

    print("[CLIPD V3] 1/4 Fetching purity-gated Wikimedia portraits (0 CF neurons)...", flush=True)
    portrait_holmes = fetch_wikimedia_photo_uri(
        "Elizabeth Holmes",
        verify_purity=True,
        niche="internet_drama",
        shot_type="ground_photo",
    )
    portrait_carreyrou = fetch_wikimedia_photo_uri(
        "John Carreyrou",
        verify_purity=True,
        niche="internet_drama",
        shot_type="ground_photo",
        exclude_uris={portrait_holmes} if portrait_holmes else None,
    )
    print(f"  - Portrait 'Elizabeth Holmes': {'OK' if portrait_holmes else 'FALLBACK'}", flush=True)
    print(f"  - Portrait 'John Carreyrou': {'OK' if portrait_carreyrou else 'FALLBACK'}", flush=True)

    print("[CLIPD V3] 2/4 Synthesizing silence-trimmed Kokoro narration (verlo_deep)...", flush=True)
    tts = synthesize_text_segments(
        [b["narration"] for b in raw_beats],
        WORK_DIR / "tts",
        voice_preset="verlo_deep",
        speed=1.02,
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
            "bg_uri": "",
            "code": b["code"],
        })

    print(f"[CLIPD V3] 3/4 Mixing 5 Halal studio SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="internet_drama",
        duration=duration,
        scene_starts=beat_starts,
    )

    preload_uris = [u for u in (portrait_holmes, portrait_carreyrou) if u]
    payload = {
        "brand": "CLIPD",
        "niche": "internet_drama",
        "accent": "#ff2e43",
        "accent_glow": "rgba(255, 46, 67, 0.58)",
        "duration": round(duration, 3),
        "words": tts["words"],
        "preload_uris": preload_uris,
        "assets": {
            "portrait_holmes": portrait_holmes,
            "portrait_carreyrou": portrait_carreyrou,
        },
        "beats": payload_beats,
    }

    print("[CLIPD V3] 3.5/4 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="internet_drama")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "internet_drama", QA_DIR, use_llm=use_vision_qa)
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

    print(f"[CLIPD V3] 4/4 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[CLIPD V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_clipd_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
