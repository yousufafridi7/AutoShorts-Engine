"""Phase 10: Zero-slop Trend Radar filters, parsers, scoring, and Flask route tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import Settings
from app.db import create_user, get_connection, init_db
from app.trend_radar import (
    is_anti_slop_clean,
    parse_reddit_json,
    parse_rss_xml,
    score_idea_candidate,
)
from app.web import create_app


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        flask_env="testing",
        secret_key="test-secret-phase10",
        db_path=tmp_path / "radar.db",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        gemini_api_key="",
        gemini_writer_model="gemini-3.5-flash",
        gemini_checker_model="gemini-3.5-flash-lite",
        default_voice="am_michael",
        default_voice_speed=1.06,
        safe_top_px=250,
        safe_bottom_px=450,
        safe_right_px=160,
        halal_no_music=True,
    )


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m, "CSRF token not found"
    return m.group(1)


def test_anti_slop_filter_and_scorer() -> None:
    assert is_anti_slop_clean("Match Thread: Arsenal vs Chelsea") is False
    assert is_anti_slop_clean("10 Mind-Blowing Facts About Space You Won't Believe") is False
    assert is_anti_slop_clean("Daily Discussion Thread") is False
    assert is_anti_slop_clean("Short") is False

    good_title = "Why Panama Canal Drought Cut Shipping Transit by 36% in 2024"
    good_summary = "Global trade routes diverted billions in cargo around the chokepoint."
    assert is_anti_slop_clean(good_title, good_summary) is True

    high = score_idea_candidate(good_title, good_summary, upvotes=12000, is_timely=True)
    low = score_idea_candidate("Company updated settings today", "Minor tweak.", upvotes=0, is_timely=False)
    assert high > low + 30


def test_rss_and_reddit_parsers() -> None:
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>NASA James Webb Detects Water Vapor Around 2026 Exoplanet - Space.com</title>
      <link>https://example.com/jwst-water</link>
      <description>&lt;p&gt;Astronomers recorded &lt;b&gt;98%&lt;/b&gt; confidence.&lt;/p&gt;</description>
      <pubDate>Sun, 20 Dec 2026 08:00:00 GMT</pubDate>
      <source>Space.com</source>
    </item></channel></rss>"""
    parsed_rss = parse_rss_xml(rss, source_fallback="Fallback")
    assert len(parsed_rss) == 1
    assert parsed_rss[0]["title"].endswith("Exoplanet")
    assert "<p>" not in parsed_rss[0]["summary"]
    assert parsed_rss[0]["source_name"] == "Space.com"
    assert parsed_rss[0]["freshness"] == "timely"

    reddit_payload = json.dumps({
        "data": {
            "children": [
                {
                    "data": {
                        "title": "Japan rail operator loses $40 million after 12-second glitch",
                        "selftext": "Engineers discovered a rounding error.",
                        "permalink": "/r/nottheonion/comments/abc/test/",
                        "url": "https://example.com/rail",
                        "score": 18400,
                        "stickied": False,
                        "over_18": False,
                        "created_utc": 1797600000,
                    }
                },
                {
                    "data": {
                        "title": "Weekly Discussion Megathread",
                        "stickied": True,
                        "over_18": False,
                        "url": "https://reddit.com/r/x",
                    }
                },
            ]
        }
    })
    parsed_rd = parse_reddit_json(reddit_payload, "nottheonion")
    assert len(parsed_rd) == 1
    assert parsed_rd[0]["upvotes"] == 18400
    assert parsed_rd[0]["source_name"] == "Reddit r/nottheonion"


def test_flask_radar_route_imports_and_verifies(tmp_path: Path, monkeypatch) -> None:
    cfg = _make_settings(tmp_path)
    init_db(cfg.db_path)
    with get_connection(cfg.db_path) as conn:
        create_user(conn, "yousuf", "pass1234", role="owner")
        conn.commit()

    def _fake_radar(per_channel: int = 5):
        return {
            "geopolitics_jh": [
                {
                    "niche": "geopolitics_jh",
                    "title": "Why Suez Disruptions Rewired $1T in Global Shipping",
                    "claim_text": "Freight insurers doubled premiums across the Red Sea strait.",
                    "key_numbers": ["$1T"],
                    "named_entities": ["Suez", "Red Sea"],
                    "source_name": "BBC World",
                    "source_url": "https://www.bbc.com/news/world-suez-test",
                }
            ],
            "internet_drama": [
                {
                    "niche": "internet_drama",
                    "title": "How a 14M Subscriber Channel Collapsed in 72 Hours",
                    "claim_text": "Sponsor contract leak wiped out daily views overnight.",
                    "key_numbers": ["14M", "72"],
                    "named_entities": ["YouTube"],
                    "source_name": "Hacker News",
                    "source_url": "https://news.ycombinator.com/item?id=99999",
                }
            ],
        }

    import app.trend_radar as tr
    monkeypatch.setattr(tr, "fetch_all_channels_radar", _fake_radar)

    flask_app = create_app(cfg)
    client = flask_app.test_client()
    csrf = _extract_csrf(client.get("/login").get_data(as_text=True))
    client.post("/login", data={"csrf_token": csrf, "username": "yousuf", "password": "pass1234"})
    facts_html = client.get("/facts").get_data(as_text=True)
    assert "FETCH LIVE TRENDING (ALL 6 CHANNELS)" in facts_html

    csrf = _extract_csrf(facts_html)
    resp = client.post("/facts/radar", data={"csrf_token": csrf, "niche": "all"}, follow_redirects=True)
    assert resp.status_code == 200
    assert "imported &amp; auto-verified 2 idea(s)" in resp.get_data(as_text=True)

    with get_connection(cfg.db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM facts WHERE status = 'verified'").fetchone()[0]
        assert cnt == 2
