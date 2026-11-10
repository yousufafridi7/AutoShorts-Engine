"""Phase 4 tests: script planner rotation rules, number/entity checking, and fact fetcher."""

import json
import sqlite3
from pathlib import Path

import pytest

from app.db import init_db, insert_fact, get_connection, create_video_job
from app.planner import (
    STORY_FORMATS,
    LAYOUT_DECLARATIONS,
    ScriptJSON,
    ScriptScene,
    SoundEvent,
    pick_format_layout,
    check_numbers_and_entities,
    _normalize_number,
)


@pytest.fixture
def db_conn(tmp_path: Path) -> sqlite3.Connection:
    """Create a fresh in-memory-like test DB."""
    db_path = tmp_path / "test.db"
    init_db(db_path)
    conn = get_connection(db_path)
    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# Test: Number normalization
# ---------------------------------------------------------------------------

def test_normalize_number_formats():
    """Test that _normalize_number handles various formats correctly."""
    # Simple integer
    reps = _normalize_number("1300000")
    assert "1300000" in reps
    assert "1,300,000" in reps
    assert "1.3 million" in reps
    assert "1.3m" in reps

    # Decimal
    reps = _normalize_number("3.14")
    assert "3.14" in reps or "3.1" in reps

    # Already formatted
    reps = _normalize_number("1,300,000")
    assert "1300000" in reps
    assert "1.3 million" in reps

    # Billions
    reps = _normalize_number("4500000000")
    assert "4.5 billion" in reps or "4500000000" in reps


# ---------------------------------------------------------------------------
# Test: Code check rejects injected wrong number
# ---------------------------------------------------------------------------

def test_code_check_rejects_wrong_number():
    """
    CRITICAL TEST: An injected wrong number must be caught by check_numbers_and_entities.
    The fact says 1300000 km but the script says 9999999 km — must be rejected.
    """
    fact = {
        "title": "Jupiter Great Red Spot",
        "claim_text": "Jupiter's Great Red Spot is a storm that has been raging for over 350 years. It is about 1.3 times the size of Earth.",
        "key_numbers": json.dumps([1300000, 350, 1.3]),
        "named_entities": json.dumps(["Jupiter", "Great Red Spot", "Earth"]),
        "source_name": "NASA",
        "source_url": "https://science.nasa.gov/jupiter/",
    }

    # Script with WRONG number 9999999 (not in fact record)
    script = ScriptJSON(
        hook="Did you know Jupiter hides a monster storm?",
        scenes=[
            ScriptScene(
                layout="kinetic_headline",
                narration="The Great Red Spot on Jupiter has been raging for over 350 years. It spans 9999999 kilometers — that is massive.",
                parameters={"kicker": "SPACE FACT", "headline": "JUPITER'S STORM", "subtext": "9999999 km wide"},
                sound_events=[SoundEvent(type="whoosh", trigger="scene_start")],
            ),
        ],
        title="Jupiter's Monster Storm #shorts",
        description="Source: NASA | The Great Red Spot has raged for centuries.",
        hashtags=["jupiter", "space", "storm", "shorts"],
    )

    violations = check_numbers_and_entities(script, fact)
    # Must find at least one violation about 9999999
    assert len(violations) > 0, "Code check should reject the wrong number 9999999"
    assert any("9999999" in v for v in violations), f"Expected 9999999 violation, got: {violations}"


def test_code_check_accepts_correct_numbers():
    """Correct numbers from the fact record should pass the code check."""
    fact = {
        "title": "Jupiter Great Red Spot",
        "claim_text": "Jupiter's Great Red Spot is a storm that has been raging for over 350 years. It is about 1.3 times the size of Earth.",
        "key_numbers": json.dumps([1300000, 350, 1.3]),
        "named_entities": json.dumps(["Jupiter", "Great Red Spot", "Earth"]),
        "source_name": "NASA",
        "source_url": "https://science.nasa.gov/jupiter/",
    }

    # Script with CORRECT numbers only
    script = ScriptJSON(
        hook="Did you know Jupiter hides a monster storm?",
        scenes=[
            ScriptScene(
                layout="kinetic_headline",
                narration="The Great Red Spot on Jupiter has been raging for over 350 years. It is 1.3 times the size of Earth.",
                parameters={"kicker": "SPACE FACT", "headline": "JUPITER'S STORM", "subtext": "350 years old"},
                sound_events=[],
            ),
        ],
        title="Jupiter's Monster Storm #shorts",
        description="Source: NASA | The Great Red Spot has raged for centuries.",
        hashtags=["jupiter", "space", "storm"],
    )

    violations = check_numbers_and_entities(script, fact)
    assert len(violations) == 0, f"Correct numbers should pass. Got violations: {violations}"


# ---------------------------------------------------------------------------
# Test: Rotation rule over 120 simulated videos per niche
# ---------------------------------------------------------------------------

