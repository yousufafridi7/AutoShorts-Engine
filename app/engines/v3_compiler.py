"""Unified Production V3 Engine Compiler (ALL 6 Channels, 0 Cloudflare Neurons).

Compiles verified SQLite facts into high-retention `scene_stage.html` payloads
matching each channel's user-approved V3 visual benchmark:
  - `space`             (ORBX)         : 3D orthographic Earth + NASA JWST/Hubble + physics vectors
  - `football`          (MatchMystery) : Hybrid Explainer (Wikimedia archival + 3/4 tactical pitch)
  - `geopolitics_jh`    (MAPIT)        : Natural Earth borders + 5x6 Esri satellite + Wikimedia popups
  - `internet_drama`    (CLIPD)        : SunnyV2 kinetic receipts + Wikimedia portraits + crash chart
  - `dark_anime`        (ARCVO)        : Multi-part serialized recap + AniList official art/episodes/chars
  - `sarcastic_cartoon` (SNARK.)       : Bold-ink animated pop-art vector cartoon (0 external fetches)

All dynamic text/numbers are injected via `json.dumps(...)` (`const P = ...;`)
so apostrophes/quotes can never cause JavaScript syntax errors.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.channels import CHANNELS
from app.config import Settings, get_gemini_api_keys, get_settings
from app.engines.clipd_engine import CLIPD_PREAMBLE
from app.engines.matchmystery_engine import MM_HYBRID_PREAMBLE
from app.engines.snark_engine import SNARK_PREAMBLE
from app.engines.v3_3d_modules import (
    build_arcvo_gl,
    build_clipd_gl,
    build_mapit_gl,
    build_matchmystery_gl,
    build_orbx_gl,
    build_snark_gl,
    infer_stadium_variant,
    is_stadium_engineering_fact,
    sky_backdrop_2d_js,
)
from app.engines.yami_engine import YAMI_PREAMBLE
from app.media_gen import (
    fetch_anilist_anime_assets,
    fetch_nasa_space_photo_uri,
    fetch_satellite_tiles,
    fetch_subject_visual_uri,
    fetch_wikimedia_photo_uri,
)
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"

CHANNEL_SCENE_TYPES: dict[str, tuple[str, ...]] = {
    "space": (
        "orbx_custom_3d",
        "rogue_planet_drift",
        "unbound_escape_orbit",
        "gravity_well_drop",
        "infrared_thermal_scan",
        "dust_disk_moon_birth",
        "earth_globe_orbit",
        "cosmic_scale_compare",
        "earth_horizon_impact",
        "pulsar_beam_radar",
        "star_collapse_bracket",
        "atom_crush_compression",
        "earth_core_cutaway",
        "axis_tunnel_oscillation",
        "nasa_deep_space_reveal",
    ),
    "football": (
        "stadium_scale_drop_3d",
        "stadium_slice_3d",
        "stadium_cutaway_vault_3d",
        "stadium_swap_reveal_3d",
        "stadium_uv_cave_3d",
        "stadium_twilight_loop_3d",
        "hawkeye_cams_3d",
        "tactical_pitch_play",
        "referee_rule_morph",
        "stat_duel_split",
        "magnifier_proof_card",
        "timeline_match_clock",
        "archival_stadium_card",
        "trophy_verdict_reveal",
    ),
    "geopolitics_jh": (
        "war_campaign_3d",
        "parchment_journey_map",
        "terrain_relief_3d",
        "border_line_draw",
        "satellite_flyin_popup",
        "two_country_paradox",
        "route_corridor_zoom",
        "satellite_verdict_callout",
        "enclave_micro_map",
    ),
    "internet_drama": (
        "drama_web_3d",
        "drama_evidence_stage_3d",
        "hook_money_slam",
        "portrait_cutout_reveal",
        "receipt_document_slide",
        "headline_flash_stack",
        "crimson_crash_chart",
        "guilty_verdict_bars",
        "wealth_cube_scale",
        "crossed_vs_comparison",
    ),
    "dark_anime": (
        "series_hook_reveal",
        "character_intro_panel",
        "countdown_tension_ring",
        "manga_slash_duel",
        "radar_twist_reveal",
        "shrine_domain_3d",
        "cliffhanger_part_cta",
    ),
    "sarcastic_cartoon": (
        "shock_hook_burst",
        "two_char_argument",
        "toon_prop_3d",
        "boardroom_panic_chart",
        "absurd_prop_showcase",
        "headline_rubber_stamp",
        "kaboom_punchline_outro",
        "planet_arc_voyage",
    ),
}

CHANNEL_VISUAL_BRAND: dict[str, dict[str, str]] = {
    "space": {"brand": "ORBX", "accent": "#38bdf8", "accent_glow": "rgba(56, 189, 248, 0.58)"},
    "football": {"brand": "MATCHMYSTERY", "accent": "#22c55e", "accent_glow": "rgba(34, 197, 94, 0.58)"},
    "geopolitics_jh": {"brand": "MAPIT", "accent": "#f97316", "accent_glow": "rgba(249, 115, 22, 0.58)"},
    "internet_drama": {"brand": "CLIPD", "accent": "#ff2e43", "accent_glow": "rgba(255, 46, 67, 0.58)"},
    "dark_anime": {"brand": "ARCVO", "accent": "#a855f7", "accent_glow": "rgba(168, 85, 247, 0.58)"},
    "sarcastic_cartoon": {
        "brand": "SNARK.",
        "accent": "#facc15",
        "accent_glow": "rgba(250, 204, 21, 0.58)",
        "anchor_bg": "#111111",
    },
}


class V3QuarantineError(RuntimeError):
    """Raised when a V3 video fails deterministic or vision QA after repair."""


# ---------------------------------------------------------------------------
# Strict Pydantic Schema (zero dict[str, Any] / additionalProperties)
# ---------------------------------------------------------------------------

class V3BeatSpec(BaseModel):
    anchor: str = Field(description="Short 2-4 word ALL CAPS punchy label")
    narration: str = Field(description="One punchy spoken sentence, 8-16 words, zero fluff")
    scene_type: str = Field(description="One of the allowed scene_type IDs for this channel")
    metric_big: str = Field(default="", description="Short hero number/stat e.g. '6B TONS', '$9B', '1966'")
    metric_label: str = Field(default="", description="Short label under hero stat")
    sub_label: str = Field(default="", description="Secondary short badge/caption")
    left_label: str = Field(default="", description="Left comparison or character label")
    right_label: str = Field(default="", description="Right comparison or character label")
    outlet: str = Field(default="BREAKING", description="News/source outlet label")
    headline: str = Field(default="", description="Short 3-6 word headline or receipt title")
    bubble_text: str = Field(default="", description="Short comic speech bubble text (2-5 words)")
    mood: str = Field(default="shock", description="Character mood: shock, smug, angry, or panic")
    asset_query: str = Field(default="", description="Exact real NASA/Wikimedia/character search query")
    asset_query_2: str = Field(default="", description="Second query for split/dual panels")
    lon: float = Field(default=0.0, description="Accurate destination longitude float for MAPIT")
    lat: float = Field(default=0.0, description="Accurate destination latitude float for MAPIT")
    start_lon: float = Field(default=0.0, description="Accurate origin longitude float for MAPIT routes")
    start_lat: float = Field(default=0.0, description="Accurate origin latitude float for MAPIT routes")
    end_lon: float = Field(default=0.0, description="Accurate destination longitude float for MAPIT routes")
    end_lat: float = Field(default=0.0, description="Accurate destination latitude float for MAPIT routes")
    route_vehicle: str = Field(default="pin", description="Route icon for parchment_journey_map: 'plane', 'ship', or 'pin'")
    start_date: str = Field(default="", description="Real date or place badge for route start e.g. '2024' or 'KYIV'")
    end_date: str = Field(default="", description="Real date or place badge for route end e.g. '2026' or 'BANGUI'")
    highlight_iso: list[str] = Field(default_factory=list, description="ISO_A3 codes e.g. ['EGY','SDN']")
    start_val: str = Field(default="", description="Crash/chart peak value e.g. '$9B'")
    end_val: str = Field(default="", description="Crash/chart end value e.g. '$0'")
    drop_badge: str = Field(default="", description="Crash badge e.g. '-99%'")
    stamp_text: str = Field(default="", description="Impact stamp e.g. 'GUILTY', 'APPROVED!', 'KABOOM!'")
    sfx_type: str = Field(default="whoosh", description="thud, whoosh, pop_click, air_riser, or tension_drop")


class V3Storyboard(BaseModel):
    title: str = Field(description="Punchy Shorts title under 80 chars")
    description: str = Field(description="Short description with source name only — NEVER include any URLs, links, or domains like .com/.org/.gov")
    hashtags: list[str] = Field(default_factory=list, description="3-5 lowercase hashtags without #")
    series_name: str = Field(default="", description="Anime title for dark_anime (ARCVO) ONLY, else empty")
    beats: list[V3BeatSpec] = Field(description="6 to 7 fast-paced visual beats")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_str(val: Any, fallback: str = "") -> str:
    s = str(val or "").strip()
    return s if s else fallback


def _short_anchor(text: str, fallback: str = "KEY FACT") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 %$.,+\-/!?&']", "", str(text or "")).strip().upper()
    words = cleaned.split()[:4]
    return " ".join(words) if words else fallback


def _clean_json_for_js(obj: Any) -> str:
    """Safely serialize Python dict for embedding inside a JS script body."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _dedup_first_two_beats(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(beats) < 2:
        return beats
    h0 = re.findall(r"[a-z0-9]+", str(beats[0].get("narration", "")).lower())
    h1 = re.findall(r"[a-z0-9]+", str(beats[1].get("narration", "")).lower())
    if h0 and h1:
        s0, s1 = set(h0), set(h1)
        if len(s0 & s1) / max(1, len(s0)) >= 0.72:
            beats.pop(1)
    return beats


def _normalize_scene_types(beats: list[dict[str, Any]], niche: str) -> list[dict[str, Any]]:
    allowed = CHANNEL_SCENE_TYPES[niche]
    allowed_set = set(allowed)
    prev = ""
    cursor = 0
    for i, b in enumerate(beats):
        st = str(b.get("scene_type") or "").strip()
        if st not in allowed_set or st == prev:
            picked = None
            for off in range(len(allowed)):
                cand = allowed[(cursor + off) % len(allowed)]
                if cand != prev:
                    picked = cand
                    cursor = (cursor + off + 1) % len(allowed)
                    break
            b["scene_type"] = picked or allowed[i % len(allowed)]
        prev = b["scene_type"]
    return beats


def _channel_prompt_rules(niche: str, fact: dict[str, Any]) -> str:
    if niche == "space":
        return (
            "Channel: ORBX (Pure 3D Space & Astrophysics Animations — Bespoke Every Script). Hook with an impossible scale or cosmic shock. "
            "Use `orbx_custom_3d` on 1-2 beats when the script describes a specific spacecraft, black hole singularity, Dyson sphere, observatory, or custom physics scene, AND pair with our physics modules: "
            "`rogue_planet_drift`, `unbound_escape_orbit`, `gravity_well_drop`, `infrared_thermal_scan`, "
            "`dust_disk_moon_birth`, `star_collapse_bracket`, `atom_crush_compression`, `earth_core_cutaway`, "
            "`axis_tunnel_oscillation`, `earth_horizon_impact`, `pulsar_beam_radar`, `cosmic_scale_compare`. "
            "Use `nasa_deep_space_reveal` (with exact real `asset_query`) at most ONCE. Use `metric_big` like '12X JUPITER', '550 LY', '6B TONS'."
        )
    if niche == "football":
        hay = f"{fact.get('title', '')} {fact.get('claim_text', '')}"
        if is_stadium_engineering_fact(hay):
            return (
                "Channel: MatchMystery (100% Continuous 3D Toon Stadium Engineering Reel — Oopsie-Build style!). "
                "This story is about STADIUM ARCHITECTURE / ENGINEERING. ALL 6 beats MUST follow the continuous 6-stage 3D Toon stadium sequence in order:\n"
                "  Beat 0: `stadium_scale_drop_3d` (city/stadium exterior scale reveal, metric_big e.g. '$1.3 BILLION', stamp_text e.g. 'DEAD GRASS')\n"
                "  Beat 1: `stadium_slice_3d` (roof/pitch hydraulic slicing motion, metric_big e.g. '3 STEEL TRAYS')\n"
                "  Beat 2: `stadium_cutaway_vault_3d` (cross-section revealing subterranean storage/vault, headline e.g. 'HIDDEN VAULT')\n"
                "  Beat 3: `stadium_swap_reveal_3d` (modular swap/secondary surface reveal, metric_big e.g. '25 MINUTES')\n"
                "  Beat 4: `stadium_uv_cave_3d` (underground mechanical/UV rigs keeping turf/structure alive)\n"
                "  Beat 5: `stadium_twilight_loop_3d` (panoramic twilight stadium reveal ending with incomplete `...` loop sentence!).\n"
                "Write crisp 8-14 word spoken beats with Q&A pivots ('Wait—how?', 'Watch what happens next...') and exact real numbers."
            )
        return (
            "Channel: MatchMystery (3D Toon & Tactical Football Mystery — Oopsie-Build energy). "
            "Open Beat 0 with high-motion visual proof (`stadium_scale_drop_3d`, `hawkeye_cams_3d`, or `tactical_pitch_play`) — "
            "NEVER start or end with a flat static card! Put concrete Wikipedia-searchable `asset_query` on `magnifier_proof_card`/`archival_stadium_card`."
        )
    if niche == "geopolitics_jh":
        return (
            "Channel: MAPIT (Wars, Conflicts, Geopolitics & Borders — Johnny Harris Map + 3D Tactical War Diorama). "
            "CRITICAL GEO-PRECISION: NEVER leave `lon`, `lat`, `start_lon`, `start_lat`, `end_lon`, or `end_lat` at 0.0 or default Bir Tawil! "
            "Always look up real world longitude & latitude matching the EXACT cities/regions in that beat "
            "(e.g. Kyiv: start_lon=30.52, start_lat=50.45; Falklands: lon=-59.52, lat=-51.79; Strait of Hormuz: lon=56.25, lat=26.56) "
            "and valid ISO_A3 codes in `highlight_iso` (e.g. ['ARG','GBR']). "
            "Use `war_campaign_3d` for battles, invasions, naval clashes, artillery fronts, and military maneuvers! "
            "For `parchment_journey_map`, set `route_vehicle` to `'plane'` (fighter jets/airstrikes/flights), `'ship'` (naval fleets/blockades/expeditions), or `'pin'` (land borders), "
            "set real `start_date`/`left_label` and `end_date`/`headline` (NEVER use 'CLAIM A' or 'ORIGIN'!). "
            "CRITICAL PHOTO QUERY: `asset_query` MUST be an exact 2-3 word Wikipedia landmark/person/warship article title — NEVER vague phrases! "
            "Use `terrain_relief_3d` where mountains, canals, or chokepoints drive the terrain."
        )
    if niche == "internet_drama":
        return (
            "Channel: CLIPD (Internet Anarchist Investigative Style — Rise, Fatal Mistake, Domino Unraveling & Ruins). "
            "Tell the story as a tense investigative narrative: Peak Empire -> Fatal Mistake/Leak -> Chain Reaction -> Ruins. "
            "Open Beat 0 immediately (`hook_money_slam`, `drama_web_3d`, or `portrait_cutout_reveal`). "
            "Use `drama_web_3d` on 1-2 beats to connect evidence nodes/suspects across dark 3D conspiracy threads, alongside "
            "`crimson_crash_chart`, `receipt_document_slide`, `headline_flash_stack`, and `guilty_verdict_bars`. "
            "CRITICAL: On EVERY beat, set `asset_query` to the exact real main creator/person/company Wikipedia name "
            "(e.g. 'Logan Paul', 'Sam Bankman-Fried', 'Twitch') — NEVER put a long sentence or headline inside `asset_query`!"
        )
    if niche == "dark_anime":
        series_key = _safe_str(fact.get("series_key"))
        part_num = fact.get("part_num")
        total_parts = fact.get("total_parts")
        part_info = ""
        if series_key and part_num:
            part_info = (
                f" This is a SERIALIZED RECAP for series '{series_key.replace('_', ' ').title()}', "
                f"PART {part_num} of {total_parts or 4}. Set `series_name` to the exact official anime title. "
                "NEVER start with 'In 2006, director X released...'. Open immediately in the story's tension!"
            )
        else:
            part_info = " Set `series_name` to the exact official famous anime title discussed."
        return (
            "Channel: ARCVO (Atmospheric Serialized Anime Recaps)." + part_info +
            " Beat 0 MUST be `series_hook_reveal` (dramatic anime keyframe in rain/embers — NO boxy card!). "
            "Keep 80%+ beats in atmospheric 2D anime panels (`character_intro_panel`, `manga_slash_duel`, `countdown_tension_ring`, `radar_twist_reveal`); "
            "use `shrine_domain_3d` ONLY once on the peak climax domain/seal/supernatural power beat if needed. "
            "Put exact main character full names in `asset_query` / `asset_query_2`. Final beat MUST be `cliffhanger_part_cta`."
        )
    return (
        "Channel: SNARK. (Deadpan Sarcastic Animated Cartoon — True Stories, Terrible Decisions). "
        "Keep 80%+ beats as bold-ink 2D cartoon scenes (`shock_hook_burst`, `two_char_argument`, `boardroom_panic_chart`, `headline_rubber_stamp`); "
        "use `toon_prop_3d` ONLY on 1 beat when mocking an absurd physical vehicle/monument/object! "
        "Every beat gets a punchy 2-5 word `bubble_text`, `mood` ('shock'|'smug'|'angry'|'panic'), "
        "`stamp_text` (e.g. 'GENIUS!', 'APPROVED!', 'KABOOM!'), and `metric_big` when mocking money/numbers."
    )


