"""Render 1 fresh upgraded V2 sample for each of the 6 AutoShorts channels to Desktop/Shorts_Samples_V2."""

from __future__ import annotations

import base64
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Load .env cleanly before importing settings
_env_file = ROOT / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        _s = _line.strip()
        if _s and not _s.startswith("#") and "=" in _s:
            _k, _v = _s.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

from app.channels import CHANNELS
from app.config import get_settings
from app.media_gen import (
    fetch_nasa_space_photo_uri,
    fetch_satellite_tiles,
    fetch_wikimedia_photo_uri,
)
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import get_ffmpeg_exe, synthesize_script
from app.worker import _build_render_payload

OUT_DESKTOP = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2")
QA_DIR = ROOT / "output" / "qa_v2_6ch"
WORK_DIR = ROOT / "output" / "samples_v2_work"
FLUX_CACHE = ROOT / "output" / "flux_cache"


def _cached_jpegs(count: int, offset: int = 0) -> list[str]:
    files = sorted([p for p in FLUX_CACHE.glob("*.jpg") if p.stat().st_size > 15_000])
    out: list[str] = []
    if not files:
        return out
    for i in range(count):
        p = files[(offset + i) % len(files)]
        out.append("data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode("ascii"))
    return out


def _build_cases() -> list[dict[str, Any]]:
    print("=== PREFETCHING FREE REAL MEDIA (NASA + ESRI + WIKIMEDIA = 0 CF NEURONS) ===", flush=True)
    nasa_ns = fetch_nasa_space_photo_uri("neutron star pulsar") or fetch_nasa_space_photo_uri("nebula")
    nasa_bh = fetch_nasa_space_photo_uri("black hole accretion disk")
    nasa_jw = fetch_nasa_space_photo_uri("james webb deep field")
    print(f"  [NASA] ns={len(nasa_ns)//1024}KB bh={len(nasa_bh)//1024}KB jw={len(nasa_jw)//1024}KB", flush=True)

    sat_hormuz = fetch_satellite_tiles(56.25, 26.57, zoom=7, grid_cols=4, grid_rows=6)
    photo_hormuz = fetch_wikimedia_photo_uri("Strait of Hormuz")
    photo_holmes = fetch_wikimedia_photo_uri("Elizabeth Holmes")
    photo_aston = fetch_wikimedia_photo_uri("Ken Aston")
    photo_wembley = fetch_wikimedia_photo_uri("Wembley Stadium")
    print(f"  [Wiki] hormuz={len(photo_hormuz)//1024}KB holmes={len(photo_holmes)//1024}KB aston={len(photo_aston)//1024}KB wembley={len(photo_wembley)//1024}KB", flush=True)

    cached_anime = _cached_jpegs(4, offset=0)
    cached_stad = _cached_jpegs(2, offset=4)

    return [
        {
            "niche": "space",
            "filename": "01_ORBX_V2_Sample.mp4",
            "script": {
                "hook": "One teaspoon of this star weighs 6 billion tons.",
                "scenes": [
                    {
                        "layout": "planet_reveal",
                        "narration": "A neutron star crushes more mass than our Sun into a city 12 miles wide.",
                        "parameters": {"kicker": "ORBX // NASA ARCHIVE", "planet_name": "NEUTRON STAR", "scale_value": "12 MILES WIDE", "fact_text": "More mass than the entire Sun.", "image_data_uri": nasa_ns},
                    },
                    {
                        "layout": "scale_bar_counter",
                        "narration": "Its magnetic field bends light and rips atoms straight off nearby worlds.",
                        "parameters": {"label": "ONE TEASPOON", "target_value": 6, "unit": "B TONS", "fill_percent": 95, "subtext": "Would punch straight through Earth.", "image_data_uri": nasa_bh},
                    },
                    {
                        "layout": "solar_orbit_swallow",
                        "narration": "Spinning hundreds of times per second, it fires beams visible across galaxies.",
                        "parameters": {"body_name": "PULSAR BEAMS", "scale_factor": "716 / SEC", "comparison_text": "Faster than a kitchen blender.", "image_data_uri": nasa_jw},
                    },
                    {
                        "layout": "kinetic_headline",
                        "narration": "If one drifted close, Earth would unravel before you could blink.",
                        "parameters": {"kicker": "ORBX", "headline": "PURE COSMIC DENSITY", "subtext": "Real NASA JWST & Hubble imagery.", "light_flip": True},
                    },
                ],
            },
        },
        {
            "niche": "football",
            "filename": "02_MatchMystery_V2_Sample.mp4",
            "script": {
                "hook": "One London traffic light invented football's most dreaded card.",
                "scenes": [
                    {
                        "layout": "player_stat_card",
                        "narration": "In 1966, referee boss Ken Aston watched a violent match descend into chaos.",
                        "parameters": {
                            "kicker": "1966 REFEREE BOSS",
                            "name": "Ken Aston",
                            "image_data_uri": photo_aston,
                            "bg_data_uri": cached_stad[0] if cached_stad else "",
                            "team_color": "#EF4444",
                            "team_accent": "#FACC15",
                            "stats": [{"label": "MATCH", "value": "ENG vs ARG"}, {"label": "YEAR", "value": "1966"}, {"label": "ROLE", "value": "REFEREE"}, {"label": "RULE", "value": "BORN"}],
                        },
                    },
                    {
                        "layout": "score_timeline",
                        "narration": "Players couldn't understand Spanish or English warnings, so he thought of amber and red lights.",
                        "parameters": {
                            "bg_data_uri": cached_stad[1] if len(cached_stad) > 1 else "",
                            "photo_uri": photo_wembley,
                            "photo_caption": "Wembley Stadium · 1966 World Cup",
                            "events": [
                                {"time": "AMBER", "team": "YELLOW CARD", "score": "WARNING"},
                                {"time": "RED", "team": "RED CARD", "score": "SENT OFF"},
                                {"time": "1970", "team": "MEXICO CUP", "score": "OFFICIAL"},
                            ],
                        },
                    },
                    {
                        "layout": "trophy_spotlight",
                        "narration": "FIFA launched yellow and red cards in 1970, ending language chaos forever.",
                        "parameters": {"year": "1970 WORLD CUP", "trophy_name": "YELLOW & RED CARDS", "winner": "KEN ASTON", "subtext": "Born at a London traffic light.", "light_flip": True},
                    },
                ],
            },
        },
        {
            "niche": "dark_anime",
            "filename": "03_YAMI_V2_Sample.mp4",
            "script": {
                "hook": "One banned anime moment sent 685 kids to the hospital.",
                "scenes": [
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "On December 16, 1997, millions of fans stared at a bright blue flash.",
                        "parameters": {"kicker": "YAMI // 1997", "headline": "THE FORBIDDEN FRAME", "subtext": "December 16, 1997.", "camera_motion": "zoom_in", "image_data_uri": cached_anime[0] if cached_anime else ""},
                    },
                    {
                        "layout": "anime_manga_split",
                        "narration": "Twelve hertz strobe flashes overloaded young brains across Japan within seconds.",
                        "parameters": {"kicker": "YAMI // 12 HZ", "headline": "INSTANT OVERLOAD", "image_data_uri": cached_anime[1] if len(cached_anime) > 1 else "", "image_data_uri_2": cached_anime[2] if len(cached_anime) > 2 else ""},
                    },
                    {
                        "layout": "anime_impact_quote",
                        "narration": "That single episode vanished forever, and rewrote global broadcast law overnight.",
                        "parameters": {"kicker": "YAMI // BANNED FOREVER", "big_stat": "685", "headline": "HOSPITALIZED", "subtext": "Never aired again.", "image_data_uri": cached_anime[3] if len(cached_anime) > 3 else ""},
                    },
                ],
            },
        },
        {
            "niche": "geopolitics_jh",
            "filename": "04_MAPIT_V2_Sample.mp4",
            "script": {
                "hook": "Twenty percent of global oil squeezes through one 21-mile gap.",
                "scenes": [
                    {
                        "layout": "map_satellite_fly",
                        "narration": "Right between Iran and Oman sits the narrow Strait of Hormuz.",
                        "parameters": {"kicker": "MAPIT // CHOKEPOINT", "headline": "21 MILES WIDE", "subtext": "One corridor runs global energy.", "year": "STRAIT OF HORMUZ", "focus_lon": 56.25, "focus_lat": 26.57, "zoom_start": 1.6, "zoom_end": 2.15, "sat_map": sat_hormuz},
                    },
                    {
                        "layout": "map_photo_popup",
                        "narration": "Two-mile tanker lanes carry one-fifth of every barrel burned on Earth.",
                        "parameters": {"kicker": "MAPIT // GLOBAL OIL", "headline": "20% OF WORLD OIL", "photo_label": "Strait of Hormuz — Tanker Lane", "focus_lon": 56.25, "focus_lat": 26.57, "sat_map": sat_hormuz, "photo_uri": photo_hormuz},
                    },
                ],
            },
        },
        {
            "niche": "sarcastic_cartoon",
            "filename": "05_SNARK_V2_Sample.mp4",
            "script": {
                "hook": "NASA burned 125 million dollars over a ruler typo.",
                "scenes": [
                    {
                        "layout": "cartoon_tv_ad",
                        "narration": "One Mars team used metric newtons while the other used pounds.",
                        "parameters": {"headline": "MARS UNITS TYPO", "prop_label": "NASA OPS", "price_tag": "$125M", "subtext": "Metric vs Imperial."},
                    },
                    {
                        "layout": "cartoon_boardroom_panic",
                        "narration": "Nobody checked the spreadsheet, so the orbiter slammed straight into Mars.",
                        "parameters": {"headline": "NOBODY CHECKED.", "price_tag": "$125M"},
                    },
                    {
                        "layout": "cartoon_panel",
                        "narration": "So next time you mess up a recipe, at least it wasn't on Mars.",
                        "parameters": {"headline": "COULD BE WORSE.", "subtext": "True NASA history."},
                    },
                ],
            },
        },
        {
            "niche": "internet_drama",
            "filename": "06_CLIPD_V2_Sample.mp4",
            "script": {
                "hook": "One drop of blood built a nine billion dollar illusion.",
                "scenes": [
                    {
                        "layout": "clipd_subject_cutout",
                        "narration": "Elizabeth Holmes promised one finger prick could run hundreds of lab tests.",
                        "parameters": {"kicker": "CLIPD // THE ILLUSION", "headline": "THERANOS", "photo_uri": photo_holmes, "subtext": "Stanford dropout · $9B peak"},
                    },
                    {
                        "layout": "clipd_headline_stack",
                        "narration": "Behind closed doors, the Edison machine failed almost every real blood test.",
                        "parameters": {"kicker": "CLIPD // RECEIPTS", "headlines": ["SECRET SIEMENS MACHINES", "FAKE LAB RESULTS", "WHISTLEBLOWER EXPOSED"]},
                    },
                    {
                        "layout": "clipd_calendar_crash",
                        "narration": "Federal prosecutors closed in, wiping out nine billion dollars overnight.",
                        "parameters": {"kicker": "CLIPD // COLLAPSE", "days_count": 26, "chart_label": "VALUATION CRASH", "drop_badge": "-100%", "peak_val": "$9B", "end_val": "$0"},
                    },
                ],
            },
        },
    ]


