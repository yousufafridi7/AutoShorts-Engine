"""Post-ready ~40s sample render using the real _build_render_payload pipeline."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_script
from app.worker import _build_render_payload

WORK_DIR = Path(__file__).resolve().parent.parent / "output" / "sample_40s"
OUTPUT_MP4 = Path.home() / "Desktop" / "sample_40s.mp4"

# ~92 words -> ~39-41 seconds at Kokoro speed 1.06 (with segment pauses)
SAMPLE_SCRIPT = {
    "hook": "What actually happens if the Sun vanishes right now?",
    "scenes": [
        {
            "narration": (
                "For eight full minutes, Earth feels completely normal. "
                "Sunlight needs five hundred seconds to cross one hundred fifty million kilometers of space."
            ),
            "layout": "planet_reveal",
            "parameters": {
                "kicker": "8 MINUTES OF LIGHT",
                "planet_name": "EARTH & SUNLIGHT",
                "scale_value": "150,000,000 KM",
                "fact_text": "500 seconds until total darkness",
            },
        },
        {
            "narration": (
                "Then the sky turns pitch black, and Earth loses its gravitational anchor, "
                "shooting straight into deep space at over one hundred thousand kilometers per hour."
            ),
            "layout": "solar_orbit_swallow",
            "parameters": {
                "body_name": "GRAVITY LOST",
                "scale_factor": "107,000 KM/H",
                "comparison_text": "Earth tangents straight into deep space",
            },
        },
        {
            "narration": (
                "Within a year, global temperatures plunge to minus one hundred degrees Celsius, "
                "freezing every ocean while deep hydrothermal vents shelter life beneath the ice."
            ),
            "layout": "scale_bar_counter",
            "parameters": {
                "label": "SURFACE TEMPERATURE",
                "target_value": -100,
                "unit": "°C",
                "subtext": "Oceans freeze from the top down",
                "fill_percent": 95,
            },
        },
    ],
}


def main():
    cfg = get_settings()
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/4] Synthesizing ~40s voice with Kokoro (am_michael, speed 1.06)...")
    voice_result = synthesize_script(SAMPLE_SCRIPT, WORK_DIR)
    print(f"      Voice duration: {voice_result['duration_sec']:.1f}s, words: {len(voice_result['words'])}")

    payload = _build_render_payload("space", SAMPLE_SCRIPT, voice_result, cfg)
    scene_starts = [s["start"] for s in payload["scenes"]]

    print("[2/4] Generating Halal soundtrack (space ambience + SFX)...")
    final_audio = mix_halal_soundtrack(
        voice_result["mastered_wav"],
        WORK_DIR,
        niche="space",
        duration=payload["duration"],
        scene_starts=scene_starts,
    )

    (WORK_DIR / "payload.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("[3/4] Rendering frames via Playwright CDP + H.264 encode...")
    render_video_mp4(payload, final_audio, OUTPUT_MP4)

    size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
    print(f"[4/4] Done! 40s sample: {OUTPUT_MP4} ({size_mb:.1f} MB, {payload['duration']:.1f}s)")


if __name__ == "__main__":
    main()