def plan_v3_storyboard(
    conn: sqlite3.Connection,
    fact_id: int,
    *,
    feedback_note: str | None = None,
) -> dict[str, Any]:
    """Generate a structured, fail-closed V3 storyboard for any of the 6 channels."""
    row = conn.execute("SELECT * FROM facts WHERE id = ?", (fact_id,)).fetchone()
    if row is None:
        return {"success": False, "error": f"Fact {fact_id} not found"}

    fact = dict(row)
    niche = str(fact["niche"])
    if niche not in CHANNEL_SCENE_TYPES:
        return {"success": False, "quarantine_reason": f"Unsupported niche: {niche}"}

    keys = get_gemini_api_keys()
    if not keys:
        return {"success": False, "error": "No Gemini API keys configured"}

    from google import genai
    from google.genai import types

    allowed_scenes = ", ".join(CHANNEL_SCENE_TYPES[niche])
    extra_fb = f"\nREVISION FEEDBACK TO APPLY: {feedback_note.strip()}" if feedback_note and feedback_note.strip() else ""

    if niche == "dark_anime":
        ending_instr = "6. Final beat MUST cut on a chilling cliffhanger teasing Part N+1.\n"
    else:
        ending_instr = (
            "6. TRUE SEAMLESS LOOP: End Beat -1 with an incomplete grammatical bridge ending with `...` "
            "(e.g. '...which still leaves scientists asking...', '...and that is exactly why...') "
            "so that Final Beat + Beat 0 Hook reads as ONE continuous sentence when the Short loops! "
            "(NO closed period at the very end, NO generic 'Follow for more' filler.)\n"
        )

    prompt = (
        f"You are the showrunner for a viral vertical YouTube Short (target 30-42 seconds total).\n"
        f"{_channel_prompt_rules(niche, fact)}\n\n"
        f"VERIFIED SOURCE FACT:\n"
        f"- Title: {fact['title']}\n"
        f"- Claim: {fact['claim_text']}\n"
        f"- Key Numbers: {fact['key_numbers']}\n"
        f"- Named Entities: {fact['named_entities']}\n"
        f"- Source: {fact['source_name']}\n"
        f"{extra_fb}\n\n"
        f"ALLOWED `scene_type` VALUES (NO consecutive duplicates!): {allowed_scenes}\n\n"
        f"STRICT RULES:\n"
        f"1. Output 6 to 7 crisp beats.\n"
        f"2. Each `narration` is 1 punchy spoken sentence (8-16 words). Beat 0 is an instant scroll-stopping hook.\n"
        f"3. NEVER repeat Beat 0's sentence in Beat 1.\n"
        f"4. Each `anchor` is 2-4 words in ALL CAPS matching that exact beat.\n"
        f"5. BANNED AI SLOP PHRASES: 'buckle up', 'delve', 'tapestry', 'let's dive in', 'in today's video', 'ever wondered', 'mind-blowing', 'picture this'.\n"
        f"{ending_instr}"
        f"7. Stay 100% factually faithful to the verified claim above.\n"
        f"8. NEVER put any URLs, links, or domain names inside `description` (source name only)."
    )

    models_to_try = []
    env_m = os.environ.get("GEMINI_PLANNER_MODEL", "").strip()
    if env_m:
        models_to_try.append(env_m)
    for m in ("gemini-3.5-flash", "gemini-3.5-flash-lite"):
        if m not in models_to_try:
            models_to_try.append(m)

    last_err = ""
    rate_limited = False
    sb: V3Storyboard | None = None

    for model_name in models_to_try:
        for key in keys:
            try:
                client = genai.Client(
                    api_key=key,
                    http_options=types.HttpOptions(api_version="v1beta", timeout=45000),
                )
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=V3Storyboard,
                        temperature=0.55,
                    ),
                )
                sb = resp.parsed or V3Storyboard.model_validate_json(resp.text)
                if sb and len(sb.beats) >= 4:
                    break
            except Exception as exc:
                msg = str(exc)
                last_err = msg
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                    rate_limited = True
                    continue
                if "404" in msg or "NOT_FOUND" in msg:
                    break
                if any(tok in msg for tok in ("503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timed out", "Timeout")):
                    continue
                continue
        if sb is not None and len(sb.beats) >= 4:
            break

    if sb is None or len(sb.beats) < 4:
        if rate_limited:
            return {"success": False, "rate_limited": True, "error": f"Gemini rate limit: {last_err[:240]}"}
        return {"success": False, "quarantine_reason": f"V3 storyboard failed: {last_err[:240]}"}

    beats_raw = [b.model_dump() for b in sb.beats[:7]]
    beats_raw = _dedup_first_two_beats(beats_raw)
    for b in beats_raw:
        b["anchor"] = _short_anchor(b.get("anchor") or "", "KEY FACT")
        b["narration"] = _safe_str(b.get("narration"))
    beats_raw = [b for b in beats_raw if b["narration"]]
    if len(beats_raw) < 4:
        return {"success": False, "quarantine_reason": "V3 storyboard had fewer than 4 usable beats"}

    beats_raw = _normalize_scene_types(beats_raw, niche)

    # Guarantee full continuous 6-stage Oopsie-Style 3D stadium sequence for stadium architecture stories
    if niche == "football" and is_stadium_engineering_fact(f"{fact.get('title', '')} {fact.get('claim_text', '')}"):
        stadium_seq = [
            "stadium_scale_drop_3d",
            "stadium_slice_3d",
            "stadium_cutaway_vault_3d",
            "stadium_swap_reveal_3d",
            "stadium_uv_cave_3d",
            "stadium_twilight_loop_3d",
        ]
        for bi in range(len(beats_raw)):
            beats_raw[bi]["scene_type"] = stadium_seq[min(bi, len(stadium_seq) - 1)]
    elif niche == "football" and beats_raw[0].get("scene_type") in ("timeline_match_clock", "archival_stadium_card", "magnifier_proof_card"):
        beats_raw[0]["scene_type"] = "stadium_scale_drop_3d"
    elif niche == "dark_anime":
        beats_raw[0]["scene_type"] = "series_hook_reveal"
    elif niche == "geopolitics_jh" and beats_raw[0].get("scene_type") not in ("parchment_journey_map", "terrain_relief_3d", "border_line_draw"):
        beats_raw[0]["scene_type"] = "parchment_journey_map"
    elif niche == "internet_drama" and beats_raw[0].get("scene_type") in ("receipt_document_slide",):
        beats_raw[0]["scene_type"] = "drama_evidence_stage_3d"
    # Guarantee no two 3D beats waste time back-to-back on SNARK / ARCVO
    if niche in ("sarcastic_cartoon", "dark_anime"):
        seen_3d = False
        for i, b in enumerate(beats_raw):
            if b.get("scene_type") in ("shrine_domain_3d", "toon_prop_3d"):
                if seen_3d or i in (0, len(beats_raw) - 1):
                    b["scene_type"] = "manga_slash_duel" if niche == "dark_anime" else "absurd_prop_showcase"
                else:
                    seen_3d = True

    # Strict isolation: ARCVO (dark_anime) multi-part series metadata ONLY
    series_name = ""
    part_num = None
    total_parts = None
    if niche == "dark_anime":
        raw_sk = _safe_str(fact.get("series_key"))
        series_name = _safe_str(sb.series_name) or (raw_sk.replace("_", " ").title() if raw_sk else _safe_str(fact["title"]).split("—")[0].strip())
        is_serialized = bool(raw_sk and fact.get("part_num") is not None)
        part_num = int(fact["part_num"]) if is_serialized else 1
        total_parts = int(fact["total_parts"]) if (is_serialized and fact.get("total_parts")) else (4 if is_serialized else 1)
        beats_raw[-1]["scene_type"] = "cliffhanger_part_cta"
        if is_serialized and part_num < total_parts:
            beats_raw[-1]["stamp_text"] = f"PART {part_num + 1} NEXT"
            beats_raw[-1]["sub_label"] = f"FOLLOW FOR PART {part_num + 1}"
            if "part" not in beats_raw[-1]["narration"].lower():
                beats_raw[-1]["narration"] = f"{beats_raw[-1]['narration'].rstrip('.!?')}. Follow for Part {part_num + 1}."
        elif is_serialized:
            beats_raw[-1]["stamp_text"] = "SERIES FINALE"
            beats_raw[-1]["sub_label"] = "FOLLOW FOR NEXT ANIME"
        else:
            beats_raw[-1]["stamp_text"] = "FULL ARC NEXT"
            beats_raw[-1]["sub_label"] = "FOLLOW FOR MORE"

    hashtags = [re.sub(r"[^a-z0-9_]", "", h.lower().lstrip("#")) for h in (sb.hashtags or [])]
    hashtags = [h for h in hashtags if h][:5]
    if not hashtags:
        hashtags = list(CHANNELS[niche].get("default_tags", ["shorts"]))[:5]

    from app.auto_publish import strip_description_links

    clean_desc = strip_description_links(_safe_str(sb.description, f"Source: {fact['source_name']}"))[:300]
    script_json: dict[str, Any] = {
        "v3_engine": True,
        "niche": niche,
        "title": _safe_str(sb.title, str(fact["title"]))[:80],
        "description": clean_desc,
        "hashtags": hashtags,
        "hook": beats_raw[0]["narration"],
        "beats": beats_raw,
    }
    if niche == "dark_anime":
        script_json["series_name"] = series_name
        script_json["part_num"] = part_num
        script_json["total_parts"] = total_parts

    return {
        "success": True,
        "story_format": "v3_scene_engine",
        "lead_layout": beats_raw[0]["scene_type"],
        "script_json": script_json,
    }


# ---------------------------------------------------------------------------
# Per-Channel Deterministic Canvas2D + SVG Scene Modules
# ---------------------------------------------------------------------------

_ORBX_AMBIENT_JS = r"""
(function drawSpaceAmbient(c, t, idx) {
  if (!P.has_bg) {
    const bgG = c.createRadialGradient(W * 0.5, H * 0.44, 60, W * 0.5, H * 0.44, 920);
    bgG.addColorStop(0.0, "#102347");
    bgG.addColorStop(0.55, "#081226");
    bgG.addColorStop(1.0, "#030712");
    c.fillStyle = bgG;
    c.fillRect(0, 0, W, H);
  }
  const gx = W * (0.25 + 0.50 * (0.5 + 0.5 * Math.sin(t * 0.9 + idx)));
  const gy = 520 + (0.5 + 0.5 * Math.cos(t * 0.75 + idx)) * 680;
  const neb = c.createRadialGradient(gx, gy, 40, gx, gy, 620);
  neb.addColorStop(0.0, "rgba(56, 189, 248, 0.34)");
  neb.addColorStop(0.5, "rgba(14, 165, 233, 0.14)");
  neb.addColorStop(1.0, "rgba(2, 6, 23, 0)");
  c.fillStyle = neb;
  c.fillRect(0, 0, W, H);
  // Sweeping starfield parallax streaks
  c.save();
  for (let i = 0; i < 28; i++) {
    const sx = ((i * 197 + t * (90 + (i % 4) * 55)) % (W + 120)) - 60;
    const sy = (i * 131 + Math.sin(t * 0.6 + i) * 40) % H;
    const ln = 22 + (i % 3) * 18;
    c.strokeStyle = `rgba(186, 230, 253, ${0.22 + (i % 4) * 0.10})`;
    c.lineWidth = 2.5;
    c.beginPath(); c.moveTo(sx, sy); c.lineTo(sx - ln, sy); c.stroke();
  }
  c.restore();
})(ctx, t, P.idx || 0);
"""

_MM_BEAM_JS = r"""
(function drawStadiumBeams(c, t) {
  const g = c.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, "rgba(6, 24, 15, 0.72)");
  g.addColorStop(0.5, "rgba(10, 42, 26, 0.58)");
  g.addColorStop(1, "rgba(4, 14, 10, 0.85)");
  c.fillStyle = g;
  c.fillRect(0, 0, W, H);
  // Sweeping broadcast stadium floodlights
  c.save();
  for (let b = 0; b < 3; b++) {
    const ang = -0.55 + Math.sin(t * (0.95 + b * 0.28) + b * 2.1) * 0.42;
    const ox = b === 0 ? 120 : (b === 1 ? 540 : 960);
    c.save();
    c.translate(ox, 160);
    c.rotate(ang);
    const bg = c.createLinearGradient(0, 0, 0, 1450);
    bg.addColorStop(0, "rgba(34, 197, 94, 0.30)");
    bg.addColorStop(0.5, "rgba(187, 247, 208, 0.16)");
    bg.addColorStop(1, "rgba(34, 197, 94, 0)");
    c.fillStyle = bg;
    c.beginPath(); c.moveTo(-40, 0); c.lineTo(-260, 1450); c.lineTo(260, 1450); c.lineTo(40, 0); c.closePath(); c.fill();
    c.restore();
  }
  c.restore();
})(ctx, t);
"""

_YAMI_AURA_JS = r"""
(function drawYamiAura(c, t) {
  const ax = W * (0.20 + 0.60 * (0.5 + 0.5 * Math.sin(t * 0.85)));
  const ay = 520 + (0.5 + 0.5 * Math.cos(t * 0.7)) * 680;
  const ag = c.createRadialGradient(ax, ay, 40, ax, ay, 600);
  ag.addColorStop(0.0, "rgba(168, 85, 247, 0.34)");
  ag.addColorStop(0.55, "rgba(56, 189, 248, 0.14)");
  ag.addColorStop(1.0, "rgba(6, 4, 15, 0)");
  c.fillStyle = ag;
  c.fillRect(0, 0, W, H);
})(ctx, t);
"""


def _js_for_orbx(beat: dict[str, Any], idx: int, *, has_bg: bool = False) -> str:
    p = _clean_json_for_js({
        "scene_type": beat.get("scene_type", "gravity_well_drop"),
        "metric_big": _safe_str(beat.get("metric_big"), "COSMIC SCALE"),
        "metric_label": _safe_str(beat.get("metric_label"), beat.get("anchor", "")),
        "sub_label": _safe_str(beat.get("sub_label"), ""),
        "left_label": _safe_str(beat.get("left_label"), "EARTH"),
        "right_label": _safe_str(beat.get("right_label"), "TARGET"),
        "has_bg": bool(has_bg),
        "idx": idx,
    })
    st = beat.get("scene_type", "gravity_well_drop")
    if st == "rogue_planet_drift":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 3, 130);
