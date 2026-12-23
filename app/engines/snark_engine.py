"""Channel 6/6 Engine — SNARK. V3 (Sarcastic Animated Cartoon Comedy).

Features:
  - 100% animated bold-ink pop-art vector cartoon engine (0 Cloudflare neurons!)
  - Rotating comic sunburst backgrounds, halftone dots, thick `#111111` ink outlines
  - Expressive animated cartoon characters (bobbing, squash/stretch, talking mouths,
    sweat drops, waving arms, shock/smug/angry eyes)
  - Bouncy comic speech bubbles, jagged starburst explosions (`KABOOM!`, `APPROVED!`),
    flying papers/bolts/cash, and animated rockets/planets
  - Silence-trimmed Kokoro `am_michael` (`1.08`) + 5 Halal SFX + Live 2x2 Vision QA

Sample output: C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\06_SNARK_V3.mp4 (24fps)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\06_SNARK_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_snark_v3"
WORK_DIR = ROOT_DIR / "output" / "work_snark_v3"

SNARK_PREAMBLE = r"""
function drawComicBg(c, t, bgCol = "#facc15", rayCol = "rgba(255, 253, 245, 0.34)") {
  c.fillStyle = bgCol;
  c.fillRect(0, 0, W, H);
  // Rotating pop-art sunburst rays
  c.save();
  c.translate(W * 0.5, 830);
  c.rotate(t * 0.14);
  const rays = 14;
  c.fillStyle = rayCol;
  for (let i = 0; i < rays; i++) {
    const a0 = (i / rays) * Math.PI * 2;
    const a1 = a0 + Math.PI / rays;
    c.beginPath();
    c.moveTo(0, 0);
    c.arc(0, 0, 1400, a0, a1);
    c.closePath();
    c.fill();
  }
  c.restore();

  // Subtle bold comic panel frame
  c.strokeStyle = "#111111";
  c.lineWidth = 14;
  c.strokeRect(24, 24, W - 48, H - 48);
}

