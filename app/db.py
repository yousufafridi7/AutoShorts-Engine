"""SQLite schema, connection helper, and fact/video state transitions."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.channels import ALL_NICHES

VALID_NICHES = ALL_NICHES
_NICHE_CHECK_SQL = ", ".join(f"'{n}'" for n in VALID_NICHES)
FACT_STATUSES = ("draft", "verified", "reserved", "used", "rejected")
VIDEO_STATUSES = (
    "queued",
    "scripted",
    "voiced",
    "rendered",
    "pending_review",
    "approved",
    "downloaded",
    "scheduled",
    "quarantined",
    "failed",
    "rejected",
)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    niche TEXT NOT NULL CHECK (niche IN ('space', 'football', 'dark_anime', 'geopolitics_jh', 'sarcastic_cartoon', 'internet_drama')),
    title TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    key_numbers TEXT NOT NULL DEFAULT '[]',
    named_entities TEXT NOT NULL DEFAULT '[]',
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'verified', 'reserved', 'used', 'rejected')),
    series_key TEXT,
    part_num INTEGER,
    total_parts INTEGER,
    verified_by TEXT,
    verified_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_id INTEGER NOT NULL REFERENCES facts(id),
    niche TEXT NOT NULL CHECK (niche IN ('space', 'football', 'dark_anime', 'geopolitics_jh', 'sarcastic_cartoon', 'internet_drama')),
    story_format TEXT,
    lead_layout TEXT,
    script_json TEXT,
    personal_take TEXT,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
        'queued', 'scripted', 'voiced', 'rendered', 'pending_review',
        'approved', 'downloaded', 'scheduled', 'quarantined', 'failed', 'rejected'
    )),
    current_stage TEXT NOT NULL DEFAULT 'queued',
    error TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    file_paths TEXT NOT NULL DEFAULT '{}',
    title TEXT,
    description TEXT,
    hashtags TEXT,
    rejection_reason TEXT,
    feedback_note TEXT,
    scheduled_youtube INTEGER NOT NULL DEFAULT 0,
    scheduled_facebook INTEGER NOT NULL DEFAULT 0,
    scheduled_tiktok INTEGER NOT NULL DEFAULT 0,
    scheduled_publish_at TEXT,
    yt_video_id TEXT,
    fb_video_id TEXT,
    yt_views INTEGER,
    yt_likes INTEGER,
    fb_views INTEGER,
    fb_likes INTEGER,
    analytics_updated_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'reviewer')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id),
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'facebook')),
    views INTEGER NOT NULL DEFAULT 0,
    avg_pct_viewed REAL NOT NULL DEFAULT 0.0,
    recorded_at TEXT NOT NULL,
    UNIQUE(video_id, platform)
);

CREATE INDEX IF NOT EXISTS idx_facts_niche_status ON facts(niche, status);
CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status);
CREATE INDEX IF NOT EXISTS idx_videos_niche_created ON videos(niche, created_at);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _migrate_niche_check_constraints(conn: sqlite3.Connection) -> None:
    """Safely migrate legacy SQLite DBs to support all 6 English channels and 'quarantined' status."""
    facts_ddl_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='facts'"
    ).fetchone()
    videos_ddl_row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='videos'"
    ).fetchone()
    needs_facts = bool(facts_ddl_row and "'dark_anime'" not in (facts_ddl_row["sql"] or ""))
    videos_sql = (videos_ddl_row["sql"] or "") if videos_ddl_row else ""
    needs_videos = bool(videos_ddl_row and ("'dark_anime'" not in videos_sql or "'quarantined'" not in videos_sql))
    if not needs_facts and not needs_videos:
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.execute("BEGIN TRANSACTION;")
        if needs_facts:
            conn.execute(f"""
                CREATE TABLE facts_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    niche TEXT NOT NULL CHECK (niche IN ({_NICHE_CHECK_SQL})),
                    title TEXT NOT NULL,
                    claim_text TEXT NOT NULL,
                    key_numbers TEXT NOT NULL DEFAULT '[]',
                    named_entities TEXT NOT NULL DEFAULT '[]',
                    source_name TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'verified', 'reserved', 'used', 'rejected')),
                    series_key TEXT,
                    part_num INTEGER,
                    total_parts INTEGER,
                    verified_by TEXT,
                    verified_at TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            old_cols = [r["name"] for r in conn.execute("PRAGMA table_info(facts)").fetchall()]
            col_list = ", ".join(old_cols)
            conn.execute(f"INSERT INTO facts_new ({col_list}) SELECT {col_list} FROM facts")
            conn.execute("DROP TABLE facts")
            conn.execute("ALTER TABLE facts_new RENAME TO facts")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_facts_niche_status ON facts(niche, status)")

        if needs_videos:
            conn.execute(f"""
                CREATE TABLE videos_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fact_id INTEGER NOT NULL REFERENCES facts(id),
                    niche TEXT NOT NULL CHECK (niche IN ({_NICHE_CHECK_SQL})),
                    story_format TEXT,
                    lead_layout TEXT,
                    script_json TEXT,
                    personal_take TEXT,
                    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
                        'queued', 'scripted', 'voiced', 'rendered', 'pending_review',
                        'approved', 'downloaded', 'scheduled', 'quarantined', 'failed', 'rejected'
                    )),
                    current_stage TEXT NOT NULL DEFAULT 'queued',
                    error TEXT,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    file_paths TEXT NOT NULL DEFAULT '{{}}',
                    title TEXT,
                    description TEXT,
                    hashtags TEXT,
                    rejection_reason TEXT,
                    feedback_note TEXT,
                    scheduled_youtube INTEGER NOT NULL DEFAULT 0,
                    scheduled_facebook INTEGER NOT NULL DEFAULT 0,
                    scheduled_tiktok INTEGER NOT NULL DEFAULT 0,
                    scheduled_publish_at TEXT,
                    yt_video_id TEXT,
                    fb_video_id TEXT,
                    yt_views INTEGER,
                    yt_likes INTEGER,
                    fb_views INTEGER,
                    fb_likes INTEGER,
                    analytics_updated_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            new_cols = {r["name"] for r in conn.execute("PRAGMA table_info(videos_new)").fetchall()}
            old_cols = [
                r["name"]
                for r in conn.execute("PRAGMA table_info(videos)").fetchall()
                if r["name"] in new_cols
            ]
            col_list = ", ".join(old_cols)
            conn.execute(f"INSERT INTO videos_new ({col_list}) SELECT {col_list} FROM videos")
            conn.execute("DROP TABLE videos")
            conn.execute("ALTER TABLE videos_new RENAME TO videos")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_videos_niche_created ON videos(niche, created_at)")

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def init_db(db_path: Path) -> None:
    """Create tables and indexes if they do not exist, and run safe migrations."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(videos)").fetchall()}
        if "scheduled_tiktok" not in cols:
            conn.execute("ALTER TABLE videos ADD COLUMN scheduled_tiktok INTEGER NOT NULL DEFAULT 0")
        if "scheduled_publish_at" not in cols:
            conn.execute("ALTER TABLE videos ADD COLUMN scheduled_publish_at TEXT")
        for col_name, col_def in (
            ("yt_video_id", "TEXT"),
            ("fb_video_id", "TEXT"),
            ("yt_views", "INTEGER"),
            ("yt_likes", "INTEGER"),
            ("fb_views", "INTEGER"),
            ("fb_likes", "INTEGER"),
            ("analytics_updated_at", "TEXT"),
        ):
            if col_name not in cols:
                conn.execute(f"ALTER TABLE videos ADD COLUMN {col_name} {col_def}")
        if "feedback_note" not in cols:
            conn.execute("ALTER TABLE videos ADD COLUMN feedback_note TEXT")
        fcols = {r["name"] for r in conn.execute("PRAGMA table_info(facts)").fetchall()}
        if "series_key" not in fcols:
            conn.execute("ALTER TABLE facts ADD COLUMN series_key TEXT")
        if "part_num" not in fcols:
            conn.execute("ALTER TABLE facts ADD COLUMN part_num INTEGER")
        if "total_parts" not in fcols:
            conn.execute("ALTER TABLE facts ADD COLUMN total_parts INTEGER")
        _migrate_niche_check_constraints(conn)
        # Move already auto-posted YT+FB videos straight into POSTED ('scheduled') without waiting on TikTok
        conn.execute(
            """
            UPDATE videos
            SET status = 'scheduled'
            WHERE status IN ('approved', 'downloaded')
              AND scheduled_youtube = 1 AND scheduled_facebook = 1
            """
        )
        conn.commit()


