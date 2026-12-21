"""Render upgraded dead-center Flux-powered samples for ORBX (space) and MatchMystery (football)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.channels import CHANNELS
from app.config import get_settings
from app.media_gen import generate_football_backdrop_uri, generate_space_keyframe_uri
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import get_ffmpeg_exe, synthesize_script
from app.worker import _build_render_payload

OUT_DESKTOP = Path(r"C:\Users\myous\Desktop\Shorts_Samples_4Ch")
WORK_ROOT = ROOT / "output" / "samples_4ch"
QA_DIR = WORK_ROOT / "qa"


def _load_dotenv_cf_creds() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k in ("CF_ACCOUNT_ID", "CF_API_TOKEN") and not os.environ.get(k):
            os.environ[k] = v.strip().strip('"').strip("'")


def _build_samples() -> list[dict[str, Any]]:
    print("=== PREFETCHING FLUX SPACE & FOOTBALL BACKDROPS ($0.00) ===", flush=True)
    sp_1 = generate_space_keyframe_uri("pitch black obsidian hot Jupiter exoplanet WASP-12b being torn apart by fiery orange host star, swirling plasma bridge pulled into star, awe inspiring deep space")
    sp_2 = generate_space_keyframe_uri("close-up of a pitch black exoplanet absorbing light with razor thin glowing amber molten horizon rim, deep indigo cosmic void")
    sp_3 = generate_space_keyframe_uri("massive blazing solar flare corona erupting near a dark gas giant planet, intense golden amber and electric cyan plasma shockwaves")
    sp_4 = generate_space_keyframe_uri("egg shaped tidally distorted dark exoplanet orbiting perilously close to a gigantic radiant yellow orange star, dramatic gas tail trailing into star")
    sp_5 = generate_space_keyframe_uri("dramatic deep space wide shot of a star slowly swallowing a dark glowing planet into blazing light, cosmic finale")
    print(f"  [ORBX Flux] got {sum(1 for x in (sp_1,sp_2,sp_3,sp_4,sp_5) if x)}/5 JPEGs", flush=True)

    fb_1 = generate_football_backdrop_uri("dramatic 1958 vintage night football stadium pitch with towering bright floodlights cutting through dark misty air, emerald grass perspective, empty arena")
    fb_2 = generate_football_backdrop_uri("moody dark emerald football pitch center circle at night under golden stadium spotlights, fine rain droplets illuminated in beams")
    fb_3 = generate_football_backdrop_uri("high angle atmospheric view of a dark night soccer stadium illuminated by soft green turf lights and misty beams")
    fb_4 = generate_football_backdrop_uri("dramatic night football goal net backlit by bright stadium floodlights, dark emerald bokeh stadium crowd behind")
    fb_5 = generate_football_backdrop_uri("single dramatic warm golden spotlight beam shining down on empty emerald football turf at midnight in misty stadium")
    print(f"  [MatchMystery Flux] got {sum(1 for x in (fb_1,fb_2,fb_3,fb_4,fb_5) if x)}/5 JPEGs", flush=True)

    return [
        {
            "niche": "space",
            "filename": "05_ORBX_Space_Sample.mp4",
            "qa_prefix": "orbx",
            "hook_params": {"image_data_uri": sp_1},
            "script": {
                "hook": "NASA found a pitch-black alien world being eaten alive by its own star.",
                "scenes": [
                    {
                        "layout": "planet_reveal",
                        "narration": "Called WASP-12b, this scorching gas giant absorbs ninety-four percent of all starlight hitting its atmosphere.",
                        "parameters": {
                            "kicker": "ORBX // EXOPLANET",
                            "planet_name": "WASP-12b",
                            "scale_value": "94% LIGHT ABSORBED",
                            "fact_text": "Darker than fresh asphalt in deep space.",
                            "image_data_uri": sp_2,
                        },
                    },
                    {
                        "layout": "scale_bar_counter",
                        "narration": "Its dayside blasts past four thousand degrees Fahrenheit, hot enough to rip gas molecules right apart.",
                        "parameters": {
                            "label": "DAYSIDE TEMPERATURE",
                            "target_value": 4000,
                            "unit": "°F",
                            "fill_percent": 94,
                            "subtext": "Hot enough to rip molecules apart.",
                            "image_data_uri": sp_3,
                        },
                    },
                    {
                        "layout": "solar_orbit_swallow",
                        "narration": "It orbits so close a full year takes just over one day, stretching it like an egg.",
                        "parameters": {
                            "body_name": "TIDAL STRETCH",
                            "scale_factor": "1.1 DAYS",
                            "comparison_text": "Stretched into an egg by gravity.",
                            "image_data_uri": sp_4,
                        },
                    },
                    {
                        "layout": "kinetic_headline",
                        "narration": "Astronomers estimate it only has about ten million years left before vanishing inside its star.",
                        "parameters": {
                            "kicker": "ORBX // COUNTDOWN",
                            "headline": "10 MILLION YEARS LEFT",
                            "subtext": "Completely swallowed by its star.",
                            "image_data_uri": sp_5,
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
            "hook_params": {"bg_data_uri": fb_1},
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
                            "team_color": "#2563EB",
                            "team_accent": "#FACC15",
                            "bg_data_uri": fb_2,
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
                            "team_a_color": "#2563EB",
                            "team_b_color": "#F8FAFC",
                            "team_a_label": "FRANCE",
                            "team_b_label": "W. GERMANY",
                            "star_player": "FONTAINE #17",
                            "bg_data_uri": fb_3,
                        },
                    },
                    {
                        "layout": "score_timeline",
                        "narration": "He opened with a hat-trick against Paraguay, buried West Germany, and ended on thirteen total goals.",
                        "parameters": {
                            "bg_data_uri": fb_4,
                            "photo_query": "Råsunda Stadium",
                            "photo_caption": "Råsunda Stadium · Sweden 1958",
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
                            "bg_data_uri": fb_5,
                            "light_flip": True,
                        },
                    },
                ],
            },
        },
    ]


def main() -> None:
    _load_dotenv_cf_creds()
    cfg = get_settings()
    OUT_DESKTOP.mkdir(parents=True, exist_ok=True)
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    only = set(sys.argv[1:])
    for spec in _build_samples():
        niche = spec["niche"]
        if only and niche not in only:
            continue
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
        if payload["scenes"] and spec.get("hook_params"):
            payload["scenes"][0]["params"].update(spec["hook_params"])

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

        for idx, sc in enumerate(payload["scenes"]):
            mid_t = sc["start"] + (sc["end"] - sc["start"]) * 0.55
            qa_png = QA_DIR / f"qa_{spec['qa_prefix']}_b{idx+1}.png"
            subprocess.run(
                [ffmpeg, "-y", "-ss", f"{mid_t:.2f}", "-i", str(out_mp4), "-frames:v", "1", str(qa_png)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(
            f"DONE: {out_mp4.name} | {len(payload['scenes'])} beats | {payload['duration']:.1f}s | {mb:.2f} MB",
            flush=True,
        )


if __name__ == "__main__":
    main()
