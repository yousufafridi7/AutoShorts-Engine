"""Phase 8: Analytics — upsert, comparison queries, dashboard routes, CSV import."""

import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest

from app.config import Settings
from app.db import (
    create_user,
    create_video_job,
    get_analytics_comparison,
    get_connection,
    init_db,
    insert_fact,
    upsert_analytics,
)
from app.web import create_app

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    p = tmp_path / "test_p8.db"
    init_db(p)
    return p


@pytest.fixture()
def conn(db_path: Path):
    c = get_connection(db_path)
    yield c
    c.close()


def _seed_video(conn: sqlite3.Connection, niche: str, story_format: str, lead_layout: str) -> int:
    """Insert a verified fact + a video with given format/layout and return the video id."""
    fid = insert_fact(
        conn,
        niche=niche,
        title=f"Test {story_format} {lead_layout}",
        claim_text="Some claim text.",
        key_numbers=["42"],
        named_entities=["Earth"],
        source_name="Test",
        source_url="https://example.com",
        status="verified",
    )
    vid = create_video_job(conn, fid, niche)
    conn.execute(
        "UPDATE videos SET story_format = ?, lead_layout = ?, status = 'approved' WHERE id = ?",
        (story_format, lead_layout, vid),
    )
    conn.commit()
    return vid


@pytest.fixture()
def flask_client(db_path: Path):
    cfg = Settings(
        db_path=db_path,
        output_dir=db_path.parent / "output",
        secret_key="test-secret",
        flask_env="testing",
    )
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    app = create_app(cfg)
    app.config["TESTING"] = True
    with get_connection(db_path) as c:
        create_user(c, "admin", "pass123", "owner")
        c.commit()
    client = app.test_client()
    # Login
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "admin"
        sess["role"] = "owner"
        sess["csrf_token"] = "testtoken"
    return client


# ---------------------------------------------------------------------------
# Test 1: upsert_analytics insert + update + validation
# ---------------------------------------------------------------------------


def test_upsert_analytics(conn: sqlite3.Connection):
    vid = _seed_video(conn, "space", "mystery_reveal", "planet_reveal")

    # Insert
    upsert_analytics(conn, video_id=vid, platform="youtube", views=1000, avg_pct_viewed=65.5)
    conn.commit()
    row = conn.execute(
        "SELECT views, avg_pct_viewed FROM analytics WHERE video_id = ? AND platform = ?",
        (vid, "youtube"),
    ).fetchone()
    assert row["views"] == 1000
    assert row["avg_pct_viewed"] == 65.5

    # Upsert (update)
    upsert_analytics(conn, video_id=vid, platform="youtube", views=5000, avg_pct_viewed=72.3)
    conn.commit()
    row = conn.execute(
        "SELECT views, avg_pct_viewed FROM analytics WHERE video_id = ? AND platform = ?",
        (vid, "youtube"),
    ).fetchone()
    assert row["views"] == 5000
    assert row["avg_pct_viewed"] == 72.3

    # Validation: bad platform
    with pytest.raises(ValueError, match="Invalid platform"):
        upsert_analytics(conn, video_id=vid, platform="tiktok", views=10, avg_pct_viewed=50.0)

    # Validation: negative views
    with pytest.raises(ValueError, match="negative"):
        upsert_analytics(conn, video_id=vid, platform="youtube", views=-1, avg_pct_viewed=50.0)


# ---------------------------------------------------------------------------
# Test 2: get_analytics_comparison groups by format and layout
# ---------------------------------------------------------------------------


def test_analytics_comparison(conn: sqlite3.Connection):
    v1 = _seed_video(conn, "space", "mystery_reveal", "planet_reveal")
    v2 = _seed_video(conn, "space", "mystery_reveal", "scale_bar_counter")
    v3 = _seed_video(conn, "football", "top_n_countdown", "tactical_pitch_arrow")

    upsert_analytics(conn, video_id=v1, platform="youtube", views=2000, avg_pct_viewed=60.0)
    upsert_analytics(conn, video_id=v2, platform="youtube", views=4000, avg_pct_viewed=80.0)
    upsert_analytics(conn, video_id=v3, platform="facebook", views=1000, avg_pct_viewed=50.0)
    conn.commit()

    result = get_analytics_comparison(conn)
    assert "by_format" in result
    assert "by_layout" in result
    assert len(result["by_format"]) >= 2  # mystery_reveal + top_n_countdown

    # Find mystery_reveal row — should be average of v1 and v2 youtube entries
    mr = [r for r in result["by_format"] if r["key"] == "mystery_reveal"]
    assert len(mr) == 1
    assert mr[0]["entries"] == 2
    assert mr[0]["avg_views"] == 3000.0  # (2000+4000)/2

    # By layout — planet_reveal only has v1
    pr = [r for r in result["by_layout"] if r["key"] == "planet_reveal"]
    assert len(pr) == 1
    assert pr[0]["avg_views"] == 2000.0


# ---------------------------------------------------------------------------
# Test 3: Analytics page renders and manual metric add via POST
# ---------------------------------------------------------------------------


def test_analytics_page_and_add(flask_client, db_path: Path):
    # Seed a video for the metric
    with get_connection(db_path) as conn:
        vid = _seed_video(conn, "space", "mystery_reveal", "kinetic_headline")

    # GET analytics page
    resp = flask_client.get("/analytics")
    assert resp.status_code == 200
    assert b"PERFORMANCE TELEMETRY" in resp.data

    # POST add metric
    resp = flask_client.post(
        "/analytics/add",
        data={
            "csrf_token": "testtoken",
            "video_id": str(vid),
            "platform": "youtube",
            "views": "3500",
            "avg_pct_viewed": "71.2",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Analytics metric saved" in resp.data

    # Verify in DB
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT views FROM analytics WHERE video_id = ? AND platform = 'youtube'",
            (vid,),
        ).fetchone()
        assert row["views"] == 3500


# ---------------------------------------------------------------------------
# Test 4: Analytics CSV import
# ---------------------------------------------------------------------------


def test_analytics_csv_import(flask_client, db_path: Path):
    # Seed two videos
    with get_connection(db_path) as conn:
        v1 = _seed_video(conn, "space", "scale_comparison", "scale_bar_counter")
        v2 = _seed_video(conn, "football", "top_n_countdown", "ranked_list")

    # Build CSV in memory
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["video_id", "platform", "views", "avg_pct_viewed"])
    writer.writerow([v1, "youtube", 8000, 68.5])
    writer.writerow([v2, "facebook", 1200, 55.0])
    csv_bytes = csv_buf.getvalue().encode("utf-8")

    resp = flask_client.post(
        "/analytics/import-csv",
        data={
            "csrf_token": "testtoken",
            "csv_file": (io.BytesIO(csv_bytes), "metrics.csv"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Imported 2 analytics rows" in resp.data

    # Verify
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT views FROM analytics WHERE video_id = ? AND platform = 'youtube'",
            (v1,),
        ).fetchone()
        assert row["views"] == 8000
        row2 = conn.execute(
            "SELECT views FROM analytics WHERE video_id = ? AND platform = 'facebook'",
            (v2,),
        ).fetchone()
        assert row2["views"] == 1200

