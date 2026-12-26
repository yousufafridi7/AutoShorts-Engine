"""Phase 9: 6-channel English Shorts, legacy SQLite migration, media fallback, and auto-publish."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from app.auto_publish import auto_schedule_video, get_oauth_status
from app.channels import ALL_NICHES, CHANNELS, get_style_preset
from app.config import Settings
from app.db import (
    VALID_NICHES,
    create_user,
    create_video_job,
    get_connection,
    init_db,
    insert_fact,
)
from app.media_gen import generate_anime_keyframe_uri
from app.planner import pick_format_layout
from app.web import create_app


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        flask_env="testing",
        secret_key="test-secret-key-phase9",
        db_path=tmp_path / "autoshorts.db",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        gemini_api_key="",
        gemini_writer_model="gemini-3.5-flash",
        gemini_checker_model="gemini-3.5-flash-lite",
        default_voice="am_michael",
        default_voice_speed=1.06,
        safe_top_px=250,
        safe_bottom_px=450,
        safe_right_px=160,
        halal_no_music=True,
    )


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m, "CSRF token not found"
    return m.group(1)


def test_six_english_channels_and_validation(tmp_path: Path) -> None:
    assert VALID_NICHES == ALL_NICHES
    assert set(VALID_NICHES) == {
        "space",
        "football",
        "dark_anime",
        "geopolitics_jh",
        "sarcastic_cartoon",
        "internet_drama",
    }
    assert get_style_preset("dark_anime") == "anime_25d"
    assert get_style_preset("geopolitics_jh") == "johnny_harris"
    assert get_style_preset("sarcastic_cartoon") == "cartoon_sarcastic"
    assert get_style_preset("internet_drama") == "sunnyv2_kinetic"

    db_path = tmp_path / "six.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        for niche in VALID_NICHES:
            fid = insert_fact(
                conn,
                niche=niche,
                title=f"Sample {niche}",
                claim_text=f"Verified sample claim for {niche} with 1999 date.",
                key_numbers=["1999"],
                named_entities=[niche.title()],
                source_name="Archive",
                source_url="https://example.com/fact",
                status="verified",
                verified_by="tester",
            )
            vid = create_video_job(conn, fid, niche)
            assert vid > 0
            pair = pick_format_layout(
                conn,
                niche,
                {
                    "key_numbers": ["1999"],
                    "named_entities": [niche.title()],
                },
            )
            assert pair is not None

        with pytest.raises(ValueError):
            insert_fact(
                conn,
                niche="invalid_channel",
                title="Bad",
                claim_text="Bad",
                key_numbers=[],
                named_entities=[],
                source_name="Bad",
                source_url="https://example.com",
            )
        conn.commit()


def test_legacy_two_niche_db_migration_preserves_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE facts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            niche TEXT NOT NULL CHECK (niche IN ('space', 'football')),
            title TEXT NOT NULL,
            claim_text TEXT NOT NULL,
            key_numbers TEXT NOT NULL DEFAULT '[]',
            named_entities TEXT NOT NULL DEFAULT '[]',
            source_name TEXT NOT NULL,
            source_url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'verified', 'reserved', 'used', 'rejected')),
            verified_by TEXT,
            verified_at TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact_id INTEGER NOT NULL REFERENCES facts(id),
            niche TEXT NOT NULL CHECK (niche IN ('space', 'football')),
            story_format TEXT,
            lead_layout TEXT,
            script_json TEXT,
            personal_take TEXT,
            status TEXT NOT NULL DEFAULT 'queued',
            current_stage TEXT NOT NULL DEFAULT 'queued',
            error TEXT,
            retry_count INTEGER NOT NULL DEFAULT 0,
            file_paths TEXT NOT NULL DEFAULT '{}',
            title TEXT,
            description TEXT,
            hashtags TEXT,
            rejection_reason TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        INSERT INTO facts (id, niche, title, claim_text, source_name, source_url, status, created_at)
        VALUES (7, 'space', 'Legacy Star', 'Old row kept.', 'NASA', 'https://nasa.gov/', 'verified', '2026-01-01T00:00:00Z');
        INSERT INTO videos (id, fact_id, niche, status, created_at, updated_at)
        VALUES (42, 7, 'space', 'approved', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
        """
    )
    conn.commit()
    conn.close()

    init_db(db_path)

    with get_connection(db_path) as mig:
        old_fact = mig.execute("SELECT id, title, niche FROM facts WHERE id = 7").fetchone()
        assert old_fact["title"] == "Legacy Star"
        old_video = mig.execute("SELECT id, fact_id, status FROM videos WHERE id = 42").fetchone()
        assert old_video["fact_id"] == 7
        assert old_video["status"] == "approved"

        for new_niche in ("dark_anime", "geopolitics_jh", "sarcastic_cartoon", "internet_drama"):
            fid = insert_fact(
                mig,
                niche=new_niche,
                title=f"New {new_niche}",
                claim_text="Migrated schema works.",
                key_numbers=["2026"],
                named_entities=["Test"],
                source_name="Archive",
                source_url="https://example.com",
                status="verified",
            )
            assert fid > 7
        mig.commit()


