"""Channel 5/6 Engine — ARCVO V3 (Serialized Multi-Part Famous Anime Recaps).

Strictly isolated to `dark_anime` (`ARCVO`):
  - Serialized Part 1 -> Part 2 -> Part 3 ordering via `series_key` / `part_num`
    in `app/db.py` (all other 5 channels remain strictly FIFO).
  - Pulls 100% free official AniList artwork (cover, banner, streamingEpisodes
    thumbnails, and exact character portraits — 0 Cloudflare neurons!).
  - Persistent top-left series pill (`DEATH NOTE • PART 1/4`) + animated cliffhanger
    CTA (`FOLLOW FOR PART 2 ->`).

Sample output: C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\05_YAMI_V3.mp4 (24fps)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.media_gen import fetch_anilist_anime_assets
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\05_YAMI_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_yami_v3"
WORK_DIR = ROOT_DIR / "output" / "work_yami_v3"

YAMI_PREAMBLE = r"""
function drawSeriesPill(svg, seriesName, partNum, totalParts) {
  const txt = (Number(totalParts) > 1
    ? `${seriesName}  •  PART ${partNum}/${totalParts}`
    : `${seriesName}  •  ANIME LORE`
  ).toUpperCase();
  const w = Math.max(290, txt.length * 14.5 + 36);
  svg.appendChild(HLP.svgEl("rect", {
    x: 48, y: 126, width: w, height: 46, rx: 10,
    fill: "rgba(10, 6, 20, 0.88)", stroke: "#a855f7", "stroke-width": 2.5
  }));
  svg.appendChild(HLP.svgEl("text", {
    x: 48 + w / 2, y: 157, "text-anchor": "middle",
    fill: "#e9d5ff", "font-size": 21, "font-weight": 900, "letter-spacing": "0.08em"
  }, txt));
}

function drawAnimeBackdrop(c, uri, t, dur, mode = "push", tint = "rgba(10, 6, 20, 0.48)") {
  const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
  c.save();
  c.fillStyle = "#06040d";
  c.fillRect(0, 0, W, H);
  const im = uri && HLP._imgCache ? HLP._imgCache[uri] : null;
  if (im && im.complete && im.naturalWidth) {
    let sc = 1.06 + p * 0.14;
    let px = 0, py = 0;
    if (mode === "pan_right") { sc = 1.22; px = HLP.lerp(-55, 55, p); }
    else if (mode === "pull") { sc = HLP.lerp(1.24, 1.06, p); }
    else if (mode === "tight_crop") { sc = HLP.lerp(1.15, 1.28, p); py = -34; }

    const arImg = im.naturalWidth / im.naturalHeight;
    const arStage = W / H;
    let dw = W * sc, dh = H * sc;
    if (arImg > arStage) dw = dh * arImg; else dh = dw / arStage;
    c.drawImage(im, W * 0.5 - dw * 0.5 + px, H * 0.5 - dh * 0.5 + py, dw, dh);
  }
  const vig = c.createRadialGradient(W * 0.5, H * 0.46, 200, W * 0.5, H * 0.50, 980);
  vig.addColorStop(0.0, tint);
  vig.addColorStop(0.65, "rgba(10, 6, 20, 0.72)");
  vig.addColorStop(1.0, "rgba(4, 3, 10, 0.95)");
  c.fillStyle = vig;
  c.fillRect(0, 0, W, H);
  c.restore();
}

