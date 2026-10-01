"""Phase 7 tests: SQLite online backup, CLI helpers, and deployment configs."""

import sqlite3
from pathlib import Path

from app.cli import backup_sqlite_db
from app.db import get_connection, init_db, insert_fact


def test_online_sqlite_backup_creates_valid_copy(tmp_path: Path):
    db_path = tmp_path / "autoshorts.db"
    backup_dir = tmp_path / "backups"
    init_db(db_path)

    with get_connection(db_path) as conn:
        insert_fact(
            conn,
            niche="space",
            title="Backup Test Fact",
            claim_text="Testing backup 100.",
            key_numbers=[100],
            named_entities=["Test"],
            source_name="NASA",
            source_url="https://nasa.gov/backup",
            status="verified",
            verified_by="owner",
        )
        conn.commit()

    dest = backup_sqlite_db(db_path, backup_dir)
    assert dest.exists()
    assert dest.stat().st_size > 0

    with sqlite3.connect(str(dest)) as bconn:
        cnt = bconn.execute("SELECT COUNT(*) FROM facts WHERE title = 'Backup Test Fact'").fetchone()[0]
        assert cnt == 1


def test_deployment_files_present_and_configured():
    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    caddy = (root / "Caddyfile").read_text(encoding="utf-8")
    readme = (root / "README.md").read_text(encoding="utf-8")
    backup_sh = (root / "scripts" / "backup_db.sh").read_text(encoding="utf-8")

    assert "python:3.12-slim" in dockerfile
    assert "espeak-ng" in dockerfile
    assert "shm_size:" in compose
    assert "caddy:2-alpine" in compose
    assert "reverse_proxy web:5000" in caddy
    assert "rclone" in backup_sh
    assert "80" in readme and "443" in readme

