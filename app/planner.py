"""Phase 4: Gemini-powered script planner with rotation, fact-checking, and structured JSON output."""

import json
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.config import get_gemini_api_keys, get_settings
from app.db import get_connection

# ---------------------------------------------------------------------------
# Story formats & layout declarations
# ---------------------------------------------------------------------------

STORY_FORMATS = [
    "myth_vs_fact",
    "countdown",
    "what_if",
    "head_to_head",
    "mystery_reveal",
    "timeline",
    "deep_dive",
    "common_mistake",
]

# Each layout declares which data fields it NEEDS from a fact record
ALL_6_NICHES = [
    "space",
    "football",
    "dark_anime",
    "geopolitics_jh",
    "sarcastic_cartoon",
    "internet_drama",
]
LAYOUT_DECLARATIONS = {
    # Shared layouts
    "kinetic_headline": {"needs": [], "niches": ALL_6_NICHES},
    "ranked_list": {"needs": ["key_numbers"], "niches": ALL_6_NICHES},
    "vs_split": {"needs": ["named_entities"], "niches": ALL_6_NICHES},
    "image_parallax": {"needs": [], "niches": ALL_6_NICHES},
    # Space-only layouts
    "planet_reveal": {"needs": ["named_entities"], "niches": ["space"]},
    "scale_bar_counter": {"needs": ["key_numbers"], "niches": ["space"]},
    "solar_orbit_swallow": {"needs": ["key_numbers"], "niches": ["space"]},
    "timeline_warp": {"needs": ["key_numbers"], "niches": ["space"]},
    # Football-only layouts
    "tactical_pitch_arrow": {"needs": ["named_entities"], "niches": ["football"]},
    "player_stat_card": {"needs": ["key_numbers", "named_entities"], "niches": ["football"]},
    "trophy_spotlight": {"needs": ["named_entities"], "niches": ["football"]},
    "score_timeline": {"needs": ["key_numbers"], "niches": ["football"]},
}

# Signature layouts for the 4 expanded English channels (kept separate so LAYOUT_DECLARATIONS stays 12 core)
MULTICHANNEL_EXTRA_LAYOUTS = {
    # YAMI (dark_anime)
    "anime_keyframe_25d": {"needs": [], "niches": ["dark_anime"]},
    "anime_manga_split": {"needs": [], "niches": ["dark_anime"]},
    "anime_impact_quote": {"needs": [], "niches": ["dark_anime"]},
    # MAPIT (geopolitics_jh)
    "geo_map_highlight": {"needs": [], "niches": ["geopolitics_jh"]},
    "map_satellite_fly": {"needs": [], "niches": ["geopolitics_jh"]},
    "map_photo_popup": {"needs": [], "niches": ["geopolitics_jh"]},
    "map_vs_split": {"needs": [], "niches": ["geopolitics_jh"]},
    # SNARK. (sarcastic_cartoon)
    "cartoon_panel": {"needs": [], "niches": ["sarcastic_cartoon"]},
    "cartoon_tv_ad": {"needs": [], "niches": ["sarcastic_cartoon"]},
    "cartoon_money_hustle": {"needs": [], "niches": ["sarcastic_cartoon"]},
    "cartoon_boardroom_panic": {"needs": [], "niches": ["sarcastic_cartoon"]},
    "cartoon_courtroom": {"needs": [], "niches": ["sarcastic_cartoon"]},
    # CLIPD (internet_drama)
    "creator_card_crash": {"needs": [], "niches": ["internet_drama"]},
    "kinetic_number_slam": {"needs": [], "niches": ["internet_drama"]},
    "clipd_subject_cutout": {"needs": [], "niches": ["internet_drama"]},
    "clipd_headline_stack": {"needs": [], "niches": ["internet_drama"]},
    "clipd_phone_block": {"needs": [], "niches": ["internet_drama"]},
    "clipd_calendar_crash": {"needs": [], "niches": ["internet_drama"]},
}

ALL_LAYOUT_DECLARATIONS = {**LAYOUT_DECLARATIONS, **MULTICHANNEL_EXTRA_LAYOUTS}

# Strict per-channel upgraded signature layouts (ZERO generic vs_split / ranked_list / image_parallax slop)
CHANNEL_RENDER_LAYOUTS: dict[str, list[str]] = {
    "space": ["planet_reveal", "scale_bar_counter", "solar_orbit_swallow", "timeline_warp", "kinetic_headline"],
    "football": ["player_stat_card", "tactical_pitch_arrow", "score_timeline", "trophy_spotlight"],
    "dark_anime": ["anime_keyframe_25d", "anime_manga_split", "anime_impact_quote"],
    "geopolitics_jh": ["map_satellite_fly", "map_photo_popup", "map_vs_split"],
    "sarcastic_cartoon": ["cartoon_tv_ad", "cartoon_money_hustle", "cartoon_boardroom_panic", "cartoon_courtroom", "cartoon_panel"],
    "internet_drama": ["kinetic_number_slam", "clipd_subject_cutout", "clipd_headline_stack", "clipd_phone_block", "clipd_calendar_crash", "creator_card_crash"],
}

_CHANNEL_SCENE_VISUAL_RULES: dict[str, str] = {
    "space": "MANDATORY FOR EVERY `space` SCENE: include `nasa_query` (2-4 word real NASA archive query like 'neutron star', 'black hole', 'nebula') AND a vivid beat-specific `flux_prompt` describing deep-space cinematography matching that exact sentence (zero text).",
    "football": "MANDATORY FOR `football` SCENES: ONLY use `tactical_pitch_arrow` when the sentence actually describes an on-pitch play/formation (NOT for referee/rule/card stories!). Include real Wikipedia `photo_query` or player `name` AND vivid story-matched `flux_prompt` (e.g. '1966 London red yellow traffic light in night rain'). NEVER set `jersey_number` for referees, coaches, or officials!",
    "dark_anime": "MANDATORY FOR EVERY `dark_anime` SCENE: ZERO boring Wikipedia book-report openings ('In 1988, director X released...'). Write chilling dark-lore / psychological twist / forbidden-secret narration. Include a UNIQUE vivid `flux_prompt` (plus `flux_prompt_2` on `anime_manga_split`) matching that exact beat and `camera_motion`.",
    "geopolitics_jh": "MANDATORY FOR EVERY `geopolitics_jh` SCENE: include accurate `focus_lon` & `focus_lat` floats for the real place discussed, real Wikipedia `photo_query` (plus `photo_query_2` on `map_vs_split`), and `zoom_start`/`zoom_end`.",
    "sarcastic_cartoon": "MANDATORY FOR EVERY `sarcastic_cartoon` SCENE: witty deadpan sarcastic storytelling, rotating across all 5 comic scenes with ZERO consecutive repeats. Include `flux_prompt` (satirical cartoon scene matching that exact beat), `prop_label`, `price_tag`, `bubble_text`, `subtext`.",
    "internet_drama": "MANDATORY FOR EVERY `internet_drama` SCENE: start Scene 1 with `clipd_subject_cutout` (real Wikipedia `photo_query`), then rapidly rotate `kinetic_number_slam`, `clipd_headline_stack` (3 short headlines), `clipd_calendar_crash` (`days_count`, `peak_val`, `end_val`, `drop_badge`), `creator_card_crash` (`handle`, `ring_text`, `drop_badge`, `peak_val`, `end_val`), `clipd_phone_block`.",
}


