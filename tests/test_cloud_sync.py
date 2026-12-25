"""Tests for GitHub Releases cloud_sync helpers and Render lightweight config."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from app.cloud_sync import is_cloud_sync_enabled, trigger_github_render_workflow


def test_cloud_sync_disabled_by_default(monkeypatch):
    monkeypatch.delenv("GH_STORAGE_REPO", raising=False)
    monkeypatch.delenv("GH_STORAGE_TOKEN", raising=False)
    assert is_cloud_sync_enabled() is False


def test_trigger_github_render_workflow(monkeypatch):
    monkeypatch.setenv("GH_STORAGE_REPO", "yousufafridi7/AutoShorts-Engine")
    monkeypatch.setenv("GH_STORAGE_TOKEN", "ghp_testtoken")
    assert is_cloud_sync_enabled() is True

    mock_resp = MagicMock(status_code=204, text="")
    with patch("app.cloud_sync.requests.post", return_value=mock_resp) as post_mock:
        ok, msg = trigger_github_render_workflow()

    assert ok is True
    assert "triggered" in msg.lower()
    post_mock.assert_called_once()
    assert "nightly-render.yml/dispatches" in post_mock.call_args[0][0]


def test_split_vault_storage_and_public_engine_workflow(monkeypatch):
    from app.cloud_sync import _cfg, _workflow_cfg, is_render_workflow_running

    monkeypatch.setenv("GH_STORAGE_REPO", "yousufafridi7/AutoShorts-Vault")
    monkeypatch.setenv("GH_STORAGE_TOKEN", "ghp_vault_tok")
    monkeypatch.delenv("GH_WORKFLOW_REPO", raising=False)
    monkeypatch.delenv("GH_WORKFLOW_TOKEN", raising=False)

    s_repo, _ = _cfg()
    w_repo, _ = _workflow_cfg()
    assert s_repo == "yousufafridi7/AutoShorts-Vault"
    assert w_repo == "yousufafridi7/AutoShorts-Engine"

    mock_get = MagicMock(status_code=200, json=lambda: {"total_count": 0})
    with patch("app.cloud_sync.requests.get", return_value=mock_get) as get_mock:
        assert is_render_workflow_running() is False
    assert "yousufafridi7/AutoShorts-Engine/actions/workflows/" in get_mock.call_args[0][0]

    mock_post = MagicMock(status_code=204, text="")
    with patch("app.cloud_sync.requests.post", return_value=mock_post) as post_mock:
        ok, _ = trigger_github_render_workflow()
    assert ok is True
    assert "yousufafridi7/AutoShorts-Engine/actions/workflows/" in post_mock.call_args[0][0]

    monkeypatch.setenv("GH_WORKFLOW_REPO", "custom/Other-Engine")
    assert _workflow_cfg()[0] == "custom/Other-Engine"


def test_merge_results_updates_queued_in_place_and_preserves_scheduled(tmp_path: Path, monkeypatch):
    import json
    import sys
    from app import cli
    from app.db import get_connection, init_db, insert_fact

    db_path = tmp_path / "merge.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.delenv("GH_STORAGE_REPO", raising=False)
    monkeypatch.delenv("GH_STORAGE_TOKEN", raising=False)

    with get_connection(db_path) as conn:
        fid1 = insert_fact(
            conn, niche="space", title="Queued Fact", claim_text="c1",
            key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov",
            status="verified",
        )
        fid2 = insert_fact(
            conn, niche="space", title="Scheduled Fact", claim_text="c2",
            key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov",
            status="verified",
        )
        conn.execute(
            """
            INSERT INTO videos (fact_id, niche, status, current_stage, title, created_at, updated_at)
            VALUES (?, 'space', 'queued', 'queued', 'Old Title', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """,
            (fid1,),
        )
        conn.execute(
            """
            INSERT INTO videos (fact_id, niche, status, current_stage, title, scheduled_youtube, created_at, updated_at)
            VALUES (?, 'space', 'scheduled', 'rendered', 'Posted Title', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """,
            (fid2,),
        )
        conn.commit()

    res_dir = tmp_path / "results"
    res_dir.mkdir()
    (res_dir / "result_space.json").write_text(
        json.dumps({
            "facts": [],
            "videos": [
                {
                    "fact_id": fid1,
                    "niche": "space",
                    "status": "pending_review",
                    "current_stage": "rendered",
                    "title": "New Rendered Title",
                    "created_at": "2026-01-02T00:00:00Z",
                    "updated_at": "2026-01-02T00:00:00Z",
                },
                {
                    "fact_id": fid2,
                    "niche": "space",
                    "status": "pending_review",
                    "current_stage": "rendered",
                    "title": "SHOULD NOT OVERWRITE",
                    "created_at": "2026-01-02T00:00:00Z",
                    "updated_at": "2026-01-02T00:00:00Z",
                },
            ],
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(sys, "argv", ["cli", "merge-results", "--dir", str(res_dir)])
    cli.main()

    with get_connection(db_path) as conn:
        rows1 = conn.execute("SELECT status, title FROM videos WHERE fact_id = ?", (fid1,)).fetchall()
        assert len(rows1) == 1
        assert rows1[0]["status"] == "pending_review"
        assert rows1[0]["title"] == "New Rendered Title"

        rows2 = conn.execute("SELECT status, title FROM videos WHERE fact_id = ?", (fid2,)).fetchall()
        assert len(rows2) == 1
        assert rows2[0]["status"] == "scheduled"
        assert rows2[0]["title"] == "Posted Title"


def test_merge_results_never_downgrades_pending_review_to_queued(tmp_path: Path, monkeypatch):
    import json
    import sys
    from app import cli
    from app.db import get_connection, init_db, insert_fact

    db_path = tmp_path / "no_downgrade.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.delenv("GH_STORAGE_REPO", raising=False)
    monkeypatch.delenv("GH_STORAGE_TOKEN", raising=False)

    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn, niche="space", title="Rendered Fact", claim_text="c1",
            key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov",
            status="verified",
        )
        conn.execute(
            """
            INSERT INTO videos (fact_id, niche, status, current_stage, title, created_at, updated_at)
            VALUES (?, 'space', 'pending_review', 'rendered', 'Rendered Video', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """,
            (fid,),
        )
        conn.commit()

    res_dir = tmp_path / "results"
    res_dir.mkdir()
    (res_dir / "result_space.json").write_text(
        json.dumps({
            "facts": [],
            "videos": [{
                "fact_id": fid,
                "niche": "space",
                "status": "queued",
                "current_stage": "queued",
                "error": "Gemini rate limit: 429 RESOURCE_EXHAUSTED",
                "created_at": "2026-01-02T00:00:00Z",
                "updated_at": "2026-01-02T00:00:00Z",
            }],
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(sys, "argv", ["cli", "merge-results", "--dir", str(res_dir)])
    cli.main()

    with get_connection(db_path) as conn:
        row = conn.execute("SELECT status, title FROM videos WHERE fact_id = ?", (fid,)).fetchone()
        assert row["status"] == "pending_review"
        assert row["title"] == "Rendered Video"


def test_merge_results_remaps_colliding_parallel_fact_ids_and_preserves_asset_names(tmp_path: Path, monkeypatch):
    import json
    import sys
    from app import cli
    from app.db import get_connection, init_db

    db_path = tmp_path / "parallel.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.delenv("GH_STORAGE_REPO", raising=False)
    monkeypatch.delenv("GH_STORAGE_TOKEN", raising=False)

    res_dir = tmp_path / "results"
    res_dir.mkdir()
    # Both space & football started from same base DB and assigned local fact_id=99!
    (res_dir / "result_space.json").write_text(
        json.dumps({
            "facts": [{
                "id": 99, "niche": "space", "title": "Rogue Planet 99", "claim_text": "c",
                "key_numbers": "[]", "named_entities": "[]", "source_name": "NASA",
                "source_url": "https://nasa.gov", "status": "used", "created_at": "2026-01-01T00:00:00Z",
            }],
            "videos": [{
                "fact_id": 99, "niche": "space", "status": "pending_review", "current_stage": "rendered",
                "file_paths": json.dumps({"asset_name": "clip_space_abc.mp4"}),
                "title": "Rogue Planet 99", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
            }],
        }),
        encoding="utf-8",
    )
    (res_dir / "result_football.json").write_text(
        json.dumps({
            "facts": [{
                "id": 99, "niche": "football", "title": "World Cup 1966", "claim_text": "c",
                "key_numbers": "[]", "named_entities": "[]", "source_name": "FIFA",
                "source_url": "https://fifa.com", "status": "used", "created_at": "2026-01-01T00:00:00Z",
            }],
            "videos": [{
                "fact_id": 99, "niche": "football", "status": "pending_review", "current_stage": "rendered",
                "file_paths": json.dumps({"asset_name": "clip_football_xyz.mp4"}),
                "title": "World Cup 1966", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
            }],
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(sys, "argv", ["cli", "merge-results", "--dir", str(res_dir)])
    cli.main()

    with get_connection(db_path) as conn:
        facts = conn.execute("SELECT id, niche, title FROM facts ORDER BY id").fetchall()
        assert len(facts) == 2
        assert facts[0]["id"] != facts[1]["id"]
        vids = conn.execute("SELECT niche, fact_id, title, file_paths FROM videos ORDER BY id").fetchall()
        assert len(vids) == 2
        by_niche = {r["niche"]: r for r in vids}
        assert json.loads(by_niche["space"]["file_paths"])["asset_name"] == "clip_space_abc.mp4"
        assert json.loads(by_niche["football"]["file_paths"])["asset_name"] == "clip_football_xyz.mp4"
        sp_fact = conn.execute("SELECT niche FROM facts WHERE id = ?", (by_niche["space"]["fact_id"],)).fetchone()
        fb_fact = conn.execute("SELECT niche FROM facts WHERE id = ?", (by_niche["football"]["fact_id"],)).fetchone()
        assert sp_fact["niche"] == "space"
        assert fb_fact["niche"] == "football"


def test_clean_unrendered_route_removes_broken_rows_and_requeues_facts(tmp_path: Path):
    import json
    from app.config import Settings
    from app.db import get_connection, init_db, insert_fact
    from app.web import create_app

    db_path = tmp_path / "clean.db"
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    init_db(db_path)

    with get_connection(db_path) as conn:
        f_good = insert_fact(conn, niche="space", title="Good", claim_text="c", key_numbers=[], named_entities=[], source_name="S", source_url="https://s", status="used")
        f_miss = insert_fact(conn, niche="football", title="Missing", claim_text="c", key_numbers=[], named_entities=[], source_name="S", source_url="https://s", status="used")
        good_mp4 = out_dir / "video_1.mp4"
        good_mp4.write_bytes(b"mp4")
        conn.execute("INSERT INTO videos (id, fact_id, niche, status, file_paths, created_at, updated_at) VALUES (1, ?, 'space', 'pending_review', ?, '2026-01-01', '2026-01-01')", (f_good, json.dumps({"mp4": str(good_mp4)})))
        conn.execute("INSERT INTO videos (id, fact_id, niche, status, file_paths, created_at, updated_at) VALUES (2, ?, 'football', 'pending_review', '{}', '2026-01-01', '2026-01-01')", (f_miss,))
        conn.commit()

    app = create_app(Settings(db_path=db_path, output_dir=out_dir))
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "admin"
        sess["role"] = "owner"
        sess["csrf_token"] = "tok"

    r = client.post("/maintenance/clean-unrendered", data={"csrf_token": "tok"}, follow_redirects=True)
    assert r.status_code == 200
    with get_connection(db_path) as conn:
        assert [x["id"] for x in conn.execute("SELECT id FROM videos").fetchall()] == [1]
        assert conn.execute("SELECT status FROM facts WHERE id = ?", (f_miss,)).fetchone()["status"] == "verified"





