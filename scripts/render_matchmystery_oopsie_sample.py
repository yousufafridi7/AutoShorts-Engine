"""Render ~60s MatchMystery 3D Toon Diorama Sample (Oopsie-Build visual style + our hooks & loop)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from app.renderer import _launch_browser, capture_frame_jpeg, prepare_stage, render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments

STAGE_HTML = ROOT / "app" / "render_templates" / "matchmystery_toon3d_stage.html"
WORK_DIR = ROOT / "output" / "matchmystery_oopsie_sample"
STILLS_DIR = WORK_DIR / "stills"
OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\MatchMystery_OopsieStyle_Sample.mp4")

SEGMENTS = [
    "If you drop a billion-dollar football stadium in North London, grass dies in the shade while heavy NFL tackles destroy a real pitch in three hours.",
    "The fix? Tottenham didn't build one field... they sliced a ten-thousand-ton grass pitch into three giant steel trays.",
    "And instead of tearing down the stadium, the whole South Stand lifts open so all three trays roll straight under the street.",
    "In twenty-five minutes, Premier League grass disappears, exposing a full artificial NFL gridiron locked five feet below.",
    "The crazy part? Buried beneath concrete with zero sunlight, the grass survives inside a secret underground garage flooded with magenta grow lights.",
    "One weekend it hosts North London derbies, the next it holds concerts and American football, turning one pitch into a year-round money machine.",
    "So would you trust a three-piece sliding puzzle in a World Cup final, especially when you see what happens...",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills-only", action="store_true", help="Only render audio + capture 7 beat stills")
    args = parser.parse_args()

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    STILLS_DIR.mkdir(parents=True, exist_ok=True)
    payload_path = WORK_DIR / "payload.json"
    audio_path = WORK_DIR / "sound_final_norm.wav"

    if not payload_path.exists() or not audio_path.exists():
        print("[1/3] Synthesizing Kokoro voiceover (am_michael @ 1.07x)...", flush=True)
        voice = synthesize_text_segments(
            SEGMENTS,
            WORK_DIR,
            voice_preset="am_michael",
            speed=1.07,
        )
        duration = round(float(voice["duration_sec"]) + 0.12, 3)
        payload = {
            "duration": duration,
            "segments": voice["segment_timings"],
            "words": voice["words"],
        }
        payload_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print("[2/3] Mixing Halal stadium sound design + rounded SFX (-14 LUFS)...", flush=True)
        scene_starts = [s["start"] for s in voice["segment_timings"]]
        mix_halal_soundtrack(
            voice["mastered_wav"],
            WORK_DIR,
            niche="football",
            duration=duration,
            scene_starts=scene_starts,
        )
    else:
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        print(f"[Cache] Reusing audio + payload ({payload['duration']:.2f}s)", flush=True)

    dur = float(payload["duration"])
    print(f"Total duration: {dur:.2f}s | Segments: {len(payload['segments'])} | Words: {len(payload['words'])}", flush=True)

    # Always capture 7 key beat stills to verify WebGL 3D & HUD geometry cleanly
    console_errors: list[str] = []
    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
        page.on("console", lambda msg: console_errors.append(f"CONSOLE_{msg.type}: {msg.text}") if msg.type == "error" else None)
        cdp = page.context.new_cdp_session(page)
        prepare_stage(page, payload, stage_html=STAGE_HTML)

        for i, seg in enumerate(payload["segments"]):
            seg_start = float(seg["start"])
            seg_end = float(seg["end"])
            mid_t = seg_start + (seg_end - seg_start) * 0.58
            jpg = capture_frame_jpeg(page, cdp, mid_t)
            out_img = STILLS_DIR / f"beat_{i:02d}_mid.jpg"
            out_img.write_bytes(jpg)
        browser.close()

    print(f"Captured {len(payload['segments'])} stills in {STILLS_DIR} | Errors: {console_errors}", flush=True)
    if console_errors:
        raise RuntimeError(f"Browser errors detected: {console_errors}")

    if args.stills_only:
        return

    print(f"[3/3] Rendering 30fps 1080x1920 3D Toon MP4 -> {OUTPUT_MP4} ...", flush=True)
    render_video_mp4(payload, audio_path, OUTPUT_MP4, fps=30, stage_html=STAGE_HTML)
    size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
    print(f"DONE: {OUTPUT_MP4} ({size_mb:.2f} MB, {dur:.2f}s)", flush=True)


if __name__ == "__main__":
    main()