def insert_fact(
    conn: sqlite3.Connection,
    *,
    niche: str,
    title: str,
    claim_text: str,
    key_numbers: list[Any],
    named_entities: list[str],
    source_name: str,
    source_url: str,
    status: str = "draft",
    verified_by: str | None = None,
    series_key: str | None = None,
    part_num: int | None = None,
    total_parts: int | None = None,
) -> int:
    """Insert a fact record and return its row ID."""
    if niche not in VALID_NICHES:
        raise ValueError(f"Invalid niche: {niche}")
    if status not in FACT_STATUSES:
        raise ValueError(f"Invalid fact status: {status}")

    now = _now_iso()
    verified_at = now if status == "verified" else None
    cur = conn.execute(
        """
        INSERT INTO facts (
            niche, title, claim_text, key_numbers, named_entities,
            source_name, source_url, status, series_key, part_num, total_parts,
            verified_by, verified_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            niche,
            title.strip(),
            claim_text.strip(),
            json.dumps(key_numbers),
            json.dumps(named_entities),
            source_name.strip(),
            source_url.strip(),
            status,
            series_key.strip() if series_key else None,
            int(part_num) if part_num is not None else None,
            int(total_parts) if total_parts is not None else None,
            verified_by,
            verified_at,
            now,
        ),
    )
    return int(cur.lastrowid)


def reserve_next_verified_fact(conn: sqlite3.Connection, niche: str) -> sqlite3.Row | None:
    """
    Atomically pick and reserve the next verified fact for a niche.
    For YAMI (`dark_anime`) ONLY: strictly enforces sequential multi-part recap order
    (`series_key`, `part_num` Part 1 -> Part 2 -> Part 3). All other 5 channels remain
    strictly FIFO (`ORDER BY id ASC`) with zero cross-channel bleed.
    """
    if niche == "dark_anime":
        row = conn.execute(
            """
            SELECT * FROM facts
            WHERE niche = ? AND status = 'verified'
            ORDER BY
                CASE WHEN series_key IS NOT NULL AND TRIM(series_key) != '' THEN 0 ELSE 1 END,
                series_key ASC,
                COALESCE(part_num, 9999) ASC,
                id ASC
            LIMIT 1
            """,
            (niche,),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT * FROM facts
            WHERE niche = ? AND status = 'verified'
            ORDER BY id ASC
            LIMIT 1
            """,
            (niche,),
        ).fetchone()
    if row is None:
        return None

    conn.execute(
        "UPDATE facts SET status = 'reserved' WHERE id = ? AND status = 'verified'",
        (row["id"],),
    )
    return conn.execute("SELECT * FROM facts WHERE id = ?", (row["id"],)).fetchone()


