"""Phase 5: SQLite-backed resumable video worker and nightly batch scheduler."""

import inspect
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.channels import CHANNELS, get_style_preset
from app.config import Settings, get_settings

_GEO_COUNTRIES_CACHE: list[dict[str, Any]] | None = None
_GEO_COUNTRIES_PATH = Path(__file__).resolve().parent / "render_templates" / "ne_110m_countries.json"


def _load_lean_geo_countries() -> list[dict[str, Any]]:
    """Load simplified Natural Earth country border polygons (rounded to 1 decimal)."""
    global _GEO_COUNTRIES_CACHE
    if _GEO_COUNTRIES_CACHE is not None:
        return _GEO_COUNTRIES_CACHE
    if not _GEO_COUNTRIES_PATH.exists():
        return []
    raw = json.loads(_GEO_COUNTRIES_PATH.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for feat in raw.get("features", []):
        props = feat.get("properties") or {}
        iso = str(props.get("ISO_A3") or props.get("ADM0_A3") or "")
        gm = feat.get("geometry") or {}
        rings: list[list[list[float]]] = []
        if gm.get("type") == "Polygon":
            coords = gm.get("coordinates") or []
            if coords and len(coords[0]) >= 4:
                rings.append([[round(p[0], 1), round(p[1], 1)] for p in coords[0]])
        elif gm.get("type") == "MultiPolygon":
            for poly in gm.get("coordinates") or []:
                if poly and len(poly[0]) >= 4:
                    rings.append([[round(p[0], 1), round(p[1], 1)] for p in poly[0]])
        if rings:
            out.append({"id": iso, "rings": rings})
    _GEO_COUNTRIES_CACHE = out
    return out
from app.db import (
    VALID_NICHES,
    create_video_job,
    get_connection,
    init_db,
    reserve_next_verified_fact,
)
from app.planner import CHANNEL_RENDER_LAYOUTS, plan_script
from app.renderer import render_video_mp4
from app.sound import mix_halal_soundtrack
from app.voice import synthesize_script

MAX_RETRIES = 2
MAX_PIVOTS_PER_CHANNEL = 2
TARGET_UNSCHEDULED_STOCK = 84
NIGHTLY_BATCH_LIMIT = 12


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_json(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


VALID_3D_SCENES = {
    "observatory_dish",
    "waveform_tunnel",
    "void_planet_noir",
    "earth_satellite",
    "abyss_beacon",
    "stadium_bowl_3d",
    "tactical_pitch_3d",
    "trophy_pedestal_3d",
}


def _pick_3d_scene(niche: str, layout_id: str, narration: str, params: dict[str, Any]) -> str:
    """Deterministically match the Three.js 3D background set to the exact script beat."""
    explicit = params.get("scene_3d")
    if isinstance(explicit, str) and explicit in VALID_3D_SCENES:
        return explicit

    txt = (narration or "").lower()
    if niche == "football":
        if layout_id == "tactical_pitch_arrow" or any(w in txt for w in ("tactic", "formation", "offside", "card", "rule", "pass", "keeper", "match")):
            return "tactical_pitch_3d"
        if layout_id in ("trophy_spotlight", "player_stat_card") or any(w in txt for w in ("trophy", "cup", "record", "goals", "scored", "title", "champions")):
            return "trophy_pedestal_3d"
        return "stadium_bowl_3d"

    # Space niche: match scene to spoken concepts
    if any(w in txt for w in ("signal", "telescope", "radio", "nasa", "radar", "observatory", "detected", "satellite")):
        return "observatory_dish"
    if any(w in txt for w in ("earth", "sun", "orbit", "solar", "moon", "gravity")):
        return "earth_satellite"
    if layout_id == "scale_bar_counter" or any(w in txt for w in ("times", "percent", "mph", "frequency", "million", "billion", "speed")):
        return "waveform_tunnel"
    if layout_id == "timeline_warp" or any(w in txt for w in ("what if", "never", "forever", "universe", "silence", "alone", "end")):
        return "abyss_beacon"
    return "void_planet_noir"


def _build_render_payload(
    niche: str,
    script_json: dict[str, Any],
    voice_result: dict[str, Any],
    settings: Settings,
    *,
    strict_flux: bool = False,
) -> dict[str, Any]:
    """Assemble the deterministic stage.html payload from script + real voice timings."""
    seg_timings = voice_result["segment_timings"]
    raw_scenes = script_json.get("scenes", [])
    has_hook = bool((script_json.get("hook") or "").strip())

    # Segment 0 is hook (if present); subsequent segments map to scenes
    scene_offset = 1 if has_hook else 0
    render_scenes: list[dict[str, Any]] = []

    # Track first valid map coordinates across scenes so MAPIT never renders an empty map
    default_lon: float | None = None
    default_lat: float | None = None
    for sc in raw_scenes:
        sp = sc.get("parameters", {}) or {}
        if sp.get("focus_lon") is not None and sp.get("focus_lat") is not None:
            try:
                default_lon = float(sp["focus_lon"])
                default_lat = float(sp["focus_lat"])
                break
            except (TypeError, ValueError):
                pass
    if niche == "geopolitics_jh" and (default_lon is None or default_lat is None):
        default_lon, default_lat = 33.74, 21.87

    allowed_layouts = CHANNEL_RENDER_LAYOUTS.get(niche, [])
    allowed_set = set(allowed_layouts)

    def _short_words(text: str, max_words: int = 6) -> str:
        words = [w for w in (text or "").split() if w.strip()][:max_words]
        stop_tail = {"a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "and", "or", "by", "as", "is", "are", "was", "were"}
        while len(words) > 2 and words[-1].lower().strip(".,!?;:\"'") in stop_tail:
            words.pop()
        return " ".join(words).strip()

    if has_hook and seg_timings:
        hook_timing = seg_timings[0]
        hook_text = (script_json.get("hook") or "").strip()
        first_scene = raw_scenes[0] if raw_scenes else {}
        first_params = first_scene.get("parameters", {}) or {}
        first_layout = first_scene.get("layout", "")

        hook_params: dict[str, Any] = {
            "kicker": f"{CHANNELS.get(niche, {}).get('pill_text', niche.upper())}",
            "headline": _short_words(hook_text, 6) or hook_text,
            "subtext": first_params.get("kicker") or "",
            "mood": first_params.get("mood"),
        }

        if niche == "dark_anime":
            from app.media_gen import generate_anime_keyframe_uri

            hook_layout = "anime_keyframe_25d"
            hook_params["camera_motion"] = "zoom_in"
            hook_params["image_data_uri"] = generate_anime_keyframe_uri(
                f"{hook_text} dramatic opening establishing shot, wide moody dark anime composition",
                raise_on_429=strict_flux,
            )
        elif niche == "geopolitics_jh":
            from app.media_gen import fetch_satellite_tiles

            hook_layout = "map_satellite_fly"
            hook_params["focus_lon"] = default_lon
            hook_params["focus_lat"] = default_lat
            hook_params["zoom_start"] = 1.55
            hook_params["zoom_end"] = 2.05
            hook_params["sat_map"] = fetch_satellite_tiles(float(default_lon), float(default_lat), zoom=6)
        elif niche == "sarcastic_cartoon":
            from app.media_gen import generate_comic_panel_uri

            hook_layout = "cartoon_panel" if first_layout == "cartoon_tv_ad" else "cartoon_tv_ad"
            hook_params["price_tag"] = "TRUE STORY"
            hook_params["prop_label"] = first_params.get("prop_label") or "NEWS FLASH"
            c_uri = generate_comic_panel_uri(
                f"{hook_text} hilarious satirical cartoon establishing shot",
                raise_on_429=False,
            )
            if c_uri:
                hook_params["image_data_uri"] = c_uri
        elif niche == "internet_drama":
            # Always open CLIPD with explosive kinetic_number_slam so it NEVER duplicates S1's cutout photo!
            hook_layout = "kinetic_number_slam"
            hook_params["kicker"] = "CLIPD // RECEIPTS"
        elif niche == "space":
            from app.media_gen import fetch_nasa_space_photo_uri, generate_space_keyframe_uri

            hook_layout = "kinetic_headline"
            s_uri = fetch_nasa_space_photo_uri(str(first_params.get("nasa_query") or _short_words(hook_text, 4)))
            if not s_uri:
                s_uri = generate_space_keyframe_uri(
                    f"{hook_text} dramatic wide establishing deep space cinematography, glowing nebula",
                    raise_on_429=strict_flux,
                )
            if s_uri:
                hook_params["image_data_uri"] = s_uri
        elif niche == "football":
            from app.media_gen import generate_football_backdrop_uri

            hook_layout = "kinetic_headline"
            f_uri = generate_football_backdrop_uri(
                f"{hook_text} dramatic wide establishing night football stadium floodlights, misty pitch",
                raise_on_429=strict_flux,
            )
            if f_uri:
                hook_params["bg_data_uri"] = f_uri
        else:
            hook_layout = "kinetic_headline"

        hook_params["scene_3d"] = _pick_3d_scene(
            niche,
            hook_layout,
            hook_text,
            hook_params,
        )

        render_scenes.append({
            "layout": hook_layout,
            "start": hook_timing["start"],
            "end": hook_timing["end"],
            "params": hook_params,
        })

    prev_layout = render_scenes[-1]["layout"] if render_scenes else ""
    hero_football_bg = str(render_scenes[-1]["params"].get("bg_data_uri") or "") if (niche == "football" and render_scenes) else ""
    football_flux_used = 1 if hero_football_bg else 0
    remap_cursor = 0

    for idx, sc in enumerate(raw_scenes):
        seg_idx = idx + scene_offset
        if seg_idx < len(seg_timings):
            st = seg_timings[seg_idx]["start"]
            en = seg_timings[seg_idx]["end"]
        else:
            last_end = render_scenes[-1]["end"] if render_scenes else 0.0
            st, en = last_end, last_end + 3.0

        params = dict(sc.get("parameters", {}) or {})
        layout_id = sc.get("layout", "kinetic_headline")
        narration = str(sc.get("narration") or "")

        # Protect even pre-planned scripts: disallow generic slop layouts & consecutive repeats
        if allowed_layouts and (layout_id not in allowed_set or layout_id == prev_layout):
            picked = None
            for offset in range(len(allowed_layouts)):
                cand = allowed_layouts[(remap_cursor + offset) % len(allowed_layouts)]
                if cand != prev_layout:
                    picked = cand
                    remap_cursor = (remap_cursor + offset + 1) % len(allowed_layouts)
                    break
            layout_id = picked or allowed_layouts[0]
        prev_layout = layout_id

        # Belt-and-suspenders visual enrichment per channel & layout (ZERO blank backdrops!)
        if layout_id in ("player_stat_card", "image_parallax") and params.get("name") and not params.get("image_data_uri"):
            from app.fact_fetcher import fetch_player_image_data_uri

            data_uri = fetch_player_image_data_uri(str(params["name"]))
            if data_uri:
                params["image_data_uri"] = data_uri
        elif layout_id in ("anime_keyframe_25d", "anime_impact_quote") and not params.get("image_data_uri"):
            from app.media_gen import generate_anime_keyframe_uri

            params["image_data_uri"] = generate_anime_keyframe_uri(
                str(params.get("flux_prompt") or f"{params.get('headline') or ''} {narration}".strip() or "dark anime scene"),
                raise_on_429=strict_flux,
            )
            params.setdefault("camera_motion", "zoom_in" if idx % 2 == 0 else "pan_right")
        elif layout_id == "anime_manga_split":
            from app.media_gen import generate_anime_keyframe_uri

            if not params.get("image_data_uri"):
                params["image_data_uri"] = generate_anime_keyframe_uri(
                    str(params.get("flux_prompt") or params.get("headline") or narration or "dark anime duel"),
                    raise_on_429=strict_flux,
                )
            if not params.get("image_data_uri_2"):
                params["image_data_uri_2"] = generate_anime_keyframe_uri(
                    str(params.get("flux_prompt_2") or f"close up dramatic angle {narration}" or "lone swordsman in rain"),
                    raise_on_429=strict_flux,
                )
        elif layout_id in ("map_satellite_fly", "map_photo_popup", "map_vs_split", "geo_map_highlight"):
            from app.media_gen import fetch_satellite_tiles, fetch_wikimedia_photo_uri

            if params.get("focus_lon") is None or params.get("focus_lat") is None:
                params["focus_lon"] = default_lon if default_lon is not None else 33.74
                params["focus_lat"] = default_lat if default_lat is not None else 21.87
            if not params.get("sat_map"):
                params["sat_map"] = fetch_satellite_tiles(
                    float(params["focus_lon"]),
                    float(params["focus_lat"]),
                    zoom=int(params.get("tile_zoom") or 6),
                )
            if params.get("photo_query") and not params.get("photo_uri"):
                p_uri = fetch_wikimedia_photo_uri(str(params["photo_query"]))
                if p_uri:
                    params["photo_uri"] = p_uri
            if params.get("photo_query_2") and not params.get("photo_uri_2"):
                p_uri2 = fetch_wikimedia_photo_uri(str(params["photo_query_2"]))
                if p_uri2:
                    params["photo_uri_2"] = p_uri2
        elif layout_id in ("clipd_subject_cutout", "score_timeline"):
            query = params.get("photo_query") or (params.get("headline") if layout_id == "clipd_subject_cutout" else "")
            if query and not params.get("photo_uri"):
                from app.media_gen import fetch_wikimedia_photo_uri

                p_uri = fetch_wikimedia_photo_uri(str(query))
                if p_uri:
                    params["photo_uri"] = p_uri

        if layout_id == "clipd_headline_stack" and not params.get("headlines"):
            hl = str(params.get("headline") or _short_words(narration, 6) or "BREAKING RECEIPT")
            params["headlines"] = [hl, _short_words(narration, 7) or hl, "THE FULL STORY"]
        elif layout_id == "clipd_calendar_crash":
            params.setdefault("days_count", 26)
            params.setdefault("peak_val", "$100M")
            params.setdefault("end_val", "$0")
            params.setdefault("drop_badge", "-99%")
            params.setdefault("chart_label", "COLLAPSE TIMELINE")
        elif layout_id == "creator_card_crash":
            params.setdefault("handle", "@receipt")
            params.setdefault("ring_text", str(params.get("headline") or _short_words(narration, 6)))
            params.setdefault("drop_badge", "-95%")
            params.setdefault("peak_val", "10M")
            params.setdefault("end_val", "10K")

        if niche == "space" and not params.get("image_data_uri"):
            from app.media_gen import fetch_nasa_space_photo_uri, generate_space_keyframe_uri

            nq = str(params.get("nasa_query") or params.get("planet_name") or params.get("headline") or _short_words(narration, 3))
            s_uri = fetch_nasa_space_photo_uri(nq)
            if not s_uri:
                s_prompt = str(
                    params.get("flux_prompt")
                    or f"{params.get('headline') or params.get('planet_name') or ''} {narration} dramatic deep space astronomy art"
                )
                s_uri = generate_space_keyframe_uri(s_prompt, raise_on_429=strict_flux)
            if s_uri:
                params["image_data_uri"] = s_uri
        elif niche == "football":
            if not params.get("bg_data_uri"):
                if football_flux_used < 2:
                    from app.media_gen import generate_football_backdrop_uri

                    f_prompt = str(
                        params.get("flux_prompt")
                        or f"{params.get('headline') or ''} {narration} dramatic night football stadium floodlights"
                    )
                    f_uri = generate_football_backdrop_uri(f_prompt, raise_on_429=strict_flux)
                    if f_uri:
                        params["bg_data_uri"] = f_uri
                        football_flux_used += 1
                        if not hero_football_bg:
                            hero_football_bg = f_uri
                elif hero_football_bg:
                    params["bg_data_uri"] = hero_football_bg
            if layout_id == "player_stat_card":
                params.setdefault("team_color", "#2563EB")
                params.setdefault("team_accent", "#FACC15")
            elif layout_id == "tactical_pitch_arrow":
                params.setdefault("team_a_color", "#2563EB")
                params.setdefault("team_b_color", "#EF4444")
        elif niche == "sarcastic_cartoon" and layout_id == "cartoon_tv_ad" and params.get("flux_prompt") and not params.get("image_data_uri"):
            from app.media_gen import generate_comic_panel_uri

            c_uri = generate_comic_panel_uri(str(params["flux_prompt"]), raise_on_429=False)
            if c_uri:
                params["image_data_uri"] = c_uri

        params["scene_3d"] = _pick_3d_scene(
            niche,
            layout_id,
            narration,
            params,
        )

        render_scenes.append({
            "layout": layout_id,
            "start": st,
            "end": en,
            "params": params,
        })

    try:
        style_preset = get_style_preset(niche)
    except KeyError:
        style_preset = "football_3d" if niche == "football" else "space_3d"

    payload: dict[str, Any] = {
        "niche": niche,
        "style_preset": style_preset,
        "duration": float(voice_result["duration_sec"]),
        "scenes": render_scenes,
        "words": voice_result["words"],
        "safeZones": {
            "top": settings.safe_top_px,
            "bottom": settings.safe_bottom_px,
            "right": settings.safe_right_px,
        },
        "showSafeZones": False,
    }
    if style_preset == "johnny_harris":
        payload["geo_countries"] = _load_lean_geo_countries()
    return payload


def process_video_job(
    conn: sqlite3.Connection,
    video_id: int,
    settings: Settings | None = None,
    *,
    planner_fn: Callable[[sqlite3.Connection, int], dict[str, Any]] = plan_script,
    voice_fn: Callable[..., dict[str, Any]] = synthesize_script,
    sound_fn: Callable[..., Path] = mix_halal_soundtrack,
    render_fn: Callable[..., Path] = render_video_mp4,
) -> dict[str, Any]:
    """
    Execute resumable stages for a single video job:
    queued -> scripted -> voiced -> rendered -> pending_review.
    Returns status dict {status, stage, error}.
    """
    cfg = settings or get_settings()
    row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")

    video = dict(row)
    status = video["status"]
    niche = video["niche"]
    work_dir = cfg.output_dir / f"video_{video_id}"
    work_dir.mkdir(parents=True, exist_ok=True)
    file_paths: dict[str, Any] = _load_json(video.get("file_paths"), {})

    try:
        is_live_v3 = planner_fn is plan_script and render_fn is render_video_mp4

        # Stage 1: Script planning
        if status == "queued":
            if is_live_v3:
                from app.engines.v3_compiler import plan_v3_storyboard

                plan_res = plan_v3_storyboard(conn, video["fact_id"], feedback_note=video.get("feedback_note"))
            elif "feedback_note" in inspect.signature(planner_fn).parameters:
                plan_res = planner_fn(conn, video["fact_id"], feedback_note=video.get("feedback_note"))
            else:
                plan_res = planner_fn(conn, video["fact_id"])
            if not plan_res.get("success"):
                if plan_res.get("rate_limited"):
                    conn.execute(
                        "UPDATE videos SET error = ?, updated_at = ? WHERE id = ?",
                        (plan_res.get("error"), _now_iso(), video_id),
                    )
                    conn.commit()
                    return {"status": "queued", "stage": "queued", "deferred": True, "error": plan_res.get("error")}
                if plan_res.get("quarantine_reason"):
                    q_reason = str(plan_res["quarantine_reason"])[:500]
                    conn.execute(
                        """
                        UPDATE videos
                        SET story_format = ?, lead_layout = ?, status = 'quarantined',
                            current_stage = 'queued', error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            plan_res.get("story_format"),
                            plan_res.get("lead_layout"),
                            q_reason,
                            _now_iso(),
                            video_id,
                        ),
                    )
                    conn.commit()
                    return {"status": "quarantined", "stage": "queued", "quarantined": True, "error": q_reason}
                raise RuntimeError(plan_res.get("error") or "Script planning failed")

            script_json = plan_res["script_json"]
            hashtags = script_json.get("hashtags", [])
            hashtags_str = " ".join(f"#{h.lstrip('#')}" for h in hashtags) if isinstance(hashtags, list) else str(hashtags)

            conn.execute(
                """
                UPDATE videos
                SET story_format = ?, lead_layout = ?, script_json = ?,
                    title = ?, description = ?, hashtags = ?,
                    status = 'scripted', current_stage = 'scripted',
                    error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (
                    plan_res["story_format"],
                    plan_res["lead_layout"],
                    json.dumps(script_json),
                    script_json.get("title", ""),
                    script_json.get("description", ""),
                    hashtags_str,
                    _now_iso(),
                    video_id,
                ),
            )
            conn.commit()
            status = "scripted"
            video["script_json"] = json.dumps(script_json)

        # Stage 2: Voice synthesis + word timings
        if status == "scripted":
            script_json = _load_json(video.get("script_json"), {})
            ch_cfg = CHANNELS.get(niche, {})
            v_preset = str(ch_cfg.get("voice_preset") or cfg.default_voice)
            v_speed = float(ch_cfg.get("voice_speed") or cfg.default_voice_speed)
            if script_json.get("v3_engine") and voice_fn is synthesize_script:
                from app.voice import synthesize_text_segments

                voice_res = synthesize_text_segments(
                    [str(b.get("narration") or "") for b in script_json.get("beats", [])],
                    work_dir / "tts",
                    voice_preset=v_preset,
                    speed=v_speed,
                    trim_silence=True,
                )
            else:
                if niche in ("space", "football"):
                    v_preset = cfg.default_voice
                    v_speed = cfg.default_voice_speed
                voice_res = voice_fn(
                    script_json,
                    work_dir,
                    voice_preset=v_preset,
                    speed=v_speed,
                )
            timings_path = work_dir / "voice_timings.json"
            timings_path.write_text(
                json.dumps({
                    "duration_sec": voice_res["duration_sec"],
                    "words": voice_res["words"],
                    "segment_timings": voice_res["segment_timings"],
                }),
                encoding="utf-8",
            )
            file_paths.update({
                "voice_raw": str(voice_res["raw_wav"]),
                "voice_mastered": str(voice_res["mastered_wav"]),
                "voice_timings": str(timings_path),
            })
            conn.execute(
                """
                UPDATE videos
                SET file_paths = ?, status = 'voiced', current_stage = 'voiced',
                    error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(file_paths), _now_iso(), video_id),
            )
            conn.commit()
            status = "voiced"

        # Stage 3: Sound mix + deterministic render -> pending_review
        if status == "voiced":
            timings_path = Path(file_paths.get("voice_timings", ""))
            mastered_wav = Path(file_paths.get("voice_mastered", ""))
            script_json = _load_json(video.get("script_json"), {})
            if not timings_path.exists() or not mastered_wav.exists():
                # Ephemeral runner changed — re-synthesize voice cleanly right here before rendering
                ch_cfg = CHANNELS.get(niche, {})
                v_preset = str(ch_cfg.get("voice_preset") or cfg.default_voice)
                v_speed = float(ch_cfg.get("voice_speed") or cfg.default_voice_speed)
                if script_json.get("v3_engine") and voice_fn is synthesize_script:
                    from app.voice import synthesize_text_segments

                    voice_res = synthesize_text_segments(
                        [str(b.get("narration") or "") for b in script_json.get("beats", [])],
                        work_dir / "tts",
                        voice_preset=v_preset,
                        speed=v_speed,
                        trim_silence=True,
                    )
                else:
                    if niche in ("space", "football"):
                        v_preset = cfg.default_voice
                        v_speed = cfg.default_voice_speed
                    voice_res = voice_fn(
                        script_json,
                        work_dir,
                        voice_preset=v_preset,
                        speed=v_speed,
                    )
                timings_path = work_dir / "voice_timings.json"
                timings_path.write_text(
                    json.dumps({
                        "duration_sec": voice_res["duration_sec"],
                        "words": voice_res["words"],
                        "segment_timings": voice_res["segment_timings"],
                    }),
                    encoding="utf-8",
                )
                mastered_wav = Path(voice_res["mastered_wav"])
                file_paths.update({
                    "voice_raw": str(voice_res["raw_wav"]),
                    "voice_mastered": str(mastered_wav),
                    "voice_timings": str(timings_path),
                })
                conn.execute(
                    "UPDATE videos SET file_paths = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(file_paths), _now_iso(), video_id),
                )
                conn.commit()
            else:
                voice_res = json.loads(timings_path.read_text(encoding="utf-8"))

            if script_json.get("v3_engine"):
                from app.engines.v3_compiler import (
                    SCENE_STAGE_HTML,
                    V3QuarantineError,
                    compile_v3_payload,
                    qa_and_repair_v3_payload,
                )

                payload = compile_v3_payload(niche, script_json, voice_res, cfg)
                try:
                    qa_report = qa_and_repair_v3_payload(
                        payload,
                        niche,
                        work_dir / "qa",
                        use_vision_qa=is_live_v3,
                    )
                    file_paths["qa_report"] = str(work_dir / "qa" / "qa_report.json")
                except V3QuarantineError as qerr:
                    q_msg = str(qerr)[:500]
                    conn.execute(
                        "UPDATE videos SET status = 'quarantined', error = ?, updated_at = ? WHERE id = ?",
                        (q_msg, _now_iso(), video_id),
                    )
                    conn.commit()
                    return {"status": "quarantined", "stage": "voiced", "quarantined": True, "error": q_msg}

                beat_starts = [float(b["start"]) for b in payload["beats"]]
                final_audio = sound_fn(
                    mastered_wav,
                    work_dir,
                    niche=niche,
                    duration=payload["duration"],
                    scene_starts=beat_starts,
                )
                output_mp4 = work_dir / f"video_{video_id}.mp4"
                render_fn(payload, final_audio, output_mp4, fps=24, stage_html=SCENE_STAGE_HTML)
                _ = qa_report
            else:
                from app.media_gen import FluxQuotaExceededError

                try:
                    payload = _build_render_payload(
                        niche,
                        script_json,
                        voice_res,
                        cfg,
                        strict_flux=is_live_v3,
                    )
                except FluxQuotaExceededError as qexc:
                    conn.execute(
                        "UPDATE videos SET error = ?, updated_at = ? WHERE id = ?",
                        (f"Deferred (Flux daily quota): {qexc}"[:400], _now_iso(), video_id),
                    )
                    conn.commit()
                    return {"status": status, "stage": status, "deferred": True, "error": str(qexc)}
                scene_starts = [s["start"] for s in payload["scenes"]]

                final_audio = sound_fn(
                    mastered_wav,
                    work_dir,
                    niche=niche,
                    duration=payload["duration"],
                    scene_starts=scene_starts,
                )
                output_mp4 = work_dir / f"video_{video_id}.mp4"
                render_fn(payload, final_audio, output_mp4)

            file_paths.update({
                "final_audio": str(final_audio),
                "mp4": str(output_mp4),
            })
            conn.execute(
                """
                UPDATE videos
                SET file_paths = ?, status = 'pending_review', current_stage = 'rendered',
                    error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(file_paths), _now_iso(), video_id),
            )
            conn.commit()
            # Replace the consumed idea 1-for-1 in live runs so every channel stays stocked >= 14
            if planner_fn is plan_script:
                _restock_channel_ideas(conn, niche, target=14, min_new=1)
            return {"status": "pending_review", "stage": "rendered", "error": None}

        return {"status": status, "stage": video["current_stage"], "error": None}

    except Exception as exc:
        retries = int(video.get("retry_count") or 0) + 1
        new_status = "failed" if retries > MAX_RETRIES else status
        conn.execute(
            """
            UPDATE videos
            SET status = ?, retry_count = ?, error = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, retries, str(exc)[:500], _now_iso(), video_id),
        )
        conn.commit()
        return {"status": new_status, "stage": status, "error": str(exc)}


def rerender_with_personal_take(
    conn: sqlite3.Connection,
    video_id: int,
    take_text: str,
    settings: Settings | None = None,
    *,
    voice_fn: Callable[..., dict[str, Any]] = synthesize_script,
    sound_fn: Callable[..., Path] = mix_halal_soundtrack,
    render_fn: Callable[..., Path] = render_video_mp4,
) -> dict[str, Any]:
    """
    Save an optional personal take, append it as the final narrated scene,
    re-render audio + video, and return the video to pending_review.
    """
    cfg = settings or get_settings()
    row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")

    clean_take = take_text.strip()
    if not clean_take:
        raise ValueError("Personal take text cannot be empty")

    script_json = _load_json(row["script_json"], {})
    scenes = [s for s in script_json.get("scenes", []) if not s.get("is_personal_take")]
    scenes.append({
        "layout": "kinetic_headline",
        "narration": clean_take,
        "is_personal_take": True,
        "parameters": {
            "kicker": "PERSONAL TAKE",
            "headline": clean_take[:72],
            "subtext": "",
        },
        "sound_events": [{"type": "whoosh", "trigger": "scene_start"}],
    })
    script_json["scenes"] = scenes

    conn.execute(
        """
        UPDATE videos
        SET personal_take = ?, script_json = ?, status = 'scripted',
            current_stage = 'scripted', error = NULL, updated_at = ?
        WHERE id = ?
        """,
        (clean_take, json.dumps(script_json), _now_iso(), video_id),
    )
    conn.commit()

    return process_video_job(
        conn,
        video_id,
        cfg,
        voice_fn=voice_fn,
        sound_fn=sound_fn,
        render_fn=render_fn,
    )


def _restock_channel_ideas(
    conn: sqlite3.Connection,
    niche: str,
    *,
    target: int = 14,
    min_new: int = 1,
) -> int:
    """Keep verified idea stock >= target and replace consumed ideas 1-for-1."""
    v_cnt = int(
        conn.execute(
            "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
            (niche,),
        ).fetchone()[0]
    )
    if v_cnt >= target + 4:
        return 0
    needed = max(min_new, target - v_cnt)
    if needed <= 0:
        return 0
    try:
        from app.fact_fetcher import (
            fetch_football_wiki_facts,
            fetch_nasa_apod_facts,
            generate_viral_ideas,
            import_discovered_facts,
        )
        from app.idea_council import run_idea_council

        valid_ideas = run_idea_council(niche, count=max(3, needed + 1), conn=conn)
        if not valid_ideas:
            ideas = generate_viral_ideas(niche, count=max(3, needed))
            valid_ideas = [i for i in ideas if "error" not in i]
        if not valid_ideas and niche in ("space", "football"):
            valid_ideas = (
                fetch_football_wiki_facts(per_topic=2)
                if niche == "football"
                else fetch_nasa_apod_facts(count=5)
            )
        if valid_ideas:
            res = import_discovered_facts(conn, valid_ideas, auto_verify=True)
            return int(res.get("inserted", 0)) if isinstance(res, dict) else len(valid_ideas)
    except Exception as exc:
        print(f"[Restock] {niche} auto-restock skipped: {exc}", flush=True)
    return 0


def count_unscheduled_stock(conn: sqlite3.Connection, niche: str | None = None) -> int:
    """Count active/ready videos not yet scheduled on both platforms (optionally per niche)."""
    if niche:
        row = conn.execute(
            """
            SELECT COUNT(*) FROM videos
            WHERE status IN ('queued', 'scripted', 'voiced', 'rendered', 'pending_review', 'approved', 'downloaded')
              AND (scheduled_youtube = 0 OR scheduled_facebook = 0)
              AND niche = ?
            """,
            (niche,),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT COUNT(*) FROM videos
            WHERE status IN ('queued', 'scripted', 'voiced', 'rendered', 'pending_review', 'approved', 'downloaded')
              AND (scheduled_youtube = 0 OR scheduled_facebook = 0)
            """
        ).fetchone()
    return int(row[0])


def run_nightly_batch(
    conn: sqlite3.Connection,
    settings: Settings | None = None,
    *,
    max_new_jobs: int = NIGHTLY_BATCH_LIMIT,
    target_stock: int = TARGET_UNSCHEDULED_STOCK,
    max_process_jobs: int | None = None,
    niche_filter: str | None = None,
    force_new: bool = False,
    max_pivots_per_channel: int = MAX_PIVOTS_PER_CHANNEL,
    on_job_done: Callable[[int, dict[str, Any]], None] | None = None,
    planner_fn: Callable[[sqlite3.Connection, int], dict[str, Any]] = plan_script,
    voice_fn: Callable[..., dict[str, Any]] = synthesize_script,
    sound_fn: Callable[..., Path] = mix_halal_soundtrack,
    render_fn: Callable[..., Path] = render_video_mp4,
) -> dict[str, Any]:
    """
    Queue up to max_new_jobs (balanced across niches or scoped to niche_filter),
    process pending jobs one at a time, and perform Same-Night Auto-Pivot on
    quarantined/failed ideas up to max_pivots_per_channel before tripping the
    circuit breaker + Day-1 webhook alert.
    """
    from app.qa_gate import notify_alert_webhook

    cfg = settings or get_settings()
    if niche_filter and niche_filter in VALID_NICHES:
        active_niches = (niche_filter,)
        stock = count_unscheduled_stock(conn, niche_filter)
        channel_target = max(1, (target_stock + len(VALID_NICHES)) // len(VALID_NICHES)) if target_stock >= len(VALID_NICHES) else target_stock
        needed = max(0, max_new_jobs) if force_new else max(0, min(max_new_jobs, channel_target - stock))
    else:
        active_niches = VALID_NICHES
        stock = count_unscheduled_stock(conn)
        needed = max(0, max_new_jobs) if force_new else max(0, min(max_new_jobs, target_stock - stock))

    created_ids: list[int] = []
    per_niche_target = max(1, needed // len(active_niches)) if needed > 0 else 0

    for niche in active_niches:
        # Auto-refill & auto-verify viral ideas when verified stock runs low (live runs only)
        if planner_fn is plan_script:
            _restock_channel_ideas(conn, niche, target=14, min_new=0)

    # Queue new jobs in round-robin order so every batch stays balanced across channels
    for _ in range(per_niche_target):
        for niche in active_niches:
            if len(created_ids) >= needed:
                break
            fact = reserve_next_verified_fact(conn, niche)
            if fact is None:
                continue
            vid_id = create_video_job(conn, fact["id"], niche)
            created_ids.append(vid_id)
        if len(created_ids) >= needed:
            break
    conn.commit()

    # Process queued/in-progress jobs one at a time (revisions with feedback_note first)
    limit_sql = f" LIMIT {int(max_process_jobs)}" if max_process_jobs is not None else ""
    if niche_filter and niche_filter in VALID_NICHES:
        pending_rows = conn.execute(
            f"""
            SELECT id, niche FROM videos
            WHERE status IN ('queued', 'scripted', 'voiced') AND niche = ?
            ORDER BY CASE WHEN feedback_note IS NOT NULL AND feedback_note != '' THEN 0 ELSE 1 END, id ASC
            {limit_sql}
            """,
            (niche_filter,),
        ).fetchall()
    else:
        pending_rows = conn.execute(
            f"""
            SELECT id, niche FROM videos
            WHERE status IN ('queued', 'scripted', 'voiced')
            ORDER BY CASE WHEN feedback_note IS NOT NULL AND feedback_note != '' THEN 0 ELSE 1 END, id ASC
            {limit_sql}
            """
        ).fetchall()

    queue: list[tuple[int, str]] = [(int(r["id"]), str(r["niche"])) for r in pending_rows]
    results = []
    consecutive_failures: dict[str, int] = {}
    pivots_used: dict[str, int] = {}
    tripped_niches: set[str] = set()

    q_idx = 0
    while q_idx < len(queue):
        vid_id, v_niche = queue[q_idx]
        q_idx += 1
        if v_niche in tripped_niches:
            continue

        print(f"[Batch] Processing video #{vid_id} ({v_niche})...", flush=True)
        res = process_video_job(
            conn,
            vid_id,
            cfg,
            planner_fn=planner_fn,
            voice_fn=voice_fn,
            sound_fn=sound_fn,
            render_fn=render_fn,
        )
        results.append({"video_id": vid_id, "niche": v_niche, **res})
        print(f"[Batch] Finished video #{vid_id}: status={res.get('status')}, error={res.get('error')}", flush=True)
        if on_job_done is not None:
            on_job_done(vid_id, res)
        if res.get("deferred"):
            break

        status_out = res.get("status")
        if status_out == "pending_review":
            consecutive_failures[v_niche] = 0
        elif status_out in ("quarantined", "failed"):
            fails = consecutive_failures.get(v_niche, 0) + 1
            consecutive_failures[v_niche] = fails
            used = pivots_used.get(v_niche, 0)
            if used < max_pivots_per_channel:
                next_fact = reserve_next_verified_fact(conn, v_niche)
                if next_fact is not None:
                    pivot_id = create_video_job(conn, next_fact["id"], v_niche)
                    conn.commit()
                    created_ids.append(pivot_id)
                    pivots_used[v_niche] = used + 1
                    queue.append((pivot_id, v_niche))
                    print(f"[AutoPivot] {v_niche}: queued replacement video #{pivot_id} (pivot {used + 1}/{max_pivots_per_channel})", flush=True)
            else:
                tripped_niches.add(v_niche)
                msg = (
                    f"Circuit breaker tripped for '{v_niche}': {fails} consecutive ideas failed/quarantined. "
                    f"Last error: {res.get('error')}"
                )
                print(f"[CircuitBreaker] {msg}", flush=True)
                notify_alert_webhook("AutoShorts Circuit Breaker", msg)

    return {
        "initial_stock": stock,
        "created_jobs": created_ids,
        "processed": results,
        "pivots_used": pivots_used,
        "tripped_niches": sorted(tripped_niches),
    }


def main() -> None:
    """Worker polling loop."""
    settings = get_settings()
    init_db(settings.db_path)
    print(f"[Worker] Started with DB at {settings.db_path}")
    while True:
        with get_connection(settings.db_path) as conn:
            pending = conn.execute(
                "SELECT id FROM videos WHERE status IN ('queued', 'scripted', 'voiced') ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if pending:
                res = process_video_job(conn, pending["id"], settings)
                print(f"[Worker] Processed video {pending['id']}: {res['status']}")
                if res.get("deferred"):
                    time.sleep(300)
                    continue
        time.sleep(15)


if __name__ == "__main__":
    main()



