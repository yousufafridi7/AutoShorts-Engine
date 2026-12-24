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
from app.engines.yami_engine import YAMI_PREAMBLE
from app.media_gen import (
    fetch_anilist_anime_assets,
    fetch_nasa_space_photo_uri,
    fetch_satellite_tiles,
    fetch_wikimedia_photo_uri,
)
from app.qa_gate import run_binary_vision_qa, run_deterministic_stage_qa

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENE_STAGE_HTML = ROOT_DIR / "app" / "render_templates" / "scene_stage.html"

CHANNEL_SCENE_TYPES: dict[str, tuple[str, ...]] = {
    "space": (
        "gravity_well_drop",
        "earth_globe_orbit",
        "nasa_deep_space_reveal",
        "cosmic_scale_compare",
        "earth_horizon_impact",
        "pulsar_beam_radar",
        "ghosted_cutaway_core",
        "orbital_signal_arcs",
    ),
    "football": (
        "archival_stadium_card",
        "tactical_pitch_play",
        "stat_duel_split",
        "referee_rule_morph",
        "timeline_match_clock",
        "trophy_verdict_reveal",
        "magnifier_proof_card",
    ),
    "geopolitics_jh": (
        "border_line_draw",
        "satellite_flyin_popup",
        "two_country_paradox",
        "route_corridor_zoom",
        "satellite_verdict_callout",
        "enclave_micro_map",
    ),
    "internet_drama": (
        "hook_money_slam",
        "portrait_cutout_reveal",
        "receipt_document_slide",
        "headline_flash_stack",
        "crimson_crash_chart",
        "guilty_verdict_bars",
        "wealth_cube_scale",
    ),
    "dark_anime": (
        "series_hook_reveal",
        "character_intro_panel",
        "countdown_tension_ring",
        "manga_slash_duel",
        "radar_twist_reveal",
        "cliffhanger_part_cta",
    ),
    "sarcastic_cartoon": (
        "shock_hook_burst",
        "two_char_argument",
        "boardroom_panic_chart",
        "absurd_prop_showcase",
        "headline_rubber_stamp",
        "kaboom_punchline_outro",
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
    lon: float = Field(default=0.0, description="Accurate longitude float for MAPIT")
    lat: float = Field(default=0.0, description="Accurate latitude float for MAPIT")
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
            "Channel: ORBX (Space & Astrophysics). Hook with an impossible scale or cosmic shock. "
            "Every beat MUST have `asset_query` = a crisp 2-4 word NASA image archive query "
            "(e.g. 'carina nebula webb', 'black hole', 'neutron star', 'solar flare', 'hubble deep field'). "
            "Use `metric_big` for numbers like '6B TONS', '14.3M KM'. Use `ghosted_cutaway_core` for interior "
            "structure/core mechanics and `orbital_signal_arcs` for trajectories/gravitational pull/signals. NEVER write textbook intros."
        )
    if niche == "football":
        return (
            "Channel: MatchMystery (Hybrid Football Explainer). Mix archival photos, broadcast graphics, "
            "and 3/4 tactical pitch diagrams. ONLY use `tactical_pitch_play` when the line actually describes "
            "on-pitch positioning/tactics/passes/goals (NOT for boardroom/rule/referee history!). "
            "Use `magnifier_proof_card` to zoom into an iconic player, match photo, or historical proof. "
            "Every beat MUST have `asset_query` = a real Wikipedia football photo query "
            "(e.g. 'Wembley Stadium', 'World Cup trophy', 'football referee red card', 'Camp Nou')."
        )
    if niche == "geopolitics_jh":
        return (
            "Channel: MAPIT (Geopolitics & Borders — Johnny Harris style). "
            "Provide accurate `lon` and `lat` floats (e.g. Bir Tawil: lon=33.74, lat=21.87; Strait of Hormuz: lon=56.25, lat=26.56) "
            "and valid ISO_A3 country codes in `highlight_iso` (e.g. ['EGY','SDN']). "
            "Use `enclave_micro_map` for tiny enclaves, exclaves, or bizarre border towns. "
            "Provide ground-level `asset_query` for Wikimedia photo popups (e.g. 'Red Sea Egypt beach', 'Sahara desert dunes')."
        )
    if niche == "internet_drama":
        return (
            "Channel: CLIPD (Internet Drama & Receipts — SunnyV2 kinetic style). "
            "Open with `hook_money_slam` or `portrait_cutout_reveal`. Use `wealth_cube_scale` when visualizing "
            "massive dollar losses, payouts, or valuations next to a human scale figure. "
            "Put exact real person names in `asset_query` (e.g. 'Elizabeth Holmes', 'Sam Bankman-Fried', 'John Carreyrou') "
            "for Wikimedia portrait cutouts! Include real `outlet`, `headline`, `start_val`, `end_val`, `drop_badge`, `stamp_text`."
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
            "Channel: ARCVO (Serialized Anime Recaps)." + part_info +
            " Put exact main character full names in `asset_query` / `asset_query_2` "
            "(e.g. 'Light Yagami', 'Ryuk', 'L Lawliet', 'Eren Yeager', 'Mikasa Ackerman'). "
            "Make the final beat `cliffhanger_part_cta` with a strong follow hook."
        )
    return (
        "Channel: SNARK. (Deadpan Sarcastic Animated Cartoon — True Stories, Terrible Decisions). "
        "Keep narration hilarious, dry, and razor-sharp. Every beat gets a punchy 2-5 word `bubble_text`, "
        "`mood` ('shock'|'smug'|'angry'|'panic'), `stamp_text` (e.g. 'GENIUS!', 'APPROVED!', 'KABOOM!'), "
        "and `metric_big` when mocking money/numbers."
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

    prompt = (
        f"You are the showrunner for a viral vertical YouTube Short (target 30-38 seconds total).\n"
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
        f"6. Stay 100% factually faithful to the verified claim above.\n"
        f"7. NEVER put any URLs, links, or domain names inside `description` (source name only)."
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
                client = genai.Client(api_key=key)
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

    # Strict isolation: ARCVO (dark_anime) multi-part series metadata ONLY
    series_name = ""
    part_num = None
    total_parts = None
    if niche == "dark_anime":
        raw_sk = _safe_str(fact.get("series_key"))
        series_name = _safe_str(sb.series_name) or (raw_sk.replace("_", " ").title() if raw_sk else _safe_str(fact["title"]).split("—")[0].strip())
        part_num = int(fact["part_num"]) if fact.get("part_num") is not None else 1
        total_parts = int(fact["total_parts"]) if fact.get("total_parts") is not None else 4
        beats_raw[-1]["scene_type"] = "cliffhanger_part_cta"
        if part_num < total_parts:
            beats_raw[-1]["stamp_text"] = f"PART {part_num + 1} NEXT"
            beats_raw[-1]["sub_label"] = f"FOLLOW FOR PART {part_num + 1}"
            if "part" not in beats_raw[-1]["narration"].lower():
                beats_raw[-1]["narration"] = f"{beats_raw[-1]['narration'].rstrip('.!?')}. Follow for Part {part_num + 1}."
        else:
            beats_raw[-1]["stamp_text"] = "SERIES FINALE"
            beats_raw[-1]["sub_label"] = "FOLLOW FOR NEXT ANIME"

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


def _js_for_orbx(beat: dict[str, Any], idx: int) -> str:
    p = _clean_json_for_js({
        "scene_type": beat.get("scene_type", "gravity_well_drop"),
        "metric_big": _safe_str(beat.get("metric_big"), "COSMIC SCALE"),
        "metric_label": _safe_str(beat.get("metric_label"), beat.get("anchor", "")),
        "sub_label": _safe_str(beat.get("sub_label"), ""),
        "left_label": _safe_str(beat.get("left_label"), "EARTH"),
        "right_label": _safe_str(beat.get("right_label"), "TARGET"),
        "idx": idx,
    })
    st = beat.get("scene_type", "gravity_well_drop")
    if st == "gravity_well_drop":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 1, 90);
const dropP = HLP.clamp(t / Math.max(0.5, dur * 0.55), 0, 1);
const impactT = Math.max(0, t - 0.35);
const warp = 95 + 115 * Math.sin(t * 2.1) + (impactT > 0 ? Math.sin(impactT * 6) * 28 : 0);
const cx = W * 0.5, cy = 890, rows = 14, cols = 14, gW = 920, gH = 560;
ctx.save(); ctx.lineWidth = 3.2;
for (let r = 0; r <= rows; r++) {
  ctx.beginPath();
  for (let c = 0; c <= cols; c++) {
    const u = (c / cols - 0.5) * 2, v = (r / rows - 0.5) * 2;
    const well = warp * Math.exp(-(u*u + v*v) * 2.8);
    const sx = cx + u * (gW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gH * 0.5) * 0.62 + well;
    if (c === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = `rgba(56, 189, 248, ${0.34 + (r/rows)*0.48})`; ctx.stroke();
}
for (let c = 0; c <= cols; c++) {
  ctx.beginPath();
  for (let r = 0; r <= rows; r++) {
    const u = (c / cols - 0.5) * 2, v = (r / rows - 0.5) * 2;
    const well = warp * Math.exp(-(u*u + v*v) * 2.8);
    const sx = cx + u * (gW * 0.5) * (1 + v * 0.24);
    const sy = cy + v * (gH * 0.5) * 0.62 + well;
    if (r === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  }
  ctx.strokeStyle = "rgba(125, 211, 252, 0.45)"; ctx.stroke();
}
const orbY = HLP.lerp(420, cy + 80, dropP);
HLP.drawGlowCircle(ctx, cx, orbY, 44 * (1 + 0.14 * Math.sin(t * 7)), "#ffffff", "#38bdf8", 1);
for (let k = 0; k < 3; k++) {
  const rp = (t * 0.65 + k * 0.33) % 1;
  const rx = 70 + rp * 430;
  ctx.strokeStyle = `rgba(125, 211, 252, ${(1 - rp) * 0.85})`; ctx.lineWidth = 4.5 * (1 - rp * 0.4);
  ctx.beginPath(); ctx.ellipse(cx, cy + warp * 0.28, rx, rx * 0.38, 0, 0, Math.PI * 2); ctx.stroke();
}
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1295, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 48, "font-weight": 900, "letter-spacing": "0.06em" }, P.metric_big));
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
const rot = -18 + t * 38;
HLP.drawEarthHorizon(ctx, 540, 1140 + Math.sin(t * 1.4) * 18, 1080, rot);
const drop = HLP.clamp((t * 0.52) % 1, 0, 1);
const bx = HLP.lerp(180, 560, drop);
const by = HLP.lerp(360, 1080, HLP.easeInCubic(drop));
ctx.save();
const tg = ctx.createLinearGradient(bx - 210, by - 260, bx, by);
tg.addColorStop(0, "rgba(249,115,22,0)"); tg.addColorStop(1, "rgba(253,224,71,0.98)");
ctx.strokeStyle = tg; ctx.lineWidth = 28; ctx.lineCap = "round";
ctx.beginPath(); ctx.moveTo(bx - 210, by - 260); ctx.lineTo(bx, by); ctx.stroke();
for (let k = 0; k < 3; k++) {
  const rp = (t * 0.72 + k * 0.33) % 1;
  ctx.strokeStyle = `rgba(253, 224, 71, ${(1 - rp) * 0.78})`; ctx.lineWidth = 6 * (1 - rp * 0.4);
  ctx.beginPath(); ctx.ellipse(540, 1060, 90 + rp * 440, 35 + rp * 165, 0, 0, Math.PI * 2); ctx.stroke();
}
ctx.restore();
HLP.drawGlowCircle(ctx, bx, by, 58, "#fff", "#f97316", 1);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 520, "text-anchor": "middle", fill: "#fde047", "font-size": 56, "font-weight": 900 }, P.metric_big));
"""
    elif st == "ghosted_cutaway_core":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 19, 105);
const p = HLP.clamp(t / Math.max(0.25, dur), 0, 1);
const floatY = Math.sin(t * 1.9) * 20;
const r = 245 + Math.sin(t * 1.3) * 14;
HLP.drawGhostedCutaway(ctx, 540, 825 + floatY, r, t, {
  shellAlpha: 0.28,
  coreColor: "#38bdf8",
  hotColor: "#f97316",
});
const ringP = (t * 0.7) % 1;
ctx.save();
ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - ringP) * 0.78})`;
ctx.lineWidth = 4;
ctx.beginPath(); ctx.ellipse(540, 825 + floatY, r + 40 + ringP * 140, (r + 40 + ringP * 140) * 0.34, -0.18, 0, Math.PI * 2); ctx.stroke();
ctx.restore();
HLP.drawKeywordStrip(ctx, 540, 1215, (P.metric_label || "INTERNAL CORE").slice(0, 22).toUpperCase(), Math.min(1, p * 2.2), "#38bdf8", "#020617", 28);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1305, "text-anchor": "middle", fill: "#e0f2fe", "font-size": 52, "font-weight": 900 }, P.metric_big));
"""
    elif st == "orbital_signal_arcs":
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 23, 110);
const p = HLP.clamp(t / Math.max(0.25, dur), 0, 1);
const rot = -28 + t * 44;
const gy = 875 + Math.sin(t * 1.4) * 16;
HLP.drawGlobeSignalArcs(ctx, 540, gy, 270, rot, t, {
  arcs: [
    { a: [-165, -75], ctrl: [-20, -405], b: [160, -55], color: "#38bdf8" },
    { a: [-120, 50], ctrl: [35, -315], b: [175, 25], color: "#ffdb26" },
    { a: [-45, -140], ctrl: [215, -285], b: [130, 110], color: "#f97316" },
  ]
});
ctx.save();
ctx.strokeStyle = "rgba(186, 230, 253, 0.55)"; ctx.lineWidth = 3.5; ctx.setLineDash([14, 10]);
ctx.beginPath(); ctx.ellipse(540, gy, 395, 130, 0.14 + Math.sin(t * 0.6) * 0.08, 0, Math.PI * 2); ctx.stroke();
ctx.restore();
HLP.drawKeywordStrip(ctx, 540, 1235, (P.left_label + " → " + P.right_label).slice(0, 24).toUpperCase(), Math.min(1, p * 2.2), "#ffdb26", "#020617", 26);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1320, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 48, "font-weight": 900 }, P.metric_big));
"""
    else:  # pulsar_beam_radar
        body = r"""