def create_video_job(conn: sqlite3.Connection, fact_id: int, niche: str) -> int:
    """Create a queued video job for a reserved fact."""
    now = _now_iso()
    cur = conn.execute(
        """
        INSERT INTO videos (fact_id, niche, status, current_stage, created_at, updated_at)
        VALUES (?, ?, 'queued', 'queued', ?, ?)
        """,
        (fact_id, niche, now, now),
    )
    return int(cur.lastrowid)


def approve_video(conn: sqlite3.Connection, video_id: int) -> None:
    """Mark video approved and mark its underlying fact as used."""
    row = conn.execute("SELECT fact_id FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")
    now = _now_iso()
    conn.execute(
        "UPDATE videos SET status = 'approved', updated_at = ? WHERE id = ?",
        (now, video_id),
    )
    conn.execute("UPDATE facts SET status = 'used' WHERE id = ?", (row["fact_id"],))


def reject_video(conn: sqlite3.Connection, video_id: int, reason: str) -> None:
    """Mark video rejected and return its underlying fact to verified."""
    row = conn.execute("SELECT fact_id FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")
    now = _now_iso()
    conn.execute(
        "UPDATE videos SET status = 'rejected', rejection_reason = ?, updated_at = ? WHERE id = ?",
        (reason.strip(), now, video_id),
    )
    conn.execute("UPDATE facts SET status = 'verified' WHERE id = ?", (row["fact_id"],))


