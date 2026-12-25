"""Phase 5: Flask Review Dashboard with auth, CSRF, rate-limiting, and weekly export."""

import csv
import functools
import io
import json
import os
import secrets
import threading
import time
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from app.auto_publish import (
    auto_schedule_video,
    format_slot_display,
    get_oauth_status,
    get_schedule_tz,
    refresh_live_analytics,
    sync_past_post_ids,
)
from app.channels import CHANNELS
from app.cloud_sync import (
    ensure_video_local,
    is_cloud_sync_enabled,
    is_render_workflow_failing,
    is_render_workflow_running,
    list_release_assets,
    sync_db_down,
    sync_db_if_stale,
    sync_db_up,
    trigger_github_render_workflow,
)
from app.config import Settings, get_settings
from app.db import (
    VALID_NICHES,
    approve_video,
    authenticate_user,
    disregard_video,
    get_analytics_comparison,
    get_connection,
    init_db,
    insert_fact,
    reject_video,
    send_video_for_revision,
    upsert_analytics,
)
from app.fact_fetcher import (
    fetch_football_wiki_facts,
    fetch_nasa_apod_facts,
    fetch_space_wiki_facts,
    generate_viral_ideas,
    import_discovered_facts,
)
from app.importer import import_facts_csv
from app.worker import (
    TARGET_UNSCHEDULED_STOCK,
    count_unscheduled_stock,
    rerender_with_personal_take,
    run_nightly_batch,
)

DAILY_POST_RATE = sum(int(c.get("daily_quota", 2)) for c in CHANNELS.values())  # 12 across 6 channels
LOW_FACT_THRESHOLD = 14
LOGIN_WINDOW_SEC = 300
LOGIN_MAX_ATTEMPTS = 8


def _build_schedule_view_data(
    conn,
    *,
    niche_filter: str = "all",
    state_filter: str = "all",
) -> dict[str, Any]:
    """Build calendar-grouped slots and analytics totals for scheduled/posted videos."""
    sql = """
        SELECT id, niche, title, status, scheduled_youtube, scheduled_facebook,
               scheduled_publish_at, yt_video_id, fb_video_id,
               yt_views, yt_likes, fb_views, fb_likes, analytics_updated_at, updated_at
        FROM videos
        WHERE scheduled_youtube = 1 OR scheduled_facebook = 1 OR status = 'scheduled'
    """
    params: list[Any] = []
    if niche_filter and niche_filter != "all":
        sql += " AND niche = ?"
        params.append(niche_filter)
    sql += " ORDER BY COALESCE(scheduled_publish_at, updated_at) DESC, id DESC"
    rows = conn.execute(sql, params).fetchall()

    tz = get_schedule_tz()
    tz_label = datetime.now(tz).tzname() or "LOCAL"
    now_utc = datetime.now(timezone.utc)

    items: list[dict[str, Any]] = []
    calendar_days: dict[str, dict[str, Any]] = {}
    total_posted = 0
    total_scheduled = 0
    total_yt_views = 0
    total_fb_views = 0
    total_yt_likes = 0
    total_fb_likes = 0

    for r in rows:
        raw_ts = (r["scheduled_publish_at"] or "").strip() or (r["updated_at"] or "").strip()
        is_posted = True
        date_key = "UNSCHEDULED"
        date_label = "UNSCHEDULED"
        time_label = "—"
        slot_hour = -1
        publish_iso = ""
        if raw_ts:
            try:
                dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                publish_iso = dt.isoformat()
                is_posted = dt <= now_utc
                local_dt = dt.astimezone(tz)
                date_key = local_dt.date().isoformat()
                date_label = local_dt.strftime("%a, %b %d, %Y")
                time_label = local_dt.strftime("%I:%M %p").lstrip("0") + f" {tz_label}"
                slot_hour = local_dt.hour
            except ValueError:
                pass

        if is_posted:
            total_posted += 1
        else:
            total_scheduled += 1

        if state_filter == "posted" and not is_posted:
            continue
        if state_filter == "scheduled" and is_posted:
            continue

        yt_v = int(r["yt_views"] or 0) if r["yt_views"] is not None else None
        fb_v = int(r["fb_views"] or 0) if r["fb_views"] is not None else None
        yt_l = int(r["yt_likes"] or 0) if r["yt_likes"] is not None else None
        fb_l = int(r["fb_likes"] or 0) if r["fb_likes"] is not None else None
        total_yt_views += yt_v or 0
        total_fb_views += fb_v or 0
        total_yt_likes += yt_l or 0
        total_fb_likes += fb_l or 0

        ch = CHANNELS.get(r["niche"], {})
        yt_id = (r["yt_video_id"] or "").strip()
        fb_id = (r["fb_video_id"] or "").strip()
        entry = {
            "id": r["id"],
            "niche": r["niche"],
            "brand": ch.get("label", r["niche"].upper()),
            "title": (r["title"] or f"Video #{r['id']}").strip(),
            "is_posted": is_posted,
            "state_label": "POSTED / LIVE" if is_posted else "SCHEDULED",
            "date_key": date_key,
            "date_label": date_label,
            "time_label": time_label,
            "publish_iso": publish_iso,
            "slot_hour": slot_hour,
            "scheduled_youtube": bool(r["scheduled_youtube"]),
            "scheduled_facebook": bool(r["scheduled_facebook"]),
            "yt_video_id": yt_id,
            "fb_video_id": fb_id,
            "yt_url": f"https://www.youtube.com/shorts/{yt_id}" if yt_id else "",
            "fb_url": f"https://www.facebook.com/reel/{fb_id}" if fb_id else "",
            "yt_views": yt_v,
            "yt_likes": yt_l,
            "fb_views": fb_v,
            "fb_likes": fb_l,
            "analytics_updated_at": r["analytics_updated_at"],
        }
        items.append(entry)
        day_bucket = calendar_days.setdefault(
            date_key,
            {"date_key": date_key, "date_label": date_label, "entries": []},
        )
        day_bucket["entries"].append(entry)

    sorted_days = sorted(calendar_days.values(), key=lambda d: d["date_key"], reverse=True)
    for d in sorted_days:
        d["entries"].sort(key=lambda e: (e["slot_hour"], e["brand"]))

    return {
        "items": items,
        "calendar_days": sorted_days,
        "tz_label": tz_label,
        "summary": {
            "total_posted": total_posted,
            "total_scheduled": total_scheduled,
            "total_yt_views": total_yt_views,
            "total_fb_views": total_fb_views,
            "total_yt_likes": total_yt_likes,
            "total_fb_likes": total_fb_likes,
        },
    }


