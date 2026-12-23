"""Channel 3/6 Engine — MAPIT V3 (Geopolitics / Borders — Johnny Harris Style).

Features:
  - 100% free real Esri World Imagery satellite tiles (0 Cloudflare neurons)
  - Natural Earth country polygons + animated border & route lines
  - Purity-gated Wikimedia archival photo popups pinned directly onto maps
  - Silence-trimmed Kokoro narration (`verlo_deep`, 0.98) + 5 Halal SFX
  - Deterministic DOM/Motion QA + 2x2 Binary Vision QA gate

Sample output: C:\\Users\\myous\\Desktop\\Shorts_Samples_V2\\03_MAPIT_V3.mp4 (24fps)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.media_gen import fetch_satellite_tiles, fetch_wikimedia_photo_uri
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_text_segments
from app.worker import _load_lean_geo_countries

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"
DEFAULT_OUTPUT_MP4 = Path(r"C:\Users\myous\Desktop\Shorts_Samples_V2\03_MAPIT_V3.mp4")
QA_DIR = ROOT_DIR / "output" / "qa_mapit_v3"
WORK_DIR = ROOT_DIR / "output" / "work_mapit_v3"


def build_mapit_v3_beats() -> list[dict[str, str]]:
    """8 fast Johnny-Harris-style map & popup beats: Bir Tawil Border Paradox."""
    return [
        {
            "anchor": "1899 BORDER",
            "narration": "In eighteen ninety-nine, Britain drew a straight line between Egypt and Sudan.",
            "wiki_query": "",
            "sat_key": "",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const zoom = HLP.lerp(24, 34, p);
HLP.drawGeoBorderMap(ctx, 31.5, 22.0, zoom, {
  highlightIds: ["EGY", "SDN"],
  highlightColor: "rgba(233, 223, 200, 0.22)",
  routes: [
    { pts: [[25.0, 22.0], [36.9, 22.0]], color: "#f97316", width: 8, progress: HLP.easeOutCubic(Math.min(1, p * 1.2)) }
  ]
});
svg.appendChild(HLP.svgEl("text", { x: 430, y: 650, "text-anchor": "middle", fill: "#e9dfc8", "font-size": 34, "font-weight": 900, "letter-spacing": "0.18em" }, "EGYPT"));
svg.appendChild(HLP.svgEl("text", { x: 470, y: 1120, "text-anchor": "middle", fill: "#e9dfc8", "font-size": 34, "font-weight": 900, "letter-spacing": "0.18em" }, "SUDAN"));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 895, "text-anchor": "middle", fill: "#fb923c", "font-size": 24, "font-weight": 900 }, "22ND PARALLEL (1899)"));
"""
        },
        {
            "anchor": "1902 RE-DRAW",
            "narration": "Three years later, they bent the border to match local tribes.",
            "wiki_query": "",
            "sat_key": "",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const zoom = HLP.lerp(36, 48, p);
const bendP = HLP.easeInOutQuart(Math.min(1, p * 1.15));
HLP.drawGeoBorderMap(ctx, 34.2, 22.0, zoom, {
  highlightIds: ["EGY", "SDN"],
  highlightColor: "rgba(233, 223, 200, 0.18)",
  routes: [
    { pts: [[28.0, 22.0], [36.9, 22.0]], color: "rgba(233,223,200,0.45)", width: 4, dash: [10, 10], progress: 1 },
    { pts: [[31.5, 22.0], [33.2, 21.7], [34.2, 21.7], [34.8, 22.0], [35.5, 23.2], [36.8, 22.0]], color: "#f97316", width: 8, progress: bendP }
  ]
});
svg.appendChild(HLP.svgEl("text", { x: 350, y: 970, "text-anchor": "middle", fill: "#facc15", "font-size": 24, "font-weight": 900 }, "BIR TAWIL"));
svg.appendChild(HLP.svgEl("text", { x: 740, y: 760, "text-anchor": "middle", fill: "#38bdf8", "font-size": 24, "font-weight": 900 }, "HALAIB"));
"""
        },
        {
            "anchor": "HALAIB TRIANGLE",
            "narration": "The eastern zone had Red Sea coastline, fertile land, and oil.",
            "wiki_query": "Red Sea Egypt",
            "sat_key": "halaib",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const sat = HLP.assets.sat_halaib;
HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.46, HLP.lerp(1.35, 1.65, p), -p * 36, p * 22, { t, showPin: true });
HLP.drawPhotoPopup(ctx, HLP.assets.wiki_red_sea, 730, 680, 350, 250, "RED SEA COAST", p * 1.6, 0.05);
svg.appendChild(HLP.svgEl("text", { x: 320, y: 1275, "text-anchor": "middle", fill: "#f97316", "font-size": 34, "font-weight": 900 }, "20,580 KM²"));
"""
        },
        {
            "anchor": "EMPTY DESERT",
            "narration": "Meanwhile, Bir Tawil was eight hundred square miles of barren desert.",
            "wiki_query": "Sahara desert",
            "sat_key": "birtawil",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const sat = HLP.assets.sat_birtawil;
HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.46, HLP.lerp(1.40, 1.82, p), p * 28, -p * 18, { t, showPin: true });
HLP.drawPhotoPopup(ctx, HLP.assets.wiki_desert, 330, 675, 360, 250, "BIR TAWIL", p * 1.6, -0.05);
svg.appendChild(HLP.svgEl("text", { x: 730, y: 1275, "text-anchor": "middle", fill: "#facc15", "font-size": 34, "font-weight": 900 }, "2,060 KM²"));
"""
        },
        {
            "anchor": "THE PARADOX",
            "narration": "Egypt claims the 1899 line. Sudan claims the 1902 line.",
            "wiki_query": "",
            "sat_key": "",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
HLP.drawGeoBorderMap(ctx, 34.4, 22.1, HLP.lerp(56, 68, p), {
  highlightIds: ["EGY", "SDN"],
  highlightColor: "rgba(233, 223, 200, 0.16)",
  routes: [
    { pts: [[31.5, 22.0], [36.8, 22.0]], color: "#38bdf8", width: 7, progress: 1 },
    { pts: [[31.5, 22.0], [33.2, 21.7], [34.2, 21.7], [34.8, 22.0], [35.5, 23.2], [36.8, 22.0]], color: "#f97316", width: 7, progress: 1 }
  ]
});
// Animated comparison cards showing BOTH countries pointing at Halaib!
const pop = HLP.easeOutBack(Math.min(1, p * 1.6));
ctx.save();
ctx.fillStyle = "rgba(15,36,33,0.92)"; ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.roundRect(110, 560, 380 * pop, 120, 16); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#f8fafc"; ctx.font = '900 26px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("EGYPT → 1899 = HALAIB", 300, 628);

ctx.fillStyle = "rgba(15,36,33,0.92)"; ctx.strokeStyle = "#f97316"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.roundRect(590, 1020, 380 * pop, 120, 16); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#f8fafc"; ctx.fillText("SUDAN → 1902 = HALAIB", 780, 1088);
ctx.restore();
"""
        },
        {
            "anchor": "ZERO CLAIMANTS",
            "narration": "Claiming Bir Tawil would mean giving up Halaib — so neither wants it.",
            "wiki_query": "",
            "sat_key": "birtawil",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const sat = HLP.assets.sat_birtawil;
HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.48, HLP.lerp(1.5, 1.32, p), 0, 0, { t, showPin: false });

