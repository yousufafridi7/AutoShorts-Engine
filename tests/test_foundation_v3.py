"""Unit & integration tests for Phase 1 Foundation V3 upgrades."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from app.config import get_settings
from app.db import create_user, get_connection, init_db, insert_fact
from app.media_gen import _get_cf_accounts, is_image_pure_for_channel
from app.planner import ScriptJSON, ScriptScene, SceneParameters, resolve_football_visual_mode
from app.qa_gate import run_deterministic_stage_qa, stitch_2x2_grid
from app.sound import generate_halal_assets, mix_halal_soundtrack
from app.voice import SAMPLE_RATE, _trim_segment_silence, get_ffmpeg_exe
from app.web import create_app
from app.worker import process_video_job, run_nightly_batch


def test_trim_segment_silence_shifts_word_timings() -> None:
    sr = SAMPLE_RATE
    lead = np.zeros(int(0.50 * sr), dtype=np.float32)
    speech = np.full(int(0.60 * sr), 0.25, dtype=np.float32)
    tail = np.zeros(int(0.50 * sr), dtype=np.float32)
    audio = np.concatenate([lead, speech, tail])
    words = [
        {"word": "Hello", "start": 0.52, "end": 0.78},
        {"word": "world", "start": 0.80, "end": 1.08},
    ]
    trimmed, shifted = _trim_segment_silence(audio, words, seg_start=0.0, sample_rate=sr)
    assert len(trimmed) < len(audio)
    # Leading trim should remove ~0.455s (0.50s - 0.045s pad)
    assert 0.02 <= shifted[0]["start"] <= 0.12
    assert shifted[-1]["end"] <= round(len(trimmed) / float(sr), 3) + 0.002


def test_halal_assets_five_sfx_and_mix(tmp_path: Path) -> None:
    assets = generate_halal_assets(tmp_path, "space", 4.0)
    for key in ("ambience", "thud", "whoosh", "pop_click", "air_riser", "tension_drop"):
        assert key in assets
        assert assets[key].exists()
        assert assets[key].stat().st_size > 100

    # Create a short dummy voice WAV
    voice_wav = tmp_path / "dummy_voice.wav"
    subprocess.run(
        [
            get_ffmpeg_exe(), "-y", "-f", "lavfi",
            "-i", "anoisesrc=d=3.5:c=pink:r=48000:a=0.15",
            "-ac", "2", str(voice_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    mixed = mix_halal_soundtrack(
        voice_wav, tmp_path, niche="space", duration=3.5, scene_starts=[0.0, 1.0, 2.0, 2.9]
    )
    assert mixed.exists()
    assert mixed.stat().st_size > 10_000


def test_cf_accounts_multi_rotation_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CF_ACCOUNTS", "acctA:tokA,acctB:tokB")
    assert _get_cf_accounts() == [("acctA", "tokA"), ("acctB", "tokB")]
    monkeypatch.delenv("CF_ACCOUNTS", raising=False)
    monkeypatch.setenv("CF_ACCOUNT_ID", "singleAcct")
    monkeypatch.setenv("CF_API_TOKEN", "singleTok")
    assert _get_cf_accounts() == [("singleAcct", "singleTok")]
    assert _get_cf_accounts(account_id="overrideA", api_token="overrideT") == [("overrideA", "overrideT")]


def test_image_purity_deterministic_and_cache(tmp_path: Path) -> None:
    ok, reason = is_image_pure_for_channel(b"tiny", "space", "nebula", use_llm=False, cache_dir=tmp_path)
    assert not ok
    assert reason == "invalid_or_tiny_image"

    fake_jpg = b"\xff\xd8\xff\xe0" + (b"\x00" * 4096)
    ok2, _ = is_image_pure_for_channel(fake_jpg, "space", "nebula", use_llm=False, cache_dir=tmp_path)
    assert ok2

    # Pre-seed purity cache as rejected for shot_type='auto' -> must return False without LLM
    import hashlib
    digest = hashlib.sha256(fake_jpg + b"|v2|space|auto").hexdigest()[:16]
    (tmp_path / f"purity_{digest}.json").write_text(
        json.dumps({"is_pure": False, "reason": "text_infographic"}), encoding="utf-8"
    )
    ok3, r3 = is_image_pure_for_channel(fake_jpg, "space", "nebula", use_llm=True, cache_dir=tmp_path)
    assert not ok3
    assert r3 == "text_infographic"

    # Separate shot_type='ground_photo' cache must NOT collide with 'auto'
    ok4, r4 = is_image_pure_for_channel(
        fake_jpg, "geopolitics_jh", "sahara dunes", shot_type="ground_photo", use_llm=False, cache_dir=tmp_path
    )
    assert ok4
    assert r4 == "deterministic_ok"


def test_resolve_football_visual_mode() -> None:
    def _mk_script(narr: str, mode: str | None = None) -> ScriptJSON:
        return ScriptJSON(
            hook="Wait until you hear this football story.",
            scenes=[ScriptScene(layout="player_stat_card", narration=narr, parameters=SceneParameters())],
            title="Test",
            description="Test",
            hashtags=["football"],
            visual_mode=mode,
        )

    assert resolve_football_visual_mode(
        {"title": "How Traffic Lights Invented Red Cards", "claim_text": "Referee Ken Aston saw a traffic light."},
        _mk_script("The referee pulled out the very first red card."),
    ) == "hybrid_explainer"


def test_plan_script_fail_closed_council(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app import planner

    db_path = tmp_path / "fail_closed.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn,
            niche="space",
            title="Neutron Star Density",
            claim_text="One teaspoon weighs 6 billion tons.",
            key_numbers=[6],
            named_entities=["Earth"],
            source_name="NASA",
            source_url="https://nasa.gov",
            status="verified",
        )
        conn.commit()

        fake_script = ScriptJSON(
            hook="One teaspoon weighs six billion tons.",
            scenes=[
                ScriptScene(
                    layout="planet_reveal",
                    narration="It drops straight through Earth in seconds.",
                    parameters=SceneParameters(nasa_query="nebula"),
                ),
            ],
            title="Teaspoon of Star",
            description="NASA fact",
            hashtags=["space"],
        )

        class _FailVerdict:
            overall_score = 5.2
            passed = False
            revision_feedback = "Hook is boring and visual is generic."

        monkeypatch.setattr(planner, "generate_and_score_hooks", lambda *a, **k: "One teaspoon weighs six billion tons.")
        monkeypatch.setattr(planner, "generate_script", lambda *a, **k: fake_script.model_copy(deep=True))
        monkeypatch.setattr(planner, "humanize_script", lambda s, f: s)
        monkeypatch.setattr(planner, "check_numbers_and_entities", lambda s, f: [])
        monkeypatch.setattr(planner, "check_claims_with_model", lambda s, f: [])
        monkeypatch.setattr(planner, "critique_script_and_storyboard", lambda s, f, n: _FailVerdict())

        res = planner.plan_script(conn, fid, max_retries=1, run_council_gate=True)
        assert res["success"] is False
        assert "quarantine_reason" in res
        assert "5.2/10" in res["quarantine_reason"]


def test_deterministic_qa_catches_static_and_passes_motion(tmp_path: Path) -> None:
    stage_html = Path(__file__).resolve().parent.parent / "app" / "render_templates" / "scene_stage.html"

    static_payload = {
        "brand": "ORBX",
        "duration": 2.0,
        "words": [{"word": "STATIC", "start": 0.1, "end": 1.8}],
        "beats": [{
            "start": 0.0,
            "end": 2.0,
            "anchor": "STATIC TEST",
            "bg_uri": "",
            "code": "ctx.fillStyle='#38bdf8'; ctx.fillRect(390,700,300,300);",
        }],
    }
    res_static = run_deterministic_stage_qa(static_payload, stage_html, tmp_path / "static_qa", niche="space")
    assert res_static["passed"] is False
    assert any("static_frame" in r for r in res_static["beat_reasons"].get(0, []))

    motion_payload = {
        "brand": "ORBX",
        "duration": 2.0,
        "words": [{"word": "MOTION", "start": 0.1, "end": 1.8}],
        "beats": [{
            "start": 0.0,
            "end": 2.0,
            "anchor": "MOTION TEST",
            "bg_uri": "",
            "code": "const x = 180 + (t / dur) * 700; HLP.drawGlowCircle(ctx, x, 850, 95, '#ffffff', '#38bdf8', 1);",
        }],
    }
    res_motion = run_deterministic_stage_qa(motion_payload, stage_html, tmp_path / "motion_qa", niche="space")
    assert res_motion["passed"] is True
    assert res_motion["scene_errors"] == []

    grid = stitch_2x2_grid(res_motion["mid_stills"], tmp_path / "grid.jpg")
    assert grid.exists()
    assert grid.stat().st_size > 2000


def test_worker_autopivot_circuit_breaker_and_quarantine_tab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "pivot.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    settings = get_settings()

    alerts: list[str] = []
    with patch("app.qa_gate.notify_alert_webhook", side_effect=lambda t, m: alerts.append(m) or True):
        with get_connection(db_path) as conn:
            for i in range(4):
                insert_fact(
                    conn,
                    niche="space",
                    title=f"Space Idea {i}",
                    claim_text="Test claim 100.",
                    key_numbers=[100],
                    named_entities=["Earth"],
                    source_name="NASA",
                    source_url="https://nasa.gov",
                    status="verified",
                )
            create_user(conn, "owner", "secret123", role="owner")
            conn.commit()

            def _always_quarantine(c, fid, **kw):
                return {
                    "success": False,
                    "story_format": "what_if",
                    "lead_layout": "planet_reveal",
                    "quarantine_reason": "Council rejected 5.0/10",
                    "error": "Council rejected 5.0/10",
                }

            res = run_nightly_batch(
                conn,
                settings,
                max_new_jobs=1,
                max_pivots_per_channel=2,
                niche_filter="space",
                planner_fn=_always_quarantine,
            )
            assert res["pivots_used"]["space"] == 2
            assert res["tripped_niches"] == ["space"]
            assert len(res["processed"]) == 3
            assert all(item["status"] == "quarantined" for item in res["processed"])
            assert len(alerts) == 1

    # Verify Flask dashboard renders QUARANTINED tab cleanly with alert banner
    app = create_app()
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "owner"
        sess["role"] = "owner"
        sess["csrf_token"] = "tok"
    resp = client.get("/?status=quarantined")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "QUARANTINED (3)" in body
    assert "quarantined videos" in body


def test_worker_voiced_missing_files_recovers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "voiced_recover.db"
    init_db(db_path)
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    settings = get_settings()

    with get_connection(db_path) as conn:
        fid = insert_fact(
            conn,
            niche="space",
            title="Ephemeral Runner Test",
            claim_text="Fact text.",
            key_numbers=[10],
            named_entities=["Mars"],
            source_name="NASA",
            source_url="https://nasa.gov",
            status="verified",
        )
        conn.execute(
            """
            INSERT INTO videos (fact_id, niche, script_json, status, current_stage, file_paths, created_at, updated_at)
            VALUES (?, 'space', ?, 'voiced', 'voiced', ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """,
            (
                fid,
                json.dumps({"hook": "Hi Mars.", "scenes": [{"layout": "planet_reveal", "narration": "Mars is dusty.", "parameters": {}}]}),
                json.dumps({"voice_timings": "/nonexistent/timings.json", "voice_mastered": "/nonexistent/m.wav"}),
            ),
        )
        vid = int(conn.execute("SELECT id FROM videos").fetchone()[0])
        conn.commit()

        voice_called = [0]

        def _fake_voice(script, work_dir, **kw):
            voice_called[0] += 1
            raw = work_dir / "raw.wav"
            mast = work_dir / "mast.wav"
            raw.write_bytes(b"WAV")
            mast.write_bytes(b"WAV")
            return {
                "raw_wav": raw,
                "mastered_wav": mast,
                "duration_sec": 2.0,
                "words": [{"word": "Hi", "start": 0.0, "end": 0.5}],
                "segment_timings": [{"index": 0, "start": 0.0, "end": 1.0}, {"index": 1, "start": 1.0, "end": 2.0}],
            }

        def _fake_sound(wav, work_dir, **kw):
            out = work_dir / "final.wav"
            out.write_bytes(b"WAV")
            return out

        def _fake_render(payload, audio_wav, output_mp4, **kw):
            output_mp4.write_bytes(b"MP4")
            return output_mp4

        out = process_video_job(
            conn,
            vid,
            settings,
            voice_fn=_fake_voice,
            sound_fn=_fake_sound,
            render_fn=_fake_render,
        )
        assert out["status"] == "pending_review"
        assert voice_called[0] == 1


def test_yami_series_ordering_isolated_from_other_channels(tmp_path: Path) -> None:
    from app.db import reserve_next_verified_fact

    db_path = tmp_path / "yami_series.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        # Insert Death Note parts OUT OF ORDER in dark_anime
        insert_fact(
            conn, niche="dark_anime", title="Death Note Pt 3", claim_text="c3",
            key_numbers=[], named_entities=[], source_name="AniList", source_url="https://anilist.co",
            status="verified", series_key="death_note", part_num=3, total_parts=4,
        )
        insert_fact(
            conn, niche="dark_anime", title="Death Note Pt 1", claim_text="c1",
            key_numbers=[], named_entities=[], source_name="AniList", source_url="https://anilist.co",
            status="verified", series_key="death_note", part_num=1, total_parts=4,
        )
        insert_fact(
            conn, niche="dark_anime", title="Death Note Pt 2", claim_text="c2",
            key_numbers=[], named_entities=[], source_name="AniList", source_url="https://anilist.co",
            status="verified", series_key="death_note", part_num=2, total_parts=4,
        )
        # Insert FIFO items in space (must NOT reorder!)
        insert_fact(
            conn, niche="space", title="First Space", claim_text="s1",
            key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov",
            status="verified", series_key="ignored", part_num=9, total_parts=10,
        )
        insert_fact(
            conn, niche="space", title="Second Space", claim_text="s2",
            key_numbers=[], named_entities=[], source_name="NASA", source_url="https://nasa.gov",
            status="verified", series_key="ignored", part_num=1, total_parts=10,
        )
        conn.commit()

        assert reserve_next_verified_fact(conn, "dark_anime")["title"] == "Death Note Pt 1"
        assert reserve_next_verified_fact(conn, "dark_anime")["title"] == "Death Note Pt 2"
        assert reserve_next_verified_fact(conn, "dark_anime")["title"] == "Death Note Pt 3"
        # Space stays strictly FIFO
        assert reserve_next_verified_fact(conn, "space")["title"] == "First Space"


def test_v3_compiler_all_6_niches(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.engines import v3_compiler

    # Stub all external network fetches so test runs cleanly offline in <1s
    monkeypatch.setattr(v3_compiler, "fetch_nasa_space_photo_uri", lambda *a, **k: "")
    monkeypatch.setattr(v3_compiler, "fetch_wikimedia_photo_uri", lambda *a, **k: "")
    monkeypatch.setattr(v3_compiler, "fetch_satellite_tiles", lambda *a, **k: {"tiles": []})
    monkeypatch.setattr(
        v3_compiler,
        "fetch_anilist_anime_assets",
        lambda *a, **k: {"cover": "", "banner": "", "episodes": [], "characters": {}},
    )

    fake_voice = {
        "duration_sec": 6.0,
        "words": [{"word": "TEST", "start": 0.1, "end": 0.5}],
        "segment_timings": [{"start": i * 2.0, "end": (i + 1) * 2.0} for i in range(3)],
    }
    for niche, scene_types in v3_compiler.CHANNEL_SCENE_TYPES.items():
        script = {
            "v3_engine": True,
            "niche": niche,
            "series_name": "Death Note" if niche == "dark_anime" else "",
            "part_num": 1 if niche == "dark_anime" else None,
            "total_parts": 4 if niche == "dark_anime" else None,
            "beats": [
                {
                    "anchor": "BEAT ONE",
                    "narration": "Don't break quotes 'here' or \"here\".",
                    "scene_type": scene_types[0],
                    "metric_big": "$9B",
                    "headline": "Test's Headline",
                    "asset_query": "Test Query",
                    "lon": 33.74,
                    "lat": 21.87,
                },
                {
                    "anchor": "BEAT TWO",
                    "narration": "Second beat moves fast.",
                    "scene_type": scene_types[1],
                },
                {
                    "anchor": "BEAT THREE",
                    "narration": "Final punchline lands cleanly.",
                    "scene_type": scene_types[-1],
                },
            ],
        }
        payload = v3_compiler.compile_v3_payload(niche, script, fake_voice)
        assert payload["niche"] == niche
        assert len(payload["beats"]) == 3
        assert all(isinstance(b["code"], str) and len(b["code"]) > 40 for b in payload["beats"])
        assert payload["duration"] > 6.0


def test_all_44_v3_scene_modules_pass_deterministic_qa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.engines import v3_compiler

    total_modules = sum(len(v) for v in v3_compiler.CHANNEL_SCENE_TYPES.values())
    assert total_modules == 63

    monkeypatch.setattr("app.engines.v3_3d_modules.get_gemini_api_keys", lambda *a, **k: [])
    monkeypatch.setattr(v3_compiler, "fetch_nasa_space_photo_uri", lambda *a, **k: "")
    monkeypatch.setattr(v3_compiler, "fetch_wikimedia_photo_uri", lambda *a, **k: "")
    monkeypatch.setattr(v3_compiler, "fetch_subject_visual_uri", lambda *a, **k: "")
    monkeypatch.setattr(v3_compiler, "fetch_satellite_tiles", lambda *a, **k: {"tiles": []})
    monkeypatch.setattr(
        v3_compiler,
        "fetch_anilist_anime_assets",
        lambda *a, **k: {"cover": "", "banner": "", "episodes": [], "characters": {}},
    )

    for niche, stypes in v3_compiler.CHANNEL_SCENE_TYPES.items():
        beats = [{
            "anchor": f"BEAT {i+1}",
            "narration": "Fast kinetic regression check.",
            "scene_type": st,
            "metric_big": "$9B",
            "metric_label": "METRIC LABEL",
            "left_label": "LEFT",
            "right_label": "RIGHT",
            "headline": "HEADLINE TEST",
            "bubble_text": "WAIT WHAT?!",
            "stamp_text": "APPROVED!",
            "start_val": "$9B",
            "end_val": "$0",
            "drop_badge": "-99%",
            "lon": 33.74,
            "lat": 21.87,
            "highlight_iso": ["EGY", "SDN"],
        } for i, st in enumerate(stypes)]
        voice = {
            "duration_sec": len(beats) * 4.0,
            "words": [{"word": "TEST", "start": i * 4.0 + 0.2, "end": i * 4.0 + 1.2} for i in range(len(beats))],
            "segment_timings": [{"start": i * 4.0, "end": (i + 1) * 4.0} for i in range(len(beats))],
        }
        script = {
            "v3_engine": True,
            "niche": niche,
            "series_name": "Death Note",
            "part_num": 1,
            "total_parts": 4,
            "beats": beats,
        }
        payload = v3_compiler.compile_v3_payload(niche, script, voice)
        res = run_deterministic_stage_qa(payload, v3_compiler.SCENE_STAGE_HTML, tmp_path / niche, niche=niche)
        assert res["scene_errors"] == [], f"{niche} JS errors: {res['scene_errors']}"
        assert res["passed"] is True, f"{niche} failed beats: {res['beat_reasons']}"