const cx = W * 0.5, cy = 870;
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const px = HLP.lerp(cx - 150, cx + 80, HLP.easeInOutQuart(p));
const py = HLP.lerp(cy + 50, cy - 40, HLP.easeInOutQuart(p));
const R = 185 + p * 32;
const atm = ctx.createRadialGradient(px, py, R * 0.72, px, py, R * 1.65);
atm.addColorStop(0, "rgba(56,189,248,0.34)"); atm.addColorStop(0.55, "rgba(14,165,233,0.12)"); atm.addColorStop(1, "rgba(0,0,0,0)");
ctx.fillStyle = atm; ctx.beginPath(); ctx.arc(px, py, R * 1.65, 0, Math.PI * 2); ctx.fill();
const pg = ctx.createRadialGradient(px - R * 0.42, py - R * 0.36, R * 0.08, px, py, R);
pg.addColorStop(0, "#7dd3fc"); pg.addColorStop(0.28, "#1e3a5f"); pg.addColorStop(0.72, "#0b1324"); pg.addColorStop(1, "#020617");
ctx.fillStyle = pg; ctx.beginPath(); ctx.arc(px, py, R, 0, Math.PI * 2); ctx.fill();
ctx.strokeStyle = "rgba(125,211,252,0.70)"; ctx.lineWidth = 3.5;
ctx.beginPath(); ctx.arc(px, py, R, -2.55, -0.75); ctx.stroke();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1245, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 34, "font-weight": 900 }, P.metric_big));
"""
    elif st == "unbound_escape_orbit":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 7, 110);
const sunX = 275, sunY = 665;
const sg = ctx.createRadialGradient(sunX, sunY, 10, sunX, sunY, 105);
sg.addColorStop(0, "#fffbeb"); sg.addColorStop(0.35, "#f59e0b"); sg.addColorStop(1, "rgba(0,0,0,0)");
ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(sunX, sunY, 105, 0, Math.PI * 2); ctx.fill();
for (let k = 1; k <= 3; k++) {
  const rx = 60 * k, ry = 30 * k;
  ctx.strokeStyle = "rgba(148,163,184,0.38)"; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.ellipse(sunX, sunY, rx, ry, -0.2, 0, Math.PI * 2); ctx.stroke();
  const a = t * (2.4 / k) + k;
  HLP.drawGlowCircle(ctx, sunX + Math.cos(a) * rx, sunY + Math.sin(a) * ry, 8, "#e2e8f0", "#38bdf8", 0.85);
}
const ep = HLP.easeOutCubic(HLP.clamp(t / Math.max(0.2, dur), 0, 1));
ctx.strokeStyle = "#f43f5e"; ctx.lineWidth = 4; ctx.setLineDash([14, 9]);
ctx.beginPath(); ctx.moveTo(410, 740); ctx.quadraticCurveTo(640, 860, 855, 1145); ctx.stroke(); ctx.setLineDash([]);
const rpx = HLP.lerp(450, 825, ep), rpy = HLP.lerp(760, 1110, ep);
HLP.drawGlowCircle(ctx, rpx, rpy, 40, "#1e293b", "#f43f5e", 1);
ctx.strokeStyle = "rgba(251,113,133,0.9)"; ctx.lineWidth = 3;
ctx.beginPath(); ctx.arc(rpx, rpy, 58 + 7 * Math.sin(t * 7), 0, Math.PI * 2); ctx.stroke();
svg.appendChild(HLP.svgEl("text", { x: rpx, y: rpy - 78, "text-anchor": "middle", fill: "#fda4af", "font-size": 24, "font-weight": 800 }, P.right_label.slice(0, 18)));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1275, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 36, "font-weight": 900 }, P.metric_big));
"""
    elif st == "infrared_thermal_scan":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 11, 100);
const cx = W * 0.5, cy = 870, R = 220;
const scanY = HLP.lerp(cy - R - 40, cy + R + 40, (t * 0.55) % 1);
const darkP = ctx.createRadialGradient(cx - 50, cy - 50, 15, cx, cy, R);
darkP.addColorStop(0, "#334155"); darkP.addColorStop(0.6, "#0f172a"); darkP.addColorStop(1, "#020617");
ctx.fillStyle = darkP; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.fill();
ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.clip();
const pulse = 0.72 + 0.28 * Math.sin(t * 4.5);
const ir = ctx.createRadialGradient(cx, cy, 20, cx, cy, R * 0.95);
ir.addColorStop(0, `rgba(251,113,133,${0.92 * pulse})`); ir.addColorStop(0.48, `rgba(225,29,72,${0.62 * pulse})`); ir.addColorStop(1, "rgba(0,0,0,0)");
ctx.fillStyle = ir; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.fill();
for (let b = -3; b <= 3; b++) {
  ctx.strokeStyle = `rgba(253,164,175,${0.32 + 0.22 * Math.sin(t * 3 + b)})`; ctx.lineWidth = 4.5;
  ctx.beginPath(); ctx.ellipse(cx + Math.sin(t + b) * 22, cy + b * 48, R * 0.92, 16, 0.08, 0, Math.PI * 2); ctx.stroke();
}
ctx.restore();
ctx.strokeStyle = "#fb7185"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.moveTo(cx - R - 55, scanY); ctx.lineTo(cx + R + 55, scanY); ctx.stroke();
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1200, "text-anchor": "middle", fill: "#fda4af", "font-size": 30, "font-weight": 900 }, P.metric_big));
"""
    elif st == "dust_disk_moon_birth":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 15, 115);
const cx = W * 0.5, cy = 870;
for (let ring = 0; ring < 5; ring++) {
  const rx = 255 + ring * 52, ry = 78 + ring * 16;
  ctx.strokeStyle = `rgba(250,204,21,${0.58 - ring * 0.08})`; ctx.lineWidth = 10 - ring * 1.4;
  ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, -0.18, Math.PI, Math.PI * 2); ctx.stroke();
}
const pg = ctx.createRadialGradient(cx - 40, cy - 40, 10, cx, cy, 140);
pg.addColorStop(0, "#fb7185"); pg.addColorStop(0.42, "#334155"); pg.addColorStop(1, "#020617");
ctx.fillStyle = pg; ctx.beginPath(); ctx.arc(cx, cy, 140, 0, Math.PI * 2); ctx.fill();
for (let ring = 0; ring < 5; ring++) {
  const rx = 255 + ring * 52, ry = 78 + ring * 16;
  ctx.strokeStyle = `rgba(251,191,36,${0.70 - ring * 0.09})`; ctx.lineWidth = 11 - ring * 1.5;
  ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, -0.18, 0, Math.PI); ctx.stroke();
}
for (let i = 0; i < 65; i++) {
  const a = t * (0.95 + (i % 5) * 0.25) + i * 0.4;
  const rx = 240 + (i % 12) * 20, ry = rx * 0.30;
  const x0 = Math.cos(a) * rx, y0 = Math.sin(a) * ry, rot = -0.18;
  const px = cx + x0 * Math.cos(rot) - y0 * Math.sin(rot);
  const py = cy + x0 * Math.sin(rot) + y0 * Math.cos(rot);
  ctx.fillStyle = i % 3 === 0 ? "#fde047" : "#38bdf8";
  ctx.beginPath(); ctx.arc(px, py, 3 + (i % 3), 0, Math.PI * 2); ctx.fill();
}
const ma = t * 1.4;
HLP.drawGlowCircle(ctx, cx + Math.cos(ma) * 320, cy + Math.sin(ma) * 96, 18, "#bae6fd", "#38bdf8", 0.95);
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1185, "text-anchor": "middle", fill: "#fde047", "font-size": 28, "font-weight": 900 }, P.metric_big));
"""
    elif st == "gravity_well_drop":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 1, 90);
const dropP = HLP.clamp(t / 0.56, 0, 1);
const impactT = Math.max(0, t - 0.50);
const warp = impactT > 0
  ? HLP.easeOutBack(HLP.clamp(impactT / 0.50, 0, 1)) * 188 + Math.sin(impactT * 10) * Math.exp(-impactT * 2.2) * 28
  : 14 * Math.sin(t * 2.2);
const cx = W * 0.5, cy = 920, rows = 15, cols = 15, gW = 900, gH = 560;
ctx.save(); ctx.lineWidth = 2.6;
for (let r = 0; r <= rows; r++) {
  ctx.beginPath();
  for (let c = 0; c <= cols; c++) {
    const u = (c / cols - 0.5) * 2, v = (r / rows - 0.5) * 2;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warp * Math.exp(-dist * dist * 3.1);
    const sx = cx + u * (gW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gH * 0.5) * 0.60 + well;
    if (c === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.24 + (r/rows)*0.40})`; ctx.stroke();
}
for (let c = 0; c <= cols; c++) {
  ctx.beginPath();
  for (let r = 0; r <= rows; r++) {
    const u = (c / cols - 0.5) * 2, v = (r / rows - 0.5) * 2;
    const dist = Math.hypot(u * 1.12, v * 1.12);
    const well = warp * Math.exp(-dist * dist * 3.1);
    const sx = cx + u * (gW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gH * 0.5) * 0.60 + well;
    if (r === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = "rgba(14, 165, 233, 0.36)"; ctx.stroke();
}
if (impactT > 0) {
  for (let k = 0; k < 3; k++) {
    const rp = ((impactT * 0.88 + k * 0.33) % 1);
    const rx = 55 + rp * 390;
    ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - rp) * 0.72})`; ctx.lineWidth = 3.5 * (1 - rp * 0.5);
    ctx.beginPath(); ctx.ellipse(cx, cy + warp * 0.26, rx, rx * 0.36, 0, 0, Math.PI * 2); ctx.stroke();
  }
}
// Metallic spoon bowl holding ultra-dense core
const spoonSink = impactT > 0 ? HLP.easeOutCubic(HLP.clamp(impactT / 0.48, 0, 1)) * 78 : Math.sin(t * 2.6) * 6;
const syBase = 795 + spoonSink;
const hGrad = ctx.createLinearGradient(cx + 68, syBase - 82, cx + 325, syBase - 145);
hGrad.addColorStop(0, "#cbd5e1"); hGrad.addColorStop(0.5, "#64748b"); hGrad.addColorStop(1, "#e2e8f0");
ctx.strokeStyle = hGrad; ctx.lineWidth = 22; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(cx + 78, syBase - 16); ctx.quadraticCurveTo(cx + 195, syBase - 62, cx + 322, syBase - 108); ctx.stroke();
const bGrad = ctx.createLinearGradient(cx - 98, syBase - 40, cx + 98, syBase + 60);
bGrad.addColorStop(0, "#e2e8f0"); bGrad.addColorStop(0.45, "#475569"); bGrad.addColorStop(1, "#94a3b8");
ctx.fillStyle = bGrad; ctx.beginPath(); ctx.ellipse(cx, syBase + 6, 98, 44, -0.05, 0, Math.PI * 2); ctx.fill();
ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 3; ctx.stroke();
ctx.fillStyle = "rgba(5, 14, 34, 0.86)"; ctx.beginPath(); ctx.ellipse(cx, syBase + 1, 78, 27, -0.05, 0, Math.PI * 2); ctx.fill();
const orbY = dropP < 1 ? HLP.lerp(420, syBase - 2, HLP.easeInCubic(dropP)) : syBase - 2;
if (dropP < 1) {
  const tg = ctx.createLinearGradient(cx, orbY - 190, cx, orbY);
  tg.addColorStop(0, "rgba(56, 189, 248, 0)"); tg.addColorStop(1, "rgba(186, 230, 253, 0.94)");
  ctx.strokeStyle = tg; ctx.lineWidth = 10;
  ctx.beginPath(); ctx.moveTo(cx, orbY - 190); ctx.lineTo(cx, orbY); ctx.stroke();
}
HLP.drawGlowCircle(ctx, cx, orbY, 26 * (1 + 0.08 * Math.sin(t * 14)), "#ffffff", "#38bdf8", 1);
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1295, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 48, "font-weight": 900, "letter-spacing": "0.06em" }, P.metric_big));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1340, "text-anchor": "middle", fill: "rgba(226,232,240,0.75)", "font-size": 24, "font-weight": 700, "letter-spacing": "0.18em" }, (P.metric_label || "GRAVITY WELL DEPTH").slice(0, 24)));
"""
    elif st == "earth_globe_orbit":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 3, 100);
const rot = -20 + t * 48;
const globeX = 540 + Math.sin(t * 0.9) * 38;
const globeY = 850 + Math.cos(t * 0.8) * 24;
HLP.drawEarthGlobe(ctx, globeX, globeY, 275, rot, { clouds: true, atmosphere: true });
const ang = t * 2.1;
const sx = globeX + Math.cos(ang) * 375;
const sy = globeY + Math.sin(ang) * 145;
ctx.save();
ctx.strokeStyle = "rgba(56, 189, 248, 0.72)"; ctx.lineWidth = 4; ctx.setLineDash([14, 10]);
ctx.beginPath(); ctx.ellipse(globeX, globeY, 375, 145, -0.14 + Math.sin(t * 0.5) * 0.1, 0, Math.PI * 2); ctx.stroke();
ctx.restore();
HLP.drawGlowCircle(ctx, sx, sy, 28, "#fff", "#f97316", 1);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1280, "text-anchor": "middle", fill: "#e0f2fe", "font-size": 46, "font-weight": 900 }, P.metric_big));
"""
    elif st == "nasa_deep_space_reveal":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 7, 90);
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const scanY = HLP.lerp(280, 1340, (t * 0.42) % 1);
ctx.save();
const beam = ctx.createLinearGradient(0, scanY - 120, 0, scanY + 120);
beam.addColorStop(0, "rgba(56,189,248,0)");
beam.addColorStop(0.5, "rgba(56,189,248,0.42)");
beam.addColorStop(1, "rgba(56,189,248,0)");
ctx.fillStyle = beam;
ctx.fillRect(0, scanY - 120, W, 240);
ctx.strokeStyle = "rgba(186, 230, 253, 0.92)"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.moveTo(60, scanY); ctx.lineTo(1020, scanY); ctx.stroke();
const rad = 160 + (t * 48) % 210;
ctx.strokeStyle = "rgba(125, 211, 252, 0.92)"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.arc(540, 840, rad, 0, Math.PI * 2); ctx.stroke();
ctx.beginPath(); ctx.arc(540, 840, rad * 1.25, t * 1.3, t * 1.3 + 1.8); ctx.stroke();
ctx.beginPath(); ctx.arc(540, 840, rad * 1.25, t * 1.3 + Math.PI, t * 1.3 + Math.PI + 1.8); ctx.stroke();
ctx.restore();
const cardY = HLP.lerp(1360, 1230, HLP.easeOutCubic(Math.min(1, p * 1.3)));
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY, "text-anchor": "middle", fill: "#38bdf8", "font-size": 56, "font-weight": 900 }, P.metric_big));
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 52, "text-anchor": "middle", fill: "#e2e8f0", "font-size": 26, "font-weight": 700 }, P.metric_label));
"""
    elif st == "cosmic_scale_compare":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 11, 80);
const p = HLP.easeOutBack(HLP.clamp(t / 0.8, 0, 1));
const rL = 125 * p + Math.sin(t * 2.2) * 14;
const rR = 205 * p + Math.cos(t * 1.9) * 18;
HLP.drawEarthGlobe(ctx, 290, 860, rL, -25 + t * 42, { clouds: true, atmosphere: true });
HLP.drawGlowCircle(ctx, 760, 860, rR * 0.72, "#fde68a", "#f97316", 0.96);
ctx.save(); ctx.strokeStyle = "rgba(255,255,255,0.55)"; ctx.lineWidth = 4; ctx.setLineDash([12, 8]);
ctx.beginPath(); ctx.moveTo(435, 860); ctx.lineTo(605, 860); ctx.stroke(); ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 290, y: 1125, "text-anchor": "middle", fill: "#bae6fd", "font-size": 28, "font-weight": 900 }, P.left_label.slice(0, 14)));
svg.appendChild(HLP.svgEl("text", { x: 760, y: 1125, "text-anchor": "middle", fill: "#fdba74", "font-size": 28, "font-weight": 900 }, P.right_label.slice(0, 14)));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1290, "text-anchor": "middle", fill: "#f8fafc", "font-size": 46, "font-weight": 900 }, P.metric_big));
"""
    elif st == "earth_horizon_impact":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 13, 95);
