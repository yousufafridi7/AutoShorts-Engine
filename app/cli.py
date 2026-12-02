"""CLI utilities for user management, safe SQLite backups, and manual batch runs."""

import argparse
import json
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

    sub.add_parser("run-batch", help="Run one nightly batch cycle")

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

    elif args.command == "run-batch":
        conn = get_connection(settings.db_path)
        res = None
        synced_ids: set[int] = set()

        def _sync_single_job(video_id: int, job_res: dict) -> None:
            if not is_cloud_sync_enabled():
                return
            if job_res.get("status") == "pending_review":
                row = conn.execute(
                    "SELECT file_paths FROM videos WHERE id = ?",
                    (video_id,),
                ).fetchone()
                if row:
                    fp = json.loads(row["file_paths"] or "{}")
                    if fp.get("mp4"):
                        mp4_path = Path(fp["mp4"])
                        if mp4_path.exists():
                            try:
                                sync_video_up(mp4_path, video_id)
                                synced_ids.add(video_id)
                            except Exception as exc:
                                print(f"Warning: failed to sync video #{video_id}: {exc}", flush=True)
            try:
                sync_db_up(settings.db_path)
            except Exception as exc:
                print(f"Warning: failed to sync DB after video #{video_id}: {exc}", flush=True)

        try:
            res = run_nightly_batch(
                conn,
                settings,
                max_process_jobs=6,
                on_job_done=_sync_single_job,
            )
        finally:
            try:
                if is_cloud_sync_enabled():
                    rows = conn.execute(
                        "SELECT id, file_paths FROM videos WHERE status = 'pending_review'"
                    ).fetchall()
                    for r in rows:
                        if r["id"] in synced_ids:
                            continue
                        fp = json.loads(r["file_paths"] or "{}")
                        if fp.get("mp4"):
                            mp4_path = Path(fp["mp4"])
                            if mp4_path.exists():
                                try:
                                    sync_video_up(mp4_path, r["id"])
                                except Exception as exc:
                                    print(f"Warning: failed to sync video #{r['id']}: {exc}")
            finally:
                conn.close()
            if is_cloud_sync_enabled():
                sync_db_up(settings.db_path)
        if res is not None:
            print(f"Batch complete: created={len(res['created_jobs'])}, processed={len(res['processed'])}")
            for item in res["processed"]:
                print(f"  -> video #{item.get('video_id')}: status={item.get('status')}, error={item.get('error')}")


if __name__ == "__main__":
    main()



