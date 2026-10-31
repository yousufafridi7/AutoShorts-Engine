"""Phase 5 tests: worker resumable queue, auth/CSRF/rate-limit, personal take re-render, and weekly ZIP/CSV."""

import csv
import io
import json
import re
import zipfile
from pathlib import Path

from app.config import Settings
from app.db import create_user, get_connection, init_db, insert_fact
from app.web import create_app
from app.worker import process_video_job, rerender_with_personal_take, run_nightly_batch


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        flask_env="development",
        secret_key="test-secret-key",
        db_path=tmp_path / "test.db",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
    )


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([a-f0-9]+)"', html)
    assert m, "CSRF token not found in HTML"
    return m.group(1)


def _fake_planner(conn, fact_id: int) -> dict:
    return {
        "success": True,
        "story_format": "myth_vs_fact",
        "lead_layout": "kinetic_headline",
        "script_json": {
            "hook": "Test hook for video.",
            "scenes": [
                {
                    "layout": "kinetic_headline",
                    "narration": "Test narration with fact number 100.",
                    "parameters": {"kicker": "TEST", "headline": "100 UNITS", "subtext": "Verified"},
                    "sound_events": [{"type": "whoosh", "trigger": "scene_start"}],
                }
            ],
            "title": "Test Video Title",
            "description": "Test description.",
            "hashtags": ["space", "test"],
        },
        "error": None,
    }


def _fake_voice(script_json: dict, work_dir: Path, **_kwargs) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    raw = work_dir / "voice_raw.wav"
    mastered = work_dir / "voice_mastered.wav"
    raw.write_bytes(b"RIFFfakewav")
    mastered.write_bytes(b"RIFFfakewav")
    scenes = script_json.get("scenes", [])
    seg_timings = [{"index": 0, "start": 0.0, "end": 1.5}]
    words = [{"word": "Test", "start": 0.0, "end": 0.5}]
    t = 1.5
    for idx, sc in enumerate(scenes, start=1):
        seg_timings.append({"index": idx, "start": t, "end": t + 2.0})
        words.append({"word": f"Scene{idx}", "start": t, "end": t + 0.5})
        t += 2.0
    return {
        "raw_wav": raw,
        "mastered_wav": mastered,
        "sample_rate": 24000,
        "duration_sec": t,
        "words": words,
        "segment_timings": seg_timings,
    }


def _fake_sound(voice_wav: Path, work_dir: Path, **_kwargs) -> Path:
    out = work_dir / "sound_final_norm.wav"
    out.write_bytes(b"RIFFfakenorm")
    return out


def _fake_render(payload: dict, audio_wav: Path, output_mp4: Path, **_kwargs) -> Path:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    output_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + json.dumps(payload).encode("utf-8"))
    return output_mp4


def test_auth_csrf_rate_limit_and_roles(tmp_path: Path):
    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        create_user(conn, "owner_user", "ownerpass123", role="owner")
        create_user(conn, "friend_user", "friendpass123", role="reviewer")
        conn.commit()

    app = create_app(cfg)
    client = app.test_client()

    # Unauthenticated dashboard redirects to /login
    r = client.get("/")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]

    # POST without CSRF token fails with 400
    r = client.post("/login", data={"username": "owner_user", "password": "ownerpass123"})
    assert r.status_code == 400

    # Fetch login page for CSRF token
    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.get_data(as_text=True))

    # Wrong password returns 401; after 8 attempts returns 429
    for i in range(8):
        bad = client.post("/login", data={"csrf_token": csrf, "username": "owner_user", "password": "wrong"})
        assert bad.status_code == 401
    blocked = client.post("/login", data={"csrf_token": csrf, "username": "owner_user", "password": "ownerpass123"})
    assert blocked.status_code == 429

    # Login as reviewer from a different IP (X-Forwarded-For not used, use fresh app/client)
    app2 = create_app(cfg)
    rev_client = app2.test_client()
    csrf2 = _extract_csrf(rev_client.get("/login").get_data(as_text=True))
    ok = rev_client.post("/login", data={"csrf_token": csrf2, "username": "friend_user", "password": "friendpass123"})
    assert ok.status_code == 302

    # Reviewer cannot call owner-only endpoint (/batch/run) -> 403
    dash_html = rev_client.get("/").get_data(as_text=True)
    csrf_rev = _extract_csrf(dash_html)
    forbidden = rev_client.post("/batch/run", data={"csrf_token": csrf_rev})
    assert forbidden.status_code == 403


