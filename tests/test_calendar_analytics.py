"""Tests for Posting Calendar tab, YT/FB ID tracking, and live analytics sync."""

import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import patch

from app.auto_publish import refresh_live_analytics, sync_past_post_ids
from app.config import Settings
from app.db import get_connection, init_db
from app.web import create_app


class _FakeResp:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _seed_video(db_path, *, title: str, publish_at: str, yt_id: str | None = None, fb_id: str | None = None):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO facts (niche, title, claim_text, source_name, source_url, status, created_at)
            VALUES ('space', ?, 'Fact body', 'NASA', 'https://nasa.gov', 'used', ?)
            """,
            (title, now),
        )
        fid = cur.lastrowid
        vcur = conn.execute(
            """
            INSERT INTO videos (
                fact_id, niche, story_format, lead_layout, title, status,
                scheduled_youtube, scheduled_facebook, scheduled_publish_at,
                yt_video_id, fb_video_id, created_at, updated_at
            ) VALUES (?, 'space', 'deep_dive', 'split', ?, 'scheduled', 1, 1, ?, ?, ?, ?, ?)
            """,
            (fid, title, publish_at, yt_id, fb_id, now, now),
        )
        conn.commit()
        return int(vcur.lastrowid)


def test_calendar_and_analytics_routes(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    past_iso = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    future_iso = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    _seed_video(db_path, title="Black Hole Time Warp", publish_at=past_iso, yt_id="yt123", fb_id="fb456")
    _seed_video(db_path, title="Neutron Star Density", publish_at=future_iso)

    cfg = Settings(db_path=db_path, output_dir=tmp_path / "out")
    app = create_app(cfg)
    app.config["TESTING"] = True
    client = app.test_client()

    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "admin"
        sess["role"] = "owner"

    r_cal = client.get("/calendar")
    assert r_cal.status_code == 200
    html = r_cal.get_data(as_text=True)
    assert "Black Hole Time Warp" in html
    assert "Neutron Star Density" in html
    assert "POSTED / LIVE" in html
    assert "SCHEDULED" in html
    assert "CANADA (EST/EDT)" in html
    assert "PST (LA)" in html
    assert "CALENDAR GRID" in html
    assert "https://www.youtube.com/shorts/yt123" in html

    r_ana = client.get("/analytics")
    assert r_ana.status_code == 200
    a_html = r_ana.get_data(as_text=True)
    assert "REFRESH LIVE VIEWS" in a_html
    assert "SYNC PAST POSTS" in a_html
    assert "ALL PLATFORMS" in a_html
    assert "YOUTUBE" in a_html
    assert "FACEBOOK" in a_html
    assert "ORBX" in a_html
    assert "SNARK." in a_html
    assert "Black Hole Time Warp" in a_html
    assert "Neutron Star Density" not in a_html
    assert "ENTER METRICS" not in a_html
    assert "BY STORY FORMAT" not in a_html

    # Verify /calendar/retry-fb/<id> route does not 500 even when MP4/OAuth missing
    with client.session_transaction() as sess:
        sess["csrf_token"] = "tok123"
    r_retry = client.post("/calendar/retry-fb/2", data={"csrf_token": "tok123"}, follow_redirects=True)
    assert r_retry.status_code == 200

    # Verify crash-proof JSON /api/videos/<id>/auto-schedule endpoint & dashboard buttons
    r_api_sched = client.post("/api/videos/1/auto-schedule", headers={"X-CSRFToken": "tok123"})
    assert r_api_sched.status_code == 200
    assert r_api_sched.get_json()["already_scheduled"] is True

    r_dash = client.get("/?status=pending_review")
    assert r_dash.status_code == 200


def test_refresh_live_analytics_and_sync_past_ids(tmp_path, monkeypatch):
    db_path = tmp_path / "sync.db"
    init_db(db_path)
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    vid1 = _seed_video(db_path, title="Europa Ice Ocean", publish_at=past_iso)

    monkeypatch.setenv("YT_CLIENT_ID_SPACE", "cid")
    monkeypatch.setenv("YT_CLIENT_SECRET_SPACE", "csec")
    monkeypatch.setenv("YT_REFRESH_TOKEN_SPACE", "rtok")
    monkeypatch.setenv("FB_PAGE_ID_SPACE", "page1")
    monkeypatch.setenv("FB_PAGE_TOKEN_SPACE", "fbtok")

    def fake_urlopen(req, timeout=30):
        url = req.full_url
        if "oauth2.googleapis.com/token" in url:
            return _FakeResp({"access_token": "tok"})
        if "youtube/v3/channels" in url:
            return _FakeResp({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if "youtube/v3/playlistItems" in url:
            return _FakeResp({"items": [{"snippet": {"title": "Europa Ice Ocean!", "resourceId": {"videoId": "yt999"}}}]})
        if "video_reels" in url:
            return _FakeResp({"data": [{"id": "fb888", "description": "Europa Ice Ocean\n\nMore info"}]})
        if "youtube/v3/videos" in url:
            return _FakeResp({"items": [{"id": "yt999", "statistics": {"viewCount": "1420", "likeCount": "85"}}]})
        if "graph.facebook.com" in url and "fb888" in url:
            return _FakeResp({"views": 3100, "likes": {"summary": {"total_count": 120}}})
        raise AssertionError(f"Unexpected URL: {url}")

    with patch("app.auto_publish.urlopen", side_effect=fake_urlopen):
        with get_connection(db_path) as conn:
            sync_res = sync_past_post_ids(conn, niche="space")
            assert sync_res["matched_yt"] == 1
            assert sync_res["matched_fb"] == 1

            ref_res = refresh_live_analytics(conn, niche="space")
            assert ref_res["updated_yt"] == 1
            assert ref_res["updated_fb"] == 1

            row = conn.execute(
                "SELECT yt_video_id, fb_video_id, yt_views, yt_likes, fb_views, fb_likes FROM videos WHERE id = ?",
                (vid1,),
            ).fetchone()
            assert row["yt_video_id"] == "yt999"
            assert row["fb_video_id"] == "fb888"
            assert row["yt_views"] == 1420
            assert row["yt_likes"] == 85
            assert row["fb_views"] == 3100
            assert row["fb_likes"] == 120