const cx = W * 0.5, groundY = 995;
const impactT = dur * 0.34;
const fallP = HLP.clamp(t / Math.max(0.2, impactT), 0, 1);
const postT = Math.max(0, t - impactT);
HLP.drawEarthHorizon(ctx, cx, groundY, 1260, -18 + t * 14);
ctx.save();
if (postT > 0) {
  const crackP = HLP.easeOutCubic(HLP.clamp(postT / 0.65, 0, 1));
  const crackPaths = [
    [[0, 6], [-56, 48], [-128, 72], [-210, 148], [-285, 192]],
    [[0, 6], [-28, 72], [-80, 126], [-122, 215]],
    [[0, 6], [52, 46], [122, 82], [186, 156], [260, 210]],
    [[0, 6], [26, 62], [68, 134], [108, 224]],
  ];
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  for (const pts of crackPaths) {
    const cnt = Math.max(2, Math.ceil(pts.length * crackP));
    ctx.strokeStyle = `rgba(249, 115, 22, ${0.55 * (1 - postT * 0.08)})`; ctx.lineWidth = 20;
    ctx.beginPath(); ctx.moveTo(cx + pts[0][0], groundY + pts[0][1]);
    for (let i = 1; i < cnt; i++) ctx.lineTo(cx + pts[i][0], groundY + pts[i][1]);
    ctx.stroke();
    ctx.strokeStyle = `rgba(254, 240, 138, ${0.98 * (1 - postT * 0.08)})`; ctx.lineWidth = 4.5; ctx.stroke();
  }
  for (let k = 0; k < 2; k++) {
    const sp = (t * 0.72 + k * 0.45) % 1;
    ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - sp) * 0.90})`; ctx.lineWidth = 8 * (1 - sp * 0.6);
    ctx.beginPath(); ctx.ellipse(cx, groundY, 45 + sp * 420, 16 + sp * 95, 0, 0, Math.PI * 2); ctx.stroke();
  }
  for (let i = 0; i < 24; i++) {
    const ang = -Math.PI * (0.12 + HLP.rand(i * 19) * 0.76);
    const spd = 210 + HLP.rand(i * 7) * 320;
    const px = cx + Math.cos(ang) * spd * postT * 0.55;
    const py = groundY + Math.sin(ang) * spd * postT * 0.55 + 200 * postT * postT;
    if (py < 1380) HLP.drawGlowCircle(ctx, px, py, 6, "#fef08a", "#f97316", Math.max(0.1, 1 - postT * 0.45));
  }
}
const orbY = fallP < 1 ? HLP.lerp(400, groundY, HLP.easeInCubic(fallP)) : groundY + HLP.easeOutCubic(HLP.clamp(postT / 1.8, 0, 1)) * 260;
const tg = ctx.createLinearGradient(cx, Math.max(360, orbY - 240), cx, orbY);
tg.addColorStop(0, "rgba(56, 189, 248, 0)"); tg.addColorStop(1, "rgba(186, 230, 253, 0.95)");
ctx.strokeStyle = tg; ctx.lineWidth = 14;
ctx.beginPath(); ctx.moveTo(cx, Math.max(360, orbY - 240)); ctx.lineTo(cx, orbY); ctx.stroke();
HLP.drawGlowCircle(ctx, cx, orbY, 28, "#ffffff", "#38bdf8", 1);
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 515, "text-anchor": "middle", fill: "#fde047", "font-size": 56, "font-weight": 900 }, P.metric_big));
"""
    elif st == "star_collapse_bracket":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 19, 100);
const cx = W * 0.5, cy = 835;
const collapseP = HLP.easeInOutQuart(HLP.clamp((t - 0.08) / Math.max(0.4, dur * 0.58), 0, 1));
const starR = HLP.lerp(280, 42, collapseP);
ctx.save();
for (let k = 0; k < 3; k++) {
  const sp = (t * 0.65 + k * 0.33) % 1;
  ctx.strokeStyle = k % 2 === 0 ? `rgba(56, 189, 248, ${(1 - sp) * 0.85})` : `rgba(251, 191, 36, ${(1 - sp) * 0.72})`;
  ctx.lineWidth = 8 * (1 - sp * 0.6);
  ctx.beginPath(); ctx.arc(cx, cy, 55 + sp * 430, 0, Math.PI * 2); ctx.stroke();
}
for (let i = 0; i < 40; i++) {
  const ang = (i / 40) * Math.PI * 2 + t * 0.25;
  const dist = (1 - ((t * (0.65 + HLP.rand(i * 11) * 0.7) + HLP.rand(i * 7)) % 1)) * 410 + starR;
  ctx.strokeStyle = collapseP > 0.65 ? "rgba(125,211,252,0.58)" : "rgba(253,224,71,0.50)";
  ctx.lineWidth = 2.6;
  ctx.beginPath(); ctx.moveTo(cx + Math.cos(ang) * dist, cy + Math.sin(ang) * dist);
  ctx.lineTo(cx + Math.cos(ang) * (dist + 46), cy + Math.sin(ang) * (dist + 46)); ctx.stroke();
}
const bg = ctx.createRadialGradient(cx - starR * 0.22, cy - starR * 0.22, starR * 0.08, cx, cy, starR);
if (collapseP < 0.72) {
  bg.addColorStop(0, "#ffffff"); bg.addColorStop(0.38, "#fde047"); bg.addColorStop(0.80, "#ea580c"); bg.addColorStop(1, "#7c2d12");
} else {
  bg.addColorStop(0, "#ffffff"); bg.addColorStop(0.45, "#7dd3fc"); bg.addColorStop(1, "#0284c7");
}
ctx.fillStyle = bg; ctx.beginPath(); ctx.arc(cx, cy, starR, 0, Math.PI * 2); ctx.fill();
ctx.restore();
const span = Math.max(68, starR * 2 + 12), bxL = cx - span / 2, bxR = cx + span / 2, by = 1205;
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by, x2: bxR, y2: by, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxL, y1: by - 22, x2: bxL, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("line", { x1: bxR, y1: by - 22, x2: bxR, y2: by + 22, stroke: "#38bdf8", "stroke-width": 4 }));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1292, "text-anchor": "middle", fill: collapseP > 0.72 ? "#7dd3fc" : "#fde047", "font-size": 52, "font-weight": 900 }, P.metric_big));
"""
    elif st == "atom_crush_compression":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 23, 95);
const cx = W * 0.5, cy = 830;
const crushP = HLP.easeInOutQuart(HLP.clamp((t - 0.06) / Math.max(0.4, dur * 0.62), 0, 1));
const orbitScale = HLP.lerp(1.0, 0.16, crushP);
for (let i = 0; i < 8; i++) {
  const ang = (i / 8) * Math.PI * 2;
  const outer = HLP.lerp(425, 225, crushP) + Math.sin(t * 9) * 10;
  const inner = outer - 76;
  const x1 = cx + Math.cos(ang) * outer, y1 = cy + Math.sin(ang) * outer;
  const x2 = cx + Math.cos(ang) * inner, y2 = cy + Math.sin(ang) * inner;
  svg.appendChild(HLP.svgEl("line", { x1, y1, x2, y2, stroke: "#f43f5e", "stroke-width": 7, "stroke-linecap": "round" }));
  svg.appendChild(HLP.svgEl("polygon", {
    points: `${x2},${y2} ${x2 + Math.cos(ang + 2.55) * 18},${y2 + Math.sin(ang + 2.55) * 18} ${x2 + Math.cos(ang - 2.55) * 18},${y2 + Math.sin(ang - 2.55) * 18}`,
    fill: "#f43f5e"
  }));
}
ctx.save();
const tilts = [0.22, -0.52, 1.05];
for (let k = 0; k < 3; k++) {
  ctx.save(); ctx.translate(cx, cy); ctx.rotate(tilts[k] + t * (0.65 + k * 0.2));
  const rx = 290 * orbitScale, ry = 112 * orbitScale;
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.80 - crushP * 0.30})`; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); ctx.stroke();
  const eAng = t * (4.2 + k * 1.4) + k * 2.1;
  HLP.drawGlowCircle(ctx, Math.cos(eAng) * rx, Math.sin(eAng) * ry, 14, "#ffffff", "#38bdf8", 0.95);
  ctx.restore();
}
const offsets = [[0,0],[1,0],[-1,0],[0.5,0.87],[-0.5,0.87],[0.5,-0.87],[-0.5,-0.87]];
const spread = HLP.lerp(56, 46, crushP), vib = crushP > 0.6 ? Math.sin(t * 36) * 3.5 : 0;
for (let i = 0; i < offsets.length; i++) {
  const ox = cx + offsets[i][0] * spread + (i % 2 === 0 ? vib : -vib);
  const oy = cy + offsets[i][1] * spread + (i % 3 === 0 ? -vib : vib);
  const g = ctx.createRadialGradient(ox - 8, oy - 8, 4, ox, oy, 28);
  g.addColorStop(0, "#ffffff"); g.addColorStop(0.45, i % 2 === 0 ? "#38bdf8" : "#818cf8"); g.addColorStop(1, "#0f172a");
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(ox, oy, 27, 0, Math.PI * 2); ctx.fill();
}
ctx.restore();
const emptyPct = Math.max(0.0, HLP.lerp(99.9, 0.0, crushP));
svg.appendChild(HLP.svgEl("text", { x: cx, y: 1295, "text-anchor": "middle", fill: "#fda4af", "font-size": 46, "font-weight": 900 }, `${emptyPct.toFixed(1)}% EMPTY SPACE`));
"""
    elif st == "earth_core_cutaway":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 29, 95);
const cx = W * 0.45, cy = 860, R = 310;
const sliceP = HLP.easeInOutQuart(HLP.clamp(t / Math.max(0.4, dur * 0.85), 0, 1));
const orbY = HLP.lerp(cy - R - 80, cy + R + 45, sliceP);
HLP.drawEarthGlobe(ctx, cx, cy, R, 12 + t * 24, { tiltLat: 18, cutaway: true });
const boreTop = cy - R, boreBot = Math.min(cy + R, Math.max(boreTop, orbY));
if (boreBot > boreTop) {
  const bGrad = ctx.createLinearGradient(cx - 24, 0, cx + 24, 0);
  bGrad.addColorStop(0, "rgba(56, 189, 248, 0)"); bGrad.addColorStop(0.5, "rgba(186, 230, 253, 0.94)"); bGrad.addColorStop(1, "rgba(56, 189, 248, 0)");
  ctx.fillStyle = bGrad; ctx.fillRect(cx - 24, boreTop, 48, boreBot - boreTop);
}
HLP.drawGlowCircle(ctx, cx, orbY, 26, "#ffffff", "#38bdf8", 1);
const gx = 890, gyTop = cy - R, gyBot = cy + R;
const fillH = HLP.clamp((orbY - gyTop) / (gyBot - gyTop), 0, 1);
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyBot, stroke: "rgba(148,163,184,0.38)", "stroke-width": 8, "stroke-linecap": "round" }));
svg.appendChild(HLP.svgEl("line", { x1: gx, y1: gyTop, x2: gx, y2: gyTop + (gyBot - gyTop) * fillH, stroke: "#38bdf8", "stroke-width": 8, "stroke-linecap": "round" }));
svg.appendChild(HLP.svgEl("text", { x: gx, y: gyTop - 26, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 28, "font-weight": 900 }, "DEPTH"));
svg.appendChild(HLP.svgEl("text", { x: gx, y: gyBot + 52, "text-anchor": "middle", fill: "#f8fafc", "font-size": 36, "font-weight": 900 }, `${HLP.fmtInt(fillH * 3959)} MI`));
svg.appendChild(HLP.svgEl("text", { x: cx + 22, y: cy - 236, fill: "#5eead4", "font-size": 22, "font-weight": 800 }, "CRUST"));
svg.appendChild(HLP.svgEl("text", { x: cx + 100, y: cy - 108, fill: "#fdba74", "font-size": 22, "font-weight": 800 }, "MANTLE"));
svg.appendChild(HLP.svgEl("text", { x: cx + 22, y: cy + 8, fill: "#1e293b", "font-size": 22, "font-weight": 900 }, "CORE"));
"""
    elif st == "axis_tunnel_oscillation":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 31, 95);
const cx = W * 0.5, cy = 855, R = 250, omega = 4.2;
const amp = 365 * (1 - 0.05 * (t / Math.max(0.5, dur)));
const orbY = cy + Math.cos(t * omega) * amp;
HLP.drawEarthGlobe(ctx, cx, cy, R, -45 + t * 28, { tiltLat: 16 });
ctx.save();
ctx.strokeStyle = "rgba(186, 230, 253, 0.58)"; ctx.lineWidth = 4; ctx.setLineDash([12, 12]);
ctx.beginPath(); ctx.moveTo(cx, cy - 385); ctx.lineTo(cx, cy + 385); ctx.stroke();
ctx.setLineDash([]);
for (let k = 1; k <= 14; k++) {
  const tk = Math.max(0, t - k * 0.022);
  const yk = cy + Math.cos(tk * omega) * amp;
  ctx.fillStyle = `rgba(56, 189, 248, ${(1 - k / 15) * 0.58})`;
  ctx.beginPath(); ctx.arc(cx, yk, 22 * (1 - k / 18), 0, Math.PI * 2); ctx.fill();
}
HLP.drawGlowCircle(ctx, cx, orbY, 24, "#ffffff", "#38bdf8", 1);
ctx.restore();
const dirSign = orbY > cy ? -1 : 1, arrowY = orbY + dirSign * 64;
svg.appendChild(HLP.svgEl("line", { x1: cx + 78, y1: orbY, x2: cx + 78, y2: arrowY + dirSign * 30, stroke: "#38bdf8", "stroke-width": 7, "stroke-linecap": "round" }));
svg.appendChild(HLP.svgEl("polygon", { points: `${cx+78},${arrowY+dirSign*46} ${cx+62},${arrowY+dirSign*16} ${cx+94},${arrowY+dirSign*16}`, fill: "#38bdf8" }));
svg.appendChild(HLP.svgEl("text", { x: cx + 112, y: (orbY + arrowY) / 2 + 8, fill: "#7dd3fc", "font-size": 24, "font-weight": 800 }, "GRAVITY"));
"""
    else:  # pulsar_beam_radar
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 17, 115);
const cx = 540, cy = 835, tilt = -0.58 + t * 14.0;
ctx.save(); ctx.translate(cx, cy); ctx.rotate(tilt);
for (const side of [-1, 1]) {
  for (let ring = 1; ring <= 3; ring++) {
    ctx.strokeStyle = `rgba(129, 140, 248, ${0.46 - ring * 0.10})`; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.ellipse(side * (92 * ring), 0, 92 * ring, 155 * ring * 0.65, 0, 0, Math.PI * 2); ctx.stroke();
  }
}
ctx.globalCompositeOperation = "lighter";
for (const dir of [-1, 1]) {
  const grad = ctx.createLinearGradient(0, 0, 0, dir * 680);
  grad.addColorStop(0.0, "rgba(255,255,255,0.96)"); grad.addColorStop(0.18, "rgba(56,189,248,0.85)");
  grad.addColorStop(0.55, "rgba(139,92,246,0.42)"); grad.addColorStop(1.0, "rgba(56,189,248,0)");
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.moveTo(-18, 0); ctx.lineTo(-148, dir * 680); ctx.lineTo(148, dir * 680); ctx.lineTo(18, 0); ctx.closePath(); ctx.fill();
}
ctx.globalCompositeOperation = "source-over";
ctx.restore();
HLP.drawGlowCircle(ctx, cx, cy, 46, "#ffffff", "#38bdf8", 1);
const frac = HLP.easeOutCubic(HLP.clamp(t / Math.max(0.4, dur * 0.6), 0, 1));
svg.appendChild(HLP.svgEl("circle", { cx, cy: 1270, r: 82, fill: "rgba(3,7,18,0.62)", stroke: "rgba(148,163,184,0.28)", "stroke-width": 8 }));
svg.appendChild(HLP.svgEl("circle", { cx, cy: 1270, r: 82, fill: "none", stroke: "#38bdf8", "stroke-width": 8, "stroke-dasharray": `${515 * frac} 515`, "stroke-linecap": "round", transform: `rotate(-90 ${cx} 1270)` }));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1285, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 36, "font-weight": 900 }, P.metric_big));
"""
    return f"const P = {_clean_json_for_js(json.loads(p))};\n{_ORBX_AMBIENT_JS}\n{body}"