def send_video_for_revision(conn: sqlite3.Connection, video_id: int, feedback: str) -> None:
    """Queue video for regeneration in next batch with owner's feedback message."""
    row = conn.execute("SELECT id FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")
    now = _now_iso()
    conn.execute(
        """
        UPDATE videos
        SET feedback_note = ?, status = 'queued', current_stage = 'queued',
            error = NULL, retry_count = 0, updated_at = ?
        WHERE id = ?
        """,
        (feedback.strip(), now, video_id),
    )


def disregard_video(conn: sqlite3.Connection, video_id: int, reason: str = "Disregarded by owner") -> None:
    """Permanently reject both the video and its underlying fact/idea so a fresh one is used."""
    row = conn.execute("SELECT fact_id FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")
    now = _now_iso()
    conn.execute(
        "UPDATE videos SET status = 'rejected', rejection_reason = ?, updated_at = ? WHERE id = ?",
        (reason.strip(), now, video_id),
    )
    conn.execute("UPDATE facts SET status = 'rejected' WHERE id = ?", (row["fact_id"],))


def create_user(
    conn: sqlite3.Connection,
    username: str,
    password: str,
    role: str = "reviewer",
) -> int:
    """Create a dashboard user with a hashed password."""
    from werkzeug.security import generate_password_hash

    if role not in ("owner", "reviewer"):
        raise ValueError(f"Invalid role: {role}")
    now = _now_iso()
    cur = conn.execute(
        """
        INSERT INTO users (username, password_hash, role, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (username.strip(), generate_password_hash(password), role, now),
    )
    return int(cur.lastrowid)


def authenticate_user(conn: sqlite3.Connection, username: str, password: str) -> sqlite3.Row | None:
    """Verify username and password; return user row or None."""
    from werkzeug.security import check_password_hash

    row = conn.execute(
        "SELECT * FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()
    if row is None:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return row


def upsert_analytics(
    conn: sqlite3.Connection,
    *,
    video_id: int,
    platform: str,
    views: int,
    avg_pct_viewed: float,
) -> None:
    """Insert or update analytics metrics for a video on youtube or facebook."""
    if platform not in ("youtube", "facebook"):
        raise ValueError(f"Invalid platform: {platform}")
    if views < 0:
        raise ValueError("views cannot be negative")
    if avg_pct_viewed < 0:
        raise ValueError("avg_pct_viewed cannot be negative")

    now = _now_iso()
    conn.execute(
        """
        INSERT INTO analytics (video_id, platform, views, avg_pct_viewed, recorded_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(video_id, platform) DO UPDATE SET
            views = excluded.views,
            avg_pct_viewed = excluded.avg_pct_viewed,
            recorded_at = excluded.recorded_at
        """,
        (video_id, platform, int(views), float(avg_pct_viewed), now),
    )


def get_analytics_comparison(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """Compare average views and avg % viewed grouped by story_format and lead_layout."""
    by_format = [
        dict(r)
        for r in conn.execute(
            """
            SELECT COALESCE(v.story_format, 'unknown') AS key,
                   COUNT(a.id) AS entries,
                   ROUND(AVG(a.views), 1) AS avg_views,
                   ROUND(AVG(a.avg_pct_viewed), 1) AS avg_pct_viewed
            FROM analytics a
            JOIN videos v ON v.id = a.video_id
            GROUP BY v.story_format
            ORDER BY avg_views DESC
            """
        ).fetchall()
    ]
    by_layout = [
        dict(r)
        for r in conn.execute(
            """
            SELECT COALESCE(v.lead_layout, 'unknown') AS key,
                   COUNT(a.id) AS entries,
                   ROUND(AVG(a.views), 1) AS avg_views,
                   ROUND(AVG(a.avg_pct_viewed), 1) AS avg_pct_viewed
            FROM analytics a
            JOIN videos v ON v.id = a.video_id
            GROUP BY v.lead_layout
            ORDER BY avg_views DESC
            """
        ).fetchall()
    ]
    return {"by_format": by_format, "by_layout": by_layout}