def test_media_gen_offline_svg_fallback() -> None:
    uri = generate_anime_keyframe_uri("lone samurai in neon rain", account_id="", api_token="")
    assert uri.startswith("data:image/svg+xml;base64,")


def test_auto_publish_dry_run_and_missing_oauth_dashboard(tmp_path: Path, monkeypatch) -> None:
    for pref in [c["oauth_env_prefix"] for c in CHANNELS.values()]:
        monkeypatch.delenv(f"YT_REFRESH_TOKEN_{pref}", raising=False)
        monkeypatch.delenv(f"FB_PAGE_TOKEN_{pref}", raising=False)
    monkeypatch.delenv("YT_CLIENT_ID", raising=False)
    monkeypatch.delenv("YT_CLIENT_SECRET", raising=False)

    assert get_oauth_status("dark_anime")["oauth_ready"] is False

    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        create_user(conn, "yousuf", "pass1234", role="owner")
        fid = insert_fact(
            conn,
            niche="internet_drama",
            title="Creator Crash",
            claim_text="Views fell 99% after controversy in 2024.",
            key_numbers=["99", "2024"],
            named_entities=["Creator"],
            source_name="Archive",
            source_url="https://example.com",
            status="verified",
        )
        vid = create_video_job(conn, fid, "internet_drama")
        conn.execute(
            "UPDATE videos SET status = 'pending_review', title = 'Creator Downfall' WHERE id = ?",
            (vid,),
        )
        conn.commit()

        dry = auto_schedule_video(conn, vid, dry_run=True)
        assert dry["ok"] is True
        assert dry["dry_run"] is True
        assert "youtube" in dry["results"] and "facebook" in dry["results"]

    app = create_app(cfg)
    client = app.test_client()
    csrf = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post("/login", data={"csrf_token": csrf, "username": "yousuf", "password": "pass1234"})

    dash_html = client.get("/").get_data(as_text=True)
    for label in ("SPACE", "FOOTBALL", "DARK ANIME", "GEOPOLITICS", "SARCASTIC CARTOON", "INTERNET DRAMA"):
        assert label in dash_html

    csrf = _extract_csrf(dash_html)
    resp = client.post(f"/videos/{vid}/auto-schedule", data={"csrf_token": csrf}, follow_redirects=True)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Connect OAuth Tokens in Env" in body

    with get_connection(cfg.db_path) as conn:
        st = conn.execute("SELECT status FROM videos WHERE id = ?", (vid,)).fetchone()["status"]
        assert st == "approved"