function drawAnimeCharacterPanel(c, uri, cx, cy, w, h, label, enterP = 1, border = "#a855f7", t = 0) {
  const sc = HLP.lerp(0.84, 1.0, HLP.easeOutBack(HLP.clamp(enterP, 0, 1)));
  const bob = Math.sin(t * 2.1) * 5;
  c.save();
  c.translate(cx, cy + bob);
  c.scale(sc, sc);

  c.fillStyle = border;
  c.beginPath(); c.roundRect(-w / 2 + 12, -h / 2 + 12, w, h, 20); c.fill();

  c.fillStyle = "#0b0716";
  c.beginPath(); c.roundRect(-w / 2, -h / 2, w, h, 20); c.fill();
  c.strokeStyle = "#f8fafc"; c.lineWidth = 3.5; c.stroke();

  const im = uri && HLP._imgCache ? HLP._imgCache[uri] : null;
  if (im && im.complete && im.naturalWidth) {
    c.save();
    c.beginPath(); c.roundRect(-w / 2 + 5, -h / 2 + 5, w - 10, h - 10, 16); c.clip();
    const zoom = 1.03 + 0.06 * Math.min(1, t / 3.5);
    const arImg = im.naturalWidth / im.naturalHeight;
    const arBox = (w - 10) / (h - 10);
    let dw = (w - 10) * zoom, dh = (h - 10) * zoom;
    if (arImg > arBox) dw = dh * arImg; else dh = dw / arImg;
    c.filter = "contrast(1.10) saturate(1.06)";
    c.drawImage(im, -dw / 2, -h / 2 + 5, dw, dh);
    c.filter = "none";
    const fg = c.createLinearGradient(0, h / 2 - 110, 0, h / 2);
    fg.addColorStop(0, "rgba(6,4,15,0)"); fg.addColorStop(1, "rgba(6,4,15,0.85)");
    c.fillStyle = fg; c.fillRect(-w / 2, h / 2 - 110, w, 110);
    c.restore();
  }

  if (label) {
    c.fillStyle = border;
    const lw = Math.min(w - 28, Math.max(130, label.length * 16 + 34));
    c.beginPath(); c.roundRect(-w / 2 + 14, h / 2 - 54, lw, 38, 10); c.fill();
    c.fillStyle = "#ffffff"; c.font = '900 20px "Segoe UI", sans-serif';
    c.textAlign = "left"; c.textBaseline = "middle";
    c.fillText(label.toUpperCase(), -w / 2 + 28, h / 2 - 34);
  }
  c.restore();
}

function drawEmbersAndRain(c, t, count = 42, mode = "embers") {
  c.save();
  for (let i = 0; i < count; i++) {
    const s = 17.3 + i * 29.1;
    const x = HLP.rand(s) * W;
    if (mode === "rain") {
      const y = ((HLP.rand(s + 2) * H + t * 1350) % (H + 80)) - 40;
      c.strokeStyle = i % 3 === 0 ? "rgba(168, 85, 247, 0.48)" : "rgba(244, 63, 94, 0.32)";
      c.lineWidth = 2.2;
      c.beginPath(); c.moveTo(x, y); c.lineTo(x - 14, y + 68); c.stroke();
    } else {
      const y = H - (((HLP.rand(s + 2) * H + t * (95 + HLP.rand(s + 5) * 140)) % H));
      const drift = Math.sin(t * 2.2 + i) * 24;
      const r = 2.0 + HLP.rand(s + 7) * 4.5;
      c.fillStyle = i % 4 === 0 ? "rgba(244, 63, 94, 0.72)" : "rgba(192, 132, 252, 0.75)";
      c.beginPath(); c.arc(x + drift, y, r, 0, Math.PI * 2); c.fill();
    }
  }
  c.restore();
}