def test_worker_resumable_and_rate_limit_defer(tmp_path: Path):
    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        fid = insert_fact(
            conn,
            niche="space",
            title="Fact 1",
            claim_text="Space fact 100.",
            key_numbers=[100],
            named_entities=["Space"],
            source_name="NASA",
            source_url="https://nasa.gov/1",
            status="verified",
            verified_by="owner",
        )
        conn.commit()

        # Rate-limited planner defers without marking failed
        def _rate_limited_planner(_c, _f):
            return {"success": False, "rate_limited": True, "error": "429 RESOURCE_EXHAUSTED"}

        batch_res = run_nightly_batch(
            conn, cfg, max_new_jobs=1, planner_fn=_rate_limited_planner,
            voice_fn=_fake_voice, sound_fn=_fake_sound, render_fn=_fake_render,
        )
        assert len(batch_res["created_jobs"]) == 1
        vid_id = batch_res["created_jobs"][0]
        assert batch_res["processed"][0]["deferred"] is True

        row = conn.execute("SELECT status, retry_count FROM videos WHERE id = ?", (vid_id,)).fetchone()
        assert row["status"] == "queued"
        assert row["retry_count"] == 0

        # Resume with working planner -> reaches pending_review
        res = process_video_job(
            conn, vid_id, cfg, planner_fn=_fake_planner,
            voice_fn=_fake_voice, sound_fn=_fake_sound, render_fn=_fake_render,
        )
        assert res["status"] == "pending_review"


def test_full_dashboard_flow_take_approve_and_weekly_zip(tmp_path: Path):
    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        create_user(conn, "owner", "pass1234", role="owner")
        insert_fact(
            conn,
            niche="space",
            title="Test Space Fact",
            claim_text="Test claim 100.",
            key_numbers=[100],
            named_entities=["Test"],
            source_name="NASA",
            source_url="https://nasa.gov/test",
            status="verified",
            verified_by="owner",
        )
        conn.commit()
        batch = run_nightly_batch(
            conn, cfg, max_new_jobs=1, planner_fn=_fake_planner,
            voice_fn=_fake_voice, sound_fn=_fake_sound, render_fn=_fake_render,
        )
        vid_id = batch["created_jobs"][0]

        # Test personal take re-render
        take_res = rerender_with_personal_take(
            conn, vid_id, "That scale is unreal.", cfg,
            voice_fn=_fake_voice, sound_fn=_fake_sound, render_fn=_fake_render,
        )
        assert take_res["status"] == "pending_review"
        row = conn.execute("SELECT personal_take, script_json FROM videos WHERE id = ?", (vid_id,)).fetchone()
        assert row["personal_take"] == "That scale is unreal."
        assert len(json.loads(row["script_json"])["scenes"]) == 2

    # Login to Flask dashboard, approve, download weekly ZIP + CSV, mark scheduled
    app = create_app(cfg)
    client = app.test_client()
    csrf = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post("/login", data={"csrf_token": csrf, "username": "owner", "password": "pass1234"})

    review_html = client.get(f"/videos/{vid_id}").get_data(as_text=True)
    assert "That scale is unreal." in review_html
    csrf = _extract_csrf(review_html)

    # Approve video
    r_app = client.post(f"/videos/{vid_id}/approve", data={"csrf_token": csrf})
    assert r_app.status_code == 302

    # Download weekly ZIP
    r_zip = client.post("/download/weekly", data={"csrf_token": csrf})
    assert r_zip.status_code == 200
    assert r_zip.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(r_zip.data), "r") as zf:
        names = zf.namelist()
        assert f"space_video_{vid_id}.mp4" in names
        assert "schedule.csv" in names
        csv_text = zf.read("schedule.csv").decode("utf-8")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(rows) == 1
        assert rows[0]["title"] == "Test Video Title"
        assert "NASA" in rows[0]["description"]

    # Mark scheduled on YT, FB & TikTok
    r_sched = client.post(
        f"/videos/{vid_id}/schedule",
        data={
            "csrf_token": csrf,
            "scheduled_youtube": "1",
            "scheduled_facebook": "1",
            "scheduled_tiktok": "1",
        },
    )
    assert r_sched.status_code == 302

    with get_connection(cfg.db_path) as conn:
        final_row = conn.execute(
            "SELECT status, scheduled_youtube, scheduled_facebook, scheduled_tiktok FROM videos WHERE id = ?",
            (vid_id,),
        ).fetchone()
        assert final_row["status"] == "scheduled"
        assert final_row["scheduled_youtube"] == 1
        assert final_row["scheduled_facebook"] == 1
        assert final_row["scheduled_tiktok"] == 1