def _js_for_matchmystery(beat: dict[str, Any], idx: int) -> str:
    p_obj = {
        "scene_type": beat.get("scene_type", "archival_stadium_card"),
        "metric_big": _safe_str(beat.get("metric_big"), "1966"),
        "metric_label": _safe_str(beat.get("metric_label"), beat.get("anchor", "")),
        "sub_label": _safe_str(beat.get("sub_label"), ""),
        "left_label": _safe_str(beat.get("left_label"), "SIDE A"),
        "right_label": _safe_str(beat.get("right_label"), "SIDE B"),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "photo_key": f"wiki_{idx}",
        "idx": idx,
    }
    st = p_obj["scene_type"]
    if st == "tactical_pitch_play":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const cam = makeCam([14 - p * 6, 17 - p * 2.5, -2 + p * 10], [11, 0.5, 30 + p * 6], 48);
ctx.fillStyle = "#06150e"; ctx.fillRect(0, 0, W, H);
drawTacticalPitch3D(ctx, cam, t);
drawPitchLine3D(ctx, cam, [[4, 18], [9, 28], [16, 40], [18, 52]], "#facc15", 10, p * 1.25);
drawPitchLine3D(ctx, cam, [[20, 22], [15, 32], [12, 44]], "#38bdf8", 8, p * 1.15);
drawTargetRing3D(ctx, cam, 18, 52, 4.4, t, "#facc15");
drawTacticalPlayer(ctx, cam, { x: 5.5 + p * 8, z: 20 + p * 18, t, phase: 0.4, speed: 0.9, jersey: "10", label: P.left_label.slice(0, 10), kit: "#f8fafc", shorts: "#0f172a", boot: "#0f172a" });
drawTacticalPlayer(ctx, cam, { x: 16.5 - p * 4, z: 26 + p * 14, t, phase: 1.1, speed: 0.75, jersey: "6", label: P.right_label.slice(0, 10), kit: "#ef4444", shorts: "#0f172a", boot: "#0f172a" });
drawScoreBug(svg, P.metric_big.slice(0, 8), P.headline.slice(0, 14));
"""
    elif st == "referee_rule_morph":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const glow = 0.5 + 0.5 * Math.sin(t * 6);
const sway = Math.sin(t * 2.2) * 32;
ctx.save();
ctx.translate(540 - sway, 820);
ctx.rotate(-0.22 + Math.sin(t * 2.0) * 0.14);
ctx.fillStyle = "#facc15"; ctx.beginPath(); ctx.roundRect(-235, -185, 225, 340, 24); ctx.fill();
ctx.strokeStyle = "#fff"; ctx.lineWidth = 7; ctx.stroke();
ctx.restore();
ctx.save();
ctx.translate(540 + sway, 820);
ctx.rotate(0.18 - Math.sin(t * 2.0) * 0.14);
ctx.shadowColor = `rgba(239,68,68,${0.45 + glow * 0.45})`; ctx.shadowBlur = 55;
ctx.fillStyle = "#ef4444"; ctx.beginPath(); ctx.roundRect(10, -170, 225, 340, 24); ctx.fill();
ctx.strokeStyle = "#fff"; ctx.lineWidth = 7; ctx.stroke();
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1280, "text-anchor": "middle", fill: "#f8fafc", "font-size": 52, "font-weight": 900 }, P.metric_big));
"""
    elif st == "stat_duel_split":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur * 0.85), 0, 1);
const slideX = HLP.lerp(180, 0, HLP.easeOutCubic(Math.min(1, p * 1.4)));
ctx.save();
ctx.fillStyle = "rgba(15, 23, 42, 0.90)";
ctx.beginPath(); ctx.roundRect(80 - slideX, 600, 420, 470, 26); ctx.fill();
ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 6; ctx.stroke();
ctx.beginPath(); ctx.roundRect(580 + slideX, 600, 420, 470, 26); ctx.fill();
ctx.strokeStyle = "#ef4444"; ctx.lineWidth = 6; ctx.stroke();
const b1 = 60 + 240 * p, b2 = 40 + 185 * p;
ctx.fillStyle = "#22c55e"; ctx.fillRect(145 - slideX, 1020 - b1, 290, b1);
ctx.fillStyle = "#ef4444"; ctx.fillRect(645 + slideX, 1020 - b2, 290, b2);
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 290, y: 675, "text-anchor": "middle", fill: "#4ade80", "font-size": 34, "font-weight": 900 }, P.left_label.slice(0, 12)));
svg.appendChild(HLP.svgEl("text", { x: 790, y: 675, "text-anchor": "middle", fill: "#f87171", "font-size": 34, "font-weight": 900 }, P.right_label.slice(0, 12)));
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1275, "text-anchor": "middle", fill: "#facc15", "font-size": 48, "font-weight": 900 }, P.metric_big));
"""
    elif st == "timeline_match_clock":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const ang = -Math.PI / 2 + p * Math.PI * 2;
const cardY = HLP.lerp(820, 770, Math.sin(t * 1.4) * 0.5 + 0.5);
ctx.save();
ctx.translate(540, cardY);
ctx.fillStyle = "rgba(8, 22, 16, 0.88)";
ctx.beginPath(); ctx.arc(0, 0, 275, 0, Math.PI * 2); ctx.fill();
ctx.strokeStyle = "rgba(34, 197, 94, 0.25)"; ctx.lineWidth = 22; ctx.stroke();
ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 22; ctx.lineCap = "round";
ctx.beginPath(); ctx.arc(0, 0, 275, -Math.PI / 2, ang); ctx.stroke();
const hx = Math.cos(ang) * 235, hy = Math.sin(ang) * 235;
ctx.strokeStyle = "#facc15"; ctx.lineWidth = 8;
ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(hx, hy); ctx.stroke();
HLP.drawGlowCircle(ctx, hx, hy, 18, "#ffffff", "#facc15", 1);
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 18, "text-anchor": "middle", fill: "#f8fafc", "font-size": 86, "font-weight": 900 }, P.metric_big));
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 345, "text-anchor": "middle", fill: "#4ade80", "font-size": 32, "font-weight": 800 }, P.headline.slice(0, 28)));
"""
    elif st == "magnifier_proof_card":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const scanY = HLP.lerp(420, 1240, (t * 0.45) % 1);
ctx.save();
ctx.fillStyle = "rgba(10, 28, 19, 0.86)";
ctx.beginPath(); ctx.roundRect(75, 505, 930, 740, 30); ctx.fill();
ctx.strokeStyle = "rgba(34, 197, 94, 0.65)"; ctx.lineWidth = 5; ctx.stroke();
// Subtle tactical grid inside proof dossier
ctx.strokeStyle = "rgba(134, 239, 172, 0.14)"; ctx.lineWidth = 2;
for (let gx = 135; gx < 980; gx += 75) { ctx.beginPath(); ctx.moveTo(gx, 525); ctx.lineTo(gx, 1225); ctx.stroke(); }
for (let gy = 565; gy < 1220; gy += 75) { ctx.beginPath(); ctx.moveTo(95, gy); ctx.lineTo(985, gy); ctx.stroke(); }
ctx.strokeStyle = "rgba(250, 204, 21, 0.36)"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.moveTo(95, scanY); ctx.lineTo(985, scanY); ctx.stroke();
ctx.restore();
// Left headline dossier card + circular magnifier pop-off on right
ctx.save();
ctx.translate(275, 765 + Math.sin(t * 2.1) * 12);
ctx.fillStyle = "#052e16";
ctx.beginPath(); ctx.roundRect(-165, -145, 330, 290, 22); ctx.fill();
ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 5; ctx.stroke();
ctx.fillStyle = "#facc15"; ctx.font = '900 58px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.metric_big.slice(0, 10), 0, -24);
ctx.fillStyle = "#dcfce7"; ctx.font = '800 24px "Segoe UI", sans-serif';
ctx.fillText(P.left_label.slice(0, 14).toUpperCase(), 0, 52);
ctx.fillStyle = "#4ade80"; ctx.font = '700 22px "Segoe UI", sans-serif';
ctx.fillText(P.metric_label.slice(0, 18).toUpperCase(), 0, 96);
ctx.restore();
const pUri = HLP.assets[P.photo_key] || "";
HLP.drawMagnifierCallout(ctx, pUri, 440, 745, 705, 815, 195, P.headline.slice(0, 20), Math.min(1, p * 1.9), "#facc15", t);
HLP.drawKeywordStrip(ctx, 540, 1290, (P.sub_label || P.metric_label || P.headline).slice(0, 26).toUpperCase(), Math.min(1, p * 2.2), "#22c55e", "#052e16", 26);
"""
    else:  # archival_stadium_card / trophy_verdict_reveal
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const sc = HLP.lerp(0.84, 1.06, p);
const bobY = Math.sin(t * 2.5) * 16;
ctx.save();
ctx.translate(540, 840 + bobY); ctx.scale(sc, sc);
ctx.fillStyle = "rgba(8, 22, 16, 0.88)";
ctx.beginPath(); ctx.roundRect(-370, -195, 740, 390, 28); ctx.fill();
ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 7; ctx.stroke();
ctx.fillStyle = "#facc15";
ctx.beginPath(); ctx.roundRect(-230, -150, 460, 58, 14); ctx.fill();
ctx.fillStyle = "#111"; ctx.font = '900 28px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText(P.metric_label.slice(0, 20), 0, -121);
ctx.fillStyle = "#ffffff"; ctx.font = '900 88px "Segoe UI", sans-serif';
ctx.fillText(P.metric_big.slice(0, 12), 0, 12);
ctx.fillStyle = "#86efac"; ctx.font = '800 30px "Segoe UI", sans-serif';
ctx.fillText(P.headline.slice(0, 28), 0, 120);
ctx.restore();
"""
    return f"{MM_HYBRID_PREAMBLE}\nconst P = {_clean_json_for_js(p_obj)};\n{_MM_BEAM_JS}\n{body}"


def _js_for_mapit(beat: dict[str, Any], idx: int) -> str:
    lon = float(beat.get("lon") or 33.74)
    lat = float(beat.get("lat") or 21.87)
    s_lon = float(beat.get("start_lon") or 0.0)
    s_lat = float(beat.get("start_lat") or 0.0)
    e_lon = float(beat.get("end_lon") or 0.0)
    e_lat = float(beat.get("end_lat") or 0.0)
    if s_lon == 0.0 and s_lat == 0.0:
        s_lon, s_lat = lon - 6.0, lat - 2.0
    if e_lon == 0.0 and e_lat == 0.0:
        e_lon, e_lat = lon, lat
    vehicle = _safe_str(beat.get("route_vehicle"), "pin").lower()
    if vehicle not in ("ship", "plane", "pin"):
        hay = f"{beat.get('anchor','')} {beat.get('narration','')}".lower()
        vehicle = "plane" if any(k in hay for k in ("flight", "fly", "jet", "plane", "extradit", "air")) else (
            "ship" if any(k in hay for k in ("ship", "sea", "port", "fleet", "voyage", "strait", "canal")) else "pin"
        )
    p_obj = {
        "scene_type": beat.get("scene_type", "border_line_draw"),
        "lon": lon,
        "lat": lat,
        "start_lon": s_lon,
        "start_lat": s_lat,
        "end_lon": e_lon,
        "end_lat": e_lat,
        "route_vehicle": vehicle,
        "start_date": _safe_str(beat.get("start_date"), _safe_str(beat.get("metric_big"), "")),
        "end_date": _safe_str(beat.get("end_date"), _safe_str(beat.get("metric_label"), "")),
        "highlight_iso": list(beat.get("highlight_iso") or []),
        "sat_key": f"sat_{idx}",
        "photo_key": f"wiki_{idx}",
        "metric_big": _safe_str(beat.get("metric_big"), ""),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "left_label": _safe_str(beat.get("left_label"), _safe_str(beat.get("anchor"), "")),
        "right_label": _safe_str(beat.get("right_label"), _safe_str(beat.get("sub_label"), "")),
    }
    st = p_obj["scene_type"]
    if st == "parchment_journey_map":
        body = r"""
const routePts = [[P.start_lon, P.start_lat], [(P.start_lon + P.end_lon) * 0.5, (P.start_lat + P.end_lat) * 0.5 + 1.4], [P.end_lon, P.end_lat]];
const cLon = (P.start_lon + P.end_lon) * 0.5 || P.lon;
const cLat = (P.start_lat + P.end_lat) * 0.5 || P.lat;
HLP.drawParchmentRouteMap(ctx, cLon, cLat, HLP.lerp(20, 32, HLP.clamp(t / Math.max(0.2, dur), 0, 1)), t, dur, {
  highlightIds: P.highlight_iso,
  vehicle: P.route_vehicle,
  photoUri: HLP.assets[P.photo_key] || "",
  photoLabel: P.headline,
  routes: [{ pts: routePts }],
  stamps: [
    { x: 300, y: 520, date: P.start_date, label: P.left_label },
    { x: 750, y: 1030, date: P.end_date, label: P.headline }
  ]
});
"""
    elif st == "terrain_relief_3d":
        body = r"""
ctx.fillStyle = "rgba(8, 28, 24, 0.25)";
ctx.fillRect(0, 0, W, H);
"""
    elif st == "enclave_micro_map":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
HLP.drawOrthoEnclaveMap(ctx, P.lon, P.lat, HLP.lerp(42, 68, p), t, {
  highlightIds: P.highlight_iso,
  routes: [{ pts: [[P.lon - 2.2, P.lat - 1.0], [P.lon, P.lat], [P.lon + 2.2, P.lat + 0.8]], color: "#f97316", width: 8, progress: Math.min(1, p * 1.35) }]
});
const pUri = HLP.assets[P.photo_key] || "";
HLP.drawMagnifierCallout(ctx, pUri, 540, 840, 755, 625, 158, P.left_label.slice(0, 16), Math.min(1, p * 1.8), "#ffdb26", t);
HLP.drawKeywordStrip(ctx, 540, 1245, (P.metric_big || P.headline).slice(0, 26).toUpperCase(), Math.min(1, p * 2.1), "#ffdb26", "#111111", 30);
"""
    elif st == "satellite_flyin_popup":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const sat = HLP.assets[P.sat_key];
if (sat && sat.tiles && sat.tiles.length) {
  HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.46, HLP.lerp(1.32, 1.72, p), -p * 30, p * 18, { t, showPin: true });
} else {
  HLP.drawGeoBorderMap(ctx, P.lon, P.lat, HLP.lerp(28, 42, p), { highlightIds: P.highlight_iso, highlightColor: "rgba(249, 115, 22, 0.30)" });
}
const pUri = HLP.assets[P.photo_key] || "";
if (pUri) {
  HLP.drawMagnifierCallout(ctx, pUri, 540, 880, 725, 665, 165, P.headline.slice(0, 18), p * 1.8, "#ffdb26", t);
}
if (P.metric_big) {
  HLP.drawKeywordStrip(ctx, 540, 1280, P.metric_big.slice(0, 26).toUpperCase(), Math.min(1, p * 2.0), "#ffdb26", "#111111", 30);
}
"""
    elif st == "satellite_verdict_callout":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const sat = HLP.assets[P.sat_key];