def dedup_hook_and_scene1(script: "ScriptJSON") -> "ScriptJSON":
    """Strip any repeated opening hook sentence from Scene 1 narration."""
    if not script.scenes:
        return script
    hook = (script.hook or "").strip()
    if not hook:
        return script
    s0 = script.scenes[0]
    narr = (s0.narration or "").strip()
    if not narr:
        return script
    if narr.lower().startswith(hook.lower()):
        trimmed = narr[len(hook):].lstrip(" .,-—:;!?")
        if trimmed:
            s0.narration = trimmed
        return script
    hook_words = set(re.findall(r"[a-z0-9]+", hook.lower()))
    parts = re.split(r"(?<=[.!?])\s+", narr, maxsplit=1)
    first_words = set(re.findall(r"[a-z0-9]+", parts[0].lower()))
    if hook_words and first_words and (len(hook_words & first_words) / max(1, len(hook_words)) >= 0.65):
        if len(parts) > 1 and parts[1].strip():
            s0.narration = parts[1].strip()
    return script


def enforce_channel_layouts(script: "ScriptJSON", niche: str) -> "ScriptJSON":
    """Deterministically remap any disallowed/generic layout to the channel's upgraded signature layouts."""
    allowed = CHANNEL_RENDER_LAYOUTS.get(niche)
    if not allowed:
        return script
    allowed_set = set(allowed)
    prev_layout = ""
    cursor = 0
    for idx, sc in enumerate(script.scenes):
        if sc.layout not in allowed_set or sc.layout == prev_layout:
            picked = None
            for offset in range(len(allowed)):
                cand = allowed[(cursor + offset) % len(allowed)]
                if cand != prev_layout:
                    picked = cand
                    cursor = (cursor + offset + 1) % len(allowed)
                    break
            sc.layout = picked or allowed[0]
        if not sc.sound_events:
            sfx_type = "thud" if idx == 0 else ("reveal" if idx == len(script.scenes) - 1 else "whoosh")
            sc.sound_events = [SoundEvent(type=sfx_type, trigger="scene_start")]
        prev_layout = sc.layout
    return script

# Format ↔ preferred layouts affinity (which layouts work best with which formats)
FORMAT_LAYOUT_AFFINITY = {
    "myth_vs_fact": ["kinetic_headline", "vs_split", "scale_bar_counter", "tactical_pitch_arrow", "map_satellite_fly", "map_vs_split", "cartoon_tv_ad", "cartoon_panel", "clipd_headline_stack"],
    "countdown": ["ranked_list", "scale_bar_counter", "score_timeline", "timeline_warp", "anime_keyframe_25d", "anime_manga_split", "kinetic_number_slam"],
    "what_if": ["kinetic_headline", "planet_reveal", "scale_bar_counter", "tactical_pitch_arrow", "anime_keyframe_25d", "anime_impact_quote", "map_satellite_fly", "cartoon_boardroom_panic"],
    "head_to_head": ["vs_split", "player_stat_card", "scale_bar_counter", "map_vs_split", "clipd_subject_cutout", "creator_card_crash"],
    "mystery_reveal": ["kinetic_headline", "planet_reveal", "image_parallax", "trophy_spotlight", "anime_keyframe_25d", "anime_manga_split", "map_photo_popup", "clipd_subject_cutout", "creator_card_crash"],
    "timeline": ["timeline_warp", "score_timeline", "ranked_list", "map_satellite_fly", "clipd_calendar_crash"],
    "deep_dive": ["scale_bar_counter", "image_parallax", "kinetic_headline", "player_stat_card", "tactical_pitch_arrow", "map_satellite_fly", "map_photo_popup", "cartoon_money_hustle", "clipd_headline_stack", "creator_card_crash"],
    "common_mistake": ["kinetic_headline", "vs_split", "scale_bar_counter", "tactical_pitch_arrow", "cartoon_courtroom", "cartoon_panel", "clipd_phone_block"],
}

# ---------------------------------------------------------------------------
# Pydantic models for structured Gemini output
# ---------------------------------------------------------------------------

class SoundEvent(BaseModel):
    type: str = Field(description="SFX type: 'whoosh', 'thud', or 'reveal'")
    trigger: str = Field(description="When to trigger: 'scene_start', 'counter_tick', 'reveal'")


class RankedItem(BaseModel):
    rank: int | None = None
    label: str
    value: str


class TimelineEvent(BaseModel):
    year: str
    event: str


class StatItem(BaseModel):
    label: str
    value: str


class ScoreEvent(BaseModel):
    time: str
    team: str
    score: str


class SceneParameters(BaseModel):
    """Typed layout parameters for all 12 layouts (no additionalProperties for Gemini Dev API)."""
    kicker: str | None = None
    headline: str | None = None
    subtext: str | None = None
    label: str | None = None
    target_value: float | None = None
    unit: str | None = None
    fill_percent: float | None = None
    items: list[RankedItem] | None = None
    left_label: str | None = None
    right_label: str | None = None
    left_value: str | None = None
    right_value: str | None = None
    comparison: str | None = None
    planet_name: str | None = None
    fact_text: str | None = None
    scale_value: str | None = None
    body_name: str | None = None
    comparison_text: str | None = None
    scale_factor: str | None = None
    events: list[TimelineEvent] | None = None
    score_events: list[ScoreEvent] | None = None
    name: str | None = None
    stats: list[StatItem] | None = None
    trophy_name: str | None = None
    year: str | None = None
    winner: str | None = None
    light_flip: bool | None = Field(default=None, description="Set true on the Contrarian Snapback / shocking reveal scene to trigger a light-mode pattern interrupt")
    mood: str | None = Field(default=None, description="Visual mood: 'scary' (dark crimson storm/eclipse), 'hype', 'mystery', or 'normal'")
    scene_3d: str | None = Field(default=None, description="3D background set matching this scene: 'observatory_dish', 'waveform_tunnel', 'void_planet_noir', 'earth_satellite', 'abyss_beacon', 'stadium_bowl_3d', 'tactical_pitch_3d', or 'trophy_pedestal_3d'")
    # Expanded multi-beat channel parameters (YAMI, MAPIT, SNARK., CLIPD)
    flux_prompt: str | None = None
    flux_prompt_2: str | None = None
    camera_motion: str | None = None
    photo_query: str | None = None
    photo_query_2: str | None = None
    photo_label: str | None = None
    focus_lon: float | None = None
    focus_lat: float | None = None
    zoom_start: float | None = None
    zoom_end: float | None = None
    headlines: list[str] | None = None
    prop_label: str | None = None
    price_tag: str | None = None
    bubble_text: str | None = None
    handle: str | None = None
    ring_text: str | None = None
    chart_label: str | None = None
    drop_badge: str | None = None
    peak_val: str | None = None
    end_val: str | None = None
    days_count: int | None = None
    big_stat: str | None = None
    # MatchMystery hybrid team-color fields
    team_color: str | None = None
    team_accent: str | None = None
    team_a_color: str | None = None
    team_b_color: str | None = None
    team_a_label: str | None = None
    team_b_label: str | None = None
    star_player: str | None = None
    photo_caption: str | None = None
    jersey_number: str | None = None
    nasa_query: str | None = None


class ScriptCouncilVerdict(BaseModel):
    hook_score: float = Field(description="1-10 scroll-stopping power of 0-2s hook")
    visual_sync_score: float = Field(description="1-10 how tightly each visual matches its spoken line")
    payoff_score: float = Field(description="1-10 ending twist, pacing, and zero Wikipedia slop")
    overall_score: float = Field(description="Average score 1-10")
    passed: bool = Field(description="True only if overall_score >= 8.5")
    revision_feedback: str = Field(default="", description="Concrete fix instructions if failed")


class ScriptScene(BaseModel):
    layout: str = Field(description="Layout ID from the available layouts list")
    narration: str = Field(description="Punchy spoken narration for this visual beat (10-22 words)")
    parameters: SceneParameters = Field(description="Layout-specific parameters")
    sound_events: list[SoundEvent] = Field(default_factory=list, description="SFX triggers for this scene")