// Glowing pulsing trapezoid outline over Bir Tawil
ctx.save();
const cx = W * 0.5, cy = 830;
const pulse = 0.65 + 0.35 * Math.sin(t * 7);
ctx.strokeStyle = `rgba(249, 115, 22, ${pulse})`;
ctx.fillStyle = "rgba(249, 115, 22, 0.22)";
ctx.lineWidth = 8;
ctx.beginPath();
ctx.moveTo(cx - 210, cy - 110); ctx.lineTo(cx + 210, cy - 110);
ctx.lineTo(cx + 165, cy + 125); ctx.lineTo(cx - 165, cy + 125);
ctx.closePath(); ctx.fill(); ctx.stroke();
ctx.restore();

svg.appendChild(HLP.svgEl("text", { x: 540, y: 845, "text-anchor": "middle", fill: "#fef3c7", "font-size": 40, "font-weight": 900, "letter-spacing": "0.10em" }, "NO MAN'S LAND"));
"""
        },
        {
            "anchor": "100+ FAKE KINGS",
            "narration": "Travelers keep planting flags there to crown themselves king.",
            "wiki_query": "Desert expedition flag",
            "sat_key": "birtawil",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
const sat = HLP.assets.sat_birtawil;
HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.48, HLP.lerp(1.42, 1.68, p), -p * 24, 0, { t, showPin: true });
HLP.drawPhotoPopup(ctx, HLP.assets.wiki_flag, 540, 790, 420, 290, "0 RECOGNIZED CLAIMS", p * 1.5, -0.03);
const claims = Math.round(HLP.lerp(1, 100, HLP.easeOutCubic(Math.min(1, p * 1.2))));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1270, "text-anchor": "middle", fill: "#fb923c", "font-size": 52, "font-weight": 900 }, `${claims}+ SELF-PROCLAIMED KINGS`));
"""
        },
        {
            "anchor": "TERRA NULLIUS",
            "narration": "One colonial pencil line left Earth's weirdest border unclaimed.",
            "wiki_query": "",
            "sat_key": "",
            "code": r"""
const p = HLP.clamp(t / dur, 0, 1);
HLP.drawGeoBorderMap(ctx, 32.0, 22.0, HLP.lerp(50, 20, HLP.easeOutCubic(p)), {
  highlightIds: ["EGY", "SDN"],
  highlightColor: "rgba(249, 115, 22, 0.28)",
  routes: [
    { pts: [[25.0, 22.0], [36.9, 22.0]], color: "#f97316", width: 8, progress: 1 }
  ]
});
svg.appendChild(HLP.svgEl("circle", { cx: 585, cy: 850, r: 42 + Math.sin(t * 6) * 8, fill: "none", stroke: "#facc15", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1270, "text-anchor": "middle", fill: "#e9dfc8", "font-size": 40, "font-weight": 900, "letter-spacing": "0.10em" }, "EVERY BORDER HAS A STORY"));
"""
        },
    ]