def test_anti_slop_layout_whitelist_and_upgraded_hooks(tmp_path: Path, monkeypatch) -> None:
    from app.planner import CHANNEL_RENDER_LAYOUTS, ScriptJSON, ScriptScene, SceneParameters, enforce_channel_layouts
    from app.worker import _build_render_payload

    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_API_TOKEN", raising=False)

    # Generic slop layouts forbidden on ALL 6 channels
    for ch, layouts in CHANNEL_RENDER_LAYOUTS.items():
        for banned in ("vs_split", "ranked_list", "image_parallax", "geo_map_highlight"):
            assert banned not in layouts, f"{banned} should be forbidden on {ch}"
        if ch != "space":
            assert "kinetic_headline" not in layouts, f"kinetic_headline should be forbidden on {ch}"

    # Enforce remaps generic layouts and prevents consecutive repeats
    dirty = ScriptJSON(
        hook="One mistake killed a huge project.",
        scenes=[
            ScriptScene(layout="vs_split", narration="Beat one.", parameters=SceneParameters(headline="A")),
            ScriptScene(layout="ranked_list", narration="Beat two.", parameters=SceneParameters(headline="B")),
            ScriptScene(layout="anime_keyframe_25d", narration="Beat three.", parameters=SceneParameters(headline="C")),
            ScriptScene(layout="anime_keyframe_25d", narration="Beat four.", parameters=SceneParameters(headline="D")),
        ],
        title="Test",
        description="Test desc",
        hashtags=["anime"],
    )
    cleaned = enforce_channel_layouts(dirty, "dark_anime")
    c_layouts = [s.layout for s in cleaned.scenes]
    assert all(l in CHANNEL_RENDER_LAYOUTS["dark_anime"] for l in c_layouts)
    assert all(c_layouts[i] != c_layouts[i - 1] for i in range(1, len(c_layouts)))

    # Hook Scene 0 must use channel's upgraded signature layout (NOT plain kinetic_headline on non-space/football)
    cfg = _make_settings(tmp_path)
    voice_res = {
        "duration_sec": 12.0,
        "words": [],
        "segment_timings": [
            {"start": 0.0, "end": 4.0},
            {"start": 4.0, "end": 8.0},
            {"start": 8.0, "end": 12.0},
        ],
    }
    sample_script = {
        "hook": "A bizarre mistake broke the map.",
        "scenes": [
            {"layout": "vs_split", "narration": "First beat.", "parameters": {"headline": "One"}},
            {"layout": "ranked_list", "narration": "Second beat.", "parameters": {"headline": "Two"}},
        ],
    }
    yami_payload = _build_render_payload("dark_anime", sample_script, voice_res, cfg)
    assert yami_payload["scenes"][0]["layout"] == "anime_keyframe_25d"
    assert yami_payload["scenes"][0]["params"]["image_data_uri"].startswith("data:image/")
    assert all(s["layout"] in CHANNEL_RENDER_LAYOUTS["dark_anime"] for s in yami_payload["scenes"])

    snark_payload = _build_render_payload("sarcastic_cartoon", sample_script, voice_res, cfg)
    assert snark_payload["scenes"][0]["layout"] in ("cartoon_tv_ad", "cartoon_panel")
    assert all(s["layout"] in CHANNEL_RENDER_LAYOUTS["sarcastic_cartoon"] for s in snark_payload["scenes"])

    clipd_payload = _build_render_payload("internet_drama", sample_script, voice_res, cfg)
    assert clipd_payload["scenes"][0]["layout"] in ("kinetic_number_slam", "clipd_subject_cutout")
    assert all(s["layout"] in CHANNEL_RENDER_LAYOUTS["internet_drama"] for s in clipd_payload["scenes"])


