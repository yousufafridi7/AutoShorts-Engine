"""Phase 6 tests: all 12 deterministic layouts render cleanly + 120-video rotation coverage."""

from pathlib import Path
from playwright.sync_api import sync_playwright

from app.db import create_video_job, get_connection, init_db, insert_fact
from app.planner import LAYOUT_DECLARATIONS, STORY_FORMATS, pick_format_layout
from app.renderer import _launch_browser, capture_frame_jpeg, prepare_stage

SAMPLE_LAYOUT_PARAMS = {
    "kinetic_headline": {"kicker": "ARCHIVE", "headline": "JUPITER STORM", "subtext": "350 years"},
    "scale_bar_counter": {"label": "VOLUME", "target_value": 1300000, "unit": "EARTHS", "subtext": "Inside Sun", "fill_percent": 90},
    "tactical_pitch_arrow": {"headline": "COUNTER ATTACK", "subtext": "1970 Final"},
    "ranked_list": {"items": [{"rank": 1, "label": "OLYMPUS MONS", "value": "21 KM"}, {"rank": 2, "label": "EVEREST", "value": "8.8 KM"}]},
    "vs_split": {"left_label": "SUN", "right_label": "EARTH", "left_value": "1.3M", "right_value": "1", "comparison": "Volume ratio"},
    "image_parallax": {"headline": "DEEP FIELD", "subtext": "Galaxies in focus"},
    "planet_reveal": {"planet_name": "SATURN", "scale_value": "95 EARTHS", "fact_text": "Ring system"},
    "solar_orbit_swallow": {"body_name": "SUN VS EARTH", "scale_factor": "1,300,000x", "comparison_text": "Volume"},
    "timeline_warp": {"events": [{"year": "1977", "event": "Voyager Launch"}, {"year": "2012", "event": "Heliopause"}]},
    "player_stat_card": {"name": "RECORD SCORER", "stats": [{"label": "GOALS", "value": "91"}, {"label": "YEAR", "value": "2012"}]},
    "trophy_spotlight": {"trophy_name": "CHAMPIONSHIP", "year": "1970", "winner": "HISTORIC SIDE", "subtext": "Generic emblem"},
    "score_timeline": {"events": [{"time": "18'", "team": "SIDE A", "score": "1 - 0"}, {"time": "70'", "team": "SIDE B", "score": "1 - 1"}]},
}


def test_all_12_layouts_render_with_motion():
    """Every layout in LAYOUT_DECLARATIONS renders without JS errors and animates over t."""
    assert len(LAYOUT_DECLARATIONS) == 12
    assert set(SAMPLE_LAYOUT_PARAMS.keys()) == set(LAYOUT_DECLARATIONS.keys())

    with sync_playwright() as p:
        browser = _launch_browser(p)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        cdp = page.context.new_cdp_session(page)

        for layout_id, decl in LAYOUT_DECLARATIONS.items():
            niche = decl["niches"][0]
            payload = {
                "niche": niche,
                "duration": 3.0,
                "scenes": [
                    {
                        "layout": layout_id,
                        "start": 0.0,
                        "end": 3.0,
                        "params": SAMPLE_LAYOUT_PARAMS[layout_id],
                    }
                ],
                "words": [{"word": "Testing", "start": 0.0, "end": 1.5}],
                "safeZones": {"top": 250, "bottom": 450, "right": 160},
                "showSafeZones": False,
            }
            prepare_stage(page, payload)
            f_early = capture_frame_jpeg(page, cdp, 0.05)
            f_later = capture_frame_jpeg(page, cdp, 1.25)
            assert len(f_early) > 10_000, f"{layout_id} produced unexpectedly tiny frame"
            assert f_early[:2] == b"\xff\xd8"
            assert f_early != f_later, f"{layout_id} showed no visual motion between t=0.05 and t=1.25"

        browser.close()

    assert errors == [], f"JS page errors during layout render: {errors}"


def test_variety_coverage_over_120_videos_per_niche(tmp_path: Path):
    """Over 120 simulated videos per niche, all 8 formats and all niche layouts are used with 60-video non-repeat."""
    db_path = tmp_path / "variety.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        for niche in ("space", "football"):
            for i in range(120):
                insert_fact(
                    conn,
                    niche=niche,
                    title=f"{niche} fact {i}",
                    claim_text=f"Claim {i} with {100 + i} units.",
                    key_numbers=[100 + i],
                    named_entities=["Alpha", f"Beta{i}"],
                    source_name="Archive",
                    source_url=f"https://example.com/{niche}/{i}",
                    status="verified",
                    verified_by="owner",
                )
        conn.commit()

        for niche in ("space", "football"):
            used_pairs: list[tuple[str, str]] = []
            for _ in range(120):
                row = conn.execute(
                    "SELECT * FROM facts WHERE niche = ? AND status = 'verified' ORDER BY id LIMIT 1",
                    (niche,),
                ).fetchone()
                fact = dict(row)
                pair = pick_format_layout(conn, niche, fact)
                assert pair is not None
                used_pairs.append(pair)
                conn.execute("UPDATE facts SET status = 'reserved' WHERE id = ?", (fact["id"],))
                vid = create_video_job(conn, fact["id"], niche)
                conn.execute(
                    "UPDATE videos SET story_format = ?, lead_layout = ?, status = 'approved' WHERE id = ?",
                    (pair[0], pair[1], vid),
                )
            conn.commit()

            # All 8 story formats used
            assert {p[0] for p in used_pairs} == set(STORY_FORMATS)
            # All niche-compatible layouts used
            expected_layouts = {k for k, v in LAYOUT_DECLARATIONS.items() if niche in v["niches"]}
            assert {p[1] for p in used_pairs} == expected_layouts
            # 60-video non-repeat window
            for start in range(len(used_pairs) - 59):
                win = used_pairs[start:start + 60]
                assert len(set(win)) == 60