def render_mapit_v3_sample(
    output_mp4: Path = DEFAULT_OUTPUT_MP4,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    if output_mp4.exists():
        output_mp4.unlink()
    raw_beats = build_mapit_v3_beats()

    print("[MAPIT V3] 1/4 Fetching free Esri satellite tiles + purity-gated Wikimedia photos (0 CF neurons)...", flush=True)
    sat_halaib = fetch_satellite_tiles(36.0, 22.3, zoom=7, grid_cols=5, grid_rows=6)
    sat_birtawil = fetch_satellite_tiles(33.74, 21.87, zoom=8, grid_cols=5, grid_rows=6)
    used_uris: set[str] = set()
    wiki_red_sea = fetch_wikimedia_photo_uri(
        "Red Sea Egypt beach", verify_purity=True, niche="geopolitics_jh", shot_type="ground_photo", exclude_uris=used_uris
    )
    if wiki_red_sea:
        used_uris.add(wiki_red_sea)
    wiki_desert = fetch_wikimedia_photo_uri(
        "Sahara desert dunes", verify_purity=True, niche="geopolitics_jh", shot_type="ground_photo", exclude_uris=used_uris
    )
    if wiki_desert:
        used_uris.add(wiki_desert)
    wiki_flag = fetch_wikimedia_photo_uri(
        "Bir Tawil desert", verify_purity=True, niche="geopolitics_jh", shot_type="ground_photo", exclude_uris=used_uris
    )
    if wiki_flag:
        used_uris.add(wiki_flag)

    preload_uris: list[str] = [u for u in (wiki_red_sea, wiki_desert, wiki_flag) if u]
    for sat in (sat_halaib, sat_birtawil):
        for tile in sat.get("tiles", []):
            if tile.get("img_uri"):
                preload_uris.append(tile["img_uri"])

    print("[MAPIT V3] 2/4 Synthesizing silence-trimmed Kokoro narration (verlo_deep)...", flush=True)
    tts = synthesize_text_segments(
        [b["narration"] for b in raw_beats],
        WORK_DIR / "tts",
        voice_preset="verlo_deep",
        speed=0.98,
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

    print(f"[MAPIT V3] 3/4 Mixing 5 Halal archival SFX (-14 LUFS) | duration={duration:.2f}s...", flush=True)
    sound_wav = mix_halal_soundtrack(
        Path(tts["mastered_wav"]),
        WORK_DIR,
        niche="geopolitics_jh",
        duration=duration,
        scene_starts=beat_starts,
    )

    payload = {
        "brand": "MAPIT",
        "niche": "geopolitics_jh",
        "accent": "#f97316",
        "accent_glow": "rgba(249, 115, 22, 0.58)",
        "duration": round(duration, 3),
        "words": tts["words"],
        "geo_countries": _load_lean_geo_countries(),
        "preload_uris": preload_uris,
        "assets": {
            "sat_halaib": sat_halaib,
            "sat_birtawil": sat_birtawil,
            "wiki_red_sea": wiki_red_sea,
            "wiki_desert": wiki_desert,
            "wiki_flag": wiki_flag,
        },
        "beats": payload_beats,
    }

    print("[MAPIT V3] 3.5/4 Running deterministic DOM/motion QA + 2x2 Binary Vision QA...", flush=True)
    det_qa = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, QA_DIR, niche="geopolitics_jh")
    vis_qa = run_binary_vision_qa(det_qa["mid_stills"], payload_beats, "geopolitics_jh", QA_DIR, use_llm=use_vision_qa)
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

    print(f"[MAPIT V3] 4/4 Rendering 1080x1920 @ 24fps -> {output_mp4} ...", flush=True)
    render_video_mp4(payload, sound_wav, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
    elapsed = round(time.monotonic() - t0, 1)
    size_mb = round(output_mp4.stat().st_size / (1024 * 1024), 2)
    print(f"[MAPIT V3] DONE in {elapsed}s | {size_mb} MB | {duration:.2f}s | {output_mp4}", flush=True)
    return {
        "output_mp4": str(output_mp4),
        "duration": round(duration, 2),
        "size_mb": size_mb,
        "elapsed_sec": elapsed,
        "qa": qa_report,
    }


if __name__ == "__main__":
    res = render_mapit_v3_sample()
    if not res["qa"]["deterministic_passed"]:
        raise SystemExit(1)