def test_v2_hook_dedup_mapit_years_clipd_hook_and_429_defer(tmp_path: Path, monkeypatch) -> None:
    from app.media_gen import FluxQuotaExceededError
    from app.planner import (
        SceneParameters,
        ScriptJSON,
        ScriptScene,
        check_numbers_and_entities,
        dedup_hook_and_scene1,
    )
    from app.worker import _build_render_payload, process_video_job

    # 1) Hook dedup strips repeated hook sentence from S1
    dup = ScriptJSON(
        hook="A tiny typing error crashed a Mars probe.",
        scenes=[
            ScriptScene(
                layout="cartoon_courtroom",
                narration="A tiny typing error crashed a Mars probe. Two teams mixed up metric and imperial units.",
                parameters=SceneParameters(headline="OOPS"),
            ),
            ScriptScene(
                layout="cartoon_panel",
                narration="The probe vanished in seconds.",
                parameters=SceneParameters(headline="GONE"),
            ),
        ],
        title="Units Typo",
        description="Source: NASA",
        hashtags=["comedy"],
    )
    deduped = dedup_hook_and_scene1(dup)
    assert not deduped.scenes[0].narration.lower().startswith("a tiny typing error")
    assert "Two teams mixed up" in deduped.scenes[0].narration

    # 2) MAPIT check allows 2024/2026 context years and numbers present in title/claim
    fact = {
        "title": "The 1999 Border Redraw",
        "claim_text": "In 2026, two nations still dispute the 1999 border map.",
        "key_numbers": "[]",
        "named_entities": "[]",
        "source_name": "Archive",
    }
    s_map = ScriptJSON(
        hook="In 2024 and 2026, this 1999 border still causes tension.",
        scenes=[
            ScriptScene(
                layout="map_satellite_fly",
                narration="The 1999 line never matched real geography.",
                parameters=SceneParameters(headline="1999 BORDER"),
            ),
        ],
        title="The 1999 Border",
        description="Source: Archive",
        hashtags=["maps"],
    )
    assert check_numbers_and_entities(s_map, fact) == []

    # 3) CLIPD S0 Hook is ALWAYS kinetic_number_slam (never duplicates S1 cutout photo)
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    cfg = _make_settings(tmp_path)
    voice_res = {
        "duration_sec": 8.0,
        "words": [],
        "segment_timings": [{"start": 0.0, "end": 4.0}, {"start": 4.0, "end": 8.0}],
    }
    clipd_script = {
        "hook": "One drop of blood fooled billions.",
        "scenes": [
            {
                "layout": "clipd_subject_cutout",
                "narration": "Elizabeth Holmes raised nine billion dollars.",
                "parameters": {"headline": "THERANOS", "photo_query": "Elizabeth Holmes"},
            }
        ],
    }
    cp = _build_render_payload("internet_drama", clipd_script, voice_res, cfg)
    assert cp["scenes"][0]["layout"] == "kinetic_number_slam"
    assert cp["scenes"][1]["layout"] == "clipd_subject_cutout"

    # 4) FluxQuotaExceededError causes process_video_job to defer cleanly (no slop upload!)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        fid = insert_fact(
            conn,
            niche="dark_anime",
            title="Test Anime",
            claim_text="Dark anime lore.",
            key_numbers=[],
            named_entities=[],
            source_name="Archive",
            source_url="https://example.com",
            status="verified",
        )
        vid = create_video_job(conn, fid, "dark_anime")
        wdir = cfg.output_dir / f"video_{vid}"
        wdir.mkdir(parents=True, exist_ok=True)
        (wdir / "voice_mastered.wav").write_bytes(b"RIFF")
        (wdir / "voice_timings.json").write_text('{"duration_sec":4.0,"words":[],"segment_timings":[{"start":0.0,"end":4.0}]}', encoding="utf-8")
        import json
        conn.execute(
            "UPDATE videos SET status='voiced', current_stage='voiced', script_json=?, file_paths=? WHERE id=?",
            (
                json.dumps({"hook": "Dark secret.", "scenes": [{"layout": "anime_keyframe_25d", "narration": "A chilling twist.", "parameters": {"headline": "SECRET"}}]}),
                json.dumps({"voice_mastered": str(wdir / "voice_mastered.wav"), "voice_timings": str(wdir / "voice_timings.json")}),
                vid,
            ),
        )
        conn.commit()

        import app.worker as worker_mod

        def _raise_429(*_a, **_kw):
            raise FluxQuotaExceededError("HTTP 429 daily limit")

        monkeypatch.setattr(worker_mod, "_build_render_payload", _raise_429)
        res = process_video_job(conn, vid, cfg)
        assert res["deferred"] is True
        assert res["status"] == "voiced"