def main() -> None:
    cfg = get_settings()
    OUT_DESKTOP.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()

    for case in _build_cases():
        niche = case["niche"]
        print(f"\n=== RENDERING V2 SAMPLE: {niche} -> {case['filename']} ===", flush=True)
        ch = CHANNELS[niche]
        wdir = WORK_DIR / niche
        wdir.mkdir(parents=True, exist_ok=True)
        voice_res = synthesize_script(
            case["script"],
            wdir,
            voice_preset=str(ch.get("voice_preset") or cfg.default_voice),
            speed=float(ch.get("voice_speed") or cfg.default_voice_speed),
        )
        payload = _build_render_payload(niche, case["script"], voice_res, cfg, strict_flux=False)
        print(f"  Layouts: {[s['layout'] for s in payload['scenes']]}", flush=True)
        audio = mix_halal_soundtrack(
            Path(voice_res["mastered_wav"]),
            wdir,
            niche=niche,
            duration=payload["duration"],
            scene_starts=[s["start"] for s in payload["scenes"]],
        )
        out_mp4 = OUT_DESKTOP / case["filename"]
        render_video_mp4(payload, audio, out_mp4)
        dur = float(voice_res["duration_sec"])
        for lbl, frac in (("hook", 0.10), ("mid", 0.50), ("end", 0.86)):
            t = max(0.5, dur * frac)
            jpg = QA_DIR / f"{niche}_{lbl}.jpg"
            subprocess.run([ffmpeg, "-y", "-ss", f"{t:.2f}", "-i", str(out_mp4), "-frames:v", "1", "-q:v", "3", str(jpg)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  DONE: {out_mp4} ({dur:.1f}s, {out_mp4.stat().st_size//1024} KB)", flush=True)


if __name__ == "__main__":
    main()