function drawCartoonChar(c, cx, cy, sc = 1, opts = {}, t = 0) {
  const { outfit = "#ffffff", tie = "#f43f5e", mood = "shock", hair = "#111111", skin = "#fcd5b5", wave = 1, flip = 1 } = opts;
  const bob = Math.sin(t * 5.2) * 7;
  const talk = Math.abs(Math.sin(t * 14));
  c.save();
  c.translate(cx, cy + bob);
  c.scale(sc * flip, sc);
  c.strokeStyle = "#111111";
  c.lineWidth = 6.5;
  c.lineJoin = "round";
  c.lineCap = "round";

  // Arms waving dynamically
  const armWave = Math.sin(t * 8.5) * 0.38 * wave;
  c.save(); c.translate(-74, 34); c.rotate(-0.45 + armWave);
  c.fillStyle = outfit; c.beginPath(); c.roundRect(-20, -14, 40, 118, 20); c.fill(); c.stroke();
  c.fillStyle = skin; c.beginPath(); c.arc(0, 112, 22, 0, Math.PI * 2); c.fill(); c.stroke();
  c.restore();

  c.save(); c.translate(74, 34); c.rotate(0.45 - armWave);
  c.fillStyle = outfit; c.beginPath(); c.roundRect(-20, -14, 40, 118, 20); c.fill(); c.stroke();
  c.fillStyle = skin; c.beginPath(); c.arc(0, 112, 22, 0, Math.PI * 2); c.fill(); c.stroke();
  c.restore();

  // Torso
  c.fillStyle = outfit;
  c.beginPath(); c.roundRect(-78, 12, 156, 175, 42); c.fill(); c.stroke();
  if (tie) {
    c.fillStyle = tie;
    c.beginPath(); c.moveTo(0, 16); c.lineTo(-18, 92); c.lineTo(0, 130); c.lineTo(18, 92); c.closePath(); c.fill(); c.stroke();
  }

  // Head
  c.fillStyle = skin;
  c.beginPath(); c.arc(0, -68, 86, 0, Math.PI * 2); c.fill(); c.stroke();
  // Hair cap
  c.fillStyle = hair;
  c.beginPath(); c.arc(0, -86, 86, Math.PI * 0.96, Math.PI * 2.04); c.fill(); c.stroke();

  // Expressive eyes
  const eyeR = mood === "shock" ? 20 : 14;
  c.fillStyle = "#ffffff";
  c.beginPath(); c.arc(-28, -68, eyeR, 0, Math.PI * 2); c.fill(); c.stroke();
  c.beginPath(); c.arc(28, -68, eyeR, 0, Math.PI * 2); c.fill(); c.stroke();
  c.fillStyle = "#111111";
  c.beginPath(); c.arc(-28, -68, mood === "shock" ? 6 : 8, 0, Math.PI * 2); c.fill();
  c.beginPath(); c.arc(28, -68, mood === "shock" ? 6 : 8, 0, Math.PI * 2); c.fill();

  // Eyebrows
  c.beginPath();
  if (mood === "angry") {
    c.moveTo(-48, -104); c.lineTo(-10, -90); c.moveTo(48, -104); c.lineTo(10, -90);
  } else if (mood === "smug") {
    c.moveTo(-48, -96); c.lineTo(-10, -92); c.moveTo(10, -102); c.lineTo(48, -92);
  } else {
    c.moveTo(-48, -106); c.lineTo(-14, -100); c.moveTo(48, -106); c.lineTo(14, -100);
  }
  c.stroke();

  // Animated mouth
  c.fillStyle = "#111111";
  if (mood === "shock") {
    c.beginPath(); c.ellipse(0, -24, 24, 16 + talk * 14, 0, 0, Math.PI * 2); c.fill();
  } else if (mood === "smug") {
    c.beginPath(); c.moveTo(-26, -24); c.quadraticCurveTo(8, -10, 32, -30); c.stroke();
  } else {
    c.beginPath(); c.roundRect(-24, -30, 48, 12 + talk * 12, 8); c.fill();
  }

  // Flying cartoon sweat drops when panicking
  if (mood === "shock" || mood === "sweat") {
    const sy = -110 + ((t * 90) % 50);
    c.fillStyle = "#38bdf8";
    c.beginPath(); c.ellipse(98, sy, 10, 18, 0.25, 0, Math.PI * 2); c.fill(); c.stroke();
  }
  c.restore();
}

function drawSpeechBubble(c, cx, cy, text, enterP = 1, w = 360) {
  const sc = HLP.lerp(0.65, 1.0, HLP.easeOutBack(HLP.clamp(enterP, 0, 1)));
  c.save();
  c.translate(cx, cy);
  c.scale(sc, sc);
  const h = 92;
  c.fillStyle = "#111111";
  c.beginPath(); c.roundRect(-w / 2 + 8, -h / 2 + 8, w, h, 24); c.fill();
  c.fillStyle = "#fffdf5"; c.strokeStyle = "#111111"; c.lineWidth = 6;
  c.beginPath(); c.roundRect(-w / 2, -h / 2, w, h, 24); c.fill(); c.stroke();
  c.fillStyle = "#111111"; c.font = '900 32px "Segoe UI", sans-serif';
  c.textAlign = "center"; c.textBaseline = "middle";
  c.fillText(text, 0, 2);
  c.restore();
}