def test_auto_schedule_route_calls_ensure_video_local_in_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.web as web_mod

    db_path = tmp_path / "auto_sched.db"
    out_dir = tmp_path / "out"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(out_dir))
    monkeypatch.setenv("YT_CLIENT_ID", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET", "csec")
    monkeypatch.setenv("YT_REFRESH_TOKEN_SARCASTIC_CARTOON", "rtok")

    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn,
            niche="sarcastic_cartoon",
            title="Auto Schedule Test",
            claim_text="Test claim.",
            key_numbers=[],
            named_entities=[],
            source_name="Archive",
            source_url="https://example.com",
            status="verified",
        )
        vid = create_video_job(conn, fid, "sarcastic_cartoon")
        conn.execute(
            "UPDATE videos SET status = 'pending_review', file_paths = ? WHERE id = ?",
            ('{"mp4": "/tmp/nonexistent_remote.mp4"}', vid),
        )
        conn.commit()

    calls: list[tuple[object, object]] = []
    monkeypatch.setattr(web_mod, "is_cloud_sync_enabled", lambda: True)
    monkeypatch.setattr(web_mod, "sync_db_up", lambda *a, **k: None)
    monkeypatch.setattr(web_mod, "sync_db_if_stale", lambda *a, **k: None)
    monkeypatch.setattr(
        web_mod,
        "ensure_video_local",
        lambda mp4_p, v_id: (calls.append((mp4_p, v_id)) or True),
    )
    monkeypatch.setattr(
        web_mod,
        "auto_schedule_video",
        lambda conn, v_id, mp4_override=None: {
            "ok": True,
            "publish_at": "2026-12-24T14:00:00Z",
            "results": {"youtube": {"ok": True}},
        },
    )

    app = web_mod.create_app()
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "owner"
        sess["role"] = "owner"
        sess["csrf_token"] = "tok"

    resp = client.post(f"/videos/{vid}/auto-schedule", data={"csrf_token": "tok"})
    assert resp.status_code == 302
    assert len(calls) == 1
    assert isinstance(calls[0][0], Path)
    assert calls[0][1] == vid


def test_find_next_available_slot_rolls_over_and_moves_to_scheduled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    from app.auto_publish import find_next_available_slot_iso, format_slot_display
    import app.auto_publish as ap_mod

    db_path = tmp_path / "slots.db"
    init_db(db_path)
    monkeypatch.setenv("YT_CLIENT_ID", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET", "csec")
    monkeypatch.setenv("YT_REFRESH_TOKEN_SPACE", "rtok")
    monkeypatch.setenv("FB_PAGE_ID_SPACE", "pid")
    monkeypatch.setenv("FB_PAGE_TOKEN_SPACE", "ptok")
    monkeypatch.delenv("SCHEDULE_TZ", raising=False)

    # 2026-12-23 06:00 UTC = 2026-12-23 01:00 AM EST
    fixed_now = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"mp4")

    monkeypatch.setattr(ap_mod, "_schedule_yt_short", lambda *a, **k: {"ok": True, "video_id": "yt1"})
    monkeypatch.setattr(ap_mod, "_schedule_fb_reel", lambda *a, **k: {"ok": True, "video_id": "fb1"})

    with get_connection(db_path) as conn:
        ids = []
        for i in range(6):
            fid = insert_fact(
                conn, niche="space", title=f"Space {i}", claim_text="c",
                key_numbers=[], named_entities=[], source_name="NASA",
                source_url="https://nasa.gov", status="verified",
            )
            ids.append(create_video_job(conn, fid, "space"))
        conn.commit()

        # 6 consecutive videos -> strictly 2/day across 3 local EST days (2 PM & 8 PM EST = 19:00Z & 01:00Z next UTC day)
        expected = [
            "2026-12-23T19:00:00Z",  # Dec 23 2:00 PM EST
            "2026-12-24T01:00:00Z",  # Dec 23 8:00 PM EST
            "2026-12-24T19:00:00Z",  # Dec 24 2:00 PM EST
            "2026-12-25T01:00:00Z",  # Dec 24 8:00 PM EST
            "2026-12-25T19:00:00Z",  # Dec 25 2:00 PM EST
            "2026-12-26T01:00:00Z",  # Dec 25 8:00 PM EST
        ]
        tor = ZoneInfo("America/Toronto")
        per_day: dict[object, int] = {}
        seen_slots: set[str] = set()
        for vid, exp in zip(ids, expected):
            slot = find_next_available_slot_iso(conn, "space", now_utc=fixed_now)
            assert slot == exp
            assert slot not in seen_slots
            seen_slots.add(slot)
            ld = datetime.fromisoformat(slot.replace("Z", "+00:00")).astimezone(tor).date()
            per_day[ld] = per_day.get(ld, 0) + 1
            assert per_day[ld] <= 2

            res = auto_schedule_video(conn, vid, publish_at=slot, mp4_override=mp4)
            assert res["ok"] is True
            row = conn.execute("SELECT status, scheduled_publish_at, scheduled_tiktok FROM videos WHERE id = ?", (vid,)).fetchone()
            assert row["status"] == "scheduled"
            assert row["scheduled_publish_at"] == exp
            assert row["scheduled_tiktok"] == 0

        assert all(cnt == 2 for cnt in per_day.values())
        assert "2:00 PM EST" in format_slot_display("2026-12-23T19:00:00Z")


