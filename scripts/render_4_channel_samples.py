"""Render 4 upgraded, centered, multi-beat 1080x1920 30fps Shorts samples (YAMI, MAPIT, SNARK., CLIPD)."""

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
from app.media_gen import (
    fetch_satellite_tiles,
    fetch_wikimedia_photo_uri,
    generate_anime_keyframe_uri,
)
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


def _gen_flux_checked(label: str, prompt: str) -> str:
    uri = generate_anime_keyframe_uri(prompt)
    kind = "JPEG" if uri.startswith("data:image/jpeg") else "SVG-FALLBACK"
    print(f"  [Flux] {label}: {kind} ({len(uri)//1024} KB)", flush=True)
    return uri


def _fetch_photo_checked(label: str, *queries: str) -> str:
    for q in queries:
        uri = fetch_wikimedia_photo_uri(q)
        if uri:
            print(f"  [Wiki] {label} ('{q}'): OK ({len(uri)//1024} KB)", flush=True)
            return uri
    print(f"  [Wiki] {label}: EMPTY", flush=True)
    return ""


def _build_samples() -> list[dict[str, Any]]:
    print("=== PREFETCHING SCRIPT-MATCHED REAL ASSETS ($0.00) ===", flush=True)

    # 1. YAMI — 6 UNIQUE Cloudflare Flux anime keyframes for Berserk 1997
    y1 = _gen_flux_checked(
        "studio_1997",
        "1997 late-night dark anime studio desk, single flickering desk lamp, stacked hand-drawn storyboards and ink pens, exhausted mood, deep indigo shadows, violet window light",
    )
    y2a = _gen_flux_checked(
        "animator_hand",
        "close-up dark anime shot of an animator hand gripping a dip pen sketching a giant dark greatsword on animation cel paper, dramatic cyan rim light",
    )
    y2b = _gen_flux_checked(
        "swordsman_rain",
        "lone dark-armored medieval swordsman standing motionless in torrential midnight rain, torn black cloak, greatsword planted in mud, violet lightning sky",
    )
    y3 = _gen_flux_checked(
        "fog_battlefield",
        "haunting dark fantasy medieval battlefield shrouded in thick midnight fog, broken banners and silhouettes of swords planted in mist, stark chiaroscuro indigo painting",
    )
    y4 = _gen_flux_checked(
        "crimson_eclipse",
        "towering blood-crimson solar eclipse hanging over ancient crumbling stone ruins, swirling violet storm clouds, dark gothic anime climax frame, terrifying awe",
    )
    y5 = _gen_flux_checked(
        "moonlit_silence",
        "solitary cloaked warrior silhouette gazing up at a pale cyan moon in dead silent rain, wide moody anime ending frame, vast dark indigo sky",
    )

    # 2. MAPIT — Real Esri World Imagery satellite tiles (watermark-free) + Real Wikimedia photos
    print("  [Map] Fetching Esri satellite tiles for Bir Tawil / Halaib...", flush=True)
    sat_wide = fetch_satellite_tiles(34.3, 22.1, zoom=6, grid_cols=4, grid_rows=6)
    sat_bir = fetch_satellite_tiles(33.74, 21.87, zoom=7, grid_cols=4, grid_rows=6)
    sat_hal = fetch_satellite_tiles(35.80, 22.35, zoom=6, grid_cols=4, grid_rows=6)
    print(f"  [Map] wide={len(sat_wide['tiles'])} bir={len(sat_bir['tiles'])} hal={len(sat_hal['tiles'])}", flush=True)

    photo_bir = _fetch_photo_checked("Bir Tawil", "Bir Tawil")
    photo_hal = _fetch_photo_checked("Halaib/RedSea", "Red Sea Riviera", "Marsa Alam", "Shalatin")
    photo_quibi = _fetch_photo_checked("Quibi Founder", "Jeffrey Katzenberg", "Quibi")

    map_labels_wide = [
        {"text": "EGYPT", "lon": 31.8, "lat": 25.0, "size": 30},
        {"text": "SUDAN", "lon": 32.0, "lat": 18.8, "size": 30},
        {"text": "RED SEA", "lon": 37.3, "lat": 21.0, "size": 24, "color": "rgba(186,230,253,0.92)"},
        {"text": "BIR TAWIL", "lon": 33.74, "lat": 21.15, "size": 20, "color": "#F97316"},
        {"text": "HALAIB", "lon": 35.80, "lat": 22.75, "size": 20, "color": "#F97316"},
    ]

    # Real 1899 straight 22nd parallel vs 1902 British administrative redraw
    border_1899 = [[29.8, 22.0], [37.4, 22.0]]
    border_1902 = [
        [29.8, 22.0], [33.15, 22.0], [33.55, 21.70],
        [34.15, 21.78], [34.40, 22.0], [35.40, 22.0],
        [35.62, 22.42], [36.30, 23.08], [37.20, 23.22],
    ]

    return [
        # ------------------------------------------------------------------
        # 1. YAMI (dark_anime) — 6 beats, 6 unique Flux anime shots
        # ------------------------------------------------------------------
        {
            "niche": "dark_anime",
            "filename": "01_YAMI_Berserk_1997_Sample.mp4",
            "qa_prefix": "yami",
            "hook_layout": "anime_keyframe_25d",
            "hook_params": {
                "kicker": "YAMI // 1997",
                "headline": "NEARLY BROKE. LEGEND.",
                "subtext": "A shoestring gamble changed anime.",
                "camera_motion": "zoom_in",
                "image_data_uri": y1,
            },
            "script": {
                "hook": "In 1997, one anime studio almost ran out of money.",
                "scenes": [
                    {
                        "layout": "anime_manga_split",
                        "narration": "OLM adapted Kentaro Miura's dark manga Berserk on a brutal late-night TV budget.",
                        "parameters": {
                            "kicker": "YAMI // MANGA ADAPTATION",
                            "headline": "NO BUDGET",
                            "image_data_uri": y2a,
                            "image_data_uri_2": y2b,
                        },
                    },
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "Haunting still frames replaced flashy combat, turning every silent pause into pure dread.",
                        "parameters": {
                            "kicker": "YAMI // STILL FRAMES",
                            "headline": "SILENCE AS A WEAPON",
                            "subtext": "Every painted frame hit harder.",
                            "camera_motion": "pan_right",
                            "image_data_uri": y3,
                        },
                    },
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "Then they cut almost every supernatural arc and ended right on the Eclipse cliffhanger.",
                        "parameters": {
                            "kicker": "YAMI // THE ECLIPSE",
                            "headline": "THE ECLIPSE",
                            "subtext": "No rescue. No reset button.",
                            "camera_motion": "shake",
                            "image_data_uri": y4,
                        },
                    },
                    {
                        "layout": "anime_impact_quote",
                        "narration": "Viewers sat staring at the credits in dead silence, completely wrecked.",
                        "parameters": {
                            "kicker": "YAMI // FINAL COUNT",
                            "big_stat": "25",
                            "headline": "EPISODES. ZERO MERCY.",
                            "subtext": "Ended on a nightmare.",
                            "image_data_uri": y4,
                        },
                    },
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "Nearly thirty years later, it still defines dark fantasy anime.",
                        "parameters": {
                            "kicker": "YAMI // LEGACY",
                            "headline": "STILL UNMATCHED",
                            "subtext": "The dark side of anime.",
                            "camera_motion": "zoom_out",
                            "image_data_uri": y5,
                        },
                    },
                ],
            },
        },
        # ------------------------------------------------------------------
        # 2. MAPIT (geopolitics_jh) — 6 beats, Real Esri Satellite + Wikimedia Polaroids
        # ------------------------------------------------------------------
        {
            "niche": "geopolitics_jh",
            "filename": "02_MAPIT_Bir_Tawil_Border_Sample.mp4",
            "qa_prefix": "mapit",
            "hook_layout": "map_satellite_fly",
            "hook_params": {
                "kicker": "MAPIT // UNCLAIMED",
                "headline": "LAND NOBODY WANTS",
                "subtext": "Zero flags. Zero owners.",
                "year": "EGYPT / SUDAN",
                "focus_lon": 33.74,
                "focus_lat": 21.87,
                "zoom_start": 1.55,
                "zoom_end": 2.05,
                "map_labels": map_labels_wide,
                "sat_map": sat_wide,
            },
            "script": {
                "hook": "There is a real piece of land that zero countries want.",
                "scenes": [
                    {
                        "layout": "map_photo_popup",
                        "narration": "It is called Bir Tawil, two thousand sixty square kilometers of empty desert.",
                        "parameters": {
                            "kicker": "MAPIT // BIR TAWIL",
                            "headline": "2,060 SQ KM OF SAND",
                            "photo_label": "Bir Tawil — Empty Desert Basin",
                            "focus_lon": 33.74,
                            "focus_lat": 21.87,
                            "sat_map": sat_bir,
                            "photo_uri": photo_bir,
                        },
                    },
                    {
                        "layout": "map_satellite_fly",
                        "narration": "In 1899, Britain drew a straight ruler line, then moved it three years later.",
                        "parameters": {
                            "kicker": "MAPIT // TWO MAPS",
                            "headline": "1899 VS 1902 BORDERS",
                            "subtext": "One pen stroke broke the map.",
                            "year": "BRITISH REDRAW",
                            "focus_lon": 34.3,
                            "focus_lat": 22.1,
                            "zoom_start": 1.65,
                            "zoom_end": 1.95,
                            "border_1": border_1899,
                            "border_2": border_1902,
                            "legend_1": "1899 STRAIGHT",
                            "legend_2": "1902 REDRAW",
                            "map_labels": map_labels_wide,
                            "sat_map": sat_wide,
                        },
                    },
                    {
                        "layout": "map_photo_popup",
                        "narration": "That second line swapped the desert for the rich Red Sea coast of Halaib.",
                        "parameters": {
                            "kicker": "MAPIT // HALAIB COAST",
                            "headline": "THE REAL PRIZE",
                            "photo_label": "Red Sea Coast — Ports & Resources",
                            "focus_lon": 35.80,
                            "focus_lat": 22.35,
                            "sat_map": sat_hal,
                            "photo_uri": photo_hal,
                        },
                    },
                    {
                        "layout": "map_vs_split",
                        "narration": "Claiming Bir Tawil means giving up the coast, so neither nation wants it.",
                        "parameters": {
                            "kicker": "MAPIT // THE CATCH",
                            "headline": "DESERT OR COASTLINE?",
                            "left_label": "BIR TAWIL",
                            "left_value": "Dry Sand · 0 Ports",
                            "right_label": "HALAIB",
                            "right_value": "Red Sea · 10x Bigger",
                            "comparison": "CLAIM ONE = LOSE THE OTHER",
                            "focus_lon": 34.3,
                            "focus_lat": 22.1,
                            "sat_map": sat_wide,
                            "photo_uri": photo_bir,
                            "photo_uri_2": photo_hal,
                        },
                    },
                    {
                        "layout": "map_satellite_fly",
                        "narration": "Both countries politely say no, and every border has a story.",
                        "parameters": {
                            "kicker": "MAPIT // STILL OPEN",
                            "headline": "STILL UNCLAIMED",
                            "subtext": "Every border has a story.",
                            "year": "TODAY",
                            "focus_lon": 34.3,
                            "focus_lat": 22.1,
                            "zoom_start": 1.95,
                            "zoom_end": 1.62,
                            "border_1": border_1899,
                            "border_2": border_1902,
                            "legend_1": "1899",
                            "legend_2": "1902",
                            "map_labels": map_labels_wide,
                            "sat_map": sat_wide,
                        },
                    },
                ],
            },
        },
        # ------------------------------------------------------------------
        # 3. SNARK. (sarcastic_cartoon) — 6 beats, ALL 5 full-screen vector scenes
        # ------------------------------------------------------------------
        {
            "niche": "sarcastic_cartoon",
            "filename": "03_SNARK_Pepsi_Fighter_Jet_Sample.mp4",
            "qa_prefix": "snark",
            "hook_layout": "cartoon_tv_ad",
            "hook_params": {
                "headline": "7 MILLION POINTS. ONE JET.",
                "price_tag": "7,000,000",
                "prop_label": "POINTS!",
                "subtext": "Pepsi aired this on national TV.",
            },
            "script": {
                "hook": "In 1996, a student tried to buy a fighter jet with soda points.",
                "scenes": [
                    {
                        "layout": "cartoon_panel",
                        "narration": "Pepsi joked a Harrier jet cost seven million points, and forgot to write just kidding.",
                        "parameters": {
                            "headline": "FORGOT THE FINE PRINT.",
                            "subtext": "Narrator: Not a great plan.",
                        },
                    },
                    {
                        "layout": "cartoon_money_hustle",
                        "narration": "So John Leonard did the math, raised seven hundred thousand dollars, and called their bluff.",
                        "parameters": {
                            "headline": "TIME TO DO THE MATH",
                            "target_value": 700000,
                            "subtext": "Found a loophole. Raised the cash.",
                        },
                    },
                    {
                        "layout": "cartoon_boardroom_panic",
                        "narration": "Then he mailed Pepsi a giant check for the jet, and lawyers suddenly panicked.",
                        "parameters": {
                            "headline": "MAIL THE CHECK. PANIC.",
                            "price_tag": "$700,000",
                        },
                    },
                    {
                        "layout": "cartoon_courtroom",
                        "narration": "Pepsi sued him in federal court, and the judge ruled nobody takes soda ads seriously.",
                        "parameters": {
                            "headline": "CASE DISMISSED.",
                            "bubble_text": "BAM!",
                            "subtext": "Judge: Obviously a joke.",
                        },
                    },
                    {
                        "layout": "cartoon_panel",
                        "narration": "He never got his jet, and Pepsi finally learned what disclaimers are for. Totally fair.",
                        "parameters": {
                            "headline": "TOTALLY FAIR.",
                            "subtext": "True stories. Terrible decisions.",
                        },
                    },
                ],
            },
        },
        # ------------------------------------------------------------------
        # 4. CLIPD (internet_drama) — 6 beats, ALL 6 SunnyV2 kinetic shot types
        # ------------------------------------------------------------------
        {
            "niche": "internet_drama",
            "filename": "04_CLIPD_Quibi_Collapse_Sample.mp4",
            "qa_prefix": "clipd",
            "hook_layout": "kinetic_number_slam",
            "hook_params": {
                "kicker": "CLIPD // APRIL 2020",
                "headline": "$1.75B",
                "subtext": "BURNED IN 6 MONTHS",
            },
            "script": {
                "hook": "One streaming app burned one point seven five billion dollars in six months.",
                "scenes": [
                    {
                        "layout": "clipd_subject_cutout",
                        "narration": "Hollywood veteran Jeffrey Katzenberg promised Quibi would reinvent movies for your commute.",
                        "parameters": {
                            "kicker": "CLIPD // THE FOUNDER",
                            "headline": "QUIBI'S $1.75B BET",
                            "subtext": "10-minute shows. Big Hollywood stars.",
                            "photo_uri": photo_quibi,
                        },
                    },
                    {
                        "layout": "clipd_phone_block",
                        "narration": "Except you could only watch on your phone, with screenshots completely blocked.",
                        "parameters": {
                            "kicker": "CLIPD // FATAL RULE",
                            "headline": "NO SHARING ALLOWED",
                            "subtext": "NO SCREENSHOTS · NO TV CASTING",
                        },
                    },
                    {
                        "layout": "clipd_headline_stack",
                        "narration": "Then lockdowns killed commuting, free trials expired, and headlines turned brutal.",
                        "parameters": {
                            "kicker": "CLIPD // THE FALLOUT",
                            "headlines": [
                                "LOCKDOWNS HIT: NOBODY IS COMMUTING",
                                "QUIBI LOSES 92% AFTER FREE TRIAL",
                                "HOLLYWOOD EXECS DEMAND ANSWERS",
                            ],
                        },
                    },
                    {
                        "layout": "creator_card_crash",
                        "narration": "By October, the founders sent out one short farewell letter ending the whole thing.",
                        "parameters": {
                            "handle": "FAREWELL LETTER",
                            "kicker": "OCT 2020 · OFFICIAL MEMO",
                            "ring_text": "We are winding down the business.",
                            "subtext": "Blamed the timing. Returned remaining cash.",
                            "hide_chart": True,
                        },
                    },
                    {
                        "layout": "clipd_calendar_crash",
                        "narration": "One hundred ninety-eight days from launch to shutdown. Internet receipts in sixty seconds.",
                        "parameters": {
                            "kicker": "CLIPD // FINAL RECEIPT",
                            "days_count": 198,
                            "chart_label": "TRIAL CONVERSION",
                            "drop_badge": "-92% DROP",
                            "peak_val": "1.7M DL",
                            "end_val": "$0 APP",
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
        if payload["scenes"]:
            payload["scenes"][0]["layout"] = spec["hook_layout"]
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

        # Save a QA frame from EVERY beat + 3 key summary indices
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
