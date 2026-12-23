"""Token-driven YouTube Data API v3 & Meta Graph API auto-scheduler for AutoShorts."""

from __future__ import annotations

import json
import os
import re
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


# 2:00 PM & 8:00 PM Canadian Eastern Time (EST / Toronto) -> 19:00 UTC & 01:00 UTC
DAILY_SLOTS_UTC: tuple[int, int] = (1, 19)
NICHE_MINUTE_OFFSET: dict[str, int] = {
    "space": 0,
    "football": 5,
    "geopolitics_jh": 10,
    "internet_drama": 15,
    "dark_anime": 20,
    "sarcastic_cartoon": 25,
}
MIN_FUTURE_BUFFER_MIN = 30

_URL_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|\b(?:[a-zA-Z0-9-]+\.)+(?:com|org|net|gov|edu|io|co|tv|uk|ca|jp|info|news)(?:/\S*)?\b)",
    re.IGNORECASE,
)


def strip_description_links(text: str) -> str:
    """Remove all URLs/links/bare domains so YouTube never blocks Shorts descriptions."""
    cleaned = _URL_RE.sub("", text or "")
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\bSource\s*:\s*(?=$|\n|#)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    lines = [ln.strip().rstrip(".,;:-") if ln.strip().endswith((" :", ":")) else ln.strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def compute_next_slot_iso(niche: str, slot_index: int = 0) -> str:
    """Compute a deterministic UTC publish slot (2 reels/day: 2 PM & 8 PM EST = 19:00 & 01:00 UTC)."""
    base_day = datetime.now(timezone.utc).date() + timedelta(days=1 + (slot_index // len(DAILY_SLOTS_UTC)))
    hour = DAILY_SLOTS_UTC[slot_index % len(DAILY_SLOTS_UTC)]
    offset_min = NICHE_MINUTE_OFFSET.get(niche, 0)
    dt = datetime(base_day.year, base_day.month, base_day.day, hour, offset_min, tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def find_next_available_slot_iso(
    conn: sqlite3.Connection,
    niche: str,
    *,
    now_utc: datetime | None = None,
) -> str:
    """
    Pick the earliest open slot out of this channel's 2 daily Canadian Eastern Time slots
    (19:00 & 01:00 UTC = 2:00 PM & 8:00 PM EST / 12:00 AM & 6:00 AM PKT).
    Automatically skips passed slots (with 30-min safety buffer) and rolls to the next day
    when today's 2 slots are already booked.
    """
    now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    earliest = now + timedelta(minutes=MIN_FUTURE_BUFFER_MIN)
    offset_min = NICHE_MINUTE_OFFSET.get(niche, 0)

    occupied: set[tuple[Any, int]] = set()
    legacy_untracked = 0
    rows = conn.execute(
        """
        SELECT scheduled_publish_at, updated_at
        FROM videos
        WHERE niche = ? AND (scheduled_youtube = 1 OR scheduled_facebook = 1)
        """,
        (niche,),
    ).fetchall()
    cutoff = now - timedelta(days=14)
    for r in rows:
        raw_ts = (r["scheduled_publish_at"] or "").strip() if "scheduled_publish_at" in r.keys() else ""
        if raw_ts:
            try:
                dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).astimezone(timezone.utc)
                occupied.add((dt.date(), dt.hour))
                continue
            except ValueError:
                pass
        raw_upd = (r["updated_at"] or "").strip()
        if raw_upd:
            try:
                udt = datetime.fromisoformat(raw_upd.replace("Z", "+00:00")).astimezone(timezone.utc)
                if udt >= cutoff:
                    legacy_untracked += 1
            except ValueError:
                pass

    skipped_legacy = 0
    for day_offset in range(0, 366):
        day = now.date() + timedelta(days=day_offset)
        for hour in DAILY_SLOTS_UTC:
            cand = datetime(day.year, day.month, day.day, hour, offset_min, tzinfo=timezone.utc)
            if cand < earliest:
                continue
            if (day, hour) in occupied:
                continue
            if skipped_legacy < legacy_untracked:
                skipped_legacy += 1
                continue
            return cand.strftime("%Y-%m-%dT%H:%M:%SZ")
    return compute_next_slot_iso(niche, slot_index=0)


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
    clean_desc = strip_description_links(description)
    meta = {
        "snippet": {
            "title": title[:100],
            "description": clean_desc[:4900],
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


def _schedule_fb_reel(
    video_path: Path,
    title: str,
    description: str,
    publish_at: str,
    prefix: str,
) -> dict[str, Any]:
    """Upload and schedule a Facebook Reel using Meta's official 3-phase Reels API."""
    page_id = os.environ[f"FB_PAGE_ID_{prefix}"]
    token = os.environ[f"FB_PAGE_TOKEN_{prefix}"]
    ts = int(datetime.fromisoformat(publish_at.replace("Z", "+00:00")).timestamp())
    endpoint = f"{META_GRAPH_BASE}/{page_id}/video_reels"

    # Phase 1: Initialize upload session
    start_body = urlencode({"upload_phase": "start", "access_token": token}).encode("utf-8")
    start_req = Request(
        endpoint,
        data=start_body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(start_req, timeout=60) as resp:
        start_data = json.loads(resp.read().decode("utf-8"))
    video_id = str(start_data.get("video_id") or "").strip()
    upload_url = str(start_data.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{video_id}").strip()
    if not video_id:
        raise RuntimeError(f"Facebook Reels start phase did not return video_id: {start_data}")

    # Phase 2: Binary upload
    raw = video_path.read_bytes()
    upload_req = Request(
        upload_url,
        data=raw,
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(len(raw)),
            "Content-Type": "application/octet-stream",
        },
        method="POST",
    )
    with urlopen(upload_req, timeout=300) as resp:
        resp.read()

    # Phase 3: Finish & schedule
    caption = "\n\n".join(p for p in [title.strip(), description.strip()] if p)[:2000]
    finish_body = urlencode({
        "upload_phase": "finish",
        "video_id": video_id,
        "video_state": "SCHEDULED",
        "scheduled_publish_time": ts,
        "description": caption,
        "access_token": token,
    }).encode("utf-8")
    finish_req = Request(
        endpoint,
        data=finish_body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(finish_req, timeout=60) as resp:
        finish_data = json.loads(resp.read().decode("utf-8"))
    if finish_data.get("success") is False:
        raise RuntimeError(f"Facebook Reels finish phase failed: {finish_data}")
    return {"ok": True, "video_id": video_id, "publish_at": publish_at}


def _format_http_error(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        try:
            body = exc.read().decode("utf-8", errors="ignore").strip()[:300]
            if body:
                return f"HTTP {exc.code}: {body}"
        except Exception:
            pass
    return str(exc)


def auto_schedule_video(
    conn: sqlite3.Connection,
    video_id: int,
    *,
    platforms: tuple[str, ...] = ("youtube", "facebook"),
    publish_at: str | None = None,
    mp4_override: Path | None = None,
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
    clean_body = strip_description_links(row["description"] or "")
    description = "\n\n".join(p for p in [clean_body, hashtags] if p)
    tags = [t.lstrip("#").strip() for t in hashtags.split() if t.strip()]
    if publish_at:
        slot_iso = publish_at
    else:
        slot_iso = find_next_available_slot_iso(conn, niche)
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
    mp4_path = mp4_override if (mp4_override and mp4_override.exists()) else Path(file_paths.get("mp4") or "")
    results: dict[str, Any] = {}
    yt_flag = int(row["scheduled_youtube"] or 0)
    fb_flag = int(row["scheduled_facebook"] or 0)

    for plat in platforms:
        if plat == "youtube":
            if yt_flag:
                results["youtube"] = {"ok": True, "already_posted": True}
                continue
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
                results["youtube"] = {"ok": False, "error": _format_http_error(exc)}
        elif plat == "facebook":
            if fb_flag:
                results["facebook"] = {"ok": True, "already_posted": True}
                continue
            if not oauth["facebook"]:
                results["facebook"] = {"ok": False, "error": f"Missing FB OAuth env vars for {pref}"}
                continue
            if not mp4_path.exists():
                results["facebook"] = {"ok": False, "error": f"MP4 missing: {mp4_path}"}
                continue
            try:
                results["facebook"] = _schedule_fb_reel(mp4_path, title, description, slot_iso, pref)
                fb_flag = 1
            except (HTTPError, URLError, RuntimeError, OSError) as exc:
                results["facebook"] = {"ok": False, "error": _format_http_error(exc)}

    all_configured_posted = (
        (yt_flag or not oauth["youtube"])
        and (fb_flag or not oauth["facebook"])
        and bool(yt_flag or fb_flag)
    )
    new_status = "scheduled" if all_configured_posted else row["status"]
    saved_slot = slot_iso if (yt_flag or fb_flag) else (row["scheduled_publish_at"] if "scheduled_publish_at" in row.keys() else None)
    conn.execute(
        """
        UPDATE videos
        SET scheduled_youtube = ?, scheduled_facebook = ?, scheduled_publish_at = ?,
            status = ?, updated_at = ?
        WHERE id = ?
        """,
        (yt_flag, fb_flag, saved_slot, new_status, datetime.now(timezone.utc).isoformat(), video_id),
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
