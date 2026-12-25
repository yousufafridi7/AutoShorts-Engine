"""CLI utilities for user management, safe SQLite backups, and manual batch runs."""

import argparse
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.cloud_sync import is_cloud_sync_enabled, sync_db_down, sync_db_up, sync_video_up
from app.config import get_settings
from app.db import create_user, get_connection, init_db
from app.worker import run_nightly_batch


def backup_sqlite_db(db_path: Path, backup_dir: Path) -> Path:
    """Create a consistent online SQLite backup using sqlite3.Connection.backup()."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_path = backup_dir / f"autoshorts_{stamp}.db"

    with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(dest_path)) as dst:
        src.backup(dst)
    return dest_path


def main() -> None:
    parser = argparse.ArgumentParser(description="AutoShorts-Engine CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    u_parser = sub.add_parser("create-user", help="Create an owner or reviewer user")
    u_parser.add_argument("--username", required=True)
    u_parser.add_argument("--password", required=True)
    u_parser.add_argument("--role", choices=["owner", "reviewer"], default="reviewer")

    b_parser = sub.add_parser("backup-db", help="Create an online SQLite backup")
    b_parser.add_argument("--dest", default="backups", help="Backup output directory")

    rb_parser = sub.add_parser("run-batch", help="Run one nightly batch cycle")
    rb_parser.add_argument("--niche", default="all", help="Channel niche or 'all'")
    rb_parser.add_argument("--max-jobs", type=int, default=0, help="Override MAX_BATCH_JOBS (0=env default)")
    rb_parser.add_argument("--force-new", action="store_true", help="Queue new jobs even when target stock is full")
    rb_parser.add_argument("--export-result", default="", help="Write channel result JSON for parallel merge-db")

    mr_parser = sub.add_parser("merge-results", help="Merge parallel channel result JSONs into SQLite DB")
    mr_parser.add_argument("--dir", required=True, help="Directory containing result_*.json files")

    r_parser = sub.add_parser("fetch-radar", help="Pull live zero-slop trending ideas")
    r_parser.add_argument("--niche", default="all", help="Channel niche or 'all'")
    r_parser.add_argument("--count", type=int, default=5, help="Ideas per channel")
    r_parser.add_argument("--import-db", action="store_true", help="Import & auto-verify into SQLite DB")

    c_parser = sub.add_parser("run-council", help="Run 4-Agent Idea Council (70/30 evergreen/timely, >=8.0 gate)")
    c_parser.add_argument("--niche", default="all", help="Channel niche or 'all'")
    c_parser.add_argument("--count", type=int, default=5, help="Approved ideas per channel")
    c_parser.add_argument("--no-llm", action="store_true", help="Run deterministic offline strategist/critic")
    c_parser.add_argument("--import-db", action="store_true", help="Import & auto-verify into SQLite DB")

    args = parser.parse_args()
    settings = get_settings()
    if is_cloud_sync_enabled():
        sync_db_down(settings.db_path)
    init_db(settings.db_path)

    if args.command == "create-user":
        with get_connection(settings.db_path) as conn:
            uid = create_user(conn, args.username, args.password, role=args.role)
            conn.commit()
        print(f"Created user '{args.username}' (id={uid}, role={args.role})")

    elif args.command == "backup-db":
        out = backup_sqlite_db(settings.db_path, Path(args.dest))
        print(f"Database backed up to {out}")

    elif args.command == "fetch-radar":
        from app.channels import ALL_NICHES
        from app.fact_fetcher import import_discovered_facts
        from app.trend_radar import fetch_live_trending_ideas

        targets = list(ALL_NICHES) if args.niche == "all" else [args.niche]
        total_inserted = 0
        for ch in targets:
            ideas = fetch_live_trending_ideas(ch, count=args.count)
            print(f"[{ch}] fetched {len(ideas)} live idea(s)")
            for item in ideas:
                print(f"  ({item['trend_score']:5.1f} | {item['freshness']:9s}) {item['title']} — {item['source_name']}")
            if args.import_db and ideas:
                with get_connection(settings.db_path) as conn:
                    res = import_discovered_facts(conn, ideas, auto_verify=True)
                    total_inserted += res["inserted"]
        if args.import_db:
            if is_cloud_sync_enabled():
                sync_db_up(settings.db_path)
            print(f"Imported & auto-verified {total_inserted} new live idea(s).")

    elif args.command == "run-council":
        from app.channels import ALL_NICHES
        from app.fact_fetcher import import_discovered_facts
        from app.idea_council import run_idea_council

        targets = list(ALL_NICHES) if args.niche == "all" else [args.niche]
        total_inserted = 0
        with get_connection(settings.db_path) as conn:
            for ch in targets:
                ideas = run_idea_council(
                    ch,
                    count=args.count,
                    conn=conn,
                    use_llm=(not args.no_llm),
                )
                print(f"[{ch}] council approved {len(ideas)} idea(s) (>=8.0/10)")
                for item in ideas:
                    print(
                        f"  ({item['council_score']:4.1f} | {item['bucket']:9s}) "
                        f"{item['title']} — {item['source_name']}"
                    )
                if args.import_db and ideas:
                    res = import_discovered_facts(conn, ideas, auto_verify=True)
                    total_inserted += res["inserted"]
        if args.import_db:
            if is_cloud_sync_enabled():
                sync_db_up(settings.db_path)
            print(f"Imported & auto-verified {total_inserted} council idea(s).")

    elif args.command == "run-batch":
        max_jobs = args.max_jobs if args.max_jobs > 0 else int(os.environ.get("MAX_BATCH_JOBS", "12"))
        niche_filter = None if args.niche == "all" else args.niche
        export_path = Path(args.export_result) if args.export_result else None
        conn = get_connection(settings.db_path)
        res = None
        synced_ids: set[int] = set()

        def _preserve_remote_dashboard_states(local_conn: sqlite3.Connection) -> None:
            """Pull latest remote DB before uploading so GHA never clobbers Render approvals/posts."""
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
                tmp_remote = Path(tf.name)
            try:
                if not sync_db_down(tmp_remote):
                    return
                with sqlite3.connect(str(tmp_remote)) as rconn:
                    rconn.row_factory = sqlite3.Row
                    rcols = {r["name"] for r in rconn.execute("PRAGMA table_info(videos)").fetchall()}
                    has_pub_at = "scheduled_publish_at" in rcols
                    sel = (
                        "SELECT id, status, scheduled_youtube, scheduled_facebook, scheduled_tiktok, "
                        + ("scheduled_publish_at, " if has_pub_at else "")
                        + "updated_at FROM videos WHERE status IN ('approved', 'downloaded', 'scheduled', 'rejected') "
                        + "OR scheduled_youtube = 1 OR scheduled_facebook = 1"
                    )
                    for rr in rconn.execute(sel).fetchall():
                        lr = local_conn.execute("SELECT status FROM videos WHERE id = ?", (rr["id"],)).fetchone()
                        if lr and lr["status"] != rr["status"] or (rr["scheduled_youtube"] or rr["scheduled_facebook"]):
                            local_conn.execute(
                                """
                                UPDATE videos
                                SET status = ?, scheduled_youtube = MAX(scheduled_youtube, ?),
                                    scheduled_facebook = MAX(scheduled_facebook, ?),
                                    scheduled_tiktok = MAX(scheduled_tiktok, ?),
                                    scheduled_publish_at = COALESCE(?, scheduled_publish_at),
                                    updated_at = ?
                                WHERE id = ?
                                """,
                                (
                                    rr["status"],
                                    rr["scheduled_youtube"],
                                    rr["scheduled_facebook"],
                                    rr["scheduled_tiktok"],
                                    rr["scheduled_publish_at"] if has_pub_at else None,
                                    rr["updated_at"],
                                    rr["id"],
                                ),
                            )
                    local_conn.commit()
            except Exception as exc:
                print(f"Warning: remote state merge skipped: {exc}")
            finally:
                if tmp_remote.exists():
                    tmp_remote.unlink()

        def _upload_video_unique(video_id: int) -> None:
            import uuid

            row = conn.execute(
                "SELECT niche, file_paths FROM videos WHERE id = ?",
                (video_id,),
            ).fetchone()
            if not row:
                return
            try:
                fp = json.loads((row["file_paths"] or "").strip() or "{}")
            except (TypeError, ValueError):
                fp = {}
            if not isinstance(fp, dict):
                fp = {}
            if fp.get("mp4"):
                mp4_path = Path(fp["mp4"])
                if mp4_path.exists():
                    asset_name = (fp.get("asset_name") or "").strip() or f"clip_{row['niche']}_{uuid.uuid4().hex[:10]}.mp4"
                    if fp.get("asset_name") != asset_name:
                        fp["asset_name"] = asset_name
                        conn.execute(
                            "UPDATE videos SET file_paths = ? WHERE id = ?",
                            (json.dumps(fp), video_id),
                        )
                        conn.commit()
                    sync_video_up(mp4_path, video_id, asset_name=asset_name)
                    synced_ids.add(video_id)

        def _sync_single_job(video_id: int, job_res: dict) -> None:
            if not is_cloud_sync_enabled():
                return
            if job_res.get("status") == "pending_review":
                try:
                    _upload_video_unique(video_id)
                except Exception as exc:
                    print(f"Warning: failed to sync video #{video_id}: {exc}", flush=True)
            if export_path is None:
                try:
                    _preserve_remote_dashboard_states(conn)
                    sync_db_up(settings.db_path)
                except Exception as exc:
                    print(f"Warning: failed to sync DB after video #{video_id}: {exc}", flush=True)

        try:
            res = run_nightly_batch(
                conn,
                settings,
                max_new_jobs=max_jobs,
                max_process_jobs=max_jobs,
                niche_filter=niche_filter,
                force_new=bool(getattr(args, "force_new", False)),
                on_job_done=_sync_single_job,
            )
        finally:
            try:
                if is_cloud_sync_enabled():
                    rows = conn.execute(
                        "SELECT id FROM videos WHERE status = 'pending_review'"
                    ).fetchall()
                    for r in rows:
                        if r["id"] in synced_ids:
                            continue
                        try:
                            _upload_video_unique(r["id"])
                        except Exception as exc:
                            print(f"Warning: failed to sync video #{r['id']}: {exc}")
                if export_path is not None and res is not None:
                    export_path.parent.mkdir(parents=True, exist_ok=True)
                    touched_ids = sorted({int(item["video_id"]) for item in res["processed"]} | {int(i) for i in res["created_jobs"]})
                    vid_rows = []
                    fact_rows = []
                    if touched_ids:
                        ph = ",".join("?" for _ in touched_ids)
                        vid_rows = [dict(r) for r in conn.execute(f"SELECT * FROM videos WHERE id IN ({ph})", tuple(touched_ids)).fetchall()]
                        fids = sorted({int(vr["fact_id"]) for vr in vid_rows})
                        if fids:
                            fph = ",".join("?" for _ in fids)
                            fact_rows = [dict(r) for r in conn.execute(f"SELECT * FROM facts WHERE id IN ({fph})", tuple(fids)).fetchall()]
                    export_path.write_text(
                        json.dumps({"niche": args.niche, "facts": fact_rows, "videos": vid_rows}, indent=2),
                        encoding="utf-8",
                    )
            finally:
                if is_cloud_sync_enabled() and export_path is None:
                    _preserve_remote_dashboard_states(conn)
                conn.close()
            if is_cloud_sync_enabled() and export_path is None:
                sync_db_up(settings.db_path)
        if res is not None:
            print(f"Batch complete: created={len(res['created_jobs'])}, processed={len(res['processed'])}")
            for item in res["processed"]:
                print(f"  -> video #{item.get('video_id')}: status={item.get('status')}, error={item.get('error')}")

    elif args.command == "merge-results":
        res_dir = Path(args.dir)
        files = sorted(res_dir.rglob("result_*.json"))
        merged_facts = 0
        merged_videos = 0
        with get_connection(settings.db_path) as conn:
            for fp in files:
                data = json.loads(fp.read_text(encoding="utf-8"))
                fact_id_map: dict[int, int] = {}
                for frow in data.get("facts", []):
                    existing_f = conn.execute(
                        "SELECT id FROM facts WHERE niche = ? AND title = ? ORDER BY id ASC LIMIT 1",
                        (frow["niche"], frow["title"]),
                    ).fetchone()
                    if existing_f:
                        real_fid = int(existing_f["id"])
                        conn.execute(
                            "UPDATE facts SET status = ? WHERE id = ?",
                            (frow["status"], real_fid),
                        )
                    else:
                        fcur = conn.execute(
                            """
                            INSERT INTO facts (
                                niche, title, claim_text, key_numbers, named_entities,
                                source_name, source_url, status, series_key, part_num, total_parts,
                                verified_by, verified_at, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                frow["niche"], frow["title"], frow["claim_text"],
                                frow["key_numbers"], frow["named_entities"], frow["source_name"],
                                frow["source_url"], frow["status"], frow.get("series_key"),
                                frow.get("part_num"), frow.get("total_parts"),
                                frow.get("verified_by"), frow.get("verified_at"), frow["created_at"],
                            ),
                        )
                        real_fid = int(fcur.lastrowid)
                    fact_id_map[int(frow["id"])] = real_fid
                    merged_facts += 1
                for vrow in data.get("videos", []):
                    real_fid = fact_id_map.get(int(vrow["fact_id"]), int(vrow["fact_id"]))
                    # Match by remapped fact_id + niche regardless of status so queued -> pending_review updates in place (zero duplicates!)
                    exists = conn.execute(
                        "SELECT id, status, scheduled_youtube, scheduled_facebook FROM videos WHERE fact_id = ? AND niche = ? ORDER BY id DESC LIMIT 1",
                        (real_fid, vrow["niche"]),
                    ).fetchone()
                    if exists:
                        # Never overwrite approved/downloaded/scheduled states set on Render dashboard!
                        if exists["status"] in ("approved", "downloaded", "scheduled") or exists["scheduled_youtube"] or exists["scheduled_facebook"]:
                            continue
                        # Never let a rate-limited/deferred queued/scripted/voiced result downgrade an already-rendered pending_review video!
                        if exists["status"] == "pending_review" and vrow.get("status") in ("queued", "scripted", "voiced"):
                            continue
                        conn.execute(
                            """
                            UPDATE videos
                            SET story_format=?, lead_layout=?, script_json=?, status=?, current_stage=?,
                                error=?, retry_count=?, file_paths=?, title=?, description=?, hashtags=?, updated_at=?
                            WHERE id=?
                            """,
                            (
                                vrow.get("story_format"), vrow.get("lead_layout"), vrow.get("script_json"),
                                vrow["status"], vrow.get("current_stage", "queued"), vrow.get("error"),
                                vrow.get("retry_count", 0), vrow.get("file_paths", "{}"),
                                vrow.get("title"), vrow.get("description"), vrow.get("hashtags"),
                                vrow["updated_at"], exists["id"],
                            ),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO videos (
                                fact_id, niche, story_format, lead_layout, script_json, personal_take,
                                status, current_stage, error, retry_count, file_paths, title, description,
                                hashtags, rejection_reason, feedback_note, scheduled_youtube,
                                scheduled_facebook, scheduled_tiktok, created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                real_fid, vrow["niche"], vrow.get("story_format"),
                                vrow.get("lead_layout"), vrow.get("script_json"), vrow.get("personal_take"),
                                vrow["status"], vrow.get("current_stage", "queued"), vrow.get("error"),
                                vrow.get("retry_count", 0), vrow.get("file_paths", "{}"),
                                vrow.get("title"), vrow.get("description"), vrow.get("hashtags"),
                                vrow.get("rejection_reason"), vrow.get("feedback_note"),
                                vrow.get("scheduled_youtube", 0), vrow.get("scheduled_facebook", 0),
                                vrow.get("scheduled_tiktok", 0), vrow["created_at"], vrow["updated_at"],
                            ),
                        )
                    merged_videos += 1
            conn.commit()
        if is_cloud_sync_enabled():
            sync_db_up(settings.db_path)
        print(f"Merged {len(files)} result file(s): facts={merged_facts}, videos={merged_videos}")


if __name__ == "__main__":
    main()