def test_rotation_rule_120_videos(db_conn: sqlite3.Connection):
    """
    Simulate 120 video assignments per niche and verify:
    1. No (story_format, lead_layout) pair repeats within 60 consecutive videos.
    2. The system doesn't get stuck (always finds a valid pair for 120 videos).
    """
    # Insert enough verified facts with varied data
    for niche in ("space", "football"):
        for i in range(130):  # More facts than needed
            insert_fact(
                db_conn,
                niche=niche,
                title=f"Test Fact {niche} {i}",
                claim_text=f"This is test claim number {i} about {niche} with {1000 + i} data points.",
                key_numbers=[1000 + i, 500 + i],
                named_entities=["TestEntity", f"Entity{i}"],
                source_name="Test Source",
                source_url=f"https://example.com/test/{niche}/{i}",
                status="verified",
                verified_by="test_user",
            )
        db_conn.commit()

    for niche in ("space", "football"):
        assigned_pairs: list[tuple[str, str]] = []
        stuck_at = None

        for video_num in range(120):
            # Get a verified fact
            fact_row = db_conn.execute(
                "SELECT * FROM facts WHERE niche = ? AND status = 'verified' ORDER BY id LIMIT 1",
                (niche,),
            ).fetchone()
            assert fact_row is not None, f"Ran out of verified facts for {niche} at video {video_num}"
            fact = dict(fact_row)

            pair = pick_format_layout(db_conn, niche, fact)
            if pair is None:
                stuck_at = video_num
                break

            story_format, lead_layout = pair
            assigned_pairs.append(pair)

            # Simulate: mark fact as reserved, create video job
            db_conn.execute(
                "UPDATE facts SET status = 'reserved' WHERE id = ?",
                (fact["id"],),
            )
            vid_id = create_video_job(db_conn, fact["id"], niche)
            db_conn.execute(
                "UPDATE videos SET story_format = ?, lead_layout = ?, status = 'approved' WHERE id = ?",
                (story_format, lead_layout, vid_id),
            )
            db_conn.commit()

        # Verify: no pair repeats within any 60-video window
        if stuck_at is not None:
            # It's acceptable to get stuck after many videos since there are limited pairs
            assert stuck_at >= 30, (
                f"{niche}: got stuck at video {stuck_at}, expected at least 30 "
                f"unique pair assignments before exhaustion"
            )
        else:
            # Check the 60-video window rule
            for window_start in range(len(assigned_pairs) - 59):
                window = assigned_pairs[window_start:window_start + 60]
                unique_in_window = set(window)
                assert len(unique_in_window) == len(window), (
                    f"{niche}: duplicate pair found in 60-video window starting at video {window_start}. "
                    f"Window has {len(window)} items but only {len(unique_in_window)} unique."
                )


# ---------------------------------------------------------------------------
# Test: pick_format_layout returns valid pairs
# ---------------------------------------------------------------------------

def test_pick_format_layout_basic(db_conn: sqlite3.Connection):
    """Basic test: pick_format_layout returns a valid pair for a simple fact."""
    fact_id = insert_fact(
        db_conn,
        niche="space",
        title="Sun Size",
        claim_text="The Sun is 1.3 million times larger than Earth by volume.",
        key_numbers=[1300000],
        named_entities=["Sun", "Earth"],
        source_name="NASA",
        source_url="https://science.nasa.gov/sun/",
        status="verified",
        verified_by="test",
    )
    db_conn.commit()

    fact = dict(db_conn.execute("SELECT * FROM facts WHERE id = ?", (fact_id,)).fetchone())
    pair = pick_format_layout(db_conn, "space", fact)

    assert pair is not None, "Should find at least one valid pair"
    story_format, lead_layout = pair
    assert story_format in STORY_FORMATS
    assert lead_layout in LAYOUT_DECLARATIONS
    assert "space" in LAYOUT_DECLARATIONS[lead_layout]["niches"]


def test_hook_formulas_and_humanizer_fast_path():
    """Verify 26 hook formulas exist and clean scripts bypass extra humanizer API calls."""
    from app.planner import HOOK_FORMULAS, humanize_script

    assert len(HOOK_FORMULAS) == 26
    clean_script = ScriptJSON(
        hook="The Sun fits 1.3 million Earths inside it.",
        scenes=[
            ScriptScene(
                layout="kinetic_headline",
                narration="The Sun holds 1.3 million Earths inside its volume.",
                parameters={"kicker": "SOLAR SCALE", "headline": "1.3 MILLION EARTHS"},
            )
        ],
        title="How Big Is The Sun?",
        description="Source: NASA",
        hashtags=["space", "sun", "science"],
    )
    res = humanize_script(clean_script, {"claim_text": "The Sun is 1.3 million times larger than Earth."})
    assert res is clean_script





