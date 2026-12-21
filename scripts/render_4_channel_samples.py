"""Render 4 complete, postable 1080x1920 30fps Shorts samples (YAMI, MAPIT, SNARK., CLIPD)."""

from __future__ import annotations

import base64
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

ANIME_SHOT_1 = Path(r"C:\Users\myous\.gemini\antigravity\brain\aa9dd62a-9d16-450b-a671-f4e6e30375e7\anime_shot_1_1797755184760.jpg")
ANIME_SHOT_2 = Path(r"C:\Users\myous\.gemini\antigravity\brain\aa9dd62a-9d16-450b-a671-f4e6e30375e7\anime_shot_2_1797755201016.jpg")


def _file_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _build_samples() -> list[dict[str, Any]]:
    a1 = _file_data_uri(ANIME_SHOT_1) if ANIME_SHOT_1.exists() else ""
    a2 = _file_data_uri(ANIME_SHOT_2) if ANIME_SHOT_2.exists() else ""

    return [
        {
            "niche": "dark_anime",
            "filename": "01_YAMI_Berserk_1997_Sample.mp4",
            "qa_name": "qa_yami.png",
            "hook_layout": "anime_keyframe_25d",
            "hook_params": {"kicker": "YAMI // 1997", "headline": "TINY BUDGET. LEGEND.", "subtext": "Berserk broke dark anime.", "image_data_uri": a1},
            "script": {
                "hook": "In 1997, one anime studio almost ran out of money.",
                "scenes": [
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "OLM adapted Kentaro Miura's dark manga Berserk on a shoestring late-night TV budget. Still frames replaced full combat animation, and raw acoustic guitars replaced flashy openings.",
                        "parameters": {
                            "kicker": "YAMI // ARCHIVE",
                            "headline": "STILL FRAMES. PURE DREAD.",
                            "subtext": "Late-night TV constraints created art.",
                            "image_data_uri": a1,
                        },
                    },
                    {
                        "layout": "anime_keyframe_25d",
                        "narration": "They cut almost every supernatural arc and ended right on the Eclipse cliffhanger. Viewers were left staring at the credits in dead silence, and it still defines dark fantasy today.",
                        "parameters": {
                            "kicker": "YAMI // THE ECLIPSE",
                            "headline": "NO HAPPY ENDING.",
                            "subtext": "25 episodes. Zero mercy.",
                            "image_data_uri": a2,
                        },
                    },
                ],
            },
        },
        {
            "niche": "geopolitics_jh",
            "filename": "02_MAPIT_Bir_Tawil_Border_Sample.mp4",
            "qa_name": "qa_mapit.png",
            "hook_layout": "geo_map_highlight",
            "hook_params": {"kicker": "MAPIT // 1902", "headline": "LAND NOBODY WANTS.", "subtext": "2,060 sq km unclaimed.", "focus_lon": 33.7, "focus_lat": 21.9, "highlight_iso": ["EGY", "SDN"]},
            "script": {
                "hook": "There is a real piece of land that zero countries want.",
                "scenes": [
                    {
                        "layout": "geo_map_highlight",
                        "narration": "It is called Bir Tawil, two thousand sixty square kilometers of desert wedged between Egypt and Sudan. In 1899, Britain drew a straight ruler line.",
                        "parameters": {
                            "kicker": "MAPIT // 1899 LINE",
                            "headline": "BIR TAWIL",
                            "subtext": "Two colonial maps disagreed.",
                            "year": "1899 VS 1902",
                            "focus_lon": 33.7,
                            "focus_lat": 21.9,
                            "highlight_iso": ["EGY", "SDN"],
                        },
                    },
                    {
                        "layout": "geo_map_highlight",
                        "narration": "Three years later, Britain drew a second border that swapped it for the far richer coastal Halaib Triangle. Claiming Bir Tawil means giving up the coast, so both nations politely say no.",
                        "parameters": {
                            "kicker": "MAPIT // THE CATCH",
                            "headline": "TAKE IT? LOSE THE COAST.",
                            "subtext": "Every border has a story.",
                            "year": "STILL UNCLAIMED",
                            "focus_lon": 35.0,
                            "focus_lat": 22.1,
                            "highlight_iso": ["EGY", "SDN"],
                        },
                    },
                ],
            },
        },
        {
            "niche": "sarcastic_cartoon",
            "filename": "03_SNARK_Pepsi_Fighter_Jet_Sample.mp4",
            "qa_name": "qa_snark.png",
            "hook_layout": "cartoon_panel",
            "hook_params": {"headline": "7 MILLION POINTS. ONE JET.", "subtext": "Pepsi forgot the fine print."},
            "script": {
                "hook": "In 1996, a college student tried to buy a fighter jet with soda points.",
                "scenes": [
                    {
                        "layout": "cartoon_panel",
                        "narration": "Pepsi aired a TV ad joking that seven million Pepsi Points bought a thirty-three million dollar Harrier jet. Shockingly, they forgot to write just kidding.",
                        "parameters": {
                            "headline": "PEPSI: JUST KIDDING LOL.",
                            "subtext": "Narrator: They did not write that.",
                        },
                    },
                    {
                        "layout": "cartoon_panel",
                        "narration": "John Leonard raised seven hundred thousand dollars from investors and mailed Pepsi a check. Pepsi sued him instead, and the judge ruled nobody takes soda ads seriously. Totally fair.",
                        "parameters": {
                            "headline": "JUDGE: OBVIOUSLY A JOKE.",
                            "subtext": "True stories. Terrible decisions.",
                        },
                    },
                ],
            },
        },
        {
            "niche": "internet_drama",
            "filename": "04_CLIPD_Quibi_Collapse_Sample.mp4",
            "qa_name": "qa_clipd.png",
            "hook_layout": "creator_card_crash",
            "hook_params": {
                "handle": "QUIBI LAUNCH",
                "kicker": "APRIL 2020 · $1.75B RAISED",
                "ring_text": "We are reinventing Hollywood in 10-minute clips.",
                "subtext": "No screenshots. No TV casting. Mobile only.",
                "chart_label": "FUNDING BURN",
                "drop_badge": "6 MONTHS",
                "peak_val": "$1.75B",
                "end_val": "CLOSED",
            },
            "script": {
                "hook": "One streaming app burned one point seven five billion dollars in six months.",
                "scenes": [
                    {
                        "layout": "creator_card_crash",
                        "narration": "In April 2020, Quibi launched with huge Hollywood stars and a strict rule: you could only watch on your phone, and you couldn't even take screenshots to share memes.",
                        "parameters": {
                            "handle": "QUIBI EXECS",
                            "kicker": "APRIL 2020 · $1.75B",
                            "ring_text": "No screenshots allowed. Mobile only.",
                            "subtext": "Launched right as everyone stayed home.",
                            "chart_label": "SUBSCRIBER RETENTION",
                            "drop_badge": "-92% DROP",
                            "peak_val": "1.7M DL",
                            "end_val": "8% PAID",
                        },
                    },
                    {
                        "layout": "creator_card_crash",
                        "narration": "Their timing landed right during global lockdowns, when nobody was commuting anywhere. By October 2020, they blamed the pandemic and shut the whole app down.",
                        "parameters": {
                            "handle": "FAREWELL LETTER",
                            "kicker": "OCTOBER 2020 · SHUTDOWN",
                            "ring_text": "We are winding down the business.",
                            "subtext": "Internet receipts in 60 seconds.",
                            "chart_label": "COMPANY LIFESPAN",
                            "drop_badge": "198 DAYS",
                            "peak_val": "$1.75B",
                            "end_val": "$0 APP",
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
        print(f"=== RENDERING {niche} ({ch['label']}) ===", flush=True)

        voice_res = synthesize_script(
            spec["script"],
            wdir,
            voice_preset=str(ch["voice_preset"]),
            speed=float(ch["voice_speed"]),
        )
        payload = _build_render_payload(niche, spec["script"], voice_res, cfg)
        # Swap hook scene layout to channel signature style so frame 0 screams the brand!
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

        mid_t = max(2.0, payload["duration"] * 0.45)
        qa_png = QA_DIR / spec["qa_name"]
        subprocess.run(
            [ffmpeg, "-y", "-ss", f"{mid_t:.2f}", "-i", str(out_mp4), "-frames:v", "1", str(qa_png)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        mb = out_mp4.stat().st_size / (1024 * 1024)
        print(f"DONE: {out_mp4.name} | {payload['duration']:.1f}s | {mb:.2f} MB", flush=True)


if __name__ == "__main__":
    main()
