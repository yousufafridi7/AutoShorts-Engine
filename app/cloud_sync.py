"""Optional GitHub Releases storage sync for split Render (web) + GitHub Actions (render) mode."""

import os
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Any

import requests

RELEASE_TAG = "storage-v1"
WORKFLOW_FILE = "nightly-render.yml"
_SYNC_LOCK = threading.RLock()


def is_cloud_sync_enabled() -> bool:
    """Return True when both GH_STORAGE_REPO and GH_STORAGE_TOKEN are configured."""
    return bool(os.getenv("GH_STORAGE_REPO", "").strip() and os.getenv("GH_STORAGE_TOKEN", "").strip())


def _cfg() -> tuple[str, dict[str, str]]:
    repo = os.getenv("GH_STORAGE_REPO", "").strip()
    token = os.getenv("GH_STORAGE_TOKEN", "").strip()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    return repo, headers


def _workflow_cfg() -> tuple[str, dict[str, str]]:
    """Return (repo, headers) for GitHub Actions dispatch/status (split from private Vault storage)."""
    wf_repo = os.getenv("GH_WORKFLOW_REPO", "").strip()
    if not wf_repo:
        storage_repo = os.getenv("GH_STORAGE_REPO", "").strip()
        if storage_repo.lower().endswith("-vault"):
            wf_repo = storage_repo[:-6] + "-Engine"
        else:
            wf_repo = storage_repo
    wf_token = os.getenv("GH_WORKFLOW_TOKEN", "").strip() or os.getenv("GH_STORAGE_TOKEN", "").strip()
    headers = {
        "Authorization": f"Bearer {wf_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    return wf_repo, headers


def _get_or_create_release() -> dict[str, Any]:
    repo, headers = _cfg()
    r = requests.get(
        f"https://api.github.com/repos/{repo}/releases/tags/{RELEASE_TAG}",
        headers=headers,
        timeout=20,
    )
    if r.status_code == 200:
        return r.json()
    if r.status_code == 404:
        cr = requests.post(
            f"https://api.github.com/repos/{repo}/releases",
            headers=headers,
            json={
                "tag_name": RELEASE_TAG,
                "name": "AutoShorts Cloud Storage",
                "body": "Automated SQLite DB and rendered MP4 storage for Render + GitHub Actions.",
                "draft": False,
                "prerelease": True,
            },
            timeout=20,
        )
        cr.raise_for_status()
        return cr.json()
    r.raise_for_status()
    return {}


def _cleanup_sqlite_sidecars(db_path: Path) -> None:
    """Remove stale SQLite WAL/SHM files before replacing a DB file on disk."""
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = db_path.parent / f"{db_path.name}{suffix}"
        if sidecar.exists():
            try:
                sidecar.unlink()
            except OSError:
                pass


def _download_asset(asset_name: str, dest_path: Path) -> bool:
    if not is_cloud_sync_enabled():
        return False
    repo, headers = _cfg()
    rel = _get_or_create_release()
    asset = next((a for a in rel.get("assets", []) if a["name"] == asset_name), None)
    if not asset:
        return False

    dl_headers = {**headers, "Accept": "application/octet-stream"}
    r = requests.get(asset["url"], headers=dl_headers, stream=True, timeout=60)
    r.raise_for_status()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".tmp")
    with open(tmp_path, "wb") as f:
        for chunk in r.iter_content(chunk_size=65536):
            if chunk:
                f.write(chunk)
    if dest_path.suffix == ".db":
        _cleanup_sqlite_sidecars(dest_path)
    tmp_path.replace(dest_path)
    return True


def _upload_asset(asset_name: str, src_path: Path, content_type: str = "application/octet-stream") -> dict[str, Any]:
    if not is_cloud_sync_enabled() or not src_path.exists():
        return {}
    repo, headers = _cfg()
    rel = _get_or_create_release()

    # Delete existing asset with same name before re-uploading
    existing = next((a for a in rel.get("assets", []) if a["name"] == asset_name), None)
    if existing:
        requests.delete(
            f"https://api.github.com/repos/{repo}/releases/assets/{existing['id']}",
            headers=headers,
            timeout=20,
        )

    upload_url = rel["upload_url"].split("{")[0]
    up_headers = {**headers, "Content-Type": content_type}
    with open(src_path, "rb") as f:
        r = requests.post(
            f"{upload_url}?name={asset_name}",
            headers=up_headers,
            data=f,
            timeout=120,
        )
    r.raise_for_status()
    try:
        return r.json()
    except Exception:
        return {}


_LAST_SYNC_CHECK = 0.0
_LAST_REMOTE_TS = ""


def sync_db_down(db_path: Path) -> bool:
    """Download autoshorts.db from GitHub storage release if present (thread-safe, WAL-safe)."""
    global _LAST_REMOTE_TS
    with _SYNC_LOCK:
        try:
            ok = _download_asset("autoshorts.db", db_path)
            if ok:
                rel = _get_or_create_release()
                asset = next((a for a in rel.get("assets", []) if a["name"] == "autoshorts.db"), None)
                if asset:
                    _LAST_REMOTE_TS = asset.get("updated_at", "")
            return ok
        except Exception as exc:
            print(f"[cloud_sync] sync_db_down skipped: {exc}")
            return False


