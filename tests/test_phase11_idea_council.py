"""Phase 11: 4-Agent Idea Council tests (uncle-news blocklist, 70/30 mix, >=8.0 gate, Jaccard dedup)."""

from __future__ import annotations

from pathlib import Path

from app.channels import get_channel
from app.db import get_connection, init_db, insert_fact
from app.idea_council import (
    enforce_evergreen_timely_ratio,
    is_near_duplicate,
    run_idea_council,
)
from app.trend_radar import is_blocked_uncle_source


def test_locked_short_channel_names() -> None:
    assert get_channel("dark_anime")["label"] == "YAMI"
    assert get_channel("geopolitics_jh")["label"] == "MAPIT"
    assert get_channel("sarcastic_cartoon")["label"] == "SNARK"
    assert get_channel("internet_drama")["label"] == "CLIPD"


def test_uncle_news_domain_and_box_score_blocklist() -> None:
    assert is_blocked_uncle_source("https://www.ca.gov/news/123", "California State Portal", "Cleanup") is True
    assert is_blocked_uncle_source("https://www.cbp.gov/newsroom/local", "CBP", "Seizure") is True
    assert is_blocked_uncle_source("https://www.boredpanda.com/movie-mistake", "Bored Panda", "Mistake") is True
    assert is_blocked_uncle_source("https://sports.ndtv.com/x", "NDTV Sports", "Controversy") is True
    assert is_blocked_uncle_source("https://timesofindia.indiatimes.com/x", "Indiatimes", "Drama") is True
    assert is_blocked_uncle_source(
        "https://www.example-sports.com/story",
        "Sports",
        "Real Madrid maintain record with 4-2 Arsenal win",
    ) is True

    # High-signal sources MUST pass
    assert is_blocked_uncle_source("https://www.occrp.org/en/investigations/bcci", "OCCRP", "How $20B vanished") is False
    assert is_blocked_uncle_source("https://en.wikipedia.org/wiki/Bir_Tawil", "Wikipedia Vault", "Land nobody claims") is False


def test_70_30_evergreen_timely_ratio_and_jaccard_dedup() -> None:
    pool = [
        {"title": f"Evergreen {i}", "bucket": "evergreen", "source_url": f"https://eg/{i}"}
        for i in range(10)
    ] + [
        {"title": f"Timely {i}", "bucket": "timely", "source_url": f"https://tm/{i}"}
        for i in range(10)
    ]
    picked = enforce_evergreen_timely_ratio(pool, count=10, evergreen_ratio=0.70)
    assert len(picked) == 10
    eg_cnt = sum(1 for p in picked if p["bucket"] == "evergreen")
    tm_cnt = sum(1 for p in picked if p["bucket"] == "timely")
    assert eg_cnt == 7
    assert tm_cnt == 3

    existing = ["Why the Back-Pass Rule Changed Football in 1992"]
    assert is_near_duplicate("Why the Back-Pass Rule Changed Football Forever in 1992", existing) is True
    assert is_near_duplicate("How One Belgian Town Has 22 Separate Borders", existing) is False


def test_run_idea_council_offline_end_to_end_with_dedup_and_gate(tmp_path: Path) -> None:
    db_path = tmp_path / "council.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        insert_fact(
            conn,
            niche="geopolitics_jh",
            title="Bir Tawil — The 2,060 sq km Desert Nobody Wants",
            claim_text="Egypt and Sudan both reject Bir Tawil.",
            key_numbers=["2,060"],
            named_entities=["Bir Tawil", "Egypt", "Sudan"],
            source_name="Wikipedia Vault",
            source_url="https://en.wikipedia.org/wiki/Bir_Tawil",
            status="verified",
        )
        conn.commit()

        def _fake_harvester(_niche: str, max_candidates: int = 18):
            return [
                {
                    "title": "Bir Tawil — The 2,060 sq km Desert Nobody Wants",
                    "summary": "Egypt and Sudan both reject Bir Tawil because of a 1902 treaty.",
                    "url": "https://en.wikipedia.org/wiki/Bir_Tawil",
                    "source_name": "Wikipedia Vault",
                    "upvotes": 4000,
                    "is_timely": False,
                    "bucket": "evergreen",
                },
                {
                    "title": "Baarle-Hertog has 22 Belgian enclaves inside one Dutch town",
                    "summary": "Medieval treaties split houses and cafes across 22 borders.",
                    "url": "https://en.wikipedia.org/wiki/Baarle-Hertog",
                    "source_name": "Wikipedia Vault",
                    "upvotes": 4500,
                    "is_timely": False,
                    "bucket": "evergreen",
                },
                {
                    "title": "OCCRP uncovers $2.3B shadow tanker sanctions network",
                    "summary": "Shell firms rerouted oil across 4 maritime chokepoints.",
                    "url": "https://www.occrp.org/en/shadow-tanker-network",
                    "source_name": "OCCRP",
                    "upvotes": 6000,
                    "is_timely": True,
                    "bucket": "timely",
                },
                {
                    "title": "CA.gov announces $46M river press release",
                    "summary": "Local agency press release.",
                    "url": "https://www.ca.gov/news/river",
                    "source_name": "CA.gov",
                    "upvotes": 100,
                    "is_timely": True,
                    "bucket": "timely",
                },
            ]

        approved = run_idea_council(
            "geopolitics_jh",
            count=4,
            conn=conn,
            use_llm=False,
            min_score=8.0,
            harvester_fn=_fake_harvester,
        )
        titles = [a["title"] for a in approved]
        assert not any("Bir Tawil" in t for t in titles), "Existing DB idea should be deduped"
        assert not any("CA.gov" in t for t in titles), "Uncle-news .gov must be blocked"
        assert any("Baarle-Hertog" in t for t in titles)
        assert any("OCCRP" in t for t in titles)
        assert all(a["council_score"] >= 8.0 for a in approved)