function drawRocket(c, x, y, angle = 0, sc = 1, t = 0) {
  c.save();
  c.translate(x, y);
  c.rotate(angle);
  c.scale(sc, sc);
  c.strokeStyle = "#111111"; c.lineWidth = 6; c.lineJoin = "round";
  // Animated flame flicker
  const fl = 48 + Math.sin(t * 28) * 18;
  c.fillStyle = "#f97316";
  c.beginPath(); c.moveTo(-22, 68); c.lineTo(0, 68 + fl); c.lineTo(22, 68); c.closePath(); c.fill(); c.stroke();
  // Fins
  c.fillStyle = "#f43f5e";
  c.beginPath(); c.moveTo(-36, 30); c.lineTo(-68, 76); c.lineTo(-26, 68); c.closePath(); c.fill(); c.stroke();
  c.beginPath(); c.moveTo(36, 30); c.lineTo(68, 76); c.lineTo(26, 68); c.closePath(); c.fill(); c.stroke();
  // Body
  c.fillStyle = "#fffdf5";
  c.beginPath(); c.moveTo(0, -108); c.quadraticCurveTo(46, -42, 36, 68); c.lineTo(-36, 68); c.quadraticCurveTo(-46, -42, 0, -108); c.closePath(); c.fill(); c.stroke();
  // Window
  c.fillStyle = "#38bdf8"; c.beginPath(); c.arc(0, -24, 20, 0, Math.PI * 2); c.fill(); c.stroke();
  c.restore();
}

function drawComicBurst(c, cx, cy, R, text, fill = "#f43f5e", t = 0) {
  const pulse = 1 + 0.06 * Math.sin(t * 14);
  c.save();
  c.translate(cx, cy);
  c.scale(pulse, pulse);
  c.fillStyle = fill; c.strokeStyle = "#111111"; c.lineWidth = 8;
  c.beginPath();
  const spikes = 14;
  for (let i = 0; i < spikes * 2; i++) {
    const r = i % 2 === 0 ? R : R * 0.66;
    const a = (i / (spikes * 2)) * Math.PI * 2;
    if (i === 0) c.moveTo(Math.cos(a) * r, Math.sin(a) * r);
    else c.lineTo(Math.cos(a) * r, Math.sin(a) * r);
  }
  c.closePath(); c.fill(); c.stroke();
  c.fillStyle = "#fffdf5"; c.strokeStyle = "#111111"; c.lineWidth = 5;
  c.font = '900 72px "Segoe UI", sans-serif'; c.textAlign = "center"; c.textBaseline = "middle";
  c.strokeText(text, 0, 4); c.fillText(text, 0, 4);
  c.restore();
}
"""


def build_snark_v3_beats() -> list[dict[str, str]]:
    """8 hilarious animated cartoon beats: $125M Mars Climate Orbiter Unit Typo."""
    return [
        {
            "anchor": "$125M TYPO",
            "narration": "NASA lost a hundred twenty-five million dollar orbiter over one unit typo.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#facc15", "rgba(255,253,245,0.40)");
drawRocket(ctx, 765, 760 + Math.sin(t * 6) * 20, 0.28 + Math.sin(t * 10) * 0.08, 1.35, t);
drawCartoonChar(ctx, 320, 940, 1.45, { outfit: "#ffffff", tie: "#2563eb", mood: "shock", wave: 1.5 }, t);
drawSpeechBubble(ctx, 330, 585, "WAIT... WHAT?!", Math.min(1, p * 3.0), 340);
"""
        },
        {
            "anchor": "286 DAYS IN SPACE",
            "narration": "For ten months, the probe cruised smoothly across space toward Mars.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#14b8a6", "rgba(255,253,245,0.20)");