if (sat && sat.tiles && sat.tiles.length) {
  HLP.drawSatMap(ctx, sat, W * 0.5, H * 0.46, HLP.lerp(1.32, 1.72, p), -p * 30, p * 18, { t, showPin: true });
} else {
  HLP.drawGeoBorderMap(ctx, P.lon, P.lat, HLP.lerp(28, 42, p), { highlightIds: P.highlight_iso, highlightColor: "rgba(249, 115, 22, 0.30)" });
}
const pUri = HLP.assets[P.photo_key];
if (pUri) {
  HLP.drawPhotoPopup(ctx, pUri, 690, 680, 350, 245, P.headline.slice(0, 18), p * 1.6, 0.04);
}
if (P.metric_big) {
  HLP.drawKeywordStrip(ctx, 540, 1285, P.metric_big.slice(0, 26).toUpperCase(), Math.min(1, p * 2.0), "#f97316", "#111111", 30);
}
"""
    elif st == "two_country_paradox":
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
HLP.drawGeoBorderMap(ctx, P.lon, P.lat, HLP.lerp(26, 38, p), {
  highlightIds: P.highlight_iso,
  highlightColor: "rgba(233, 223, 200, 0.22)",
  routes: [{ pts: [[P.lon - 6, P.lat], [P.lon + 6, P.lat]], color: "#f97316", width: 7, progress: Math.min(1, p * 1.2) }]
});
const pop = HLP.easeOutBack(Math.min(1, p * 1.6));
ctx.save(); ctx.translate(290, 1080); ctx.scale(pop, pop);
ctx.fillStyle = "rgba(15,36,33,0.92)"; ctx.beginPath(); ctx.roundRect(-170, -64, 340, 128, 16); ctx.fill();
ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 4; ctx.stroke();
ctx.fillStyle = "#e9dfc8"; ctx.font = '900 28px "Segoe UI", sans-serif'; ctx.textAlign = "center"; ctx.fillText(P.left_label.slice(0, 14), 0, 10);
ctx.restore();
ctx.save(); ctx.translate(790, 1080); ctx.scale(pop, pop);
ctx.fillStyle = "rgba(15,36,33,0.92)"; ctx.beginPath(); ctx.roundRect(-170, -64, 340, 128, 16); ctx.fill();
ctx.strokeStyle = "#f97316"; ctx.lineWidth = 4; ctx.stroke();
ctx.fillStyle = "#e9dfc8"; ctx.font = '900 28px "Segoe UI", sans-serif'; ctx.textAlign = "center"; ctx.fillText(P.right_label.slice(0, 14), 0, 10);
ctx.restore();
"""
    else:  # border_line_draw / route_corridor_zoom
        body = r"""
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
HLP.drawGeoBorderMap(ctx, P.lon, P.lat, HLP.lerp(20, 34, p), {
  highlightIds: P.highlight_iso,
  highlightColor: "rgba(249, 115, 22, 0.28)",
  routes: [
    { pts: [[P.lon - 8, P.lat - 2], [P.lon - 1, P.lat + 1], [P.lon + 7, P.lat - 1]], color: "#f97316", width: 8, progress: HLP.easeOutCubic(Math.min(1, p * 1.25)) }
  ]
});
const pulse = 20 + Math.sin(t * 7) * 8;
HLP.drawGlowCircle(ctx, 540, 880, pulse, "#fff", "#f97316", 0.95);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1275, "text-anchor": "middle", fill: "#e9dfc8", "font-size": 40, "font-weight": 900, "letter-spacing": "0.10em" }, P.headline.slice(0, 22).toUpperCase()));
"""
    return f"const P = {_clean_json_for_js(p_obj)};\n{body}"


def _js_for_clipd(beat: dict[str, Any], idx: int) -> str:
    subj_fallback = _safe_str(beat.get("asset_query"), _safe_str(beat.get("headline"), beat.get("anchor", "")))
    p_obj = {
        "scene_type": beat.get("scene_type", "portrait_cutout_reveal"),
        "portrait_key": f"portrait_{idx}",
        "portrait_fallback": "portrait_0",
        "metric_big": _safe_str(beat.get("metric_big"), "$9B"),
        "metric_label": _safe_str(beat.get("metric_label"), beat.get("anchor", "")),
        "outlet": _safe_str(beat.get("outlet"), "INVESTIGATION"),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "left_label": _safe_str(beat.get("left_label"), subj_fallback),
        "start_val": _safe_str(beat.get("start_val"), "$100M"),
        "end_val": _safe_str(beat.get("end_val"), "$0"),
        "drop_badge": _safe_str(beat.get("drop_badge"), "-99%"),
        "stamp_text": _safe_str(beat.get("stamp_text"), "EXPOSED"),
    }
    st = p_obj["scene_type"]
    if st == "hook_money_slam":
        body = r"""
drawNewsroomBg(ctx, t);
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const sc = HLP.lerp(0.80, 1.08, p);
const sy = 860 + Math.sin(t * 2.6) * 18;
// Sweeping crimson spotlight band
ctx.save();
const beamX = HLP.lerp(-200, W + 200, (t * 0.55) % 1);
const bg = ctx.createLinearGradient(beamX - 180, 0, beamX + 180, 0);
bg.addColorStop(0, "rgba(255,46,67,0)"); bg.addColorStop(0.5, "rgba(255,46,67,0.34)"); bg.addColorStop(1, "rgba(255,46,67,0)");
ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
ctx.restore();
ctx.save(); ctx.translate(540, sy); ctx.scale(sc, sc);
ctx.fillStyle = "#ff2e43";
ctx.beginPath(); ctx.roundRect(-390, -180, 780, 360, 28); ctx.fill();
ctx.fillStyle = "#080a0f";
ctx.beginPath(); ctx.roundRect(-374, -164, 748, 328, 22); ctx.fill();
ctx.fillStyle = "#facc15"; ctx.font = '900 112px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText(P.metric_big.slice(0, 10), 0, -18);
ctx.fillStyle = "#f8fafc"; ctx.font = '800 34px "Segoe UI", sans-serif';
ctx.fillText(P.metric_label.slice(0, 24).toUpperCase(), 0, 92);
ctx.restore();
"""
    elif st == "headline_flash_stack":
        body = r"""
drawNewsroomBg(ctx, t);
const bgUri = HLP.assets[P.portrait_key] || HLP.assets[P.portrait_fallback] || "";
if (bgUri) {
  ctx.save(); ctx.globalAlpha = 0.28;
  drawPortraitCutout(ctx, bgUri, 540, 780, 480, 540, "", 1, "?", t);
  ctx.restore();
}
drawHeadlineCard(ctx, 520, 620, 820, P.outlet, P.headline, Math.min(1, t / 0.4), -0.04, Math.min(1, t / 0.7));
drawHeadlineCard(ctx, 560, 860, 820, "RECEIPT #2", P.metric_label || P.headline, Math.min(1, Math.max(0, (t - 0.35) / 0.4)), 0.03, Math.min(1, Math.max(0, (t - 0.6) / 0.5)));
drawHeadlineCard(ctx, 535, 1100, 820, "VERDICT", P.stamp_text, Math.min(1, Math.max(0, (t - 0.7) / 0.4)), -0.02, 1);
"""
    elif st == "crossed_vs_comparison":
        body = r"""
drawNewsroomBg(ctx, t);
const p = HLP.clamp(t / Math.max(0.25, dur), 0, 1);
ctx.save();
const beamX = HLP.lerp(-180, W + 180, (t * 0.56) % 1);
const bg = ctx.createLinearGradient(beamX - 200, 0, beamX + 200, 0);
bg.addColorStop(0, "rgba(255,46,67,0)"); bg.addColorStop(0.5, "rgba(255,46,67,0.34)"); bg.addColorStop(1, "rgba(255,46,67,0)");
ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
ctx.restore();
const cx = W * 0.5, shakeX = Math.sin(t * 24) * (p < 0.65 ? 12 : 4);
const bobY = Math.sin(t * 2.4) * 14;
ctx.save();
ctx.fillStyle = "#111827"; ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.roundRect(140 + shakeX, 515 + bobY, 800, 245, 24); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#94a3b8"; ctx.font = '800 22px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText("WHAT INVESTORS SAW", cx + shakeX, 580 + bobY);
ctx.fillStyle = "#ffffff"; ctx.font = '900 50px "Segoe UI", sans-serif';
ctx.fillText(P.left_label.slice(0, 18).toUpperCase(), cx + shakeX, 665 + bobY);
const xP = HLP.easeOutCubic(HLP.clamp((p - 0.14) / 0.30, 0, 1));
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 18; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(270, 550 + bobY); ctx.lineTo(HLP.lerp(270, 810, xP), HLP.lerp(550, 725, xP) + bobY); ctx.stroke();
ctx.beginPath(); ctx.moveTo(810, 550 + bobY); ctx.lineTo(HLP.lerp(810, 270, xP), HLP.lerp(550, 725, xP) + bobY); ctx.stroke();
// Bottom amber truth box with spinning rotor icon
ctx.globalAlpha = HLP.clamp((p - 0.12) * 3, 0, 1);
ctx.fillStyle = "#0f172a"; ctx.strokeStyle = "#facc15"; ctx.lineWidth = 5;
ctx.beginPath(); ctx.roundRect(140, 845 - bobY, 800, 290, 24); ctx.fill(); ctx.stroke();
ctx.save(); ctx.translate(275, 990 - bobY); ctx.rotate(t * 7.5);
ctx.strokeStyle = "#facc15"; ctx.lineWidth = 4;
ctx.beginPath(); ctx.arc(0, 0, 76, 0, Math.PI * 2); ctx.stroke();
for (let k = 0; k < 6; k++) {
  const a = (k / 6) * Math.PI * 2;
  ctx.fillStyle = k % 2 === 0 ? "#ff2e43" : "#38bdf8";
  ctx.beginPath(); ctx.arc(Math.cos(a) * 50, Math.sin(a) * 50, 14, 0, Math.PI * 2); ctx.fill();
}
ctx.restore();
ctx.fillStyle = "#facc15"; ctx.font = '800 22px "Segoe UI", sans-serif'; ctx.textAlign = "left";
ctx.fillText("WHAT ACTUALLY HAPPENED", 405, 935 - bobY);
ctx.fillStyle = "#ffffff"; ctx.font = '900 46px "Segoe UI", sans-serif';
ctx.fillText((P.metric_label || P.headline).slice(0, 16).toUpperCase(), 405, 1015 - bobY);
ctx.restore();
"""
    elif st == "crimson_crash_chart":
        body = r"""
drawNewsroomBg(ctx, t);
const p = HLP.clamp(t / Math.max(0.2, dur * 0.90), 0, 1);
// Full-height sweeping crimson spotlight band
ctx.save();
const beamX = HLP.lerp(-180, W + 180, (t * 0.58) % 1);
const bg = ctx.createLinearGradient(beamX - 200, 0, beamX + 200, 0);
bg.addColorStop(0, "rgba(255,46,67,0)"); bg.addColorStop(0.5, "rgba(255,46,67,0.38)"); bg.addColorStop(1, "rgba(255,46,67,0)");
ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
ctx.restore();
ctx.save();
const cardY = HLP.lerp(590, 520, p);
ctx.fillStyle = "rgba(17, 24, 39, 0.80)";
ctx.beginPath(); ctx.roundRect(90, cardY, 900, 610, 24); ctx.fill();
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 7; ctx.stroke();
const pts = [[140, cardY + 110], [310, cardY + 95], [480, cardY + 195], [650, cardY + 375], [820, cardY + 495], [940, cardY + 550]];
const count = Math.max(2, Math.ceil(pts.length * p));
ctx.beginPath(); ctx.moveTo(pts[0][0], cardY + 595);
for (let i = 0; i < count; i++) ctx.lineTo(pts[i][0], pts[i][1]);
ctx.lineTo(pts[count - 1][0], cardY + 595); ctx.closePath();
ctx.fillStyle = "rgba(255, 46, 67, 0.42)"; ctx.fill();
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 16; ctx.lineCap = "round"; ctx.lineJoin = "round";
ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]);
for (let i = 1; i < count; i++) ctx.lineTo(pts[i][0], pts[i][1]);
ctx.stroke();
const last = pts[count - 1];
HLP.drawGlowCircle(ctx, last[0], last[1], 36 + Math.sin(t * 9) * 8, "#fff", "#ff2e43", 1);
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 220, y: cardY + 75, "text-anchor": "middle", fill: "#4ade80", "font-size": 42, "font-weight": 900 }, P.start_val));
svg.appendChild(HLP.svgEl("text", { x: 860, y: cardY + 465, "text-anchor": "middle", fill: "#ff2e43", "font-size": 48, "font-weight": 900 }, P.end_val));
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 695, "text-anchor": "middle", fill: "#facc15", "font-size": 62, "font-weight": 900 }, P.drop_badge));
"""
    elif st == "wealth_cube_scale":
        body = r"""
drawNewsroomBg(ctx, t);
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
ctx.save();
const beamX = HLP.lerp(-180, W + 180, (t * 0.52) % 1);
const bg = ctx.createLinearGradient(beamX - 210, 0, beamX + 210, 0);
bg.addColorStop(0, "rgba(250,204,21,0)"); bg.addColorStop(0.5, "rgba(250,204,21,0.28)"); bg.addColorStop(1, "rgba(250,204,21,0)");
ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
ctx.restore();
const res = HLP.drawWealthCubes(ctx, 515, 1110, 12, t, dur, { cubeW: 66, cols: 3, rows: 2 });
HLP.drawKeywordStrip(ctx, 540, Math.max(545, res.topY - 72), P.metric_big.slice(0, 18).toUpperCase(), Math.min(1, p * 2.1), "#ff2e43", "#ffffff", 42);
HLP.drawKeywordStrip(ctx, 540, 1245, (P.metric_label || P.headline).slice(0, 26).toUpperCase(), Math.min(1, p * 1.9), "#facc15", "#111111", 28);
"""
    elif st == "guilty_verdict_bars":
        body = r"""
drawNewsroomBg(ctx, t);
const uri = HLP.assets[P.portrait_key] || HLP.assets[P.portrait_fallback] || "";
drawPortraitCutout(ctx, uri, 540, 820, 500, 620, P.left_label, Math.min(1, t / 0.4), "!", t);
const barP = HLP.easeOutCubic(HLP.clamp((t - 0.15) / Math.max(0.6, dur * 0.65), 0, 1));
ctx.save(); ctx.fillStyle = "#334155";
for (let x = 220; x <= 860; x += 128) {
  ctx.fillRect(x, 380, 26, 860 * barP);
}
ctx.restore();
const stP = HLP.easeOutBack(HLP.clamp((t - 0.35) / Math.max(0.5, dur * 0.5), 0, 1));
ctx.save(); ctx.translate(540, 840); ctx.rotate(-0.14); ctx.scale(stP * 1.18, stP * 1.18);
ctx.fillStyle = "rgba(8,10,15,0.72)"; ctx.beginPath(); ctx.roundRect(-255, -74, 510, 148, 18); ctx.fill();
ctx.strokeStyle = "#ff2e43"; ctx.lineWidth = 12; ctx.stroke();
ctx.fillStyle = "#ff2e43"; ctx.font = '900 76px "Segoe UI", sans-serif';
ctx.textAlign = "center"; ctx.textBaseline = "middle";
ctx.fillText(P.stamp_text.slice(0, 10), 0, 4);
ctx.restore();
"""
    else:  # portrait_cutout_reveal / receipt_document_slide
        body = r"""
drawNewsroomBg(ctx, t);
const p = HLP.clamp(t / Math.max(0.2, dur), 0, 1);
const uri = HLP.assets[P.portrait_key] || HLP.assets[P.portrait_fallback] || "";
const init = (P.left_label || "?").trim().slice(0, 2).toUpperCase() || "?";
drawPortraitCutout(ctx, uri, 265, 800, 325, 430, P.left_label, Math.min(1, p * 2.5), init, t);
drawReceiptCard(ctx, 735, 650, 520, P.outlet, P.headline.slice(0, 26), Math.min(1, p * 2.8), "#ff2e43");
drawReceiptCard(ctx, 735, 815, 520, "KEY METRIC", (P.metric_big + " " + P.metric_label).trim().slice(0, 26), Math.max(0, (p - 0.2) * 2.8), "#facc15");
drawReceiptCard(ctx, 735, 980, 520, "VERDICT", P.stamp_text.slice(0, 20), Math.max(0, (p - 0.4) * 2.8), "#38bdf8");
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1255, "text-anchor": "middle", fill: "#facc15", "font-size": 40, "font-weight": 900, "letter-spacing": "0.10em" }, P.metric_big.slice(0, 18)));
"""
    return f"{CLIPD_PREAMBLE}\nconst P = {_clean_json_for_js(p_obj)};\n{body}"