def test_revision_feedback_disregard_and_ayan_views(tmp_path: Path):
    """Test owner feedback revision queue, permanent disregard, auto-verify, and Ayan's 2-mode batch."""
    from app.fact_fetcher import import_discovered_facts

    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        create_user(conn, "yousuf", "pass1234", role="owner")
        create_user(conn, "ayan", "pass1234", role="reviewer")
        res = import_discovered_facts(
            conn,
            [
                {
                    "niche": "space",
                    "title": "What if Moon vanished?",
                    "claim_text": "Tides drop by 75% and days shorten.",
                    "key_numbers": ["75"],
                    "named_entities": ["Moon"],
                    "source_name": "NASA",
                    "source_url": "https://science.nasa.gov/",
                },
                {
                    "niche": "football",
                    "title": "Why back-pass rule happened",
                    "claim_text": "In 1992 FIFA banned keepers picking up back-passes.",
                    "key_numbers": ["1992"],
                    "named_entities": ["FIFA"],
                    "source_name": "FIFA",
                    "source_url": "https://fifa.com/",
                },
            ],
            auto_verify=True,
        )
        assert res["inserted"] == 2
        v_cnt = conn.execute("SELECT COUNT(*) FROM facts WHERE status = 'verified'").fetchone()[0]
        assert v_cnt == 2

        batch = run_nightly_batch(
            conn, cfg, max_new_jobs=2, planner_fn=_fake_planner,
            voice_fn=_fake_voice, sound_fn=_fake_sound, render_fn=_fake_render,
        )
        v1, v2 = batch["created_jobs"]

    app = create_app(cfg)
    client = app.test_client()

    # Login as owner (yousuf) -> send v1 for revision, disregard v2
    csrf = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post("/login", data={"csrf_token": csrf, "username": "yousuf", "password": "pass1234"})
    csrf = _extract_csrf(client.get("/").get_data(as_text=True))

    r_rev = client.post(
        f"/videos/{v1}/revise",
        data={"csrf_token": csrf, "feedback_note": "Make hook sharper"},
    )
    assert r_rev.status_code == 302

    r_dis = client.post(
        f"/videos/{v2}/disregard",
        data={"csrf_token": csrf, "reason": "Boring angle"},
    )
    assert r_dis.status_code == 302

    with get_connection(cfg.db_path) as conn:
        row1 = conn.execute("SELECT status, feedback_note FROM videos WHERE id = ?", (v1,)).fetchone()
        assert row1["status"] == "queued"
        assert row1["feedback_note"] == "Make hook sharper"

        row2 = conn.execute("SELECT status, fact_id FROM videos WHERE id = ?", (v2,)).fetchone()
        assert row2["status"] == "rejected"
        fact2 = conn.execute("SELECT status FROM facts WHERE id = ?", (row2["fact_id"],)).fetchone()
        assert fact2["status"] == "rejected"

        # Approve v1 directly so Ayan sees it
        conn.execute("UPDATE videos SET status = 'approved' WHERE id = ?", (v1,))
        conn.commit()

    # Switch to reviewer (ayan) -> verify Single Video Upload + Batch Upload modes render
    client.post("/logout", data={"csrf_token": csrf})
    csrf = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post("/login", data={"csrf_token": csrf, "username": "ayan", "password": "pass1234"})
    ayan_html = client.get("/").get_data(as_text=True)
    assert "SINGLE VIDEO UPLOAD" in ayan_html
    assert "BATCH UPLOAD" in ayan_html
    assert "Test Video Title" in ayan_html