class ScriptJSON(BaseModel):
    hook: str = Field(description="Opening hook narration (8-14 words, immediate scroll-stopper)")
    scenes: list[ScriptScene] = Field(description="6-8 fast-paced visual beats (each 10-22 words, 3.5-5.5s), NEVER repeating the hook line or same layout twice in a row")
    title: str = Field(description="YouTube Shorts title (max 80 chars)")
    description: str = Field(description="YouTube description with source credit (max 300 chars)")
    hashtags: list[str] = Field(description="3-5 relevant hashtags without # prefix")
    visual_mode: str | None = Field(default=None, description="For football: 'on_pitch_3d' or 'doc_broadcast'")


_FOOTBALL_DOC_KEYWORDS = (
    "referee", "red card", "yellow card", "traffic light", "scam",
    "fake player", "bankrupt", "lawsuit", "arrested", "banned",
    "rule", "contract", "bribe", "transfer fee", "fifa", "court",
)
_FOOTBALL_ON_PITCH_KEYWORDS = (
    "sprint", "dribble", "free kick", "bicycle kick", "counter attack",
    "offside trap", "assist", "solo goal", "tactic", "formation",
    "penalty kick", "corner kick", "overhead kick", "volley",
)


def resolve_football_visual_mode(fact: dict[str, Any], script: ScriptJSON) -> str:
    """Route all MatchMystery stories to the unified Hybrid Explainer (doc + 3/4 tactical pitch)."""
    return "hybrid_explainer"


class HookCandidate(BaseModel):
    formula_id: int = Field(description="1-26 hook formula index used")
    hook_text: str = Field(description="8-16 word spoken opening hook")
    score: int = Field(description="Strength score 1-10 on curiosity, clarity, and shock")
    reason: str = Field(description="Brief reason for the score")


class HookSelectionResult(BaseModel):
    candidates: list[HookCandidate] = Field(description="3 hook candidates scored 1-10")
    best_hook: str = Field(description="The highest-scoring hook (rewrite if none scored >= 8)")


# ---------------------------------------------------------------------------
# 26 Proven Hook Formulas + Voice Profile (Skill System)
# ---------------------------------------------------------------------------

HOOK_FORMULAS = [
    "1. Impossible Scale: 'X is so big/fast/old that [relatable comparison].'",
    "2. Direct Contrarian: 'Everything you learned about X is backwards.'",
    "3. Time-Delay Shock: 'Right now, X is happening, and we won't know for Y.'",
    "4. Hidden Rule/Constraint: 'Nobody talks about the one rule that keeps X alive.'",
    "5. Exact Number Anchor: 'One single [number] changed [entity] forever.'",
    "6. What-If Extinction/Vanish: 'What actually happens if X vanished right now?'",
    "7. Underdog Anomaly: 'Statistically, X should never have happened.'",
    "8. Silent Killer/Danger: 'The deadliest thing about X isn't what you think.'",
    "9. Unbroken Record: 'For X years, nobody has come close to this.'",
    "10. Two-Second Mystery: 'Look closely at X — something is missing.'",
    "11. Tiny vs Massive: 'Something the size of X can destroy/outweigh Y.'",
    "12. First-Time Witness: 'In [year], humans saw something that shouldn't exist.'",
    "13. Countdown Stakes: 'Three seconds decided the fate of X.'",
    "14. Misunderstood Hero/Villain: 'X gets blamed for Y, but the truth is weirder.'",
    "15. Zero-to-Hundred Flip: 'In under [time], X went from nothing to unstoppable.'",
    "16. Sensory Immersion: 'If you stood on X, you'd last less than [time].'",
    "17. Broken Math: 'The numbers behind X literally break normal physics/records.'",
    "18. Forgotten Turning Point: 'One quiet moment in [year] rewrote history.'",
    "19. Direct Challenge: 'Most fans/people miss the real reason X happened.'",
    "20. Paradox Reveal: 'The colder/smaller/slower X gets, the deadlier it becomes.'",
    "21. Proof in Plain Sight: 'There's a clue inside X that explains everything.'",
    "22. Outnumbered Odds: 'Against [number] odds, X pulled off the impossible.'",
    "23. Frozen in Time: 'X hasn't changed a millimeter in [number] years.'",
    "24. Chain Reaction: 'One tiny shift in X triggers a domino effect across Y.'",
    "25. Secret Cost: 'Winning/surviving X came with a bizarre hidden price.'",
    "26. Snapback Tease: 'The first part of X makes sense — the ending doesn't.'",
]

BANNED_AI_PHRASES = (
    "buckle up",
    "delve",
    "tapestry",
    "mind-blowing",
    "let's dive in",
    "in today's video",
    "ever wondered",
    "it's worth noting",
    "picture this",
    "here's the crazy part",
)

VOICE_PROFILE_RULES = """VOICE & HUMANIZER RULES (for natural Kokoro speech):
- Sound like a sharp, curious human narrator talking to a friend (zero hype-bro or robotic AI tone).
- Use short, punchy sentences (6-14 words on average) with active verbs.
- NEVER use banned AI clichés: "buckle up", "delve", "tapestry", "mind-blowing", "let's dive in", "in today's video", "ever wondered", "it's worth noting", "picture this", "here's the crazy part".
- Keep every number and proper noun strictly from the fact record."""


# ---------------------------------------------------------------------------
# Rotation logic
# ---------------------------------------------------------------------------

def _get_recent_pairs(conn: sqlite3.Connection, niche: str, limit: int = 60) -> list[tuple[str, str]]:
    """Get the last N (story_format, lead_layout) pairs used for a niche."""
    rows = conn.execute(
        """
        SELECT story_format, lead_layout FROM videos
        WHERE niche = ? AND story_format IS NOT NULL AND lead_layout IS NOT NULL
              AND status NOT IN ('failed', 'rejected')
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (niche, limit),
    ).fetchall()
    return [(r["story_format"], r["lead_layout"]) for r in rows]


def _get_last_format(conn: sqlite3.Connection, niche: str) -> str | None:
    """Get the story format of the most recent video for a niche."""
    row = conn.execute(
        """
        SELECT story_format FROM videos
        WHERE niche = ? AND story_format IS NOT NULL
              AND status NOT IN ('failed', 'rejected')
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (niche,),
    ).fetchone()
    return row["story_format"] if row else None


def _layout_fits_fact(layout_id: str, fact: dict[str, Any]) -> bool:
    """Check if a layout's data requirements are met by the fact record."""
    decl = ALL_LAYOUT_DECLARATIONS.get(layout_id)
    if not decl:
        return False
    for need in decl["needs"]:
        fact_data = fact.get(need)
        if isinstance(fact_data, str):
            try:
                fact_data = json.loads(fact_data)
            except (json.JSONDecodeError, TypeError):
                fact_data = []
        if not fact_data:
            return False
    return True