def _js_for_yami(beat: dict[str, Any], idx: int, series_name: str, part_num: int, total_parts: int) -> str:
    p_obj = {
        "scene_type": beat.get("scene_type", "series_hook_reveal"),
        "series_name": series_name,
        "part_num": part_num,
        "total_parts": total_parts,
        "ep_key": f"ep{idx % 6}",
        "char_key": f"char_{idx}",
        "char_key_2": f"char_{idx}_2",
        "left_label": _safe_str(beat.get("left_label"), beat.get("anchor", "")),
        "right_label": _safe_str(beat.get("right_label"), "RIVAL"),
        "metric_big": _safe_str(beat.get("metric_big"), ""),
        "stamp_text": _safe_str(beat.get("stamp_text"), f"PART {part_num + 1} NEXT"),
        "sub_label": _safe_str(beat.get("sub_label"), f"FOLLOW FOR PART {part_num + 1}"),
    }
    st = p_obj["scene_type"]
    if st == "cliffhanger_part_cta":
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets.banner || HLP.assets.cover, t, dur, "pull", "rgba(18, 6, 36, 0.56)");
drawEmbersAndRain(ctx, t, 55, "embers");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const c1 = HLP.assets[P.char_key] || HLP.assets.cover;
const c2 = HLP.assets[P.char_key_2] || HLP.assets.banner || HLP.assets.cover;
drawAnimeCharacterPanel(ctx, c1, 315, 735 + Math.sin(t * 2) * 10, 355, 445, P.left_label, Math.min(1, t / 0.45), "#a855f7", t);
drawAnimeCharacterPanel(ctx, c2, 765, 735 - Math.sin(t * 2) * 10, 355, 445, P.right_label, Math.min(1, Math.max(0, (t - 0.12) / 0.45)), "#38bdf8", t + 1);
const sc = HLP.lerp(0.88, 1.04, HLP.clamp(t / Math.max(0.2, dur), 0, 1));
ctx.save(); ctx.translate(540, 1110); ctx.scale(sc, sc);
ctx.fillStyle = "rgba(168,85,247,0.92)"; ctx.beginPath(); ctx.roundRect(-360, -68, 720, 136, 22); ctx.fill();
ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 5; ctx.stroke();
ctx.fillStyle = "#ffffff"; ctx.font = '900 42px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.stamp_text.slice(0, 18) + " → FOLLOW", 0, 14);
ctx.restore();
"""
    elif st == "character_intro_panel":
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets[P.ep_key] || HLP.assets.banner || HLP.assets.cover, t, dur, "pan_right");
drawEmbersAndRain(ctx, t, 48, "embers");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const cUri = HLP.assets[P.char_key] || HLP.assets.cover;
drawAnimeCharacterPanel(ctx, cUri, 540 + Math.sin(t * 1.6) * 20, 820, 520, 650, P.left_label, Math.min(1, t / 0.5), "#a855f7", t);
"""
    elif st == "manga_slash_duel":
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets[P.ep_key] || HLP.assets.banner, t, dur, "push");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const c1 = HLP.assets[P.char_key] || HLP.assets.cover;
const c2 = HLP.assets[P.char_key_2] || HLP.assets.banner || HLP.assets.cover;
drawAnimeCharacterPanel(ctx, c1, 300, 815 + Math.sin(t * 2) * 14, 380, 520, P.left_label, Math.min(1, t / 0.45), "#a855f7", t);
drawAnimeCharacterPanel(ctx, c2, 780, 865 - Math.sin(t * 2) * 14, 380, 520, P.right_label, Math.min(1, Math.max(0, (t - 0.15) / 0.45)), "#38bdf8", t + 1);
const sl = HLP.easeOutCubic(Math.min(1, (t * 0.7) % 1));
ctx.save(); ctx.strokeStyle = "#f8fafc"; ctx.lineWidth = 14 * (1 - sl * 0.35);
ctx.beginPath(); ctx.moveTo(100, 1200); ctx.lineTo(100 + 880 * sl, 480 + (1 - sl) * 720); ctx.stroke(); ctx.restore();
"""
    elif st == "countdown_tension_ring":
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets[P.ep_key] || HLP.assets.cover, t, dur, "tight_crop");
drawEmbersAndRain(ctx, t, 55, "rain");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const ang = (t / Math.max(0.5, dur)) * Math.PI * 2;
ctx.save();
ctx.strokeStyle = "rgba(168,85,247,0.36)"; ctx.lineWidth = 24;
ctx.beginPath(); ctx.arc(540, 840, 240, 0, Math.PI * 2); ctx.stroke();
ctx.strokeStyle = "#e879f9"; ctx.lineWidth = 24; ctx.lineCap = "round";
ctx.beginPath(); ctx.arc(540, 840, 240, -Math.PI / 2, -Math.PI / 2 + ang); ctx.stroke();
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 865, "text-anchor": "middle", fill: "#f8fafc", "font-size": 76, "font-weight": 900 }, P.metric_big || "40 SEC"));
"""
    elif st == "radar_twist_reveal":
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets[P.ep_key] || HLP.assets.banner, t, dur, "push");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
for (let k = 0; k < 3; k++) {
  const rp = (t * 0.72 + k * 0.33) % 1;
  ctx.strokeStyle = `rgba(56,189,248,${(1 - rp) * 0.85})`; ctx.lineWidth = 6;
  ctx.beginPath(); ctx.arc(540, 840, 70 + rp * 380, 0, Math.PI * 2); ctx.stroke();
}
const cUri = HLP.assets[P.char_key] || HLP.assets.cover;
drawAnimeCharacterPanel(ctx, cUri, 540, 840, 460, 560, P.left_label, Math.min(1, t / 0.5), "#38bdf8", t);
"""
    elif st == "shrine_domain_3d":
        body = r"""
drawEmbersAndRain(ctx, t, 68, "rain");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
"""
    else:  # series_hook_reveal (Original atmospheric anime art + glowing aura silhouette + rain, ZERO boxy container)
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets.cover || HLP.assets.banner, t, dur, "push", "rgba(10, 6, 28, 0.34)");
// Procedural atmospheric anime silhouette aura & pulsing shockwave rings
const pulse = 0.78 + 0.22 * Math.sin(t * 4.2);
const gx = 540 + Math.sin(t * 2.4) * 85, gy = 820 + Math.cos(t * 2.0) * 55;
const aur = ctx.createRadialGradient(gx, gy, 40, gx, gy, 520);
aur.addColorStop(0.0, `rgba(168, 85, 247, ${0.46 * pulse})`);
aur.addColorStop(0.45, `rgba(56, 189, 248, ${0.26 * pulse})`);
aur.addColorStop(1.0, "rgba(6, 4, 15, 0)");
ctx.fillStyle = aur;
ctx.fillRect(0, 280, W, 1080);
if (!HLP.assets.cover && !HLP.assets.banner) {
  for (let w = 0; w < 2; w++) {
    const wp = (t * 0.75 + w * 0.5) % 1;
    ctx.strokeStyle = `rgba(192, 132, 252, ${(1 - wp) * 0.52})`;
    ctx.lineWidth = 6 * (1 - wp * 0.5);
    ctx.beginPath(); ctx.arc(540, 820, 90 + wp * 420, 0, Math.PI * 2); ctx.stroke();
  }
  ctx.save();
  for (let side of [-1, 1]) {
    ctx.fillStyle = "rgba(56, 189, 248, 0.38)";
    for (let f = 0; f < 4; f++) {
      ctx.beginPath();
      ctx.ellipse(540 + side * (165 + f * 62), 680 + f * 48 + Math.sin(t * 3 + f) * 14, 95, 22, side * (-0.45 + f * 0.16), 0, Math.PI * 2);
      ctx.fill();
    }
  }
  HLP.drawGlowCircle(ctx, 488, 720, 14, "#fde047", "#e879f9", 0.95);
  HLP.drawGlowCircle(ctx, 592, 720, 14, "#fde047", "#e879f9", 0.95);
  ctx.restore();
}
drawEmbersAndRain(ctx, t, 85, "rain");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const sc = HLP.lerp(0.92, 1.04, HLP.clamp(t / Math.max(0.2, dur), 0, 1));
ctx.save(); ctx.translate(540, 385); ctx.scale(sc, sc);
ctx.shadowColor = "rgba(56, 189, 248, 0.65)"; ctx.shadowBlur = 32;
ctx.fillStyle = "#ffffff"; ctx.font = '900 58px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.series_name.toUpperCase().slice(0, 22), 0, 0);
ctx.fillStyle = "#c084fc"; ctx.font = '800 30px "Segoe UI", sans-serif';
ctx.fillText((P.metric_big || `PART ${P.part_num} OF ${P.total_parts}`).toUpperCase().slice(0, 28), 0, 52);
ctx.restore();
"""
    return f"{YAMI_PREAMBLE}\nconst P = {_clean_json_for_js(p_obj)};\n{_YAMI_AURA_JS}\n{body}"


def _js_for_snark(beat: dict[str, Any], idx: int) -> str:
    p_obj = {
        "scene_type": beat.get("scene_type", "shock_hook_burst"),
        "bubble_text": _safe_str(beat.get("bubble_text"), "WHAT?!"),
        "mood": _safe_str(beat.get("mood"), "shock"),
        "stamp_text": _safe_str(beat.get("stamp_text"), "GENIUS!"),
        "metric_big": _safe_str(beat.get("metric_big"), "$125M"),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "photo_key": f"snark_{idx}",
        "idx": idx,
    }
    st = p_obj["scene_type"]
    bgs = ["#facc15", "#38bdf8", "#fb7185", "#4ade80", "#f97316", "#a78bfa"]
    bg_col = bgs[idx % len(bgs)]
    if st == "two_char_argument":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
ctx.fillStyle = "#111111"; ctx.fillRect(W * 0.5 - 8, 420, 16, 860);
drawCartoonChar(ctx, 290, 960, 1.08, {{ outfit: "#ffffff", tie: "#f43f5e", mood: "angry", wave: 1.4, flip: 1 }}, t);
drawCartoonChar(ctx, 790, 960, 1.08, {{ outfit: "#38bdf8", tie: "#facc15", mood: "smug", wave: -1.3, flip: -1 }}, t + 0.5);
drawSpeechBubble(ctx, 290, 620, P.bubble_text.slice(0, 16), Math.min(1, t / 0.35), 370);
drawSpeechBubble(ctx, 790, 560, P.stamp_text.slice(0, 14), Math.min(1, Math.max(0, (t - 0.35) / 0.35)), 350);
"""
    elif st == "planet_arc_voyage":
        body = r"""
