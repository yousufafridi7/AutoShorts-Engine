"""Phase 1 skeleton tests using obviously fake test fixtures."""

from pathlib import Path
from app.config import get_settings
from app.db import (
    approve_video,
    create_video_job,
    get_connection,
    init_db,
    insert_fact,
    reject_video,
    reserve_next_verified_fact,
)
from app.importer import import_facts_csv
from app.web import create_app


def test_db_fact_lifecycle_approve_and_reject(tmp_path: Path):
    db_path = tmp_path / "test.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        f1 = insert_fact(
            conn,
            niche="space",
            title="FAKE_TEST_PLANET_ZORG",
            claim_text="Fake Test Planet Zorg has 999 purple moons.",
            key_numbers=[999],
            named_entities=["Planet Zorg"],
            source_name="FAKE_TEST_SOURCE",
            source_url="https://example.invalid/fake-zorg",
            status="verified",
            verified_by="test_reviewer",
        )
        f2 = insert_fact(
            conn,
            niche="football",
            title="FAKE_TEST_CLUB_ALPHA",
            claim_text="Fake Test Club Alpha scored 777 goals in 1800.",
            key_numbers=[777, 1800],
            named_entities=["Fake Club Alpha"],
            source_name="FAKE_TEST_SOURCE",
            source_url="https://example.invalid/fake-alpha",
            status="verified",
            verified_by="test_reviewer",
        )
        conn.commit()

        # Reserve f1 -> create video -> approve -> fact becomes 'used'
        picked = reserve_next_verified_fact(conn, "space")
        assert picked is not None
        assert picked["id"] == f1
        assert picked["status"] == "reserved"

        v1 = create_video_job(conn, f1, "space")
        approve_video(conn, v1)
        conn.commit()

        assert conn.execute("SELECT status FROM facts WHERE id = ?", (f1,)).fetchone()["status"] == "used"
        assert conn.execute("SELECT status FROM videos WHERE id = ?", (v1,)).fetchone()["status"] == "approved"

        # Reserve f2 -> create video -> reject -> fact returns to 'verified'
        picked2 = reserve_next_verified_fact(conn, "football")
        assert picked2 is not None and picked2["id"] == f2
        v2 = create_video_job(conn, f2, "football")
        reject_video(conn, v2, "FAKE_TEST_REJECTION_REASON")
        conn.commit()

        assert conn.execute("SELECT status FROM facts WHERE id = ?", (f2,)).fetchone()["status"] == "verified"
        assert conn.execute("SELECT status FROM videos WHERE id = ?", (v2,)).fetchone()["status"] == "rejected"


def test_csv_import_validation(tmp_path: Path):
    db_path = tmp_path / "import.db"
    init_db(db_path)

    csv_file = tmp_path / "fake_facts.csv"
    csv_file.write_text(
        "niche,title,claim_text,key_numbers,named_entities,source_name,source_url,status\n"
        'space,FAKE_TEST_STAR,"Fake Test Star X burns at 12345 K","[12345]","[""Fake Star X""]",FAKE_TEST_NASA,https://example.invalid/star,verified\n'
        'invalid_niche,FAKE_BAD,"Bad row","[]","[]",FAKE_SRC,https://example.invalid/bad,draft\n'
        'football,FAKE_BAD_URL,"Missing http","[]","[]",FAKE_SRC,not-a-url,draft\n',
        encoding="utf-8",
    )

    with get_connection(db_path) as conn:
        result = import_facts_csv(conn, csv_file, verified_by="test_owner")
        assert result["inserted"] == 1
        assert len(result["errors"]) == 2

        row = conn.execute("SELECT * FROM facts").fetchone()
        assert row["title"] == "FAKE_TEST_STAR"
        assert row["status"] == "verified"


def test_health_endpoint(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "health.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    settings = get_settings()
    assert settings.db_path == db_path

    flask_app = create_app()
    client = flask_app.test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {
        "status": "ok",
        "facts": 0,
        "videos": 0,
        "backlog": 0,
        "rendered_today": 0,
        "unscheduled_stock": 0,
        "target_stock": 84,
    }