def pick_format_layout(
    conn: sqlite3.Connection,
    niche: str,
    fact: dict[str, Any],
) -> tuple[str, str] | None:
    """
    Pick the least-recently-used (story_format, lead_layout) pair that:
    1. The layout can show this fact (data requirements met)
    2. The layout supports this niche
    3. The pair hasn't appeared in the last 60 videos for this niche
    4. Avoids same format twice in a row (soft rule, pair rule wins)
    Returns (story_format, lead_layout) or None if no valid pair exists.
    """
    recent_pairs = _get_recent_pairs(conn, niche, 60)
    recent_set = set(recent_pairs)
    last_format = _get_last_format(conn, niche)

    # Count usage of each pair for LRU ordering
    pair_last_use: dict[tuple[str, str], int] = {}
    for idx, pair in enumerate(recent_pairs):
        if pair not in pair_last_use:
            pair_last_use[pair] = idx  # lower index = more recent

    # Build all valid candidates restricted to channel's upgraded signature layouts first
    whitelisted = CHANNEL_RENDER_LAYOUTS.get(niche)
    layout_pool = (
        [(lid, ALL_LAYOUT_DECLARATIONS[lid]) for lid in whitelisted if lid in ALL_LAYOUT_DECLARATIONS]
        if whitelisted
        else list(ALL_LAYOUT_DECLARATIONS.items())
    )

    def _collect(pool: list[tuple[str, dict[str, Any]]]) -> list[tuple[int, str, str]]:
        out: list[tuple[int, str, str]] = []
        for fmt in STORY_FORMATS:
            affinities = set(FORMAT_LAYOUT_AFFINITY.get(fmt, []))
            for layout_id, decl in pool:
                if niche not in decl["niches"]:
                    continue
                if not _layout_fits_fact(layout_id, fact):
                    continue
                pair = (fmt, layout_id)
                if pair in recent_set:
                    continue
                recency = pair_last_use.get(pair, 999)
                affinity_bonus = 10 if layout_id in affinities else 0
                penalty = -50 if (fmt == last_format) else 0
                score = recency + affinity_bonus + penalty
                out.append((score, fmt, layout_id))
        return out

    candidates = _collect(layout_pool)
    if not candidates and whitelisted:
        candidates = _collect(list(ALL_LAYOUT_DECLARATIONS.items()))

    if not candidates:
        return None

    # Sort by score descending (least recently used first)
    candidates.sort(key=lambda x: -x[0])
    return (candidates[0][1], candidates[0][2])


# ---------------------------------------------------------------------------
# Gemini API calls
# ---------------------------------------------------------------------------

def _get_gemini_client(api_key: str | None = None):
    """Create and return a google.genai Client."""
    from google import genai
    from google.genai import types
    settings = get_settings()
    keys = get_gemini_api_keys(settings)
    key = api_key or (keys[0] if keys else "")
    if not key:
        raise ValueError("GEMINI_API_KEY not set in .env")
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(api_version="v1beta", timeout=45000),
    )


def _call_with_key_rotation(fn, fallback_fn=None, rounds: int = 2, retry_delay: float = 4.0):
    """Execute fn(client) rotating through all configured Gemini keys on 429/503.

    Retries across `rounds` passes with `retry_delay` seconds between rounds so
    transient 503 demand spikes on the primary model resolve without downgrading.
    If all rounds still hit 429/503 and `fallback_fn` is provided, executes
    fallback_fn(client) across all configured keys.
    """
    import time

    keys = get_gemini_api_keys()
    if not keys:
        raise ValueError("GEMINI_API_KEY not set in .env")
    last_exc = None
    for round_idx in range(rounds):
        for key in keys:
            try:
                return fn(_get_gemini_client(api_key=key))
            except Exception as exc:
                msg = str(exc)
                last_exc = exc
                if any(tok in msg for tok in ("429", "RESOURCE_EXHAUSTED", "503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timed out", "Timeout")):
                    continue
                raise
        if round_idx + 1 < rounds and retry_delay > 0:
            time.sleep(retry_delay)

    if fallback_fn is not None:
        for key in keys:
            try:
                return fallback_fn(_get_gemini_client(api_key=key))
            except Exception as exc:
                msg = str(exc)
                last_exc = exc
                if any(tok in msg for tok in ("429", "RESOURCE_EXHAUSTED", "503", "504", "UNAVAILABLE", "DEADLINE_EXCEEDED", "timed out", "Timeout")):
                    continue
                raise
    raise last_exc


def _generate_with_fallback(
    model: str,
    fallback_model: str | None,
    contents: str,
    config: Any,
):
    """Call Gemini with key rotation + retry on primary model, then fallback_model on 503/429."""
    fallback_fn = None
    if fallback_model and fallback_model != model:
        fallback_fn = lambda client: client.models.generate_content(
            model=fallback_model,
            contents=contents,
            config=config,
        )
    return _call_with_key_rotation(
        lambda client: client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        ),
        fallback_fn=fallback_fn,
    )