def sync_db_if_stale(db_path: Path, ttl_sec: int = 60) -> None:
    """Refresh local DB from storage-v1 if remote asset updated_at changed (rate-limited by ttl_sec)."""
    global _LAST_SYNC_CHECK, _LAST_REMOTE_TS
    import time
    if not is_cloud_sync_enabled():
        return
    with _SYNC_LOCK:
        now = time.time()
        if now - _LAST_SYNC_CHECK < ttl_sec:
            return
        _LAST_SYNC_CHECK = now
        try:
            rel = _get_or_create_release()
            asset = next((a for a in rel.get("assets", []) if a["name"] == "autoshorts.db"), None)
            remote_ts = asset.get("updated_at", "") if asset else ""
            if remote_ts and remote_ts != _LAST_REMOTE_TS:
                _download_asset("autoshorts.db", db_path)
                _LAST_REMOTE_TS = remote_ts
        except Exception as exc:
            print(f"[cloud_sync] sync_db_if_stale skipped: {exc}")


def sync_db_up(db_path: Path) -> None:
    """Create a clean single-file SQLite backup snapshot and upload to GitHub storage release."""
    global _LAST_REMOTE_TS
    with _SYNC_LOCK:
        try:
            if not db_path.exists():
                return
            with tempfile.TemporaryDirectory() as td:
                snap = Path(td) / "autoshorts.db"
                src = sqlite3.connect(str(db_path), timeout=30)
                try:
                    src.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                    dst = sqlite3.connect(str(snap))
                    try:
                        src.backup(dst)
                    finally:
                        dst.close()
                finally:
                    src.close()
                meta = _upload_asset("autoshorts.db", snap, "application/x-sqlite3")
                if meta.get("updated_at"):
                    _LAST_REMOTE_TS = str(meta["updated_at"])
        except Exception as exc:
            print(f"[cloud_sync] sync_db_up warning: {exc}")


def list_release_assets() -> set[str]:
    """Return set of all asset filenames currently stored in the storage-v1 release."""
    if not is_cloud_sync_enabled():
        return set()
    try:
        rel = _get_or_create_release()
        return {str(a.get("name") or "") for a in rel.get("assets", []) if a.get("name")}
    except Exception as exc:
        print(f"[cloud_sync] list_release_assets warning: {exc}")
        return set()


def sync_video_up(mp4_path: Path, video_id: int, asset_name: str | None = None) -> None:
    """Upload rendered MP4 to GitHub storage release under a collision-proof asset name."""
    name = (asset_name or "").strip() or f"video_{video_id}.mp4"
    try:
        _upload_asset(name, mp4_path, "video/mp4")
    except Exception as exc:
        print(f"[cloud_sync] sync_video_up warning ({name}): {exc}")


def ensure_video_local(mp4_path: Path, video_id: int, asset_name: str | None = None) -> bool:
    """Ensure MP4 exists locally, downloading asset_name (or legacy video_<id>.mp4) from GitHub storage."""
    if mp4_path.exists():
        return True
    try:
        preferred = (asset_name or "").strip()
        if preferred and _download_asset(preferred, mp4_path):
            return True
        fallback = f"video_{video_id}.mp4"
        if preferred != fallback:
            return _download_asset(fallback, mp4_path)
        return False
    except Exception as exc:
        print(f"[cloud_sync] ensure_video_local warning: {exc}")
        return False


def is_render_workflow_running() -> bool:
    """Return True if nightly-render.yml already has a queued or in_progress run."""
    if not is_cloud_sync_enabled():
        return False
    repo, headers = _workflow_cfg()
    for st in ("in_progress", "queued"):
        try:
            r = requests.get(
                f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs",
                headers=headers,
                params={"status": st, "per_page": 1},
                timeout=15,
            )
            if r.status_code == 200 and r.json().get("total_count", 0) > 0:
                return True
        except Exception:
            return True  # fail-safe: avoid overlapping runs on transient API errors
    return False


def is_render_workflow_failing(window_hours: float = 3.0, min_failures: int = 2) -> bool:
    """True if the latest completed render runs all failed recently (billing/outage) so auto-chain should back off."""
    if not is_cloud_sync_enabled():
        return False
    from datetime import datetime, timedelta, timezone

    try:
        repo, headers = _workflow_cfg()
        r = requests.get(
            f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs",
            headers=headers,
            params={"status": "completed", "per_page": min_failures},
            timeout=15,
        )
        if r.status_code != 200:
            return False
        runs = r.json().get("workflow_runs", [])
        if len(runs) < min_failures:
            return False
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        for run in runs[:min_failures]:
            created = datetime.fromisoformat(str(run["created_at"]).replace("Z", "+00:00"))
            if run.get("conclusion") != "failure" or created < cutoff:
                return False
        return True
    except Exception:
        return False


def trigger_github_render_workflow() -> tuple[bool, str]:
    """Trigger the GitHub Actions nightly-render workflow remotely."""
    if not is_cloud_sync_enabled():
        return False, "Cloud sync not configured"
    repo, headers = _workflow_cfg()
    r = requests.post(
        f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW_FILE}/dispatches",
        headers=headers,
        json={"ref": "main"},
        timeout=20,
    )
    if r.status_code in (200, 204):
        return True, "GitHub Actions render workflow triggered! Videos will appear in ~3-5 minutes."
    return False, f"GitHub dispatch failed ({r.status_code}): {r.text[:200]}"