function drawCursedSealRing(c, cx, cy, R, t, color = "#a855f7") {
  c.save();
  c.translate(cx, cy);
  c.rotate(t * 0.45);
  c.strokeStyle = color; c.globalAlpha = 0.72; c.lineWidth = 3.5;
  c.beginPath(); c.arc(0, 0, R, 0, Math.PI * 2); c.stroke();
  c.setLineDash([14, 10]);
  c.beginPath(); c.arc(0, 0, R * 0.84, 0, Math.PI * 2); c.stroke();
  c.setLineDash([]);
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    c.beginPath();
    c.moveTo(Math.cos(a) * R * 0.86, Math.sin(a) * R * 0.86);
    c.lineTo(Math.cos(a) * R * 0.98, Math.sin(a) * R * 0.98);
    c.stroke();
  }
  c.restore();
}
"""


def build_yami_deathnote_part1_beats() -> list[dict[str, str]]:
    """8 fast serialized recap beats: Death Note — Part 1/4."""
    return [
        {
            "anchor": "THE NOTEBOOK",
            "narration": "A bored genius finds a black notebook fallen straight from the sky.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep0 || HLP.assets.cover, t, dur, "push", "rgba(10,6,20,0.42)");
drawEmbersAndRain(ctx, t, 48, "rain");

// Floating eerie Death Note book descending slightly with crimson rim glow
const bobY = Math.sin(t * 2.5) * 12;
ctx.save();
ctx.translate(W * 0.5, 815 + bobY);
ctx.rotate(-0.08 + Math.sin(t * 1.4) * 0.03);
ctx.fillStyle = "rgba(168, 85, 247, 0.25)";
ctx.beginPath(); ctx.roundRect(-170, -230, 340, 460, 20); ctx.fill();
ctx.fillStyle = "#09070f"; ctx.strokeStyle = "#a855f7"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.roundRect(-155, -215, 310, 430, 14); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#f8fafc"; ctx.font = '900 44px "Georgia", serif'; ctx.textAlign = "center";
ctx.fillText("DEATH", 0, -35);
ctx.fillText("NOTE", 0, 22);
ctx.restore();

drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "40 SECONDS",
            "narration": "Write anyone's name inside, and they die in forty seconds.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep1 || HLP.assets.banner || HLP.assets.cover, t, dur, "pan_right", "rgba(18,6,20,0.58)");
drawEmbersAndRain(ctx, t, 38, "embers");

drawAnimeCharacterPanel(ctx, HLP.assets.char_light, 325, 825, 325, 425, "LIGHT YAGAMI", Math.min(1, p * 2.6), "#f43f5e", t);

// 40-second crimson countdown ring on right
const cx = 760, cy = 825, R = 148;
const secsLeft = Math.max(0, Math.round(HLP.lerp(40, 0, p)));
ctx.save();
ctx.strokeStyle = "rgba(244,63,94,0.25)"; ctx.lineWidth = 14;
ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
ctx.strokeStyle = "#f43f5e"; ctx.lineWidth = 14; ctx.lineCap = "round";
ctx.beginPath(); ctx.arc(cx, cy, R, -Math.PI * 0.5, -Math.PI * 0.5 + Math.PI * 2 * (1 - p)); ctx.stroke();
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: cx, y: cy + 16, "text-anchor": "middle", fill: "#ffffff", "font-size": 86, "font-weight": 900 }, `${secsLeft}s`));
svg.appendChild(HLP.svgEl("text", { x: cx, y: cy + 62, "text-anchor": "middle", fill: "#fda4af", "font-size": 22, "font-weight": 800, "letter-spacing": "0.14em" }, "HEART ATTACK"));
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "IT'S REAL",
            "narration": "Light tests it on a live hostage taker — and forty seconds later, he drops dead.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep2 || HLP.assets.cover, t, dur, "push", "rgba(12,6,22,0.58)");
drawEmbersAndRain(ctx, t, 36, "rain");

// Animated EKG heartbeat line turning flatline in crimson!
const flatAt = 0.58;
ctx.save();
ctx.strokeStyle = p > flatAt ? "#f43f5e" : "#22c55e";
ctx.lineWidth = 8; ctx.lineCap = "round";
ctx.beginPath();
for (let x = 110; x <= 970; x += 12) {
  const frac = (x - 110) / 860;
  let y = 835;
  if (frac < flatAt) {
    const phase = (frac * 18 - t * 3.5) % 1;
    if (phase > 0.42 && phase < 0.48) y -= 95;
    else if (phase > 0.48 && phase < 0.54) y += 72;
  }
  if (x === 110) ctx.moveTo(x, y); else ctx.lineTo(x, y);
}
ctx.stroke();
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: 540, y: 1020, "text-anchor": "middle", fill: p > flatAt ? "#f43f5e" : "#86efac", "font-size": 48, "font-weight": 900, "letter-spacing": "0.14em" }, p > flatAt ? "CONFIRMED • FATAL" : "LIVE BROADCAST"));
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "SHINIGAMI",
            "narration": "Days later, the god of death who dropped it appears right in his room.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep3 || HLP.assets.banner || HLP.assets.cover, t, dur, "tight_crop", "rgba(18,5,24,0.62)");
drawEmbersAndRain(ctx, t, 52, "embers");
drawCursedSealRing(ctx, W * 0.5, 815, 305, t, "#f43f5e");
drawCursedSealRing(ctx, W * 0.5, 815, 235, -t * 1.2, "#a855f7");
drawAnimeCharacterPanel(ctx, HLP.assets.char_ryuk, W * 0.5, 815, 390, 480, "RYUK • SHINIGAMI", Math.min(1, p * 2.4), "#f43f5e", t);
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "GOD OF JUSTICE",
            "narration": "Instead of burning it, Light decides to erase every criminal on Earth.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep4 || HLP.assets.cover, t, dur, "push", "rgba(12,4,20,0.62)");
drawEmbersAndRain(ctx, t, 42, "embers");
drawAnimeCharacterPanel(ctx, HLP.assets.char_light, W * 0.5, 760, 390, 460, "KIRA • NEW GOD", Math.min(1, p * 2.4), "#a855f7", t);

const victims = Math.round(HLP.lerp(1, 52, HLP.easeOutCubic(Math.min(1, p * 1.25))));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1175, "text-anchor": "middle", fill: "#f43f5e", "font-size": 76, "font-weight": 900 }, `${victims} NAMES`));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1222, "text-anchor": "middle", fill: "#e9d5ff", "font-size": 24, "font-weight": 800, "letter-spacing": "0.16em" }, "CRIMINALS ERASED"));
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "ENTER L",
            "narration": "Then the world's greatest unnamed detective challenges Kira on live TV.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.banner || HLP.assets.cover, t, dur, "pull", "rgba(8,5,18,0.72)");
drawAnimeCharacterPanel(ctx, HLP.assets.char_light, 295, 815, 340, 455, "KIRA", Math.min(1, p * 2.8), "#f43f5e", t);
drawAnimeCharacterPanel(ctx, HLP.assets.char_l, 785, 815, 340, 455, "L • DETECTIVE", Math.max(0, (p - 0.14) * 2.8), "#38bdf8", t);

const cutP = HLP.easeOutCubic(Math.min(1, p * 2.0));
ctx.save();
ctx.strokeStyle = "#f43f5e"; ctx.lineWidth = 10; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(575, 535); ctx.lineTo(HLP.lerp(575, 505, cutP), HLP.lerp(535, 1105, cutP)); ctx.stroke();
ctx.restore();
drawEmbersAndRain(ctx, t, 36, "embers");
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "THE TRAP",
            "narration": "Light takes the bait — and L immediately pinpoints his region in Japan.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.ep5 || HLP.assets.cover, t, dur, "tight_crop", "rgba(6,8,20,0.68)");
drawEmbersAndRain(ctx, t, 34, "rain");

// Crimson radar lock closing in around target
const cx = W * 0.5, cy = 825;
const rad = HLP.lerp(360, 128, HLP.easeOutCubic(Math.min(1, p * 1.15)));
ctx.save();
ctx.strokeStyle = "#f43f5e"; ctx.lineWidth = 6;
ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2); ctx.stroke();
ctx.strokeStyle = "rgba(56,189,248,0.55)"; ctx.lineWidth = 3;
ctx.beginPath(); ctx.moveTo(cx - 320, cy); ctx.lineTo(cx + 320, cy); ctx.moveTo(cx, cy - 320); ctx.lineTo(cx, cy + 320); ctx.stroke();
HLP.drawGlowCircle(ctx, cx, cy, 18, "#ffffff", "#f43f5e", 1);
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: cx, y: 1210, "text-anchor": "middle", fill: "#fda4af", "font-size": 44, "font-weight": 900, "letter-spacing": "0.14em" }, "KANTO, JAPAN"));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1255, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 24, "font-weight": 800, "letter-spacing": "0.16em" }, "TARGET LOCKED"));
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
        {
            "anchor": "FOLLOW FOR PART 2",
            "narration": "Now a deadly mind war begins — follow right now for part two.",
            "code": YAMI_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawAnimeBackdrop(ctx, HLP.assets.cover, t, dur, "pull", "rgba(10,6,20,0.68)");
drawEmbersAndRain(ctx, t, 52, "embers");

drawAnimeCharacterPanel(ctx, HLP.assets.char_light, 325, 730, 290, 380, "KIRA", 1, "#f43f5e", t);
drawAnimeCharacterPanel(ctx, HLP.assets.char_l, 755, 730, 290, 380, "L", 1, "#38bdf8", t);

// Pulsing violet cliffhanger CTA pill
const pulse = 1 + 0.05 * Math.sin(t * 9);
ctx.save();
ctx.translate(W * 0.5, 1145);
ctx.scale(pulse, pulse);
ctx.fillStyle = "#a855f7";
ctx.beginPath(); ctx.roundRect(-305, -52, 610, 104, 24); ctx.fill();
ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 4; ctx.stroke();
ctx.fillStyle = "#ffffff"; ctx.font = '900 40px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText("PART 2 NEXT  →  FOLLOW", 0, 2);
ctx.restore();
drawSeriesPill(svg, "DEATH NOTE", 1, 4);
"""
        },
    ]