def _build_writer_prompt(
    fact: dict[str, Any],
    story_format: str,
    lead_layout: str,
    niche: str,
    winning_hook: str | None = None,
    feedback_note: str | None = None,
) -> str:
    """Build the prompt for the Gemini writer model."""
    # Parse JSON fields
    key_numbers = fact.get("key_numbers", "[]")
    if isinstance(key_numbers, str):
        key_numbers = json.loads(key_numbers)
    named_entities = fact.get("named_entities", "[]")
    if isinstance(named_entities, str):
        named_entities = json.loads(named_entities)

    available_layouts = list(
        CHANNEL_RENDER_LAYOUTS.get(niche)
        or [lid for lid, decl in ALL_LAYOUT_DECLARATIONS.items() if niche in decl["niches"]]
    )
    channel_visual_rule = _CHANNEL_SCENE_VISUAL_RULES.get(niche, "")
    hook_instruction = (
        f'- Use this pre-scored winning hook verbatim (or tightly polished without adding new facts): "{winning_hook}"'
        if winning_hook
        else "- Hook: 8-16 words, grabs attention immediately."
    )
    feedback_block = (
        f"\nOWNER REVISION FEEDBACK (MUST APPLY IN THIS NEW VERSION):\n{feedback_note.strip()}\n"
        if feedback_note and feedback_note.strip()
        else ""
    )
    part_num = fact.get("part_num")
    total_parts = fact.get("total_parts")
    is_multipart_mid = (
        (niche == "dark_anime" and (not total_parts or not part_num or int(part_num) < int(total_parts)))
        or (total_parts and part_num and int(part_num) < int(total_parts))
    )
    if is_multipart_mid:
        next_part = (int(part_num) + 1) if part_num else 2
        ending_rule = (
            f"   - 03 CLIFFHANGER + NEXT PART CTA (Final Scene): Cut right at the darkest peak of tension, set `parameters.light_flip = true`, "
            f"and end with a chilling cliffhanger + crisp CTA like 'Follow for Part {next_part}.' (NEVER use generic 'Subscribe for more facts')."
        )
    else:
        ending_rule = (
            "   - 03 CONTRARIAN SNAPBACK + TRUE SEAMLESS LOOP (Final Scene): Pay off the reveal, set `parameters.light_flip = true`, "
            "and end the VERY LAST sentence as an incomplete grammatical bridge ending with `...` (e.g. '...and that is exactly why...', '...which still leaves scientists asking...') "
            "so that `Final Scene + Opening Hook` reads as ONE continuous spoken sentence when the Short loops! "
            "(NO closed period at the end, NO generic 'Follow for more' or 'Subscribe' filler.)"
        )

    return f"""You are a scriptwriter for short vertical fact videos (YouTube Shorts / Reels).
Write a script for a {niche} facts channel in the "{story_format}" format.

FACT RECORD:
- Title: {fact['title']}
- Claim: {fact['claim_text']}
- Key Numbers: {json.dumps(key_numbers)}
- Named Entities: {json.dumps(named_entities)}
- Source: {fact['source_name']} ({fact['source_url']})
{feedback_block}
{VOICE_PROFILE_RULES}

RULES (TRIPLE HOOK RETENTION + THEORETICAL WHAT-IF STRUCTURE):
1. Use ONLY real facts/numbers/names from the record above. Do NOT invent fake historical stats, dates, or fake quotes.
2. Every concrete number and named entity MUST exist in the fact record (except clearly-framed theoretical comparisons like "theoretically", "could", "imagine").
3. NO UGLY CATALOG CODES IN HOOK OR HEADLINE: Never open the hook or `kinetic_headline.headline` with alphanumeric catalog IDs (like `SIMP J01365663+0933473`, `PSR B1257+12`, etc.). Frame it as an intriguing mystery first ("A rogue mystery planet...", "A pitch-black alien world..."), and only mention the short/readable name later if needed.
4. Structure the story using the Triple Hook + Open-Loop Retention Method:
   - 01 THE CONTEXT (Hook + Scene 1): Punchy 7-12 word intriguing/clickbaity hook that opens a curiosity loop, immediately followed by Scene 1 setting the stakes.
   - 02 THE LEAN + THEORETICAL WHAT-IF (Scenes 2-3): Escalate tension AND include 1 mind-bending, scientifically grounded theoretical consequence ("Theoretically, if this came near Earth / in modern football, it could...") so the viewer stays hooked to find out what it could actually do!
{ending_rule}
   - Set parameters.mood = "scary" on dark/dangerous space or intense moments so the visuals render a dark storm/eclipse mood.
5. ON-SCREEN TEXT BUDGET: Keep `kinetic_headline.headline` to 3-6 punchy words MAX (never a full sentence or long catalog ID) and `subtext` to <= 6 words so on-screen text stays clean, centered, and never overlaps animations.
6. The lead/primary layout MUST be "{lead_layout}".
7. Available layouts for scenes (STRICT — use ONLY these upgraded layouts, NEVER vs_split/ranked_list/image_parallax): {json.dumps(available_layouts)}
{channel_visual_rule}
8. Target total narration: 34-54 seconds when spoken at brisk Shorts pace (~2.5-2.7 words/sec, roughly 85-145 words total across hook + scenes) so animations stay fast and retention stays high.
9. {hook_instruction}
   - NEVER repeat the hook sentence inside Scene 1's narration — Scene 1 must immediately advance the story!
10. Each scene needs: layout ID, concise punchy narration (15-28 words so each visual animation stays dynamic and never stalls), layout parameters, and at least 1 `sound_events` trigger (`trigger: 'scene_start'`, type `'whoosh'`, `'thud'`, or `'reveal'`) synced to the visual reveal.
11. IMPORTANT: Never put framework labels like "THE CONTEXT", "THE LEAN", or "THE SNAPBACK" as on-screen text — use real topic labels!
12. Layout parameters vary by layout:
   - kinetic_headline: kicker (short label), headline (main text), subtext (optional detail)
   - scale_bar_counter: label, target_value (number), unit, subtext, fill_percent (0-100)
   - ranked_list: items (list of {{rank, label, value}})
   - vs_split: left_label, right_label, left_value, right_value, comparison
   - tactical_pitch_arrow: headline, subtext
   - player_stat_card: name (EXACT full player name e.g. "Just Fontaine" so the engine auto-animates a real-resemblance player portrait/character for 3-5s), jersey_number (optional), stats (list of {{label, value}})
   - trophy_spotlight: trophy_name, year, winner, subtext
   - FOOTBALL PLAYER STATS RULE: Whenever a football video features a specific player's stats or records, ALWAYS include a `player_stat_card` scene with `parameters.name` set to the player's full name!
   - score_timeline: events (list of {{time, team, score}})
   - planet_reveal: planet_name, fact_text, scale_value
   - solar_orbit_swallow: body_name, comparison_text, scale_factor
   - timeline_warp: events (list of {{year, event}})
   - image_parallax: headline, subtext
   - anime_keyframe_25d: kicker, headline, subtext, flux_prompt (specific visual prompt matching this spoken beat), camera_motion ('zoom_in'|'zoom_out'|'pan_left'|'pan_right'|'shake')
   - anime_manga_split: kicker, headline, flux_prompt (top-left panel), flux_prompt_2 (bottom-right panel)
   - anime_impact_quote: kicker, big_stat, headline, subtext, flux_prompt
   - map_satellite_fly: kicker, headline, subtext, year, focus_lon, focus_lat, zoom_start, zoom_end
   - map_photo_popup: kicker, headline, photo_query (real Wikipedia place name), photo_label, focus_lon, focus_lat
   - map_vs_split: left_label, left_value, photo_query, right_label, right_value, photo_query_2, comparison, focus_lon, focus_lat
   - geo_map_highlight: kicker, headline, subtext, focus_lon, focus_lat
   - cartoon_tv_ad: headline, prop_label, price_tag, subtext
   - cartoon_money_hustle: headline, target_value, unit, subtext
   - cartoon_boardroom_panic: headline, price_tag, subtext
   - cartoon_courtroom: headline, bubble_text, subtext
   - cartoon_panel: headline (deadpan sarcastic punchline), subtext
   - kinetic_number_slam: kicker, headline (giant number e.g. "$1.75 BILLION"), subtext
   - clipd_subject_cutout: kicker, headline, photo_query (real Wikipedia subject/logo), subtext
   - clipd_headline_stack: kicker, headlines (list of 3 short punchy headline strings)
   - clipd_phone_block: kicker, headline, subtext (constraints separated by '·')
   - clipd_calendar_crash: kicker, days_count, chart_label, drop_badge, peak_val, end_val
   - creator_card_crash: handle, kicker, ring_text (quoted line), subtext, chart_label, drop_badge, peak_val, end_val
ANTI-SLOP MULTI-BEAT RULE (FOR dark_anime, geopolitics_jh, sarcastic_cartoon, internet_drama):
- Generate 6-8 fast visual beats (~3.5-5s each). NEVER repeat the exact same layout twice in a row!
- Every beat MUST show a unique visual tied directly to its spoken words (unique flux_prompt for every YAMI beat, real photo_query + exact focus_lon/focus_lat for MAPIT, rotating across all 5 comic scenes for SNARK., rotating across all 6 kinetic shot types for CLIPD).
9. Title: max 80 chars, engaging for Shorts.
10. Description: include "Source: {fact['source_name']}" credit, max 300 chars.
11. 3-5 hashtags relevant to the topic (without # prefix).
12. Sound events: whoosh on scene transitions, thud on reveals, reveal on counter completions.
13. HASHTAGS RULE (5-7 researched tags): Use 2 high-reach niche tags + 2 viral community tags + 1-2 topic-specific tags + #shorts.
   - Space examples: #space #astronomy #spacetok #astronomyfacts #universe #science #shorts (+ topic tag like #blackhole #exoplanets #nasa)
   - Football examples: #football #soccer #futbol #footballanalysis #premierleague #championsleague #shorts (+ topic tag like #worldcup #fifa)
14. TITLE RULE (NO AI SLOP — HUMAN CREATOR STYLE, max 60 chars):
   - NEVER use colons (`"X: Y"`), `"That Changed ... Forever"`, `"How a ..."` textbook phrasing, `"Discover..."`, or clunky catalog IDs in the title.
   - Write short, punchy, human-curiosity titles like a top YouTube/Reels creator:
     * Good Space examples: `"1 Second Here Equals 1,000 Years on Earth"`, `"This Star Could Swallow 10 Billion Suns"`, `"The Planet Where It Rains Molten Iron"`
     * Good Football examples: `"This Match Was So Boring FIFA Changed the Rules"`, `"How Traffic Lights Invented Red Cards"`, `"Why Nobody Broke This 1958 World Cup Record"`
15. This is a HALAL channel: NO music references, NO inappropriate content.
"""


