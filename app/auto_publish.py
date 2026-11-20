"""Token-driven YouTube Data API v3 & Meta Graph API auto-scheduler for AutoShorts."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.channels import get_channel

YT_TOKEN_URL = "https://oauth2.googleapis.com/token"
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
META_GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _prefix(niche: str) -> str:
    return str(get_channel(niche)["oauth_env_prefix"]).upper()


def get_oauth_status(niche: str, *, env: dict[str, str] | None = None) -> dict[str, bool]:
    """Return YouTube & Meta OAuth readiness flags for a Shorts channel."""
    source = env if env is not None else os.environ
    pref = _prefix(niche)
    yt = bool(
        source.get("YT_CLIENT_ID")
        and source.get("YT_CLIENT_SECRET")
        and source.get(f"YT_REFRESH_TOKEN_{pref}")
    )
    fb = bool(
        source.get(f"FB_PAGE_ID_{pref}")
        and source.get(f"FB_PAGE_TOKEN_{pref}")
    )
    return {"youtube": yt, "facebook": fb, "oauth_ready": yt or fb}


def compute_next_slot_iso(niche: str, slot_index: int = 0) -> str:
    """Compute the next UTC publish slot (2 reels/day: 14:00 & 20:00 UTC)."""
    base_day = datetime.now(timezone.utc).date() + timedelta(days=1 + (slot_index // 2))
    hour = 14 if (slot_index % 2 == 0) else 20
    offset_min = (abs(hash(niche)) % 4) * 5
    dt = datetime(base_day.year, base_day.month, base_day.day, hour, offset_min, tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _refresh_yt_token(prefix: str) -> str:
    body = urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ[f"YT_REFRESH_TOKEN_{prefix}"],
        "grant_type": "refresh_token",
    }).encode("utf-8")
    req = Request(
        YT_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(req, timeout=30) as resp:
        return str(json.loads(resp.read().decode("utf-8"))["access_token"])


def _schedule_yt_short(video_path: Path, title: str, description: str, tags: list[str], publish_at: str, prefix: str) -> dict[str, Any]:
    meta = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:20],
            "categoryId": "27",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at,
            "selfDeclaredMadeForKids": False,
        },
    }
    token = _refresh_yt_token(prefix)
    init_req = Request(
        YT_UPLOAD_URL,
        data=json.dumps(meta).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(video_path.stat().st_size),
        },
        method="POST",
    )
    with urlopen(init_req, timeout=60) as resp:
        loc = resp.headers.get("Location")
    if not loc:
        raise RuntimeError("YouTube upload session did not return a Location header.")
    put_req = Request(loc, data=video_path.read_bytes(), headers={"Content-Type": "video/mp4"}, method="PUT")
    with urlopen(put_req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {"ok": True, "video_id": data.get("id"), "publish_at": publish_at}


def _schedule_fb_reel(title: str, description: str, publish_at: str, prefix: str) -> dict[str, Any]:
    page_id = os.environ[f"FB_PAGE_ID_{prefix}"]
    token = os.environ[f"FB_PAGE_TOKEN_{prefix}"]
    ts = int(datetime.fromisoformat(publish_at.replace("Z", "+00:00")).timestamp())
    endpoint = f"{META_GRAPH_BASE}/{page_id}/video_reels"
    body = urlencode({
        "upload_phase": "start",
        "title": title[:250],
        "description": description[:2000],
        "published": "false",
        "scheduled_publish_time": ts,
        "access_token": token,
    }).encode("utf-8")
    req = Request(endpoint, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {"ok": True, "video_id": data.get("video_id") or data.get("id"), "publish_at": publish_at}


def auto_schedule_video(
    conn: sqlite3.Connection,
    video_id: int,
    *,
    platforms: tuple[str, ...] = ("youtube", "facebook"),
    publish_at: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Schedule an approved video onto configured platforms (or return structured dry-run payload)."""
    row = conn.execute(
        """
        SELECT v.*, f.title AS fact_title
        FROM videos v JOIN facts f ON f.id = v.fact_id
        WHERE v.id = ?
        """,
        (video_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")

    niche = row["niche"]
    pref = _prefix(niche)
    title = (row["title"] or row["fact_title"] or f"Short #{video_id}").strip()
    hashtags = (row["hashtags"] or "").strip()
    description = "\n\n".join(p for p in [(row["description"] or "").strip(), hashtags] if p)
    tags = [t.lstrip("#").strip() for t in hashtags.split() if t.strip()]
    slot_iso = publish_at or compute_next_slot_iso(niche, slot_index=0)
    oauth = get_oauth_status(niche)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "video_id": video_id,
            "niche": niche,
            "publish_at": slot_iso,
            "oauth": oauth,
            "results": {
                p: {"planned": True, "title": title, "publish_at": slot_iso}
                for p in platforms
            },
        }

    file_paths = json.loads(row["file_paths"] or "{}")
    mp4_path = Path(file_paths.get("mp4") or "")
    results: dict[str, Any] = {}
    yt_flag = int(row["scheduled_youtube"] or 0)
    fb_flag = int(row["scheduled_facebook"] or 0)

    for plat in platforms:
        if plat == "youtube":
            if not oauth["youtube"]:
                results["youtube"] = {"ok": False, "error": f"Missing YT OAuth env vars for {pref}"}
                continue
            if not mp4_path.exists():
                results["youtube"] = {"ok": False, "error": f"MP4 missing: {mp4_path}"}
                continue
            try:
                results["youtube"] = _schedule_yt_short(mp4_path, title, description, tags, slot_iso, pref)
                yt_flag = 1
            except (HTTPError, URLError, RuntimeError, OSError) as exc:
                results["youtube"] = {"ok": False, "error": str(exc)}
        elif plat == "facebook":
            if not oauth["facebook"]:
                results["facebook"] = {"ok": False, "error": f"Missing FB OAuth env vars for {pref}"}
                continue
            try:
                results["facebook"] = _schedule_fb_reel(title, description, slot_iso, pref)
                fb_flag = 1
            except (HTTPError, URLError, RuntimeError, OSError) as exc:
                results["facebook"] = {"ok": False, "error": str(exc)}

    new_status = "scheduled" if (yt_flag and fb_flag and row["scheduled_tiktok"]) else row["status"]
    conn.execute(
        """
        UPDATE videos
        SET scheduled_youtube = ?, scheduled_facebook = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (yt_flag, fb_flag, new_status, datetime.now(timezone.utc).isoformat(), video_id),
    )
    conn.commit()
    return {
        "ok": any(r.get("ok") for r in results.values()),
        "dry_run": False,
        "video_id": video_id,
        "niche": niche,
        "publish_at": slot_iso,
        "oauth": oauth,
        "results": results,
    }