HLP.drawStarfield(ctx, t, P.idx + 17, 115);
const cx = 540, cy = 860, tilt = -0.35 + t * 2.4;
ctx.save(); ctx.translate(cx, cy); ctx.rotate(tilt);
const b1 = ctx.createLinearGradient(0, -540, 0, 540);
b1.addColorStop(0, "rgba(56,189,248,0)"); b1.addColorStop(0.5, "rgba(186,230,253,0.98)"); b1.addColorStop(1, "rgba(56,189,248,0)");
ctx.fillStyle = b1;
ctx.beginPath(); ctx.moveTo(-16, 0); ctx.lineTo(-140, -540); ctx.lineTo(140, -540); ctx.lineTo(16, 0); ctx.closePath(); ctx.fill();
ctx.beginPath(); ctx.moveTo(-16, 0); ctx.lineTo(-140, 540); ctx.lineTo(140, 540); ctx.lineTo(16, 0); ctx.closePath(); ctx.fill();
ctx.restore();
for (let k = 0; k < 3; k++) {
  const rp = (t * 0.78 + k * 0.33) % 1;
  ctx.strokeStyle = `rgba(56,189,248,${(1 - rp) * 0.85})`; ctx.lineWidth = 4.5;
  ctx.beginPath(); ctx.arc(cx, cy, 60 + rp * 350, 0, Math.PI * 2); ctx.stroke();
}
HLP.drawGlowCircle(ctx, cx, cy, 62, "#fff", "#38bdf8", 1);
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1295, "text-anchor": "middle", fill: "#7dd3fc", "font-size": 46, "font-weight": 900 }, P.metric_big));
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
const cam = makeCam([13 - p * 10, 22 - p * 4, -12 + p * 18], [13, 0, 34 + p * 10], 48);
ctx.fillStyle = "#06150e"; ctx.fillRect(0, 0, W, H);
drawTacticalPitch3D(ctx, cam, t);
drawPitchLine3D(ctx, cam, [[4, 18], [9, 28], [16, 40], [18, 56]], "#facc15", 10, p * 1.25);
drawPitchLine3D(ctx, cam, [[22, 22], [17, 34], [12, 48]], "#38bdf8", 8, p * 1.15);
drawTargetRing3D(ctx, cam, 18, 56, 4.5, t, "#facc15");
const px1 = proj(cam, 4 + p * 14, 0.5, 18 + p * 32);
const px2 = proj(cam, 22 - p * 8, 0.5, 22 + p * 24);
if (px1) { ctx.fillStyle = "#facc15"; ctx.beginPath(); ctx.arc(px1.x, px1.y, 24, 0, Math.PI * 2); ctx.fill(); ctx.strokeStyle = "#111"; ctx.lineWidth = 4; ctx.stroke(); }
if (px2) { ctx.fillStyle = "#ef4444"; ctx.beginPath(); ctx.arc(px2.x, px2.y, 24, 0, Math.PI * 2); ctx.fill(); ctx.strokeStyle = "#fff"; ctx.lineWidth = 4; ctx.stroke(); }
svg.appendChild(HLP.svgEl("text", { x: 540, y: 1295, "text-anchor": "middle", fill: "#facc15", "font-size": 46, "font-weight": 900 }, P.metric_big));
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
const barW = 760 * p;
const cardY = HLP.lerp(720, 620, p);
ctx.save();
ctx.fillStyle = "rgba(15, 23, 42, 0.90)";
ctx.beginPath(); ctx.roundRect(110, cardY, 860, 390, 28); ctx.fill();
ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 6; ctx.stroke();
ctx.fillStyle = "rgba(255,255,255,0.16)"; ctx.beginPath(); ctx.roundRect(160, cardY + 260, 760, 36, 18); ctx.fill();
ctx.fillStyle = "#22c55e"; ctx.beginPath(); ctx.roundRect(160, cardY + 260, Math.max(36, barW), 36, 18); ctx.fill();
const pr = 26 + Math.sin(t * 7) * 8;
ctx.fillStyle = "#facc15"; ctx.beginPath(); ctx.arc(160 + barW, cardY + 278, pr, 0, Math.PI * 2); ctx.fill();
ctx.restore();
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 135, "text-anchor": "middle", fill: "#f8fafc", "font-size": 96, "font-weight": 900 }, P.metric_big));
svg.appendChild(HLP.svgEl("text", { x: 540, y: cardY + 205, "text-anchor": "middle", fill: "#4ade80", "font-size": 30, "font-weight": 800 }, P.headline.slice(0, 28)));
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
    p_obj = {
        "scene_type": beat.get("scene_type", "border_line_draw"),
        "lon": float(beat.get("lon") or 33.74),
        "lat": float(beat.get("lat") or 21.87),
        "highlight_iso": list(beat.get("highlight_iso") or []),
        "sat_key": f"sat_{idx}",
        "photo_key": f"wiki_{idx}",
        "metric_big": _safe_str(beat.get("metric_big"), ""),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "left_label": _safe_str(beat.get("left_label"), "CLAIM A"),
        "right_label": _safe_str(beat.get("right_label"), "CLAIM B"),
    }
    st = p_obj["scene_type"]
    if st == "enclave_micro_map":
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
    p_obj = {
        "scene_type": beat.get("scene_type", "portrait_cutout_reveal"),
        "portrait_key": f"portrait_{idx}",
        "portrait_fallback": "portrait_0",
        "metric_big": _safe_str(beat.get("metric_big"), "$9B"),
        "metric_label": _safe_str(beat.get("metric_label"), beat.get("anchor", "")),
        "outlet": _safe_str(beat.get("outlet"), "BREAKING NEWS"),
        "headline": _safe_str(beat.get("headline"), beat.get("anchor", "")),
        "left_label": _safe_str(beat.get("left_label"), "SUBJECT"),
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
drawHeadlineCard(ctx, 520, 620, 820, P.outlet, P.headline, Math.min(1, t / 0.4), -0.04, Math.min(1, t / 0.7));
drawHeadlineCard(ctx, 560, 860, 820, "RECEIPT #2", P.metric_label || P.headline, Math.min(1, Math.max(0, (t - 0.35) / 0.4)), 0.03, Math.min(1, Math.max(0, (t - 0.6) / 0.5)));
drawHeadlineCard(ctx, 535, 1100, 820, "VERDICT", P.stamp_text, Math.min(1, Math.max(0, (t - 0.7) / 0.4)), -0.02, 1);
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
const uri = HLP.assets[P.portrait_key] || HLP.assets[P.portrait_fallback] || "";
const init = (P.left_label || "?").trim().slice(0, 2).toUpperCase() || "?";
drawPortraitCutout(ctx, uri, 540, 790, 540, 640, P.left_label, Math.min(1, t / 0.5), init, t);
drawHeadlineCard(ctx, 540, 1185, 860, P.outlet, P.headline, Math.min(1, Math.max(0, (t - 0.25) / 0.45)), -0.02, 1);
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
const sc = HLP.lerp(0.86, 1.06, HLP.clamp(t / Math.max(0.2, dur), 0, 1));
ctx.save(); ctx.translate(540, 820 + Math.sin(t * 2.2) * 14); ctx.scale(sc, sc);
ctx.fillStyle = "rgba(10,6,20,0.92)"; ctx.beginPath(); ctx.roundRect(-375, -160, 750, 320, 26); ctx.fill();
ctx.strokeStyle = "#a855f7"; ctx.lineWidth = 7; ctx.stroke();
ctx.fillStyle = "#e9d5ff"; ctx.font = '900 58px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.stamp_text.slice(0, 18), 0, -20);
ctx.fillStyle = "#38bdf8"; ctx.font = '900 32px "Segoe UI", sans-serif';
ctx.fillText(P.sub_label.slice(0, 24), 0, 68);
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
    else:  # series_hook_reveal
        body = r"""
drawAnimeBackdrop(ctx, HLP.assets.cover || HLP.assets.banner, t, dur, "push", "rgba(12, 6, 26, 0.38)");
drawEmbersAndRain(ctx, t, 58, "embers");
drawSeriesPill(svg, P.series_name, P.part_num, P.total_parts);
const sc = HLP.lerp(0.86, 1.06, HLP.clamp(t / Math.max(0.2, dur), 0, 1));
ctx.save(); ctx.translate(540, 860 + Math.sin(t * 2) * 12); ctx.scale(sc, sc);
ctx.fillStyle = "rgba(10, 6, 20, 0.80)"; ctx.beginPath(); ctx.roundRect(-380, -130, 760, 260, 24); ctx.fill();
ctx.strokeStyle = "#a855f7"; ctx.lineWidth = 6; ctx.stroke();
ctx.fillStyle = "#ffffff"; ctx.font = '900 58px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.series_name.toUpperCase().slice(0, 18), 0, -12);
ctx.fillStyle = "#e879f9"; ctx.font = '900 32px "Segoe UI", sans-serif';
ctx.fillText(`PART ${P.part_num} OF ${P.total_parts}`, 0, 58);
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
        "idx": idx,
    }
    st = p_obj["scene_type"]
    bgs = ["#facc15", "#38bdf8", "#fb7185", "#4ade80", "#f97316", "#a78bfa"]
    bg_col = bgs[idx % len(bgs)]
    if st == "two_char_argument":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
drawCartoonChar(ctx, 300, 960, 1.05, {{ outfit: "#ffffff", tie: "#f43f5e", mood: "angry", wave: 1.2, flip: 1 }}, t);
drawCartoonChar(ctx, 780, 960, 1.05, {{ outfit: "#38bdf8", tie: "#facc15", mood: "smug", wave: -1.1, flip: -1 }}, t + 0.5);
drawSpeechBubble(ctx, 300, 620, P.bubble_text.slice(0, 16), Math.min(1, t / 0.35), 390);
drawSpeechBubble(ctx, 780, 560, P.stamp_text.slice(0, 14), Math.min(1, Math.max(0, (t - 0.35) / 0.35)), 360);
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
ctx.save(); ctx.translate(540, 840); ctx.rotate(wob);
ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 12;
ctx.beginPath(); ctx.roundRect(-290, -180, 580, 360, 32); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#f43f5e"; ctx.font = '900 72px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.metric_big.slice(0, 10), 0, -10);
ctx.fillStyle = "#111111"; ctx.font = '900 32px "Segoe UI", sans-serif';
ctx.fillText(P.headline.slice(0, 20), 0, 78);
ctx.restore();
drawComicBurst(ctx, 800, 610, 150, P.stamp_text.slice(0, 8), "#facc15", t);
"""
    elif st == "headline_rubber_stamp":
        body = f"""
drawComicBg(ctx, t, {json.dumps(bg_col)});
ctx.save(); ctx.translate(540, 790); ctx.rotate(-0.04 + Math.sin(t * 2) * 0.02);
ctx.fillStyle = "#fffdf5"; ctx.strokeStyle = "#111111"; ctx.lineWidth = 12;
ctx.beginPath(); ctx.roundRect(-390, -210, 780, 420, 22); ctx.fill(); ctx.stroke();
ctx.fillStyle = "#111111"; ctx.font = '900 44px "Segoe UI", sans-serif'; ctx.textAlign = "center";
ctx.fillText(P.headline.slice(0, 22).toUpperCase(), 0, -40);
ctx.restore();
drawComicBurst(ctx, 540, 910, 180, P.stamp_text.slice(0, 9), "#f43f5e", t);
"""
    elif st == "kaboom_punchline_outro":
        body = f"""
drawComicBg(ctx, t, "#f43f5e");
drawCartoonChar(ctx, 540, 1010, 1.12, {{ outfit: "#facc15", tie: "#111111", mood: "smug", wave: 1.4 }}, t);
drawComicBurst(ctx, 540, 600, 205, P.stamp_text.slice(0, 9), "#facc15", t);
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
    for i, b in enumerate(beats_in):
        if i < len(seg_timings):
            st = float(seg_timings[i]["start"])
            en = float(seg_timings[i]["end"]) if i < len(beats_in) - 1 else duration
        else:
            st = float(payload_beats[-1]["end"]) if payload_beats else 0.0
            en = st + 3.5

        bg_uri = ""
        if niche == "space":
            q = _safe_str(b.get("asset_query"), "carina nebula webb")
            bg_uri = fetch_nasa_space_photo_uri(q, verify_purity=True)
            if not bg_uri:
                bg_uri = fetch_nasa_space_photo_uri("carina nebula webb", verify_purity=True)
            code = _js_for_orbx(b, i)
        elif niche == "football":
            q = _safe_str(b.get("asset_query"), "")
            st_type = b.get("scene_type", "archival_stadium_card")
            if q and st_type != "tactical_pitch_play":
                bg_uri = fetch_wikimedia_photo_uri(
                    q, verify_purity=True, niche="football", shot_type="ground_photo", exclude_uris=used_uris
                )
                if bg_uri:
                    used_uris.add(bg_uri)
                    if st_type == "magnifier_proof_card":
                        assets[f"wiki_{i}"] = bg_uri
                        preload_uris.append(bg_uri)
            code = _js_for_matchmystery(b, i)
        elif niche == "geopolitics_jh":
            st_type = b.get("scene_type", "border_line_draw")
            if st_type in ("satellite_flyin_popup", "satellite_verdict_callout"):
                lon = float(b.get("lon") or 33.74)
                lat = float(b.get("lat") or 21.87)
                sat = fetch_satellite_tiles(lon, lat, zoom=7, grid_cols=5, grid_rows=6)
                assets[f"sat_{i}"] = sat
                for tile in sat.get("tiles", []):
                    if tile.get("img_uri"):
                        preload_uris.append(tile["img_uri"])
                q = _safe_str(b.get("asset_query"))
                if q:
                    wu = fetch_wikimedia_photo_uri(
                        q, verify_purity=True, niche="geopolitics_jh", shot_type="ground_photo", exclude_uris=used_uris
                    )
                    if wu:
                        assets[f"wiki_{i}"] = wu
                        preload_uris.append(wu)
                        used_uris.add(wu)
            elif st_type == "enclave_micro_map":
                q = _safe_str(b.get("asset_query"))
                if q:
                    wu = fetch_wikimedia_photo_uri(
                        q, verify_purity=True, niche="geopolitics_jh", shot_type="ground_photo", exclude_uris=used_uris
                    )
                    if wu:
                        assets[f"wiki_{i}"] = wu
                        preload_uris.append(wu)
                        used_uris.add(wu)
            code = _js_for_mapit(b, i)
        elif niche == "internet_drama":
            q = _safe_str(b.get("asset_query"))
            if q:
                pu = fetch_wikimedia_photo_uri(
                    q, verify_purity=True, niche="internet_drama", shot_type="ground_photo", exclude_uris=used_uris
                )
                if pu:
                    assets[f"portrait_{i}"] = pu
                    preload_uris.append(pu)
                    used_uris.add(pu)
            code = _js_for_clipd(b, i)
        elif niche == "dark_anime":
            code = _js_for_yami(
                b,
                i,
                _safe_str(script_json.get("series_name"), "Death Note"),
                int(script_json.get("part_num") or 1),
                int(script_json.get("total_parts") or 4),
            )
        else:  # sarcastic_cartoon
            code = _js_for_snark(b, i)

        payload_beats.append({
            "start": round(st, 3),
            "end": round(en, 3),
            "anchor": _short_anchor(b.get("anchor") or "", "KEY FACT"),
            "narration": _safe_str(b.get("narration")),
            "bg_uri": bg_uri,
            "code": code,
        })

    payload: dict[str, Any] = {
        **brand_cfg,
        "niche": niche,
        "duration": round(duration, 3),
        "words": voice_res.get("words") or [],
        "beats": payload_beats,
    }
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