def _safe_title_filename(title: str | None, video_id: int, used_names: set[str] | None = None) -> str:
    """Build a clean, OS-safe MP4 filename from the video's title."""
    import re

    raw = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", (title or "").strip())
    raw = re.sub(r"\s+", " ", raw).strip(" .")
    if not raw:
        raw = f"video_{video_id}"
    if len(raw) > 75:
        raw = raw[:75].rstrip(" .")
    candidate = f"{raw}.mp4"
    if used_names is not None:
        if candidate.lower() in used_names:
            candidate = f"{raw} (#{video_id}).mp4"
        used_names.add(candidate.lower())
    return candidate


def create_app(settings: Settings | None = None) -> Flask:
    """Create and configure the Flask application."""
    cfg = settings or get_settings()
    if is_cloud_sync_enabled() and not cfg.db_path.exists():
        sync_db_down(cfg.db_path)
    init_db(cfg.db_path)

    def _sync_up() -> None:
        if is_cloud_sync_enabled():
            sync_db_up(cfg.db_path)

    flask_app = Flask(__name__, template_folder="templates")
    flask_app.config["SECRET_KEY"] = cfg.secret_key
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if cfg.flask_env == "production":
        flask_app.config["SESSION_COOKIE_SECURE"] = True

    login_attempts: dict[str, list[float]] = defaultdict(list)
    auto_schedule_lock = threading.Lock()

    def _get_csrf_token() -> str:
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    @flask_app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {
            "csrf_token": _get_csrf_token,
            "current_user": session.get("username"),
            "current_role": session.get("role"),
        }

    @flask_app.before_request
    def check_csrf() -> None:
        if request.method in ("POST", "PUT", "DELETE"):
            expected = session.get("csrf_token")
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            if not expected or not submitted or not secrets.compare_digest(expected, submitted):
                abort(400, description="Invalid or missing CSRF token")

    def login_required(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapper

    def owner_required(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if session.get("role") != "owner":
                abort(403, description="Owner role required")
            return fn(*args, **kwargs)
        return wrapper

    # -----------------------------------------------------------------------
    # Health & Auth
    # -----------------------------------------------------------------------

    _last_auto_chain = [0.0]
    DAILY_AUTO_RENDER_CAP = 36  # 3 parallel batches/day x 12 videos (auto-builds 84 buffer in ~3-4 days)
    AUTO_REFILL_TRIGGER_GAP = 12  # Trigger replacement batch once 1 full day's batch is posted (<= 72)

    @flask_app.get("/health")
    def health():
        sync_db_if_stale(cfg.db_path)
        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with get_connection(cfg.db_path) as conn:
            fact_count = conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0]
            video_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
            backlog = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE status IN ('queued', 'scripted', 'voiced')"
            ).fetchone()[0]
            unscheduled_stock = count_unscheduled_stock(conn)
            rendered_today = conn.execute(
                """
                SELECT COUNT(*) FROM videos
                WHERE status IN ('pending_review', 'approved', 'downloaded', 'scheduled')
                  AND created_at >= ?
                """,
                (today_prefix,),
            ).fetchone()[0]
        needs_refill = unscheduled_stock <= (TARGET_UNSCHEDULED_STOCK - AUTO_REFILL_TRIGGER_GAP)
        cooldown_sec = 180 if backlog > 0 else 1800
        if (
            is_cloud_sync_enabled()
            and (backlog > 0 or needs_refill)
            and rendered_today < DAILY_AUTO_RENDER_CAP
            and (time.time() - _last_auto_chain[0] >= cooldown_sec)
        ):
            _last_auto_chain[0] = time.time()
            try:
                if not is_render_workflow_running() and not is_render_workflow_failing():
                    trigger_github_render_workflow()
            except Exception:
                pass
        return jsonify({
            "status": "ok",
            "facts": fact_count,
            "videos": video_count,
            "backlog": backlog,
            "rendered_today": rendered_today,
            "unscheduled_stock": unscheduled_stock,
            "target_stock": TARGET_UNSCHEDULED_STOCK,
        })

    @flask_app.route("/login", methods=["GET", "POST"])
    def login():
        sync_db_if_stale(cfg.db_path)
        if request.method == "POST":
            ip = request.remote_addr or "unknown"
            now = time.time()
            recent = [t for t in login_attempts[ip] if now - t < LOGIN_WINDOW_SEC]
            login_attempts[ip] = recent
            if len(recent) >= LOGIN_MAX_ATTEMPTS:
                return render_template("login.html", error="Too many login attempts. Try again later."), 429

            username = request.form.get("username", "")
            password = request.form.get("password", "")
            with get_connection(cfg.db_path) as conn:
                user = authenticate_user(conn, username, password)

            if user is None:
                login_attempts[ip].append(now)
                return render_template("login.html", error="Invalid username or password."), 401

            login_attempts.pop(ip, None)
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))

        return render_template("login.html", error=None)

    @flask_app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # -----------------------------------------------------------------------
    # Dashboard
    # -----------------------------------------------------------------------

    @flask_app.get("/")
    @login_required
    def dashboard():
        sync_db_if_stale(cfg.db_path)
        default_status = "approved" if session.get("role") == "reviewer" else "pending_review"
        status_filter = request.args.get("status", default_status)
        niche_filter = request.args.get("niche", "all").strip().lower()
        if niche_filter != "all" and niche_filter not in VALID_NICHES:
            niche_filter = "all"
        with get_connection(cfg.db_path) as conn:
            # Buffer days left: approved/downloaded unscheduled videos / 4 per day
            ready_unscheduled = conn.execute(
                """
                SELECT COUNT(*) FROM videos
                WHERE status IN ('approved', 'downloaded')
                  AND (scheduled_youtube = 0 OR scheduled_facebook = 0 OR scheduled_tiktok = 0)
                """
            ).fetchone()[0]
            buffer_days = round(ready_unscheduled / float(DAILY_POST_RATE), 1)
            total_stock = count_unscheduled_stock(conn)

            # Verified unused facts count per niche
            verified_counts = {}
            low_fact_warnings = []
            for niche in VALID_NICHES:
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
                    (niche,),
                ).fetchone()[0]
                verified_counts[niche] = cnt
                if cnt < LOW_FACT_THRESHOLD:
                    low_fact_warnings.append(f"{niche.title()} has only {cnt} verified unused facts (target: {LOW_FACT_THRESHOLD}).")

            # Status counts
            counts_rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM videos GROUP BY status"
            ).fetchall()
            status_counts = {r["status"]: r["cnt"] for r in counts_rows}

            # Revision queue (videos sent back with owner feedback)
            revision_videos = conn.execute(
                """
                SELECT v.*, f.title AS fact_title, f.series_key, f.part_num
                FROM videos v JOIN facts f ON f.id = v.fact_id
                WHERE v.feedback_note IS NOT NULL AND TRIM(v.feedback_note) != ''
                  AND v.status IN ('queued', 'scripted', 'voiced', 'rendered', 'pending_review')
                ORDER BY v.updated_at DESC
                """
            ).fetchall()

            # Per-niche counts for current status tab
            niche_counts = {n: 0 for n in VALID_NICHES}
            if status_filter == "approved":
                nc_rows = conn.execute(
                    "SELECT niche, COUNT(*) AS cnt FROM videos WHERE status IN ('approved', 'downloaded') GROUP BY niche"
                ).fetchall()
            elif status_filter == "all":
                nc_rows = conn.execute(
                    "SELECT niche, COUNT(*) AS cnt FROM videos GROUP BY niche"
                ).fetchall()
            else:
                nc_rows = conn.execute(
                    "SELECT niche, COUNT(*) AS cnt FROM videos WHERE status = ? GROUP BY niche",
                    (status_filter,),
                ).fetchall()
            for r in nc_rows:
                niche_counts[r["niche"]] = r["cnt"]
            niche_counts["all"] = sum(niche_counts[n] for n in VALID_NICHES)

            # Filtered videos (status + niche toggle)
            where_clauses = []
            params: list[Any] = []
            if status_filter == "approved":
                where_clauses.append("v.status IN ('approved', 'downloaded')")
            elif status_filter != "all":
                where_clauses.append("v.status = ?")
                params.append(status_filter)
            if niche_filter in VALID_NICHES:
                where_clauses.append("v.niche = ?")
                params.append(niche_filter)
            where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            videos = conn.execute(
                f"""
                SELECT v.*, f.title AS fact_title, f.series_key, f.part_num
                FROM videos v JOIN facts f ON f.id = v.fact_id
                {where_sql}
                ORDER BY v.id DESC LIMIT 100
                """,
                tuple(params),
            ).fetchall()

        queued_count = sum(status_counts.get(s, 0) for s in ("queued", "scripted", "voiced"))

        channel_alerts: list[str] = []
        with get_connection(cfg.db_path) as conn:
            q_rows = conn.execute(
                "SELECT niche, COUNT(*) AS cnt FROM videos WHERE status = 'quarantined' GROUP BY niche"
            ).fetchall()
            for r in q_rows:
                if int(r["cnt"]) >= 3:
                    channel_alerts.append(f"{r['niche'].upper()} has {r['cnt']} quarantined videos — check QA/API logs.")
        if total_stock > 0 and buffer_days < 2.0:
            channel_alerts.append(f"Buffer low: {buffer_days}D left (< 2.0D).")

        return render_template(
            "dashboard.html",
            buffer_days=buffer_days,
            ready_unscheduled=ready_unscheduled,
            total_stock=total_stock,
            target_stock=TARGET_UNSCHEDULED_STOCK,
            queued_count=queued_count,
            verified_counts=verified_counts,
            verified_total=sum(verified_counts.values()),
            daily_post_rate=DAILY_POST_RATE,
            low_fact_warnings=low_fact_warnings,
            channel_alerts=channel_alerts,
            status_counts=status_counts,
            status_filter=status_filter,
            niche_filter=niche_filter,
            niche_counts=niche_counts,
            revision_videos=revision_videos,
            videos=videos,
            all_niches=VALID_NICHES,
            channels_meta=CHANNELS,
        )

    @flask_app.post("/batch/run")
    @owner_required
    def trigger_batch():
        if is_cloud_sync_enabled():
            ok, msg = trigger_github_render_workflow()
            flash(msg, "success" if ok else "error")
            return redirect(url_for("dashboard"))
        with get_connection(cfg.db_path) as conn:
            res = run_nightly_batch(conn, cfg)
        flash(f"Batch queued {len(res['created_jobs'])} new job(s), processed {len(res['processed'])}.", "success")
        return redirect(url_for("dashboard"))

    @flask_app.post("/videos/<int:video_id>/retry")
    @owner_required
    def retry_video(video_id: int):
        with get_connection(cfg.db_path) as conn:
            row = conn.execute("SELECT current_stage FROM videos WHERE id = ?", (video_id,)).fetchone()
            if not row:
                abort(404)
            stage = row["current_stage"] or "queued"
            conn.execute(
                "UPDATE videos SET status = ?, retry_count = 0, error = NULL WHERE id = ?",
                (stage, video_id),
            )
            conn.commit()
        flash(f"Video #{video_id} reset to '{stage}' for retry.", "success")
        return redirect(url_for("dashboard"))

    # -----------------------------------------------------------------------
    # Video Review, Personal Take, Approve/Reject, Schedule
    # -----------------------------------------------------------------------

    def _ensure_mp4(mp4_p: Path, video_id: int, fp: dict[str, Any]) -> bool:
        aname = (fp.get("asset_name") or "").strip()
        if aname:
            return ensure_video_local(mp4_p, video_id, asset_name=aname)
        return ensure_video_local(mp4_p, video_id)

    def _resolve_mp4_path(file_paths: dict[str, Any], video_id: int) -> Path:
        """Return a safe local MP4 Path, falling back to cfg.output_dir for cross-OS paths."""
        mp4_str = str(file_paths.get("mp4") or "").strip()
        if mp4_str and not (os.name != "nt" and ("\\" in mp4_str or (len(mp4_str) > 1 and mp4_str[1] == ":"))):
            cand = Path(mp4_str).resolve()
            if cand.exists():
                return cand
        return (cfg.output_dir / f"video_{video_id}.mp4").resolve()

    @flask_app.get("/videos/<int:video_id>")
    @login_required
    def review_video(video_id: int):
        with get_connection(cfg.db_path) as conn:
            video = conn.execute(
                """
                SELECT v.*, f.title AS fact_title, f.claim_text, f.source_name, f.source_url,
                       f.key_numbers, f.named_entities
                FROM videos v JOIN facts f ON f.id = v.fact_id
                WHERE v.id = ?
                """,
                (video_id,),
            ).fetchone()
            if video is None:
                abort(404)

        script = json.loads(video["script_json"]) if video["script_json"] else {}
        file_paths = json.loads(video["file_paths"]) if video["file_paths"] else {}
        mp4_p = _resolve_mp4_path(file_paths, video_id)
        if not mp4_p.exists() and is_cloud_sync_enabled():
            mp4_p.parent.mkdir(parents=True, exist_ok=True)
            _ensure_mp4(mp4_p, video_id, file_paths)
        has_mp4 = mp4_p.exists()
        return render_template(
            "review.html",
            video=video,
            script=script,
            has_mp4=has_mp4,
        )

    @flask_app.get("/media/<int:video_id>")
    @login_required
    def serve_video_media(video_id: int):
        with get_connection(cfg.db_path) as conn:
            row = conn.execute(
                """
                SELECT v.niche, v.title, v.file_paths, f.title AS fact_title
                FROM videos v LEFT JOIN facts f ON f.id = v.fact_id
                WHERE v.id = ?
                """,
                (video_id,),
            ).fetchone()
        if not row:
            abort(404)
        file_paths = json.loads(row["file_paths"] or "{}")
        mp4_path = _resolve_mp4_path(file_paths, video_id)
        mp4_path.parent.mkdir(parents=True, exist_ok=True)
        if not mp4_path.exists() and is_cloud_sync_enabled():
            _ensure_mp4(mp4_path, video_id, file_paths)
        if not mp4_path.exists():
            abort(404)
        as_dl = request.args.get("download") == "1"
        dl_name = _safe_title_filename(row["title"] or row["fact_title"], video_id)
        return send_file(
            mp4_path,
            mimetype="video/mp4",
            as_attachment=as_dl,
            download_name=dl_name,
        )

    @flask_app.post("/videos/<int:video_id>/take")
    @login_required
    def save_personal_take(video_id: int):
        take_text = request.form.get("personal_take", "").strip()
        if not take_text:
            flash("Personal take cannot be empty.", "error")
            return redirect(url_for("review_video", video_id=video_id))

        with get_connection(cfg.db_path) as conn:
            res = rerender_with_personal_take(conn, video_id, take_text, cfg)
        if res.get("error"):
            flash(f"Re-render error: {res['error']}", "error")
        else:
            flash("Personal take saved and video re-rendered!", "success")
        return redirect(url_for("review_video", video_id=video_id))

    @flask_app.post("/videos/<int:video_id>/approve")
    @login_required
    def approve_video_route(video_id: int):
        with get_connection(cfg.db_path) as conn:
            approve_video(conn, video_id)
            conn.commit()
        _sync_up()
        flash(f"Video #{video_id} approved and moved to Ayan's Batch!", "success")
        return redirect(url_for("dashboard", status="pending_review"))

    @flask_app.post("/videos/<int:video_id>/auto-schedule")
    @login_required
    def auto_schedule_video_route(video_id: int):
        with auto_schedule_lock:
            if is_cloud_sync_enabled():
                sync_db_if_stale(cfg.db_path, ttl_sec=0)
            with get_connection(cfg.db_path) as conn:
                row = conn.execute("SELECT id, niche, status, file_paths FROM videos WHERE id = ?", (video_id,)).fetchone()
                if row is None:
                    abort(404)
                if row["status"] == "scheduled":
                    flash(f"Video #{video_id} is already in POSTED (duplicate upload blocked).", "info")
                    return redirect(url_for("review_video", video_id=video_id))
                if row["status"] == "pending_review":
                    approve_video(conn, video_id)
                    conn.commit()
                niche = row["niche"]
                oauth = get_oauth_status(niche)
                if not oauth["oauth_ready"]:
                    _sync_up()
                    pref = CHANNELS[niche]["oauth_env_prefix"]
                    flash(
                        f"Video #{video_id} approved to Ayan's Batch. Connect OAuth Tokens in Env "
                        f"(YT_REFRESH_TOKEN_{pref} / FB_PAGE_TOKEN_{pref}) to enable direct auto-scheduling.",
                        "info",
                    )
                    return redirect(url_for("review_video", video_id=video_id))
                try:
                    file_paths = json.loads(row["file_paths"] or "{}")
                    target_mp4 = _resolve_mp4_path(file_paths, video_id)
                    if not target_mp4.exists() and is_cloud_sync_enabled():
                        target_mp4.parent.mkdir(parents=True, exist_ok=True)
                        _ensure_mp4(target_mp4, video_id, file_paths)
                    res = auto_schedule_video(conn, video_id, mp4_override=target_mp4)
                except Exception as exc:
                    _sync_up()
                    flash(f"Video #{video_id} approved, but auto-schedule failed: {exc}", "error")
                    return redirect(url_for("review_video", video_id=video_id))
            _sync_up()
        plat_res = res.get("results") or {}
        summary = " | ".join(
            f"{k.upper()}: {'OK' if v.get('ok') else v.get('error', 'ERR')}"
            for k, v in plat_res.items()
        )
        if res.get("ok"):
            flash(
                f"Video #{video_id} auto-scheduled for {format_slot_display(res['publish_at'])} ({summary})",
                "success",
            )
        else:
            flash(f"Video #{video_id} approved, but auto-schedule reported errors: {summary or plat_res}", "error")
        return redirect(url_for("review_video", video_id=video_id))

    @flask_app.post("/api/videos/<int:video_id>/auto-schedule")
    @owner_required
    def api_auto_schedule_video_route(video_id: int):
        import gc

        downloaded_temp = False
        target_mp4: Path | None = None
        try:
            with auto_schedule_lock:
                if is_cloud_sync_enabled():
                    sync_db_if_stale(cfg.db_path, ttl_sec=0)
                with get_connection(cfg.db_path) as conn:
                    row = conn.execute(
                        "SELECT id, niche, status, file_paths FROM videos WHERE id = ?",
                        (video_id,),
                    ).fetchone()
                    if row is None:
                        return jsonify({"ok": False, "video_id": video_id, "error": "Video not found"}), 404
                    if row["status"] == "scheduled":
                        return jsonify({"ok": True, "video_id": video_id, "already_scheduled": True, "summary": "Already scheduled"})
                    if row["status"] == "pending_review":
                        approve_video(conn, video_id)
                        conn.commit()
                    niche = row["niche"]
                    oauth = get_oauth_status(niche)
                    if not oauth["oauth_ready"]:
                        _sync_up()
                        pref = CHANNELS[niche]["oauth_env_prefix"]
                        return jsonify({
                            "ok": False,
                            "video_id": video_id,
                            "error": f"Missing OAuth tokens for {pref}",
                        }), 400
                    file_paths = json.loads(row["file_paths"] or "{}")
                    target_mp4 = _resolve_mp4_path(file_paths, video_id)
                    if not target_mp4.exists() and is_cloud_sync_enabled():
                        target_mp4.parent.mkdir(parents=True, exist_ok=True)
                        downloaded_temp = _ensure_mp4(target_mp4, video_id, file_paths)
                    res = auto_schedule_video(conn, video_id, mp4_override=target_mp4)
                _sync_up()
            plat_res = res.get("results") or {}
            summary = " | ".join(
                f"{k.upper()}: {'OK' if v.get('ok') else v.get('error', 'ERR')}"
                for k, v in plat_res.items()
            )
            return jsonify({
                "ok": bool(res.get("ok")),
                "video_id": video_id,
                "publish_at": format_slot_display(res["publish_at"]) if res.get("publish_at") else "",
                "summary": summary,
            }), (200 if res.get("ok") else 400)
        except Exception as exc:
            return jsonify({"ok": False, "video_id": video_id, "error": str(exc)}), 500
        finally:
            if downloaded_temp and target_mp4 and target_mp4.exists():
                try:
                    target_mp4.unlink(missing_ok=True)
                except OSError:
                    pass
            gc.collect()

    @flask_app.post("/videos/batch-approve")
    @owner_required
    def batch_approve_route():
        raw_ids = request.form.getlist("video_ids")
        video_ids: list[int] = []
        for raw in raw_ids:
            try:
                video_ids.append(int(raw))
            except (TypeError, ValueError):
                continue
        if not video_ids:
            flash("Select at least one video to approve.", "error")
            return redirect(url_for("dashboard", status="pending_review"))
        approved_count = 0
        with get_connection(cfg.db_path) as conn:
            for vid in video_ids:
                try:
                    approve_video(conn, vid)
                    approved_count += 1
                except ValueError:
                    continue
            conn.commit()
        _sync_up()
        flash(f"Batch approved {approved_count} video(s) for Ayan's Batch!", "success")
        return redirect(url_for("dashboard", status="pending_review"))

    @flask_app.post("/videos/<int:video_id>/reject")
    @login_required
    def reject_video_route(video_id: int):
        reason = request.form.get("reason", "").strip() or "Rejected in review"
        with get_connection(cfg.db_path) as conn:
            reject_video(conn, video_id, reason)
            conn.commit()
        _sync_up()
        flash(f"Video #{video_id} rejected; fact returned to verified.", "info")
        return redirect(url_for("dashboard"))

    @flask_app.post("/videos/<int:video_id>/revise")
    @owner_required
    def revise_video_route(video_id: int):
        feedback = request.form.get("feedback_note", "").strip()
        if not feedback:
            flash("Please enter feedback message for revision.", "error")
            return redirect(url_for("review_video", video_id=video_id))
        with get_connection(cfg.db_path) as conn:
            send_video_for_revision(conn, video_id, feedback)
            conn.commit()
        _sync_up()
        flash(f"Video #{video_id} queued for regeneration with your feedback.", "success")
        return redirect(url_for("dashboard"))

    @flask_app.post("/videos/<int:video_id>/disregard")
    @owner_required
    def disregard_video_route(video_id: int):
        reason = request.form.get("reason", "").strip() or "Disregarded by owner"
        with get_connection(cfg.db_path) as conn:
            disregard_video(conn, video_id, reason)
            conn.commit()
        _sync_up()
        flash(f"Video #{video_id} and its idea discarded. A fresh one will be generated.", "info")
        return redirect(url_for("dashboard"))

    @flask_app.post("/videos/<int:video_id>/schedule")
    @login_required
    def mark_scheduled_route(video_id: int):
        yt = 1 if request.form.get("scheduled_youtube") == "1" else 0
        fb = 1 if request.form.get("scheduled_facebook") == "1" else 0
        tt = 1 if request.form.get("scheduled_tiktok") == "1" else 0
        with get_connection(cfg.db_path) as conn:
            row = conn.execute("SELECT status FROM videos WHERE id = ?", (video_id,)).fetchone()
            if not row:
                abort(404)
            new_status = "scheduled" if (yt and fb and tt) else row["status"]
            conn.execute(
                """
                UPDATE videos
                SET scheduled_youtube = ?, scheduled_facebook = ?, scheduled_tiktok = ?,
                    status = ?, updated_at = ?
                WHERE id = ?
                """,
                (yt, fb, tt, new_status, datetime.now(timezone.utc).isoformat(), video_id),
            )
            conn.commit()
        _sync_up()
        flash("Schedule flags updated.", "success")
        return redirect(url_for("review_video", video_id=video_id))

    @flask_app.post("/videos/<int:video_id>/post/<platform>")
    @login_required
    def mark_platform_posted_route(video_id: int, platform: str):
        col_map = {
            "youtube": "scheduled_youtube",
            "facebook": "scheduled_facebook",
            "tiktok": "scheduled_tiktok",
        }
        col = col_map.get(platform.lower())
        if not col:
            abort(400, description="Invalid platform")
        with get_connection(cfg.db_path) as conn:
            row = conn.execute(
                "SELECT status, scheduled_youtube, scheduled_facebook, scheduled_tiktok FROM videos WHERE id = ?",
                (video_id,),
            ).fetchone()
            if not row:
                abort(404)
            flags = {
                "scheduled_youtube": row["scheduled_youtube"],
                "scheduled_facebook": row["scheduled_facebook"],
                "scheduled_tiktok": row["scheduled_tiktok"],
            }
            flags[col] = 1
            all_done = bool(flags["scheduled_youtube"] and flags["scheduled_facebook"])
            new_status = "scheduled" if all_done else row["status"]
            conn.execute(
                f"UPDATE videos SET {col} = 1, status = ?, updated_at = ? WHERE id = ?",
                (new_status, datetime.now(timezone.utc).isoformat(), video_id),
            )
            conn.commit()
        _sync_up()
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify({"ok": True, "platform": platform, "status": new_status, "all_done": all_done})
        flash(f"Marked #{video_id} posted on {platform.title()}.", "success")
        return redirect(request.referrer or url_for("dashboard"))

    # -----------------------------------------------------------------------
    # Weekly ZIP + CSV Download
    # -----------------------------------------------------------------------

    @flask_app.post("/download/weekly")
    @login_required
    def download_weekly():
        if os.getenv("RENDER") and os.getenv("ALLOW_RENDER_ZIP", "").lower() != "true":
            flash("Cloud ZIP download disabled to preserve Render 5GB Hobby bandwidth. Pull from AutoShorts-Vault locally.", "error")
            return redirect(url_for("dashboard"))
        niche_param = (request.form.get("niche") or request.args.get("niche") or "all").strip().lower()
        if niche_param != "all" and niche_param not in VALID_NICHES:
            niche_param = "all"
        with get_connection(cfg.db_path) as conn:
            if niche_param in VALID_NICHES:
                rows = conn.execute(
                    """
                    SELECT v.*, f.title AS fact_title, f.source_name, f.source_url
                    FROM videos v JOIN facts f ON f.id = v.fact_id
                    WHERE v.status IN ('approved', 'downloaded') AND v.niche = ?
                    ORDER BY v.id ASC
                    """,
                    (niche_param,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT v.*, f.title AS fact_title, f.source_name, f.source_url
                    FROM videos v JOIN facts f ON f.id = v.fact_id
                    WHERE v.status IN ('approved', 'downloaded')
                    ORDER BY v.niche, v.id ASC
                    """
                ).fetchall()

            if not rows:
                flash("No approved videos ready for download (approve videos in NEEDS REVIEW first).", "info")
                return redirect(url_for("dashboard", niche=niche_param))

            import tempfile
            from concurrent.futures import ThreadPoolExecutor
            from flask import after_this_request

            # Resolve paths and fetch any missing MP4s from storage-v1 in parallel
            prepared: list[tuple[Any, Path, str]] = []
            used_names: set[str] = set()
            to_fetch: list[tuple[Path, int, dict[str, Any]]] = []
            for row in rows:
                file_paths = json.loads(row["file_paths"] or "{}")
                mp4_path = _resolve_mp4_path(file_paths, row["id"])
                mp4_path.parent.mkdir(parents=True, exist_ok=True)
                filename = _safe_title_filename(row["title"] or row["fact_title"], row["id"], used_names)
                prepared.append((row, mp4_path, filename))
                if not mp4_path.exists() and is_cloud_sync_enabled():
                    to_fetch.append((mp4_path, row["id"], file_paths))

            if to_fetch:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    list(pool.map(lambda item: _ensure_mp4(item[0], item[1], item[2]), to_fetch))

            csv_buf = io.StringIO()
            writer = csv.writer(csv_buf)
            writer.writerow([
                "video_id", "niche", "filename", "title", "description", "hashtags", "suggested_date",
            ])

            start_date = datetime.now(timezone.utc).date() + timedelta(days=1)
            niche_counters: dict[str, int] = defaultdict(int)
            downloaded_ids: list[int] = []

            tmp_zip = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
            tmp_zip_path = Path(tmp_zip.name)
            tmp_zip.close()

            with zipfile.ZipFile(tmp_zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                for row, mp4_path, filename in prepared:
                    if mp4_path.exists():
                        zf.write(mp4_path, arcname=filename)

                    idx = niche_counters[row["niche"]]
                    niche_counters[row["niche"]] += 1
                    suggested_date = (start_date + timedelta(days=idx // 2)).isoformat()

                    desc = (row["description"] or "").strip()
                    credit = f"Source: {row['source_name']} ({row['source_url']})"
                    if row["source_name"] not in desc:
                        desc = f"{desc}\n\n{credit}".strip()

                    writer.writerow([
                        row["id"],
                        row["niche"],
                        filename,
                        row["title"] or "",
                        desc,
                        row["hashtags"] or "",
                        suggested_date,
                    ])
                    downloaded_ids.append(row["id"])

                zf.writestr("schedule.csv", csv_buf.getvalue())

            now_iso = datetime.now(timezone.utc).isoformat()
            for vid_id in downloaded_ids:
                conn.execute(
                    "UPDATE videos SET status = 'downloaded', updated_at = ? WHERE id = ?",
                    (now_iso, vid_id),
                )
            conn.commit()

        _sync_up()

        @after_this_request
        def _cleanup_tmp_zip(response):
            try:
                tmp_zip_path.unlink(missing_ok=True)
            except Exception:
                pass
            return response

        prefix = f"autoshorts_{niche_param}" if niche_param != "all" else "autoshorts_weekly"
        return send_file(
            tmp_zip_path,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.zip",
        )

    # -----------------------------------------------------------------------
    # Facts Management (Add, CSV Import, 1-Click Auto-Discover, Verify)
    # -----------------------------------------------------------------------

    @flask_app.get("/facts")
    @login_required
    def facts_page():
        niche_filter = request.args.get("niche", "all")
        status_filter = request.args.get("status", "all")
        query = "SELECT * FROM facts WHERE 1=1"
        params: list[Any] = []
        if niche_filter in VALID_NICHES:
            query += " AND niche = ?"
            params.append(niche_filter)
        if status_filter != "all":
            query += " AND status = ?"
            params.append(status_filter)
        query += " ORDER BY id DESC LIMIT 150"

        with get_connection(cfg.db_path) as conn:
            facts = conn.execute(query, params).fetchall()

        return render_template(
            "facts.html",
            facts=facts,
            niche_filter=niche_filter,
            status_filter=status_filter,
            all_niches=VALID_NICHES,
        )

    @flask_app.post("/facts/add")
    @owner_required
    def add_fact_route():
        niche = request.form.get("niche", "").strip().lower()
        title = request.form.get("title", "").strip()
        claim_text = request.form.get("claim_text", "").strip()
        source_name = request.form.get("source_name", "").strip()
        source_url = request.form.get("source_url", "").strip()
        key_numbers_raw = request.form.get("key_numbers", "[]").strip() or "[]"
        named_entities_raw = request.form.get("named_entities", "[]").strip() or "[]"
        mark_verified = request.form.get("mark_verified") == "1"

        try:
            key_numbers = json.loads(key_numbers_raw) if key_numbers_raw.startswith("[") else [
                x.strip() for x in key_numbers_raw.split(",") if x.strip()
            ]
            named_entities = json.loads(named_entities_raw) if named_entities_raw.startswith("[") else [
                x.strip() for x in named_entities_raw.split(",") if x.strip()
            ]
            with get_connection(cfg.db_path) as conn:
                insert_fact(
                    conn,
                    niche=niche,
                    title=title,
                    claim_text=claim_text,
                    key_numbers=key_numbers,
                    named_entities=named_entities,
                    source_name=source_name,
                    source_url=source_url,
                    status="verified" if mark_verified else "draft",
                    verified_by=session.get("username") if mark_verified else None,
                )
                conn.commit()
            _sync_up()
            flash("Fact added!", "success")
        except Exception as exc:
            flash(f"Error adding fact: {exc}", "error")
        return redirect(url_for("facts_page"))

    @flask_app.post("/facts/import")
    @owner_required
    def import_csv_route():
        f = request.files.get("csv_file")
        if not f or not f.filename:
            flash("No CSV file selected.", "error")
            return redirect(url_for("facts_page"))

        tmp_csv = cfg.output_dir / f"import_{secrets.token_hex(6)}.csv"
        tmp_csv.parent.mkdir(parents=True, exist_ok=True)
        f.save(tmp_csv)
        try:
            with get_connection(cfg.db_path) as conn:
                res = import_facts_csv(conn, tmp_csv, default_status="draft")
            _sync_up()
            flash(f"Imported {res['inserted']} facts ({len(res['errors'])} errors).", "success")
        except Exception as exc:
            flash(f"CSV import failed: {exc}", "error")
        finally:
            if tmp_csv.exists():
                tmp_csv.unlink()
        return redirect(url_for("facts_page"))

    @flask_app.post("/facts/council")
    @owner_required
    def run_council_route():
        from app.idea_council import run_all_channels_council, run_idea_council

        niche = (request.form.get("niche") or "all").strip().lower()
        with get_connection(cfg.db_path) as conn:
            if niche == "all":
                council_map = run_all_channels_council(per_channel=5, conn=conn)
                discovered = [item for items in council_map.values() for item in items]
                redirect_niche = "all"
            elif niche in VALID_NICHES:
                discovered = run_idea_council(niche, count=6, conn=conn)
                redirect_niche = niche
            else:
                flash(f"Unknown channel: {niche}", "error")
                return redirect(url_for("facts_page"))
            res = import_discovered_facts(conn, discovered, auto_verify=True)
        _sync_up()
        flash(
            f"Idea Council (70/30, >=8.0/10) imported & auto-verified {res['inserted']} idea(s) "
            f"({res['skipped']} duplicates skipped).",
            "success",
        )
        return redirect(url_for("facts_page", niche=redirect_niche, status="verified"))

    @flask_app.post("/facts/radar")
    @owner_required
    def fetch_radar_route():
        from app.trend_radar import fetch_all_channels_radar, fetch_live_trending_ideas

        niche = (request.form.get("niche") or "all").strip().lower()
        if niche == "all":
            radar_map = fetch_all_channels_radar(per_channel=5)
            discovered = [item for items in radar_map.values() for item in items]
            redirect_niche = "all"
        elif niche in VALID_NICHES:
            discovered = fetch_live_trending_ideas(niche, count=8)
            redirect_niche = niche
        else:
            flash(f"Unknown channel: {niche}", "error")
            return redirect(url_for("facts_page"))

        with get_connection(cfg.db_path) as conn:
            res = import_discovered_facts(conn, discovered, auto_verify=True)
        _sync_up()
        flash(
            f"Live Trend Radar imported & auto-verified {res['inserted']} idea(s) ({res['skipped']} duplicates skipped).",
            "success",
        )
        return redirect(url_for("facts_page", niche=redirect_niche, status="verified"))

    @flask_app.post("/facts/discover")
    @owner_required
    def discover_facts_route():
        niche = request.form.get("niche", "space")
        if niche == "football":
            discovered = fetch_football_wiki_facts(per_topic=2)
        else:
            discovered = fetch_nasa_apod_facts(count=5) + fetch_space_wiki_facts(per_topic=1)

        with get_connection(cfg.db_path) as conn:
            res = import_discovered_facts(conn, discovered, auto_verify=True)
        _sync_up()
        flash(f"Auto-verified {res['inserted']} facts ({res['skipped']} duplicates skipped).", "success")
        return redirect(url_for("facts_page", niche=niche, status="verified"))

    @flask_app.post("/ideas/generate")
    @owner_required
    def generate_ideas_route():
        niche = request.form.get("niche", "space")
        ideas = generate_viral_ideas(niche, count=6)
        with get_connection(cfg.db_path) as conn:
            res = import_discovered_facts(conn, ideas, auto_verify=True)
        _sync_up()
        if res["errors"] and res["inserted"] == 0:
            flash(f"Idea generation error: {res['errors'][0][:160]}", "error")
        else:
            flash(f"Generated & auto-verified {res['inserted']} viral {niche} ideas!", "success")
        return redirect(url_for("facts_page", niche=niche, status="verified"))

    @flask_app.post("/facts/<int:fact_id>/verify")
    @owner_required
    def verify_fact_route(fact_id: int):
        now = datetime.now(timezone.utc).isoformat()
        with get_connection(cfg.db_path) as conn:
            conn.execute(
                "UPDATE facts SET status = 'verified', verified_by = ?, verified_at = ? WHERE id = ?",
                (session.get("username"), now, fact_id),
            )
            conn.commit()
        _sync_up()
        flash(f"Fact #{fact_id} verified.", "success")
        return redirect(request.referrer or url_for("facts_page"))

    @flask_app.post("/facts/verify-all")
    @owner_required
    def verify_all_facts_route():
        niche = request.form.get("niche", "all")
        now = datetime.now(timezone.utc).isoformat()
        with get_connection(cfg.db_path) as conn:
            if niche in VALID_NICHES:
                cur = conn.execute(
                    "UPDATE facts SET status = 'verified', verified_by = ?, verified_at = ? WHERE status = 'draft' AND niche = ?",
                    (session.get("username"), now, niche),
                )
            else:
                cur = conn.execute(
                    "UPDATE facts SET status = 'verified', verified_by = ?, verified_at = ? WHERE status = 'draft'",
                    (session.get("username"), now),
                )
            conn.commit()
        _sync_up()
        flash(f"Verified {cur.rowcount} draft fact(s).", "success")
        return redirect(request.referrer or url_for("facts_page"))

    @flask_app.post("/facts/<int:fact_id>/reject")
    @owner_required
    def reject_fact_route(fact_id: int):
        with get_connection(cfg.db_path) as conn:
            conn.execute("UPDATE facts SET status = 'rejected' WHERE id = ?", (fact_id,))
            conn.commit()
        _sync_up()
        flash(f"Fact #{fact_id} rejected.", "info")
        return redirect(request.referrer or url_for("facts_page"))

    # -----------------------------------------------------------------------
    # Analytics (Phase 8)
    # -----------------------------------------------------------------------

    @flask_app.post("/maintenance/clean-unrendered")
    @owner_required
    def clean_unrendered_route():
        """Remove broken unrendered/collided pending_review & failed rows and re-verify their facts."""
        extra_ids_raw = (request.form.get("ids") or "").strip()
        explicit_ids = {int(x) for x in extra_ids_raw.split(",") if x.strip().isdigit()}
        assets = list_release_assets() if is_cloud_sync_enabled() else set()
        removed = 0
        with get_connection(cfg.db_path) as conn:
            rows = conn.execute(
                "SELECT id, fact_id, status, file_paths FROM videos WHERE status IN ('pending_review', 'failed')"
            ).fetchall()
            for r in rows:
                vid = int(r["id"])
                fp = json.loads(r["file_paths"] or "{}")
                mp4_p = _resolve_mp4_path(fp, vid)
                asset_key = (fp.get("asset_name") or "").strip() or f"video_{vid}.mp4"
                is_missing_mp4 = (not mp4_p.exists()) and (not assets or asset_key not in assets)
                if r["status"] == "failed" or vid in explicit_ids or is_missing_mp4:
                    conn.execute("DELETE FROM analytics WHERE video_id = ?", (vid,))
                    conn.execute("DELETE FROM videos WHERE id = ?", (vid,))
                    conn.execute("UPDATE facts SET status = 'verified' WHERE id = ? AND status = 'used'", (r["fact_id"],))
                    removed += 1
            conn.commit()
        _sync_up()
        flash(f"Cleaned {removed} unrendered/broken video row(s) and re-queued their facts.", "success")
        return redirect(url_for("dashboard"))

    @flask_app.get("/calendar")
    @login_required
    def calendar_page():
        sync_db_if_stale(cfg.db_path)
        niche_filter = request.args.get("niche", "all").strip().lower()
        state_filter = request.args.get("state", "all").strip().lower()
        with get_connection(cfg.db_path) as conn:
            data = _build_schedule_view_data(conn, niche_filter=niche_filter, state_filter=state_filter)
        return render_template(
            "calendar.html",
            channels=CHANNELS,
            niche_filter=niche_filter,
            state_filter=state_filter,
            **data,
        )

    @flask_app.post("/calendar/retry-fb/<int:video_id>")
    @owner_required
    def retry_calendar_fb_route(video_id: int):
        try:
            with get_connection(cfg.db_path) as conn:
                row = conn.execute("SELECT id, niche, file_paths, scheduled_publish_at FROM videos WHERE id = ?", (video_id,)).fetchone()
                if row is None:
                    flash(f"Video #{video_id} not found.", "error")
                    return redirect(url_for("calendar_page"))
                fps = json.loads(row["file_paths"] or "{}")
                mp4_path = Path(fps.get("mp4") or (cfg.output_dir / f"video_{video_id}.mp4"))
                _ensure_mp4(mp4_path, video_id, fps)
                pub_at = None
                raw_ts = (row["scheduled_publish_at"] or "").strip()
                if raw_ts:
                    try:
                        dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        if dt > datetime.now(timezone.utc) + timedelta(minutes=15):
                            pub_at = dt.isoformat()
                    except ValueError:
                        pass
                res = auto_schedule_video(
                    conn,
                    video_id,
                    platforms=("facebook",),
                    publish_at=pub_at,
                    mp4_override=mp4_path,
                )
            _sync_up()
            fb_res = (res.get("results") or {}).get("facebook") or {}
            if fb_res.get("ok"):
                flash(f"Facebook Reel scheduled for video #{video_id}!", "success")
            else:
                flash(f"Facebook retry failed for #{video_id}: {fb_res.get('error') or 'Unknown error'}", "error")
        except Exception as exc:
            flash(f"Facebook retry error for #{video_id}: {exc}", "error")
        return redirect(url_for("calendar_page"))

    @flask_app.get("/analytics")
    @login_required
    def analytics_page():
        sync_db_if_stale(cfg.db_path)
        niche_filter = request.args.get("niche", "all").strip().lower()
        with get_connection(cfg.db_path) as conn:
            comparison = get_analytics_comparison(conn)
            data = _build_schedule_view_data(conn, niche_filter=niche_filter, state_filter="all")
        return render_template(
            "analytics.html",
            comparison=comparison,
            channels=CHANNELS,
            niche_filter=niche_filter,
            **data,
        )

    @flask_app.post("/analytics/refresh")
    @owner_required
    def refresh_live_analytics_route():
        niche_filter = (request.form.get("niche") or "all").strip().lower()
        target_niche = None if niche_filter in ("", "all") else niche_filter
        with get_connection(cfg.db_path) as conn:
            res = refresh_live_analytics(conn, niche=target_niche)
        _sync_up()
        msg = f"Synced live stats: {res['updated_yt']} YT, {res['updated_fb']} FB."
        if res["errors"]:
            msg += f" Errors: {'; '.join(res['errors'][:2])}"
            flash(msg, "error")
        else:
            flash(msg, "success")
        return redirect(url_for("analytics_page", niche=niche_filter))

    @flask_app.post("/analytics/sync-past")
    @owner_required
    def sync_past_posts_route():
        niche_filter = (request.form.get("niche") or "all").strip().lower()
        target_niche = None if niche_filter in ("", "all") else niche_filter
        with get_connection(cfg.db_path) as conn:
            res = sync_past_post_ids(conn, niche=target_niche)
        _sync_up()
        msg = f"Matched past uploads: {res['matched_yt']} YT, {res['matched_fb']} FB."
        if res["errors"]:
            msg += f" Errors: {'; '.join(res['errors'][:2])}"
            flash(msg, "error")
        else:
            flash(msg, "success")
        return redirect(url_for("analytics_page", niche=niche_filter))

    @flask_app.post("/analytics/add")
    @owner_required
    def add_analytics_route():
        try:
            video_id = int(request.form["video_id"])
            platform = request.form["platform"]
            views = int(request.form["views"])
            avg_pct_viewed = float(request.form["avg_pct_viewed"])
            with get_connection(cfg.db_path) as conn:
                upsert_analytics(
                    conn,
                    video_id=video_id,
                    platform=platform,
                    views=views,
                    avg_pct_viewed=avg_pct_viewed,
                )
                conn.commit()
            _sync_up()
            flash("Analytics metric saved!", "success")
        except (KeyError, ValueError) as exc:
            flash(f"Error saving metric: {exc}", "error")
        return redirect(url_for("analytics_page"))

    @flask_app.post("/analytics/import-csv")
    @owner_required
    def import_analytics_csv_route():
        f = request.files.get("csv_file")
        if not f or not f.filename:
            flash("No CSV file selected.", "error")
            return redirect(url_for("analytics_page"))
        try:
            stream = io.StringIO(f.stream.read().decode("utf-8-sig"))
            reader = csv.DictReader(stream)
            count = 0
            with get_connection(cfg.db_path) as conn:
                for row in reader:
                    upsert_analytics(
                        conn,
                        video_id=int(row["video_id"]),
                        platform=row["platform"].strip().lower(),
                        views=int(row["views"]),
                        avg_pct_viewed=float(row["avg_pct_viewed"]),
                    )
                    count += 1
                conn.commit()
            _sync_up()
            flash(f"Imported {count} analytics rows.", "success")
        except Exception as exc:
            flash(f"CSV import failed: {exc}", "error")
        return redirect(url_for("analytics_page"))

    return flask_app


if __name__ == "__main__":
    import os
    app = create_app()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))



