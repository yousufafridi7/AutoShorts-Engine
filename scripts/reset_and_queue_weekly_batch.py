"""Reset live storage-v1 DB (purge old pre-upgrade videos) and queue a fresh 84-video weekly batch.

14 videos x 6 channels = 84 total, queued in round-robin order so every 12-video
GitHub Actions batch renders 2 balanced videos per channel.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import (
    VALID_NICHES,
    create_video_job,
    get_connection,
    init_db,
    reserve_next_verified_fact,
)
from app.fact_fetcher import generate_viral_ideas, import_discovered_facts

REPO = "yousufafridi7/AutoShorts-Engine"
TAG = "storage-v1"
PER_CHANNEL_TARGET = 14


def _run(cmd: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, text=True, capture_output=capture, check=False)
    if res.returncode != 0:
        err = res.stderr.strip() if capture else ""
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{err}")
    return res


def main() -> None:
    backups_dir = ROOT / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    with tempfile.TemporaryDirectory(prefix="autoshorts_reset_") as tmp:
        tmp_dir = Path(tmp)
        db_path = tmp_dir / "autoshorts.db"

        print(f"[1/6] Downloading live autoshorts.db from {REPO}@{TAG}...")
        _run([
            "gh", "release", "download", TAG,
            "-p", "autoshorts.db",
            "-D", str(tmp_dir),
            "--repo", REPO,
            "--clobber",
        ])
        if not db_path.exists():
            raise FileNotFoundError("Downloaded autoshorts.db not found!")

        backup_path = backups_dir / f"autoshorts_pre_weekly_reset_{stamp}.db"
        shutil.copy2(db_path, backup_path)
        print(f"      Saved local backup -> {backup_path}")

        init_db(db_path)
        with get_connection(db_path) as conn:
            print("[2/6] Old video counts before purge:")
            old_rows = conn.execute(
                "SELECT niche, status, COUNT(*) AS cnt FROM videos GROUP BY niche, status ORDER BY niche, status"
            ).fetchall()
            total_old = 0
            for r in old_rows:
                print(f"      - {r['niche']:20s} {r['status']:15s}: {r['cnt']}")
                total_old += int(r["cnt"])
            print(f"      Total old videos: {total_old}")

            # Mark facts linked to downloaded/pending_review videos as used so posted topics never repeat
            marked = conn.execute(
                """
                UPDATE facts
                SET status = 'used'
                WHERE id IN (
                    SELECT fact_id FROM videos
                    WHERE status IN ('downloaded', 'pending_review', 'approved', 'scheduled')
                )
                """
            ).rowcount
            deleted = conn.execute("DELETE FROM videos").rowcount
            conn.commit()
            print(f"[3/6] Marked {marked} posted/reviewed facts as 'used'; deleted {deleted} old videos.")

            print("[4/6] Checking verified unused idea counts per channel:")
            for niche in VALID_NICHES:
                v_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
                        (niche,),
                    ).fetchone()[0]
                )
                if v_cnt < PER_CHANNEL_TARGET:
                    need = PER_CHANNEL_TARGET - v_cnt + 2
                    print(f"      - {niche}: {v_cnt} verified (topping up +{need} via generate_viral_ideas)...")
                    ideas = generate_viral_ideas(niche, count=need)
                    valid = [i for i in ideas if isinstance(i, dict) and "error" not in i]
                    if valid:
                        import_discovered_facts(conn, valid, auto_verify=True)
                    v_cnt = int(
                        conn.execute(
                            "SELECT COUNT(*) FROM facts WHERE niche = ? AND status = 'verified'",
                            (niche,),
                        ).fetchone()[0]
                    )
                print(f"      - {niche:20s}: {v_cnt} verified unused")
                if v_cnt < PER_CHANNEL_TARGET:
                    raise RuntimeError(f"Channel '{niche}' only has {v_cnt} verified unused ideas (need {PER_CHANNEL_TARGET}).")

            print(f"[5/6] Queueing {PER_CHANNEL_TARGET * len(VALID_NICHES)} fresh videos in round-robin order...")
            created_ids: list[int] = []
            for _round in range(PER_CHANNEL_TARGET):
                for niche in VALID_NICHES:
                    fact = reserve_next_verified_fact(conn, niche)
                    if fact is None:
                        raise RuntimeError(f"Ran out of verified ideas for '{niche}' in round {_round + 1}")
                    vid_id = create_video_job(conn, fact["id"], niche)
                    created_ids.append(vid_id)
            conn.commit()

            queued_rows = conn.execute(
                "SELECT niche, COUNT(*) AS cnt FROM videos WHERE status = 'queued' GROUP BY niche ORDER BY niche"
            ).fetchall()
            print(f"      Queued {len(created_ids)} total videos:")
            for r in queued_rows:
                print(f"      - {r['niche']:20s}: {r['cnt']} queued")

            rem_rows = conn.execute(
                "SELECT niche, COUNT(*) AS cnt FROM facts WHERE status = 'verified' GROUP BY niche ORDER BY niche"
            ).fetchall()
            print("      Remaining verified reserve facts:")
            for r in rem_rows:
                print(f"      - {r['niche']:20s}: {r['cnt']}")

        print(f"[6/6] Purging stale video_*.mp4 assets from {REPO}@{TAG} and uploading clean autoshorts.db...")
        assets_proc = _run(
            ["gh", "release", "view", TAG, "--repo", REPO, "--json", "assets"],
            capture=True,
        )
        assets = json.loads(assets_proc.stdout).get("assets", [])
        stale_mp4s = [a["name"] for a in assets if a["name"].startswith("video_") and a["name"].endswith(".mp4")]
        print(f"      Found {len(stale_mp4s)} stale video_*.mp4 release asset(s) to delete.")
        for asset_name in stale_mp4s:
            _run(["gh", "release", "delete-asset", TAG, asset_name, "--repo", REPO, "--yes"])
            print(f"      Deleted asset: {asset_name}")

        _run([
            "gh", "release", "upload", TAG,
            str(db_path),
            "--repo", REPO,
            "--clobber",
        ])
        print("      Uploaded clean autoshorts.db to storage-v1 successfully!")

    print("DONE.")


if __name__ == "__main__":
    main()