// Cartoon Earth (left) & confused Cartoon Mars (right)
ctx.save(); ctx.strokeStyle = "#111111"; ctx.lineWidth = 7;
ctx.fillStyle = "#2563eb"; ctx.beginPath(); ctx.arc(210, 920, 110, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#22c55e"; ctx.beginPath(); ctx.ellipse(190, 895, 48, 34, -0.3, 0, Math.PI * 2); ctx.fill();
ctx.fillStyle = "#f97316"; ctx.beginPath(); ctx.arc(870, 720, 128, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
// Goofy eyes on Mars
ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(835, 705, 18, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.beginPath(); ctx.arc(895, 705, 18, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#111111"; ctx.beginPath(); ctx.arc(828, 705, 7, 0, Math.PI * 2); ctx.fill();
ctx.beginPath(); ctx.arc(888, 705, 7, 0, Math.PI * 2); ctx.fill();
// Dashed trajectory arc
ctx.setLineDash([18, 16]); ctx.strokeStyle = "#fffdf5"; ctx.lineWidth = 8;
ctx.beginPath(); ctx.moveTo(295, 860); ctx.quadraticCurveTo(540, 560, 770, 720); ctx.stroke(); ctx.setLineDash([]);
ctx.restore();
const rx = HLP.lerp(295, 740, p), ry = HLP.lerp(860, 690, p) - Math.sin(p * Math.PI) * 140;
drawRocket(ctx, rx, ry, 1.15, 0.9, t);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1235, "text-anchor": "middle", fill: "#111111", "font-size": 52, "font-weight": 900 }, `${Math.round(HLP.lerp(1, 286, p))} DAYS LATER`));
"""
        },
        {
            "anchor": "POUNDS VS NEWTONS",
            "narration": "One team coded pounds of force — while NASA assumed metric newtons.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#f43f5e", "rgba(255,253,245,0.22)");
// Bold ink center divider
ctx.fillStyle = "#111111"; ctx.fillRect(W * 0.5 - 8, 420, 16, 860);
drawCartoonChar(ctx, 270, 910, 1.32, { outfit: "#fffdf5", tie: "#f43f5e", mood: "angry", wave: 1.6 }, t);
drawCartoonChar(ctx, 810, 910, 1.32, { outfit: "#38bdf8", tie: "#111111", mood: "angry", flip: -1, wave: 1.6 }, t);
drawSpeechBubble(ctx, 270, 585, "POUNDS! (LB)", Math.min(1, p * 3.0), 310);
drawSpeechBubble(ctx, 810, 585, "NEWTONS! (N)", Math.min(1, (p - 0.12) * 3.0), 320);
"""
        },
        {
            "anchor": "NOBODY CHECKED",
            "narration": "Two teams of rocket scientists spent a year never checking the math.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#fffdf5", "rgba(250,204,21,0.45)");
drawCartoonChar(ctx, 300, 880, 1.25, { outfit: "#facc15", tie: "#111111", mood: "smug", wave: 0.7 }, t);
drawCartoonChar(ctx, 780, 880, 1.25, { outfit: "#22c55e", tie: "#111111", mood: "smug", flip: -1, wave: 0.7 }, t);
// Desk bar
ctx.fillStyle = "#78350f"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 7;
ctx.beginPath(); ctx.roundRect(110, 1020, 860, 150, 20); ctx.fill(); ctx.stroke();
// Slamming giant APPROVED comic stamp!
const sc = HLP.lerp(2.2, 1.0, HLP.easeOutBack(HLP.clamp((p - 0.18) / 0.32, 0, 1)));
ctx.save(); ctx.translate(W * 0.5, 650); ctx.rotate(-0.14); ctx.scale(sc, sc);
ctx.fillStyle = "#22c55e"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 9;
ctx.beginPath(); ctx.roundRect(-240, -68, 480, 136, 18); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#fffdf5"; ctx.font = '900 66px "Segoe UI", sans-serif'; ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText("APPROVED!", 0, 4);
ctx.restore();
"""
        },
        {
            "anchor": "TOO LOW!",
            "narration": "So the orbiter dipped fifty-seven kilometers too low into Mars.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#f97316", "rgba(255,253,245,0.22)");
// Safe vs Danger altitude lines
ctx.save(); ctx.setLineDash([16, 12]); ctx.lineWidth = 7;
ctx.strokeStyle = "#22c55e"; ctx.beginPath(); ctx.moveTo(80, 620); ctx.lineTo(1000, 620); ctx.stroke();
ctx.strokeStyle = "#111111"; ctx.beginPath(); ctx.moveTo(80, 1020); ctx.lineTo(1000, 1020); ctx.stroke();
ctx.setLineDash([]); ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 120, y: 600, fill: "#111111", "font-size": 30, "font-weight": 900 }, "SAFE: 110 KM"));
svg.appendChild(HLP.svgEl("text", { x: 120, y: 1000, fill: "#111111", "font-size": 32, "font-weight": 900 }, "DANGER: 57 KM"));

const ry = HLP.lerp(560, 1060, HLP.easeInCubic(p));
drawRocket(ctx, 560 + Math.sin(t * 18) * 14, ry, 2.75, 1.35, t);
"""
        },
        {
            "anchor": "INSTANT BARBECUE",
            "narration": "In seconds, friction turned a hundred twenty-five million dollars into confetti.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#facc15", "rgba(244,63,94,0.34)");