def test_scheduler_dst_summer_past_buffer_legacy_and_vancouver(tmp_path: Path) -> None:
    from datetime import datetime, timezone
    from app.auto_publish import find_next_available_slot_iso

    db_path = tmp_path / "dst_slots.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        # 1) Summer DST (EDT = UTC-4): 2 PM EDT = 18:00Z, 8 PM EDT = 00:00Z next UTC day
        summer_now = datetime(2026, 7, 15, 10, 0, tzinfo=timezone.utc)  # 6:00 AM EDT
        assert find_next_available_slot_iso(conn, "space", now_utc=summer_now, tz_name="America/Toronto") == "2026-07-15T18:00:00Z"

        # 2) Past-slot & 30-min buffer skip in winter EST
        # 2026-12-23 19:05Z = 2:05 PM EST -> skips 2 PM, picks 8 PM EST (2026-12-24T01:00:00Z)
        after_2pm = datetime(2026, 12, 23, 19, 5, tzinfo=timezone.utc)
        assert find_next_available_slot_iso(conn, "space", now_utc=after_2pm, tz_name="America/Toronto") == "2026-12-24T01:00:00Z"
        # 2026-12-24 00:45Z = 7:45 PM EST -> within 30-min buffer of 8 PM, rolls to Dec 24 2 PM EST (2026-12-24T19:00:00Z)
        near_8pm = datetime(2026, 12, 24, 0, 45, tzinfo=timezone.utc)
        assert find_next_available_slot_iso(conn, "space", now_utc=near_8pm, tz_name="America/Toronto") == "2026-12-24T19:00:00Z"

        # 3) SCHEDULE_TZ=America/Vancouver resolves dynamically via IANA ZoneInfo (DST-safe)
        from zoneinfo import ZoneInfo
        van_now = datetime(2026, 12, 23, 18, 0, tzinfo=timezone.utc)
        expected_van_2pm = datetime(2026, 12, 23, 14, 0, tzinfo=ZoneInfo("America/Vancouver")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert find_next_available_slot_iso(conn, "space", now_utc=van_now, tz_name="America/Vancouver") == expected_van_2pm

        # 4) Legacy rows (scheduled_publish_at IS NULL) count against their local day cap (max 2/day)
        for i in range(2):
            fid = insert_fact(
                conn, niche="football", title=f"Leg {i}", claim_text="c",
                key_numbers=[], named_entities=[], source_name="FIFA",
                source_url="https://fifa.com", status="verified",
            )
            vid = create_video_job(conn, fid, "football")
            conn.execute(
                "UPDATE videos SET scheduled_youtube = 1, scheduled_facebook = 1, scheduled_publish_at = NULL, status = 'scheduled', updated_at = ? WHERE id = ?",
                ("2026-12-23T15:00:00Z", vid),  # Dec 23 10:00 AM EST
            )
        conn.commit()
        # Because Dec 23 already has 2 legacy posts in EST, next slot MUST roll to Dec 24 2:05 PM EST (football offset +5 min)
        winter_morning = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)  # Dec 23 7:00 AM EST
        assert find_next_available_slot_iso(conn, "football", now_utc=winter_morning, tz_name="America/Toronto") == "2026-12-24T19:05:00Z"