def render_yami_v3_sample(
    output_mp4: Path = DEFAULT_OUTPUT_MP4,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if output_mp4.exists():
        output_mp4.unlink()
    raw_beats = build_yami_deathnote_part1_beats()

    print("[ARCVO V3] 1/4 Fetching free official AniList art + episode stills + characters (0 CF neurons)...", flush=True)
    ani = fetch_anilist_anime_assets("Death Note", ["Light Yagami", "Ryuk", "L Lawliet"])
    chars = ani.get("characters") or {}
    eps = ani.get("episodes") or []

    def _find_char(name: str) -> str:
        for k, v in chars.items():
            if name.lower() in k.lower():
                return v
        return ""

    assets: dict[str, str] = {
        "cover": ani.get("cover") or "",
        "banner": ani.get("banner") or "",
        "char_light": _find_char("Light"),
        "char_ryuk": _find_char("Ryuk"),
        "char_l": _find_char("L Lawliet") or _find_char("Lawliet"),
    }
    for i in range(6):
        assets[f"ep{i}"] = eps[i] if i < len(eps) else (ani.get("banner") or ani.get("cover") or "")

    for k in ("cover", "banner", "char_light", "char_ryuk", "char_l"):
        print(f"  - AniList '{k}': {'OK' if assets[k] else 'EMPTY'}", flush=True)
    print(f"  - AniList episodes fetched: {len(eps)}", flush=True)
    preload_uris = list({u for u in assets.values() if u})

    print("[ARCVO V3] 2/4 Synthesizing silence-trimmed Kokoro narration (verlo_deep)...", flush=True)
    tts = synthesize_text_segments(
        [b["narration"] for b in raw_beats],
        WORK_DIR / "tts",
        voice_preset="verlo_deep",
        speed=0.97,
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

    print(f"[ARCVO V3] 3/4 Mixing 5 Halal rain/wind SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="dark_anime",
        duration=duration,
        scene_starts=beat_starts,
    )

    payload = {
        "brand": "ARCVO",
        "niche": "dark_anime",
        "accent": "#a855f7",
        "accent_glow": "rgba(168, 85, 247, 0.58)",
        "duration": round(duration, 3),
        "words": tts["words"],
        "preload_uris": preload_uris,
        "assets": assets,
        "beats": payload_beats,
    }

    print("[ARCVO V3] 3.5/4 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="dark_anime")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "dark_anime", QA_DIR, use_llm=use_vision_qa)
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

    print(f"[ARCVO V3] 4/4 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[ARCVO V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_yami_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