def generate_and_score_hooks(
    fact: dict[str, Any],
    story_format: str,
    niche: str,
    feedback_note: str | None = None,
) -> str:
    """Skill: Generate 3 hooks from the 26 Hook Formulas, score 1-10, and pick best."""
    from google.genai import types
    settings = get_settings()
    formulas_block = "\n".join(HOOK_FORMULAS)
    fb_line = f"\nOWNER REVISION FEEDBACK: {feedback_note.strip()}\n" if feedback_note and feedback_note.strip() else ""

    prompt = f"""You are a viral short-form hook specialist for a {niche} facts channel ({story_format} format).
FACT: {fact['title']} — {fact['claim_text']}
Allowed Numbers: {fact.get('key_numbers', '[]')}
Allowed Entities: {fact.get('named_entities', '[]')}
{fb_line}
{VOICE_PROFILE_RULES}

26 PROVEN HOOK FORMULAS:
{formulas_block}

TASK:
1. Write 3 distinct, punchy, intriguing 7-12 word spoken opening hooks using 3 DIFFERENT formulas above.
2. NEVER put ugly alphanumeric catalog IDs (like `SIMP J01365663+0933473`, `PSR B1257+12`, `HD 189733b`) in the hook! Replace them with intriguing mystery framing ("a rogue mystery planet", "one forgotten rule", "a pitch-black world").
3. NEVER start with bland textbook phrasing like "Most fans miss..." or "The extreme conditions on...". Start with immediate shock, a wild "what-if", or an open curiosity loop that forces the viewer to keep watching!
4. Use ONLY numbers/entities from the fact above.
5. Score each hook 1-10 on curiosity gap, open-loop tension, and immediate punch.
6. Return the strongest hook in best_hook (if none scored >= 8, rewrite best_hook until it is >= 8/10)."""

    response = _generate_with_fallback(
        model=settings.gemini_checker_model,
        fallback_model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=HookSelectionResult,
            temperature=0.7,
        ),
    )
    res = response.parsed or HookSelectionResult.model_validate_json(response.text)
    return res.best_hook.strip()


def humanize_script(script: ScriptJSON, fact: dict[str, Any]) -> ScriptJSON:
    """Skill: Polish narration for natural spoken rhythm & strip any banned AI clichés."""
    from google.genai import types

    full_text = (script.hook + " " + " ".join(s.narration for s in script.scenes)).lower()
    has_cliche = any(phrase in full_text for phrase in BANNED_AI_PHRASES)
    has_ugly_catalog_in_hook = bool(re.search(r"\b[A-Z]{2,}\s*[A-Z]?\d{3,}", script.hook))
    if not has_cliche and not has_ugly_catalog_in_hook:
        # Fast path: still run lightweight polish only when needed or keep tight
        return script

    settings = get_settings()
    prompt = f"""Rewrite ONLY the spoken narration (hook + scenes[].narration) of this script to remove any AI clichés and sound natural when spoken aloud.
Keep ALL layouts, parameters, numbers, and proper nouns 100% identical to the fact record.
{VOICE_PROFILE_RULES}

FACT: {fact.get('claim_text', '')}
SCRIPT JSON: {script.model_dump_json()}"""

    response = _generate_with_fallback(
        model=settings.gemini_checker_model,
        fallback_model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ScriptJSON,
            temperature=0.3,
        ),
    )
    return response.parsed or ScriptJSON.model_validate_json(response.text)


def validate_script_retention(script: ScriptJSON, niche: str, fact: dict[str, Any]) -> list[str]:
    """Deterministic Script Quality Gate: checks pacing, AI clichés, and niche-specific endings."""
    issues: list[str] = []
    hook_w = len((script.hook or "").split())
    if hook_w < 5 or hook_w > 18:
        issues.append(f"Hook must be 6-16 words (got {hook_w}).")

    total_w = hook_w + sum(len((s.narration or "").split()) for s in script.scenes)
    if total_w < 65 or total_w > 160:
        issues.append(f"Total narration must be 75-150 words for 34-54s Shorts pacing (got {total_w}).")

    for i, s in enumerate(script.scenes, 1):
        sw = len((s.narration or "").split())
        if sw > 34:
            issues.append(f"Scene {i} has {sw} words (max 28-30 words so animations stay dynamic).")

    full_txt = " ".join([script.hook or ""] + [s.narration or "" for s in script.scenes]).lower()
    for cliche in ("did you know", "in a world where", "have you ever wondered", "subscribe for more"):
        if cliche in full_txt:
            issues.append(f"Remove AI cliché '{cliche}'.")

    part_num = fact.get("part_num")
    total_parts = fact.get("total_parts")
    is_multipart_mid = (
        (niche == "dark_anime" and (not total_parts or not part_num or int(part_num) < int(total_parts)))
        or (total_parts and part_num and int(part_num) < int(total_parts))
    )
    last_nar = (script.scenes[-1].narration if script.scenes else "").lower()
    if is_multipart_mid:
        if not any(tok in last_nar for tok in ("part", "next", "follow")):
            next_p = (int(part_num) + 1) if part_num else 2
            issues.append(f"Multi-part episode must end with cliffhanger + 'Follow for Part {next_p}.'")
    else:
        if "follow for more" in last_nar:
            issues.append("Standalone Short should end with a seamless loop/payoff, not 'Follow for more'.")
        raw_last = (script.scenes[-1].narration if script.scenes else "").strip()
        loop_tail_words = ("why", "when", "because", "how", "that", "which", "where", "until", "into", "about", "of", "for", "with")
        last_word = re.sub(r"[^a-z]", "", raw_last.split()[-1].lower()) if raw_last.split() else ""
        if raw_last and not raw_last.endswith("...") and last_word not in loop_tail_words:
            issues.append(
                f"Standalone Short MUST end with an open-loop bridge (`...`) that flows grammatically into the opening hook: '{script.hook}'"
            )
    return issues


def generate_script(
    fact: dict[str, Any],
    story_format: str,
    lead_layout: str,
    niche: str,
    winning_hook: str | None = None,
    feedback_note: str | None = None,
) -> ScriptJSON:
    """Call Gemini writer model to generate structured script JSON, with retention quality gate."""
    from google.genai import types
    settings = get_settings()
    prompt = _build_writer_prompt(
        fact, story_format, lead_layout, niche,
        winning_hook=winning_hook,
        feedback_note=feedback_note,
    )

    response = _generate_with_fallback(
        model=settings.gemini_writer_model,
        fallback_model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ScriptJSON,
            temperature=0.7,
        ),
    )

    script = response.parsed or ScriptJSON.model_validate_json(response.text)
    issues = validate_script_retention(script, niche, fact)
    if issues:
        polish_prompt = (
            f"{prompt}\n\n"
            f"PREVIOUS DRAFT FAILED THESE QUALITY CHECKS — FIX ALL OF THEM NOW:\n"
            + "\n".join(f"- {iss}" for iss in issues)
            + f"\n\nPREVIOUS DRAFT JSON:\n{script.model_dump_json()}"
        )
        try:
            r2 = _generate_with_fallback(
                model=settings.gemini_writer_model,
                fallback_model="gemini-3.5-flash-lite",
                contents=polish_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ScriptJSON,
                    temperature=0.5,
                ),
            )
            script = r2.parsed or ScriptJSON.model_validate_json(r2.text)
        except Exception:
            pass
    return script


# ---------------------------------------------------------------------------
# Fact checks (code-level and model-level)
# ---------------------------------------------------------------------------