def test_strip_description_links_removes_all_urls_and_domains(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.auto_publish import strip_description_links
    import app.auto_publish as ap_mod

    raw = "Amazing fact! Source: NASA (https://nasa.gov/test) and en.wikipedia.org/wiki/Test plus www.bbc.com/news and (anilist.co/anime/1535)"
    cleaned = strip_description_links(raw)
    assert "http" not in cleaned.lower()
    assert "www." not in cleaned.lower()
    assert "nasa.gov" not in cleaned.lower()
    assert "wikipedia.org" not in cleaned.lower()
    assert "bbc.com" not in cleaned.lower()
    assert "anilist.co" not in cleaned.lower()
    assert "Amazing fact!" in cleaned

    captured: list[str] = []
    monkeypatch.setenv("YT_CLIENT_ID", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET", "csec")
    monkeypatch.setenv("YT_REFRESH_TOKEN_SPACE", "rtok")
    monkeypatch.setattr(ap_mod, "_schedule_yt_short", lambda path, title, desc, *a, **k: (captured.append(desc) or {"ok": True}))

    db_path = tmp_path / "links.db"
    init_db(db_path)
    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"mp4")
    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn, niche="space", title="Link Test", claim_text="c",
            key_numbers=[], named_entities=[], source_name="NASA",
            source_url="https://nasa.gov", status="verified",
        )
        vid = create_video_job(conn, fid, "space")
        conn.execute(
            "UPDATE videos SET description = ?, hashtags = '#space #shorts' WHERE id = ?",
            ("Source: https://en.wikipedia.org/wiki/Sun and nasa.gov", vid),
        )
        conn.commit()
        res = auto_schedule_video(conn, vid, platforms=("youtube",), mp4_override=mp4)
        assert res["ok"] is True
        assert captured
        assert "http" not in captured[0].lower()
        assert "wikipedia.org" not in captured[0].lower()
        assert "nasa.gov" not in captured[0].lower()
        assert "#space #shorts" in captured[0]


def test_health_auto_buffer_3_batches_buildup_and_replace_when_needed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime, timezone
    import app.web as web_mod

    db_path = tmp_path / "autobuilt.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))

    triggers: list[int] = []
    monkeypatch.setattr(web_mod, "is_cloud_sync_enabled", lambda: True)
    monkeypatch.setattr(web_mod, "sync_db_if_stale", lambda *a, **k: None)
    monkeypatch.setattr(web_mod, "is_render_workflow_running", lambda: False)
    monkeypatch.setattr(web_mod, "is_render_workflow_failing", lambda: False)
    monkeypatch.setattr(web_mod, "trigger_github_render_workflow", lambda: (triggers.append(1) or (True, "ok")))

    today = datetime.now(timezone.utc).strftime("%Y-%m-%dT01:00:00Z")
    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn, niche="space", title="Buf Fact", claim_text="c",
            key_numbers=[], named_entities=[], source_name="NASA",
            source_url="https://nasa.gov", status="verified",
        )
        # 1) Stock <= 72 and rendered_today < 36 -> triggers!
        for _ in range(10):
            conn.execute(
                "INSERT INTO videos (fact_id, niche, status, current_stage, created_at, updated_at) VALUES (?, 'space', 'pending_review', 'rendered', ?, ?)",
                (fid, today, today),
            )
        conn.commit()

    app = web_mod.create_app()
    client = app.test_client()
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.get_json()["unscheduled_stock"] == 10
    assert len(triggers) == 1

    # 2) Buffer full (73 pending_review, created yesterday) -> does NOT trigger!
    triggers.clear()
    with get_connection(db_path) as conn:
        for _ in range(63):
            conn.execute(
                "INSERT INTO videos (fact_id, niche, status, current_stage, created_at, updated_at) VALUES (?, 'space', 'pending_review', 'rendered', '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z')",
                (fid,),
            )
        conn.commit()
    app2 = web_mod.create_app()
    r2 = app2.test_client().get("/health")
    assert r2.get_json()["unscheduled_stock"] == 73
    assert len(triggers) == 0

    # 3) rendered_today >= 36 -> pauses until next UTC day!
    triggers.clear()
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM videos")
        for _ in range(36):
            conn.execute(
                "INSERT INTO videos (fact_id, niche, status, current_stage, created_at, updated_at) VALUES (?, 'space', 'pending_review', 'rendered', ?, ?)",
                (fid, today, today),
            )
        conn.commit()
    app3 = web_mod.create_app()
    r3 = app3.test_client().get("/health")
    assert r3.get_json()["rendered_today"] == 36
    assert len(triggers) == 0


