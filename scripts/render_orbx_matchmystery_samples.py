"""Render 1 current-settings 1080x1920 30fps sample each for ORBX (space) and MatchMystery (football)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.channels import CHANNELS
from app.config import get_settings
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import get_ffmpeg_exe, synthesize_script
from app.worker import _build_render_payload

OUT_DESKTOP = Path(r"C:\Users\myous\Desktop\Shorts_Samples_4Ch")
WORK_ROOT = ROOT / "output" / "samples_4ch"
QA_DIR = WORK_ROOT / "qa"


def _build_samples() -> list[dict[str, Any]]:
    return [
        {
            "niche": "space",
            "filename": "05_ORBX_Space_Sample.mp4",
            "qa_prefix": "orbx",
            "script": {
                "hook": "NASA found a pitch-black alien world being eaten alive by its own star.",
                "scenes": [
                    {
                        "layout": "planet_reveal",
                        "narration": "Called WASP-12b, this scorching gas giant absorbs ninety-four percent of all starlight hitting its atmosphere.",
                        "parameters": {
                            "kicker": "EXOPLANET FILE",
                            "planet_name": "WASP-12b",
                            "scale_value": "94% LIGHT ABSORBED",
                            "fact_text": "Darker than fresh asphalt in deep space.",
                            "mood": "scary",
                        },
                    },
                    {
                        "layout": "scale_bar_counter",
                        "narration": "Its dayside blasts past four thousand degrees Fahrenheit, hot enough to rip gas molecules right apart.",
                        "parameters": {
                            "label": "SURFACE HEAT",
                            "target_value": 4000,
                            "unit": "°F",
                            "fill_percent": 95,
                            "subtext": "Hot enough to rip molecules apart.",
                        },
                    },
                    {
                        "layout": "solar_orbit_swallow",
                        "narration": "It orbits so close a full year takes just over one day, stretching it like an egg.",
                        "parameters": {
                            "body_name": "TIDAL STRETCH",
                            "scale_factor": "1.1 DAYS",
                            "comparison_text": "Stretched into an egg by gravity.",
                        },
                    },
                    {
                        "layout": "kinetic_headline",
                        "narration": "Astronomers estimate it only has about ten million years left before vanishing inside its star.",
                        "parameters": {
                            "kicker": "COUNTDOWN",
                            "headline": "10 MILLION YEARS LEFT",
                            "subtext": "Completely swallowed by its star.",
                            "light_flip": True,
                        },
                    },
                ],
            },
        },
        {
            "niche": "football",
            "filename": "06_MatchMystery_Football_Sample.mp4",
            "qa_prefix": "matchmystery",
            "script": {
                "hook": "One striker scored thirteen goals in a single World Cup, using borrowed boots.",
                "scenes": [
                    {
                        "layout": "player_stat_card",
                        "narration": "At the 1958 World Cup in Sweden, Frenchman Just Fontaine tore his own boots and borrowed a teammate's pair.",
                        "parameters": {
                            "kicker": "1958 RECORD",
                            "name": "Just Fontaine",
                            "jersey_number": "#17",
                            "stats": [
                                {"label": "GOALS", "value": "13"},
                                {"label": "MATCHES", "value": "6"},
                                {"label": "YEAR", "value": "1958"},
                                {"label": "STATUS", "value": "UNBROKEN"},
                            ],
                        },
                    },
                    {
                        "layout": "tactical_pitch_arrow",
                        "narration": "He scored in every single match he played, smashing four past reigning champions West Germany.",
                        "parameters": {
                            "kicker": "1958 SWEDEN",
                            "headline": "CLINICAL IN THE BOX",
                            "subtext": "Four goals in the third-place match alone.",
                        },
                    },
                    {
                        "layout": "score_timeline",
                        "narration": "He opened with a hat-trick against Paraguay, buried West Germany, and ended on thirteen total goals.",
                        "parameters": {
                            "events": [
                                {"time": "VS PAR", "team": "HAT-TRICK", "score": "3 GOALS"},
                                {"time": "VS GER", "team": "FOUR GOALS", "score": "4 GOALS"},
                                {"time": "TOTAL", "team": "6 GAMES", "score": "13 GOALS"},
                            ],
                        },
                    },
                    {
                        "layout": "trophy_spotlight",
                        "narration": "Sixty-eight years later, not even Pele, Ronaldo, or Mbappe has touched that single-tournament mark.",
                        "parameters": {
                            "year": "68 YEARS LATER",
                            "trophy_name": "GOLDEN BOOT RECORD",
                            "winner": "JUST FONTAINE",
                            "subtext": "Not even Pelé, Ronaldo, or Mbappé beat it.",
                            "light_flip": True,
                        },
                    },
                ],
            },
        },
    ]


def main() -> None:
    cfg = get_settings()
    OUT_DESKTOP.mkdir(parents=True, exist_ok=True)
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    for spec in _build_samples():
        niche = spec["niche"]
        ch = CHANNELS[niche]
        wdir = WORK_ROOT / niche
        wdir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== RENDERING {niche} ({ch['label']}) ===", flush=True)

        voice_res = synthesize_script(
            spec["script"],
            wdir,
            voice_preset=str(ch["voice_preset"]),
            speed=float(ch["voice_speed"]),
        )
        payload = _build_render_payload(niche, spec["script"], voice_res, cfg)
        scene_starts = [s["start"] for s in payload["scenes"]]
        final_audio = mix_halal_soundtrack(
            voice_res["mastered_wav"],
            wdir,
            niche=niche,
            duration=payload["duration"],
            scene_starts=scene_starts,
        )
        out_mp4 = OUT_DESKTOP / spec["filename"]
        render_video_mp4(payload, final_audio, out_mp4)

        dur = float(payload["duration"])
        for idx, frac in enumerate((0.14, 0.45, 0.85)):
            ts = max(0.5, min(dur - 0.5, dur * frac))
            qa_png = QA_DIR / f"qa_{spec['qa_prefix']}_{idx+1}.png"
            subprocess.run(
                [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(out_mp4), "-frames:v", "1", str(qa_png)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(
            f"DONE: {out_mp4.name} | {len(payload['scenes'])} beats | {dur:.1f}s | {mb:.2f} MB",
            flush=True,
        )


if __name__ == "__main__":
    main()