def _normalize_number(s: str) -> set[str]:
    """
    Convert a number into multiple string representations for matching.
    E.g., 1300000 → {"1300000", "1,300,000", "1.3 million", "1.3m"}
    """
    representations: set[str] = set()
    s = str(s).strip()
    representations.add(s)

    # Try parsing as a number
    cleaned = s.replace(",", "").replace(" ", "")
    # Remove trailing units like 'km', 'kg', etc.
    num_match = re.match(r'^([+-]?\d+\.?\d*)', cleaned)
    if not num_match:
        return representations

    num_str = num_match.group(1)
    try:
        num = float(num_str)
    except ValueError:
        return representations

    # Integer representation
    if num == int(num):
        representations.add(str(int(num)))
        representations.add(f"{int(num):,}")
    else:
        representations.add(f"{num:.1f}")
        representations.add(f"{num:.2f}")
        representations.add(str(num))

    # Million/billion/trillion representations
    abs_num = abs(num)
    sign = "-" if num < 0 else ""
    if abs_num >= 1_000_000_000_000:
        t = abs_num / 1_000_000_000_000
        for fmt in [f"{sign}{t:.1f} trillion", f"{sign}{t:.1f}t", f"{sign}{t:.0f} trillion"]:
            representations.add(fmt)
    if abs_num >= 1_000_000_000:
        b = abs_num / 1_000_000_000
        for fmt in [f"{sign}{b:.1f} billion", f"{sign}{b:.1f}b", f"{sign}{b:.0f} billion"]:
            representations.add(fmt)
    if abs_num >= 1_000_000:
        m = abs_num / 1_000_000
        for fmt in [f"{sign}{m:.1f} million", f"{sign}{m:.1f}m", f"{sign}{m:.0f} million"]:
            representations.add(fmt)
    if abs_num >= 1_000:
        k = abs_num / 1_000
        for fmt in [f"{sign}{k:.1f} thousand", f"{sign}{k:.1f}k", f"{sign}{k:.0f} thousand",
                     f"{sign}{k:.0f}k"]:
            representations.add(fmt)

    return {r.lower() for r in representations}


def _extract_all_text(script: ScriptJSON) -> str:
    """Extract all narration and on-screen text from the script."""
    parts = [script.hook]
    for scene in script.scenes:
        parts.append(scene.narration)
        params_dict = (
            scene.parameters
            if isinstance(scene.parameters, dict)
            else scene.parameters.model_dump(exclude_none=True)
        )
        for key, val in params_dict.items():
            if isinstance(val, str):
                parts.append(val)
            elif isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        for k2, v in item.items():
                            if k2 == "rank":
                                continue
                            parts.append(str(v))
                    else:
                        parts.append(str(item))
    parts.append(script.title)
    parts.append(script.description)
    return " ".join(parts)


def check_numbers_and_entities(script: ScriptJSON, fact: dict[str, Any]) -> list[str]:
    """
    Check 1 (code): every number and proper noun in narration/on-screen text
    must exist in the fact record. Returns list of violations.
    """
    violations: list[str] = []

    # Parse fact data
    key_numbers_raw = fact.get("key_numbers", "[]")
    if isinstance(key_numbers_raw, str):
        key_numbers_raw = json.loads(key_numbers_raw)

    named_entities_raw = fact.get("named_entities", "[]")
    if isinstance(named_entities_raw, str):
        named_entities_raw = json.loads(named_entities_raw)

    claim_text = fact.get("claim_text", "")
    title = fact.get("title", "")
    source_name = fact.get("source_name", "")

    # Build allowed number representations (include numbers appearing in title + claim_text too)
    allowed_numbers: set[str] = set()
    for num in key_numbers_raw:
        allowed_numbers.update(_normalize_number(num))
    for text in (title, claim_text):
        for raw_n in re.findall(r'\b\d[\d,]*\.?\d*\b', text):
            allowed_numbers.update(_normalize_number(raw_n))

    # Build allowed entity names (case-insensitive)
    allowed_entities: set[str] = set()
    for ent in named_entities_raw:
        allowed_entities.add(str(ent).lower().strip())
    # Also allow words from claim_text, title, source_name
    for text in [claim_text, title, source_name]:
        for word in text.split():
            if word[0:1].isupper() and len(word) > 1:
                allowed_entities.add(word.lower().strip(".,!?;:\"'"))

    # Extract script text
    all_text = _extract_all_text(script)

    # Check numbers: find all numbers in script text
    common_context_nums = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "20", "50", "100", "2024", "2025", "2026"}
    script_numbers = re.findall(r'\b\d[\d,]*\.?\d*\b', all_text)
    for sn in script_numbers:
        if sn in common_context_nums:
            continue
        sn_normalized = _normalize_number(sn)
        if not sn_normalized.intersection(allowed_numbers):
            # Check if the number is in claim_text or title directly
            if sn not in claim_text and sn not in title:
                violations.append(f"Number '{sn}' not found in fact record")

    # Check proper nouns: ignore the first word of each sentence (always capitalized in English)
    narration_text = script.hook + ". " + " ".join(s.narration for s in script.scenes)
    sentences = re.split(r'(?<=[.!?])\s+|[\n\r]+', narration_text)
    mid_sentence_chunks = []
    for sent in sentences:
        words_in_sent = sent.strip().split()
        if len(words_in_sent) > 1:
            mid_sentence_chunks.append(" ".join(words_in_sent[1:]))
    proper_nouns = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', " ".join(mid_sentence_chunks))
    # Common English words that start with capital at sentence start
    common_starts = {
        "the", "a", "an", "this", "that", "these", "it", "its", "but", "and",
        "or", "so", "yet", "for", "if", "when", "while", "did", "do", "does",
        "was", "were", "has", "have", "had", "can", "could", "will", "would",
        "should", "may", "might", "just", "only", "even", "ever", "never",
        "not", "no", "yes", "here", "there", "where", "how", "what", "why",
        "who", "each", "every", "some", "most", "many", "few", "all", "both",
        "over", "under", "between", "about", "around", "through", "during",
        "before", "after", "since", "until", "into", "out", "up", "down",
        "back", "once", "today", "now", "then", "still", "also", "too",
        "imagine", "think", "look", "see", "watch", "picture", "guess",
        "believe", "know", "say", "tell", "hear", "listen", "meet", "find",
        "get", "got", "make", "made", "take", "took", "come", "came", "go",
        "went", "fact", "myth", "truth", "question", "answer", "source",
        "credit", "hashtag", "shorts", "reels", "video", "channel",
        "according", "without", "deep", "crossing", "inside", "beyond",
        "during", "before", "after", "every", "because", "however",
        "meanwhile", "within", "across", "through", "until", "since",
        "while", "where", "when", "what", "why", "how", "space",
        "football", "soccer", "earth", "sun", "moon", "world", "cup",
    }

    for pn in proper_nouns:
        # Strip leading common words like "The Great Red Spot" -> "Great Red Spot"
        words = pn.split()
        while words and words[0].lower() in common_starts:
            words.pop(0)
        if not words:
            continue
        pn_clean = " ".join(words)
        pn_lower = pn_clean.lower()
        if pn_lower in allowed_entities:
            continue
        # Check if it's a substring of any allowed entity
        if any(pn_lower in ent for ent in allowed_entities):
            continue
        # Check if it appears in claim_text or title
        if pn_lower in claim_text.lower() or pn_lower in title.lower():
            continue
        violations.append(f"Proper noun '{pn_clean}' not found in fact record")

    return violations


