"""Download live storage-v1 autoshorts.db, stock >= 14 verified ideas per channel, and re-upload."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import VALID_NICHES, get_connection, init_db
from app.fact_fetcher import (
    fetch_football_wiki_facts,
    fetch_nasa_apod_facts,
    generate_viral_ideas,
    import_discovered_facts,
)
from app.idea_council import run_idea_council

TARGET_VERIFIED = 14
SYNC_DIR = ROOT / "output" / "live_sync"
DB_LOCAL = SYNC_DIR / "autoshorts.db"
REPO = "yousufafridi7/AutoShorts-Engine"


def _load_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k not in os.environ:
            os.environ[k] = v.strip().strip('"').strip("'")


def _count_verified(conn, niche: str) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
            (niche,),
        ).fetchone()[0]
    )


def main() -> None:
    _load_env()
    SYNC_DIR.mkdir(parents=True, exist_ok=True)
    print("=== DOWNLOADING LIVE autoshorts.db FROM storage-v1 ===", flush=True)
    subprocess.run(
        [
            "gh", "release", "download", "storage-v1",
            "--repo", REPO, "-p", "autoshorts.db", "-O", str(DB_LOCAL), "--clobber",
        ],
        check=True,
    )
    init_db(DB_LOCAL)

    with get_connection(DB_LOCAL) as conn:
        for niche in VALID_NICHES:
            cur = _count_verified(conn, niche)
            print(f"\n[{niche}] start verified = {cur}", flush=True)
            for rnd in range(1, 5):
                if cur >= TARGET_VERIFIED:
                    break
                need = TARGET_VERIFIED - cur
                print(f"  round {rnd}: need {need} more ideas...", flush=True)
                ideas = run_idea_council(niche, count=max(6, need + 4), conn=conn)
                if not ideas:
                    raw = generate_viral_ideas(niche, count=max(8, need + 2))
                    ideas = [i for i in raw if "error" not in i]
                if not ideas and niche in ("space", "football"):
                    ideas = (
                        fetch_football_wiki_facts(per_topic=3)
                        if niche == "football"
                        else fetch_nasa_apod_facts(count=8)
                    )
                if ideas:
                    stats = import_discovered_facts(conn, ideas, auto_verify=True)
                    print(f"    imported: {stats}", flush=True)
                cur = _count_verified(conn, niche)
                print(f"  [{niche}] now verified = {cur}", flush=True)

        print("\n=== FINAL VERIFIED COUNTS ===", flush=True)
        for niche in VALID_NICHES:
            print(f"  {niche}: {_count_verified(conn, niche)}", flush=True)

    print("\n=== UPLOADING UPDATED autoshorts.db TO storage-v1 ===", flush=True)
    subprocess.run(
        ["gh", "release", "upload", "storage-v1", str(DB_LOCAL), "--repo", REPO, "--clobber"],
        check=True,
    )
    print("LIVE DB UPDATED SUCCESSFULLY!", flush=True)


if __name__ == "__main__":
    main()