drawComicBurst(ctx, W * 0.5, 830, 340, "KABOOM!", "#f43f5e", t);
// Flying cartoon confetti bills & bolts
for (let i = 0; i < 18; i++) {
  const ang = (i / 18) * Math.PI * 2 + t * 0.8;
  const dist = 160 + ((t * 360 + i * 31) % 360);
  ctx.save(); ctx.translate(W * 0.5 + Math.cos(ang) * dist, 830 + Math.sin(ang) * dist); ctx.rotate(t * 5 + i);
  ctx.fillStyle = i % 2 === 0 ? "#22c55e" : "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 4;
  ctx.fillRect(-20, -10, 40, 20); ctx.strokeRect(-20, -10, 40, 20);
  ctx.restore();
}
"""
        },
        {
            "anchor": "MY BAD",
            "narration": "The official report basically blamed inches versus centimeters.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#fffdf5", "rgba(20,184,166,0.22)");
drawCartoonChar(ctx, W * 0.5, 920, 1.55, { outfit: "#1e293b", tie: "#facc15", mood: "sweat", wave: 0.9 }, t);
drawSpeechBubble(ctx, W * 0.5, 550, "OOPS. MY BAD.", Math.min(1, p * 3.0), 420);
// Podium
ctx.fillStyle = "#facc15"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 8;
ctx.beginPath(); ctx.roundRect(270, 1080, 540, 165, 20); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#111111"; ctx.font = '900 38px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("PRESS BRIEFING", W * 0.5, 1170);
"""
        },
        {
            "anchor": "USE METRIC",
            "narration": "Next time you fail math, at least it didn't cost a Mars probe.",
            "code": SNARK_PREAMBLE + r"""
const p = HLP.clamp(t / dur, 0, 1);
drawComicBg(ctx, t, "#facc15", "rgba(255,253,245,0.40)");
drawCartoonChar(ctx, W * 0.5, 880, 1.55, { outfit: "#f43f5e", tie: "#fffdf5", mood: "smug", wave: 1.2 }, t);
drawSpeechBubble(ctx, W * 0.5, 520, "TRUE STORIES.", Math.min(1, p * 3.0), 420);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1245, "text-anchor": "middle", fill: "#111111", "font-size": 40, "font-weight": 900, "letter-spacing": "0.06em" }, "TERRIBLE DECISIONS."));
"""
        },
    ]


def render_snark_v3_sample(
    output_mp4: Path = DEFAULT_OUTPUT_MP4,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if output_mp4.exists():
        output_mp4.unlink()
    raw_beats = build_snark_v3_beats()

    print("[SNARK. V3] 1/3 Synthesizing silence-trimmed Kokoro narration (am_michael)...", flush=True)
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
            "bg_uri": "",
            "code": b["code"],
        })

    print(f"[SNARK. V3] 2/3 Mixing 5 Halal studio SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="sarcastic_cartoon",
        duration=duration,
        scene_starts=beat_starts,
    )

    payload = {
        "brand": "SNARK.",
        "niche": "sarcastic_cartoon",
        "accent": "#facc15",
        "accent_glow": "rgba(250, 204, 21, 0.58)",
        "anchor_bg": "#111111",
        "duration": round(duration, 3),
        "words": tts["words"],
        "beats": payload_beats,
    }

    print("[SNARK. V3] 2.5/3 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="sarcastic_cartoon")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "sarcastic_cartoon", QA_DIR, use_llm=use_vision_qa)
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

    print(f"[SNARK. V3] 3/3 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[SNARK. V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_snark_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