def check_claims_with_model(script: ScriptJSON, fact: dict[str, Any]) -> list[str]:
    """
    Check 2 (model call): every claim in the script must follow from the fact record.
    Uses the checker model (Flash-Lite). Returns list of violations.
    """
    from google.genai import types

    prompt = f"""You are a fact-checker for short-form storytelling videos.
Check the script against the FACT RECORD below.
- REJECT (report as violation) any fabricated concrete stats, fake dates, fake names, or contradicted historical/scientific claims.
- ALLOW vivid descriptive phrasing, mystery framing ("a rogue mystery planet"), and clearly-framed theoretical "what-if" implications ("theoretically", "could", "imagine") that logically follow from the fact's scale/physics.

FACT RECORD:
- Title: {fact.get('title', '')}
- Claim: {fact.get('claim_text', '')}
- Key Numbers: {fact.get('key_numbers', '[]')}
- Named Entities: {fact.get('named_entities', '[]')}
- Source: {fact.get('source_name', '')}

SCRIPT TO CHECK:
Hook: {script.hook}
{chr(10).join(f'Scene {i+1}: {s.narration}' for i, s in enumerate(script.scenes))}
Title: {script.title}
Description: {script.description}

If ALL claims are supported by the fact record, respond with an empty list.
If any claim is NOT supported, list each unsupported claim as a string.
"""

    class CheckResult(BaseModel):
        violations: list[str] = Field(description="List of unsupported claims. Empty if all claims check out.")

    settings = get_settings()
    response = _generate_with_fallback(
        model=settings.gemini_checker_model,
        fallback_model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=CheckResult,
            temperature=0.1,
        ),
    )

    if response.parsed:
        return response.parsed.violations
    result = CheckResult.model_validate_json(response.text)
    return result.violations


# ---------------------------------------------------------------------------
# Main planner entry point
# ---------------------------------------------------------------------------

def critique_script_and_storyboard(
    script: ScriptJSON,
    fact: dict[str, Any],
    niche: str,
) -> ScriptCouncilVerdict:
    """Stage 1 Script & Storyboard Council: hard >= 8.5/10 retention & visual-sync gate."""
    from google.genai import types

    settings = get_settings()
    scenes_summary = "\n".join(
        f"  Beat {i+1} [{s.layout}]: {s.narration} | visuals={s.parameters.model_dump(exclude_none=True)}"
        for i, s in enumerate(script.scenes)
    )
    prompt = f"""You are the adversarial Script & Storyboard Council for a high-retention vertical Shorts empire ({niche}).
Score this draft 1-10 harshly. Reject boring Wikipedia summaries, repeated hooks, or generic/mismatched visuals!

FACT: {fact.get('title', '')} — {fact.get('claim_text', '')}
HOOK: {script.hook}
STORYBOARD:
{scenes_summary}

Scoring rules:
- hook_score (1-10): Would a scrolling stranger stop in 0-2 seconds? Textbook intros = <= 5.
- visual_sync_score (1-10): Does EVERY beat's layout + flux_prompt/nasa_query/photo_query specifically visualize that exact sentence (NO random unrelated pitch/card/generic scene)?
- payoff_score (1-10): Fast pacing, strong reveal/twist, zero hook repetition in Beat 1.
- overall_score: average of the 3.
- passed: true ONLY if overall_score >= 8.5.
- revision_feedback: If failed, give 1-2 blunt sentences telling the writer exactly what to fix."""

    response = _generate_with_fallback(
        model=settings.gemini_checker_model,
        fallback_model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ScriptCouncilVerdict,
            temperature=0.2,
        ),
    )
    verdict = response.parsed or ScriptCouncilVerdict.model_validate_json(response.text)
    avg = round((float(verdict.hook_score) + float(verdict.visual_sync_score) + float(verdict.payoff_score)) / 3.0, 2)
    verdict.overall_score = avg
    verdict.passed = avg >= 8.5
    return verdict


def plan_script(
    conn: sqlite3.Connection,
    fact_id: int,
    *,
    max_retries: int = 2,
    feedback_note: str | None = None,
    run_council_gate: bool = True,
) -> dict[str, Any]:
    """
    Full planning pipeline for a single fact:
    1. Pick (story_format, lead_layout) pair using rotation rules
    2. Generate script via Gemini writer model
    3. Code check: numbers and entities
    4. Model check: claims verification
    5. Return script JSON or error details

    Returns dict with keys: success, script_json, story_format, lead_layout, error
    """
    # Load fact
    row = conn.execute("SELECT * FROM facts WHERE id = ?", (fact_id,)).fetchone()
    if not row:
        return {"success": False, "error": f"Fact {fact_id} not found"}

    fact = dict(row)
    niche = fact["niche"]

    # Pick format/layout pair
    pair = pick_format_layout(conn, niche, fact)
    if pair is None:
        return {
            "success": False,
            "error": "No valid (story_format, lead_layout) pair available. All pairs exhausted in rotation window.",
        }

    story_format, lead_layout = pair
    last_error = None

    for attempt in range(max_retries + 1):
        try:
            # Step 1: 26-Formula Hook Writer + Scorer
            winning_hook = generate_and_score_hooks(fact, story_format, niche, feedback_note=feedback_note)

            # Step 2: Generate Triple-Hook 40-80s script
            script = generate_script(
                fact, story_format, lead_layout, niche,
                winning_hook=winning_hook,
                feedback_note=feedback_note,
            )

            # Step 3: Humanizer, Hook-Dedup, and strict channel layout gate
            script = humanize_script(script, fact)
            script = dedup_hook_and_scene1(script)
            script = enforce_channel_layouts(script, niche)
            if niche == "football":
                script.visual_mode = resolve_football_visual_mode(fact, script)

            # Step 4: Code check - numbers and entities
            code_violations = check_numbers_and_entities(script, fact)
            if code_violations:
                last_error = f"Code check failed: {'; '.join(code_violations)}"
                continue

            # Step 5: Model check - claims verification
            model_violations = check_claims_with_model(script, fact)
            if model_violations:
                last_error = f"Model check failed: {'; '.join(model_violations)}"
                continue

            # Step 6: Fail-Closed Script & Storyboard Council Gate (>= 8.5/10)
            council_score: float | None = None
            if run_council_gate:
                try:
                    verdict = critique_script_and_storyboard(script, fact, niche)
                    council_score = verdict.overall_score
                except Exception as c_exc:
                    c_str = str(c_exc)
                    if any(tok in c_str for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                        raise
                    last_error = f"Council check unavailable: {c_str[:220]}"
                    if attempt < max_retries:
                        continue
                    return {
                        "success": False,
                        "story_format": story_format,
                        "lead_layout": lead_layout,
                        "quarantine_reason": last_error,
                        "error": last_error,
                    }
                if not verdict.passed:
                    fb_extra = verdict.revision_feedback or "Improve 0-2s hook, pacing, and beat-to-visual match."
                    last_error = f"Council gate failed ({verdict.overall_score}/10): {fb_extra}"
                    if attempt < max_retries:
                        feedback_note = f"{feedback_note or ''}\nCOUNCIL REWRITE ({verdict.overall_score}/10): {fb_extra}".strip()
                        continue
                    return {
                        "success": False,
                        "story_format": story_format,
                        "lead_layout": lead_layout,
                        "council_score": council_score,
                        "quarantine_reason": last_error,
                        "error": last_error,
                    }

            script_dump = script.model_dump(exclude_none=True)
            if council_score is not None:
                script_dump["council_score"] = council_score

            # All checks passed
            return {
                "success": True,
                "script_json": script_dump,
                "story_format": story_format,
                "lead_layout": lead_layout,
                "council_score": council_score,
                "error": None,
            }

        except Exception as exc:
            error_str = str(exc)
            # Handle transient rate limiting / high-demand (429 / 503)
            if (
                "429" in error_str
                or "RESOURCE_EXHAUSTED" in error_str
                or "503" in error_str
                or "UNAVAILABLE" in error_str
            ):
                return {
                    "success": False,
                    "error": f"Rate limited / unavailable. Defer this job. Details: {error_str[:200]}",
                    "rate_limited": True,
                }
            last_error = f"Attempt {attempt + 1} error: {error_str[:300]}"

    return {
        "success": False,
        "story_format": story_format,
        "lead_layout": lead_layout,
        "error": last_error,
    }