const p = HLP.clamp(t / Math.max(0.25, dur), 0, 1);
drawComicBg(ctx, t, "#14b8a6", "rgba(255,253,245,0.20)");
ctx.save(); ctx.strokeStyle = "#111111"; ctx.lineWidth = 7;
ctx.fillStyle = "#2563eb"; ctx.beginPath(); ctx.arc(210, 920, 110, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#22c55e"; ctx.beginPath(); ctx.ellipse(190, 895, 48, 34, -0.3, 0, Math.PI * 2); ctx.fill();
ctx.fillStyle = "#f97316"; ctx.beginPath(); ctx.arc(870, 720, 128, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(835, 705, 18, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.beginPath(); ctx.arc(895, 705, 18, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#111111"; ctx.beginPath(); ctx.arc(828, 705, 7, 0, Math.PI * 2); ctx.fill();
ctx.beginPath(); ctx.arc(888, 705, 7, 0, Math.PI * 2); ctx.fill();
ctx.setLineDash([18, 16]); ctx.strokeStyle = "#fffdf5"; ctx.lineWidth = 8;
ctx.beginPath(); ctx.moveTo(295, 860); ctx.quadraticCurveTo(540, 560, 770, 720); ctx.stroke(); ctx.setLineDash([]);
ctx.restore();
const rx = HLP.lerp(295, 740, p), ry = HLP.lerp(860, 690, p) - Math.sin(p * Math.PI) * 140;
drawRocket(ctx, rx, ry, 1.2, 0.9, t);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1235, "text-anchor": "middle", fill: "#111111", "font-size": 52, "font-weight": 900 }, P.metric_big.slice(0, 18)));
"""
    elif st == "boardroom_panic_chart":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
ctx.save();
ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 10;
ctx.beginPath(); ctx.roundRect(120, 560, 840, 440, 26); ctx.fill(); ctx.stroke();
const cp = HLP.clamp(t / 1.1, 0, 1);
ctx.strokeStyle = "#f43f5e"; ctx.lineWidth = 14; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(190, 680); ctx.lineTo(190 + 680 * cp, 680 + 250 * cp); ctx.stroke();
ctx.restore();
drawCartoonChar(ctx, 540, 1110, 0.92, {{ outfit: "#ffffff", tie: "#111", mood: "shock", wave: 1.5 }}, t);
drawSpeechBubble(ctx, 760, 640, P.metric_big.slice(0, 10), Math.min(1, t / 0.4), 320);
"""
    elif st == "absurd_prop_showcase":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
const wob = Math.sin(t * 7) * 0.08;
const pUri = HLP.assets[P.photo_key] || "";
if (pUri) {{
  HLP.drawPhotoPopup(ctx, pUri, 360, 740, 440, 340, P.headline.slice(0, 18), Math.min(1, t / 0.35), -0.05);
  ctx.save(); ctx.translate(650, 990); ctx.rotate(wob);
  ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 10;
  ctx.beginPath(); ctx.roundRect(-220, -105, 440, 210, 26); ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#f43f5e"; ctx.font = '900 58px "Segoe UI", sans-serif'; ctx.textAlign = "center";
  ctx.fillText(P.metric_big.slice(0, 10), 0, -4);
  ctx.fillStyle = "#111111"; ctx.font = '900 26px "Segoe UI", sans-serif';
  ctx.fillText(P.headline.slice(0, 18), 0, 56);
  ctx.restore();
  drawComicBurst(ctx, 815, 610, 145, P.stamp_text.slice(0, 8), "#facc15", t);
}} else {{
  ctx.save(); ctx.translate(540, 840); ctx.rotate(wob);
  ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.roundRect(-290, -180, 580, 360, 32); ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#f43f5e"; ctx.font = '900 72px "Segoe UI", sans-serif'; ctx.textAlign = "center";
  ctx.fillText(P.metric_big.slice(0, 10), 0, -10);
  ctx.fillStyle = "#111111"; ctx.font = '900 32px "Segoe UI", sans-serif';
  ctx.fillText(P.headline.slice(0, 20), 0, 78);
  ctx.restore();
  drawComicBurst(ctx, 800, 610, 150, P.stamp_text.slice(0, 8), "#facc15", t);
}}
"""
    elif st == "headline_rubber_stamp":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
const pUri = HLP.assets[P.photo_key] || "";
if (pUri) {{
  HLP.drawPhotoPopup(ctx, pUri, 540, 690, 460, 320, P.headline.slice(0, 20), Math.min(1, t / 0.35), -0.04);
  drawComicBurst(ctx, 540, 1000, 175, P.stamp_text.slice(0, 9), "#f43f5e", t);
}} else {{
  ctx.save(); ctx.translate(540, 790); ctx.rotate(-0.04 + Math.sin(t * 2) * 0.02);
  ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.roundRect(-390, -210, 780, 420, 22); ctx.fill(); ctx.stroke();
  ctx.fillStyle = "#111111"; ctx.font = '900 44px "Segoe UI", sans-serif'; ctx.textAlign = "center";
  ctx.fillText(P.headline.slice(0, 22).toUpperCase(), 0, -40);
  ctx.restore();
  drawComicBurst(ctx, 540, 910, 180, P.stamp_text.slice(0, 9), "#f43f5e", t);
}}
"""
    elif st == "kaboom_punchline_outro":
        body = f"""
drawComicBg(ctx, t, "#facc15", "rgba(244,63,94,0.34)");
drawComicBurst(ctx, W * 0.5, 810, 315, P.stamp_text.slice(0, 9), "#f43f5e", t);
for (let i = 0; i < 18; i++) {{
  const ang = (i / 18) * Math.PI * 2 + t * 0.8;
  const dist = 150 + ((t * 360 + i * 31) % 360);
  ctx.save(); ctx.translate(W * 0.5 + Math.cos(ang) * dist, 810 + Math.sin(ang) * dist); ctx.rotate(t * 5 + i);
  ctx.fillStyle = i % 2 === 0 ? "#22c55e" : "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 4;
  ctx.fillRect(-20, -10, 40, 20); ctx.strokeRect(-20, -10, 40, 20);
  ctx.restore();
}}
"""
    else:  # shock_hook_burst
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
drawCartoonChar(ctx, 540, 960, 1.25, {{ outfit: "#ffffff", tie: "#f43f5e", mood: P.mood, wave: 1.4 }}, t);
drawSpeechBubble(ctx, 540, 560, P.bubble_text.slice(0, 18), Math.min(1, t / 0.35), 440);
drawComicBurst(ctx, 820, 690, 140, P.metric_big.slice(0, 7), "#f43f5e", t);
"""
    return f"{SNARK_PREAMBLE}\nconst P = {_clean_json_for_js(p_obj)};\n{body}"


# ---------------------------------------------------------------------------
# Payload Assembly (fetches 0-CF-neuron real assets per channel)
# ---------------------------------------------------------------------------

def compile_v3_payload(
    niche: str,
    script_json: dict[str, Any],
    voice_res: dict[str, Any],
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Compile a V3 storyboard + real voice timings into a `scene_stage.html` payload."""
    from app.worker import _load_lean_geo_countries

    beats_in = list(script_json.get("beats") or [])
    seg_timings = list(voice_res.get("segment_timings") or [])
    duration = float(voice_res["duration_sec"]) + 0.30
    brand_cfg = CHANNEL_VISUAL_BRAND[niche]

    assets: dict[str, Any] = {}
    preload_uris: list[str] = []
    used_uris: set[str] = set()

    # Pre-fetch per-channel 0-CF-neuron assets once before building beats
    if niche == "dark_anime":
        series_name = _safe_str(script_json.get("series_name"), "Death Note")
        char_queries = []
        for b in beats_in:
            if b.get("asset_query"):
                char_queries.append(_safe_str(b["asset_query"]))
            if b.get("asset_query_2"):
                char_queries.append(_safe_str(b["asset_query_2"]))
        char_queries = list(dict.fromkeys(char_queries))[:6]
        ani = fetch_anilist_anime_assets(series_name, char_queries)
        chars_map = ani.get("characters") or {}
        eps = ani.get("episodes") or []

        def _match_char(q: str) -> str:
            ql = (q or "").lower()
            if not ql:
                return ""
            for k, v in chars_map.items():
                if ql in k.lower() or k.lower() in ql or ql.split()[0] in k.lower():
                    return v
            return next(iter(chars_map.values()), "")

        assets["cover"] = ani.get("cover") or ""
        assets["banner"] = ani.get("banner") or assets["cover"]
        for i in range(6):
            assets[f"ep{i}"] = eps[i] if i < len(eps) else (assets["banner"] or assets["cover"])
        for i, b in enumerate(beats_in):
            assets[f"char_{i}"] = _match_char(b.get("asset_query", ""))
            assets[f"char_{i}_2"] = _match_char(b.get("asset_query_2", ""))
        preload_uris = list({u for u in assets.values() if isinstance(u, str) and u})

    payload_beats: list[dict[str, Any]] = []
    story_title = _safe_str(script_json.get("title"), "")
    stadium_variant = infer_stadium_variant(f"{story_title} {' '.join(_safe_str(b.get('narration')) for b in beats_in)}")
    story_lon = 0.0
    story_lat = 0.0
    story_iso: list[str] = []
    if niche == "geopolitics_jh":
        for _gb in beats_in:
            _glon = float(_gb.get("lon") or _gb.get("end_lon") or 0.0)
            _glat = float(_gb.get("lat") or _gb.get("end_lat") or 0.0)
            if (_glon != 0.0 or _glat != 0.0) and story_lon == 0.0 and story_lat == 0.0:
                story_lon, story_lat = _glon, _glat
            if _gb.get("highlight_iso") and not story_iso:
                story_iso = list(_gb["highlight_iso"])
        for _gb in beats_in:
            if float(_gb.get("lon") or 0.0) == 0.0 and float(_gb.get("lat") or 0.0) == 0.0 and (story_lon != 0.0 or story_lat != 0.0):
                _gb["lon"] = story_lon
                _gb["lat"] = story_lat
            if not _gb.get("highlight_iso") and story_iso:
                _gb["highlight_iso"] = list(story_iso)
    for i, b in enumerate(beats_in):
        if i < len(seg_timings):
            st = float(seg_timings[i]["start"])
            en = float(seg_timings[i]["end"]) if i < len(beats_in) - 1 else duration
        else:
            st = float(payload_beats[-1]["end"]) if payload_beats else 0.0
            en = st + 3.5

        bg_uri = ""
        gl_code = ""
        gl_rim = brand_cfg["accent"]
        hide_anchor = False
        hide_vignette = False
        st_type = str(b.get("scene_type") or "")

        if niche == "space":
            if st_type == "orbx_custom_3d":
                gl_code = build_orbx_gl(b, i, story_title=story_title)
                if gl_code:
                    code = "ctx.clearRect(0, 0, W, H); /* orbx studio_3d */"
                    hide_anchor = True
                else:
                    code = _js_for_orbx({**b, "scene_type": "earth_globe_orbit"}, i, has_bg=False)
            else:
                if st_type == "nasa_deep_space_reveal":
                    q = _safe_str(b.get("asset_query"), "carina nebula webb")
                    bg_uri = fetch_nasa_space_photo_uri(q, verify_purity=True)
                    if not bg_uri:
                        bg_uri = fetch_nasa_space_photo_uri("carina nebula webb", verify_purity=True)
                code = _js_for_orbx(b, i, has_bg=bool(bg_uri))
        elif niche == "football":
            if st_type in (
                "stadium_scale_drop_3d",
                "stadium_slice_3d",
                "stadium_cutaway_vault_3d",
                "stadium_swap_reveal_3d",
                "stadium_uv_cave_3d",
                "stadium_twilight_loop_3d",
                "hawkeye_cams_3d",
            ):
                sky_mode = (
                    "sky" if st_type in ("hawkeye_cams_3d", "stadium_swap_reveal_3d")
                    else ("cave" if st_type in ("stadium_cutaway_vault_3d", "stadium_uv_cave_3d")
                    else ("twilight" if st_type == "stadium_twilight_loop_3d" else "day"))
                )
                code = sky_backdrop_2d_js(sky_mode)
                gl_code = build_matchmystery_gl(b, i, stadium_variant)
                hide_anchor = True
                hide_vignette = True
            else:
                q = _safe_str(b.get("asset_query"), _safe_str(b.get("headline"), story_title))
                if q and st_type != "tactical_pitch_play":
                    bg_uri = fetch_subject_visual_uri(
                        q, niche="football", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                    )
                    if bg_uri:
                        used_uris.add(bg_uri)
                        if st_type == "magnifier_proof_card":
                            assets[f"wiki_{i}"] = bg_uri
                            preload_uris.append(bg_uri)
                code = _js_for_matchmystery(b, i)
        elif niche == "geopolitics_jh":
            if st_type in ("terrain_relief_3d", "war_campaign_3d"):
                gl_code = build_mapit_gl(b, i, story_title=story_title)
                if gl_code:
                    code = "ctx.clearRect(0, 0, W, H); /* studio_3d terrain/war backdrop */"
                    hide_anchor = True
                else:
                    code = _js_for_mapit({**b, "scene_type": "border_line_draw"}, i)
            else:
                if st_type in ("satellite_flyin_popup", "satellite_verdict_callout"):
                    lon = float(b.get("lon") or 33.74)
                    lat = float(b.get("lat") or 21.87)
                    sat = fetch_satellite_tiles(lon, lat, zoom=7, grid_cols=5, grid_rows=6)
                    assets[f"sat_{i}"] = sat
                    for tile in sat.get("tiles", []):
                        if tile.get("img_uri"):
                            preload_uris.append(tile["img_uri"])
                if st_type in ("satellite_flyin_popup", "satellite_verdict_callout", "enclave_micro_map", "parchment_journey_map"):
                    q = _safe_str(b.get("asset_query"), _safe_str(b.get("headline"), _safe_str(b.get("anchor"), story_title)))
                    if q:
                        wu = fetch_subject_visual_uri(
                            q, niche="geopolitics_jh", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                        )
                        if wu:
                            assets[f"wiki_{i}"] = wu
                            preload_uris.append(wu)
                            used_uris.add(wu)
                if st_type == "parchment_journey_map":
                    hide_vignette = True
                code = _js_for_mapit(b, i)
        elif niche == "internet_drama":
            raw_q = _safe_str(b.get("asset_query"))
            # Avoid polling Wikimedia with long sentence headlines like "CUSTOMER FUNDS MISSING AT FTX"
            lead_q = _safe_str(beats_in[0].get("asset_query")) if beats_in else ""
            if raw_q and len(raw_q.split()) <= 4:
                q = raw_q
            else:
                q = _safe_str(b.get("left_label")) if len(_safe_str(b.get("left_label")).split()) <= 3 else (lead_q if len(lead_q.split()) <= 4 else story_title)
            if st_type in ("drama_evidence_stage_3d", "drama_web_3d"):
                gl_code = build_clipd_gl(b, i, story_title=story_title)
                if gl_code:
                    code = f"{CLIPD_PREAMBLE}\nconst P = {{}};\ndrawNewsroomBg(ctx, t);"
                    hide_anchor = True
                else:
                    if q:
                        pu = fetch_subject_visual_uri(
                            q, niche="internet_drama", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                        )
                        if pu:
                            assets[f"portrait_{i}"] = pu
                            preload_uris.append(pu)
                            used_uris.add(pu)
                    code = _js_for_clipd({**b, "scene_type": "portrait_cutout_reveal", "left_label": _safe_str(b.get("left_label"), q)[:18]}, i)
            else:
                if q:
                    pu = fetch_subject_visual_uri(
                        q, niche="internet_drama", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                    )
                    if pu:
                        assets[f"portrait_{i}"] = pu
                        preload_uris.append(pu)
                        used_uris.add(pu)
                code = _js_for_clipd({**b, "left_label": _safe_str(b.get("left_label"), q)[:18]}, i)
        elif niche == "dark_anime":
            if st_type == "shrine_domain_3d":
                code = _js_for_yami(
                    b, i, _safe_str(script_json.get("series_name"), "Death Note"),
                    int(script_json.get("part_num") or 1), int(script_json.get("total_parts") or 4),
                )
                gl_code = build_arcvo_gl(b, _safe_str(script_json.get("series_name"), "ANIME"))
                hide_anchor = True
            else:
                if st_type == "series_hook_reveal":
                    hide_anchor = True
                code = _js_for_yami(
                    b,
                    i,
                    _safe_str(script_json.get("series_name"), "Death Note"),
                    int(script_json.get("part_num") or 1),
                    int(script_json.get("total_parts") or 4),
                )
        else:  # sarcastic_cartoon
            q = _safe_str(b.get("asset_query"), _safe_str(b.get("headline"), story_title))
            if st_type == "toon_prop_3d":
                gl_code = build_snark_gl(b, story_title=story_title)
                if gl_code:
                    code = f"{SNARK_PREAMBLE}\ndrawComicBg(ctx, t, '#facc15');"
                    hide_anchor = True
                    hide_vignette = True
                else:
                    if q:
                        su = fetch_subject_visual_uri(
                            q, niche="sarcastic_cartoon", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                        )
                        if su:
                            assets[f"snark_{i}"] = su
                            preload_uris.append(su)
                            used_uris.add(su)
                    code = _js_for_snark({**b, "scene_type": "absurd_prop_showcase"}, i)
            else:
                if st_type in ("absurd_prop_showcase", "headline_rubber_stamp") and q:
                    su = fetch_subject_visual_uri(
                        q, niche="sarcastic_cartoon", narration=_safe_str(b.get("narration")), exclude_uris=used_uris
                    )
                    if su:
                        assets[f"snark_{i}"] = su
                        preload_uris.append(su)
                        used_uris.add(su)
                code = _js_for_snark(b, i)

        payload_beats.append({
            "start": round(st, 3),
            "end": round(en, 3),
            "anchor": _short_anchor(b.get("anchor") or "", "KEY FACT"),
            "narration": _safe_str(b.get("narration")),
            "bg_uri": bg_uri,
            "code": code,
            "gl_code": gl_code,
            "gl_rim": gl_rim,
            "hide_anchor": hide_anchor,
            "hide_vignette": hide_vignette,
        })

    words_out = list(voice_res.get("words") or [])
    if niche == "football":
        words_out = [
            {
                **w,
                "hot": bool(
                    re.search(r"(\d|\?|!$)", str(w.get("word") or ""))
                    or str(w.get("word") or "").strip(".,!?").lower() in {
                        "billion", "million", "secret", "banned", "disappeared", "underground",
                        "sliced", "impossible", "zero", "never", "stadium", "pitch", "goal", "fix",
                    }
                ),
            }
            for w in words_out
        ]

    payload: dict[str, Any] = {
        **brand_cfg,
        "niche": niche,
        "duration": round(duration, 3),
        "words": words_out,
        "beats": payload_beats,
    }
    if niche == "football":
        payload["caption_mode"] = "oopsie"
    if niche in ("space", "geopolitics_jh"):
        payload["geo_countries"] = _load_lean_geo_countries()
    if preload_uris:
        payload["preload_uris"] = list(dict.fromkeys(preload_uris))
    if assets:
        payload["assets"] = assets
    return payload


def _build_fallback_beat_code(niche: str, beat: dict[str, Any], idx: int) -> str:
    """High-motion fallback module for a beat that failed static_frame QA."""
    fb = dict(beat)
    if niche == "space":
        fb["scene_type"] = "gravity_well_drop"
        return _js_for_orbx(fb, idx)
    if niche == "football":
        fb["scene_type"] = "tactical_pitch_play"
        return _js_for_matchmystery(fb, idx)
    if niche == "geopolitics_jh":
        fb["scene_type"] = "border_line_draw"
        return _js_for_mapit(fb, idx)
    if niche == "internet_drama":
        fb["scene_type"] = "crimson_crash_chart"
        return _js_for_clipd(fb, idx)
    if niche == "dark_anime":
        fb["scene_type"] = "series_hook_reveal"
        return _js_for_yami(fb, idx, str(fb.get("anchor") or "ANIME"), 1, 4)
    fb["scene_type"] = "shock_hook_burst"
    return _js_for_snark(fb, idx)


def qa_and_repair_v3_payload(
    payload: dict[str, Any],
    niche: str,
    qa_dir: Path,
    *,
    use_vision_qa: bool = True,
) -> dict[str, Any]:
    """Run deterministic DOM/motion QA + 2x2 Binary Vision QA with 1 surgical repair pass."""
    qa_dir.mkdir(parents=True, exist_ok=True)
    beats = payload.get("beats") or []

    det = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, qa_dir, niche=niche)
    if not det["passed"]:
        if det.get("scene_errors"):
            raise V3QuarantineError(f"Scene JS error: {det['scene_errors'][0]}")
        # Surgical repair: swap static beats to high-motion fallback (do NOT strip bg_uri!)
        for bi in det.get("failed_beats", []):
            if 0 <= bi < len(beats):
                reasons = det.get("beat_reasons", {}).get(bi, [])
                if any("static_frame" in str(r) or "low_contrast" in str(r) or "too_dark" in str(r) for r in reasons):
                    beats[bi]["code"] = _build_fallback_beat_code(niche, beats[bi], bi)
        det = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, qa_dir, niche=niche)
        if not det["passed"]:
            raise V3QuarantineError(
                f"Deterministic QA failed on beats {det['failed_beats']}: {det['beat_reasons']}"
            )

    vis = run_binary_vision_qa(det["mid_stills"], beats, niche, qa_dir, use_llm=use_vision_qa)
    if not vis["passed"] and vis.get("verdicts"):
        # If Vision QA flags an infographic background, strip bg_uri on that beat only
        repaired_any = False
        for td in vis["verdicts"]:
            bi = int(td.get("beat_index", -1))
            if 0 <= bi < len(beats) and td.get("has_text_infographic_bg") and beats[bi].get("bg_uri"):
                beats[bi]["bg_uri"] = ""
                repaired_any = True
        if repaired_any:
            det = run_deterministic_stage_qa(payload, SCENE_STAGE_HTML, qa_dir, niche=niche)
            vis = run_binary_vision_qa(det["mid_stills"], beats, niche, qa_dir, use_llm=use_vision_qa)

    report = {
        "deterministic_passed": det["passed"],
        "scene_errors": det["scene_errors"],
        "failed_beats_det": det["failed_beats"],
        "vision_passed": vis["passed"],
        "vision_skipped": vis.get("skipped", False),
        "failed_beats_vision": vis.get("failed_beats", []),
        "beat_fixes_vision": vis.get("beat_fixes", {}),
    }
    (qa_dir / "qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