def test_scheduler_prevents_partial_retry_drift_live_fb_collisions_and_tz_pileups(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import datetime, timezone
    from app.auto_publish import auto_schedule_video, find_next_available_slot_iso
    import app.auto_publish as ap_mod

    db_path = tmp_path / "anti_spam.db"
    init_db(db_path)
    monkeypatch.setenv("YT_CLIENT_ID", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET", "csec")
    monkeypatch.setenv("YT_REFRESH_TOKEN_SPACE", "rtok")
    monkeypatch.setenv("FB_PAGE_ID_SPACE", "pid")
    monkeypatch.setenv("FB_PAGE_TOKEN_SPACE", "ptok")
    monkeypatch.setenv("SCHEDULE_TZ", "America/Los_Angeles")

    mp4 = tmp_path / "v.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(ap_mod, "_schedule_yt_short", lambda *a, **k: {"ok": True, "video_id": "yt_retry"})
    monkeypatch.setattr(ap_mod, "_schedule_fb_reel", lambda *a, **k: {"ok": True, "video_id": "fb_new"})

    # Suppose live FB already holds 2030-06-15T21:00:00Z (2:00 PM PDT) outside DB!
    live_fb_dt = datetime(2030, 6, 15, 21, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(ap_mod, "_fetch_live_fb_scheduled_utc", lambda n: [live_fb_dt] if n == "space" else [])

    with get_connection(db_path) as conn:
        fid1 = insert_fact(conn, niche="space", title="F1", claim_text="c", key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov", status="verified")
        fid2 = insert_fact(conn, niche="space", title="F2", claim_text="c", key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov", status="verified")
        vid1 = create_video_job(conn, fid1, "space")
        vid2 = create_video_job(conn, fid2, "space")
        # 1) Partial retry: vid1 already scheduled on FB at 2030-06-16T03:00:00Z (June 15 8 PM PDT), yt=0
        conn.execute(
            "UPDATE videos SET status='approved', scheduled_facebook=1, scheduled_youtube=0, scheduled_publish_at='2030-06-16T03:00:00Z' WHERE id=?",
            (vid1,),
        )
        conn.commit()

        # Retrying vid1 MUST keep its exact existing FB slot 2030-06-16T03:00:00Z rather than drifting!
        r_retry = auto_schedule_video(conn, vid1, mp4_override=mp4)
        assert r_retry["ok"] is True
        assert r_retry["publish_at"] == "2030-06-16T03:00:00Z"

        # 2) Live FB (21:00Z = June 15 2 PM PDT) + vid1 (03:00Z = June 15 8 PM PDT) = 2/2 on June 15!
        # Next video MUST roll to June 16 2 PM PDT (2030-06-16T21:00:00Z)!
        fixed_now = datetime(2030, 6, 15, 10, 0, tzinfo=timezone.utc)
        next_slot = find_next_available_slot_iso(conn, "space", now_utc=fixed_now, include_live_fb=True)
        assert next_slot == "2030-06-16T21:00:00Z"

        # 3) Explicit collision onto vid1's occupied slot MUST raise ValueError (fail-closed!)
        with pytest.raises(ValueError, match="already occupied"):
            auto_schedule_video(conn, vid2, publish_at="2030-06-16T03:00:00Z", mp4_override=mp4)




