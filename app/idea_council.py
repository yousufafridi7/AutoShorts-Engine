"""4-Agent Idea Council for AutoShorts-Engine (70% Evergreen / 30% Timely, zero uncle news).

Agents:
1. High-Signal Harvester: Curated Wikipedia rabbit holes + high-bar Reddit + investigative RSS
   + YouTube benchmark outlier RSS + Wikimedia/HN major spikes (strict uncle-news blocklist).
2. Packaging & Angle Strategist (Gemini Free Tier): Rewrites raw signals into high-CTR creator
   titles, thumbnail hooks, and belief shifts.
3. Ruthless Virality Critic (Adversarial Gatekeeper): Scores 1-10 across CTR curiosity, visual
   fit, verifiability, and non-uncle-news; hard cutoff >= 8.0.
4. Fact-Packer, 70/30 Ratio Enforcer & Deduplicator: Jaccard dedup against SQLite + 70% evergreen
   / 30% timely balance.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field

from app.channels import ALL_NICHES
from app.config import get_gemini_api_keys, get_settings
from app.trend_radar import (
    _extract_entities,
    _extract_numbers,
    _fetch_text,
    _strip_html,
    fetch_wiki_trending_topics,
    is_anti_slop_clean,
    is_blocked_uncle_source,
    parse_reddit_json,
    parse_rss_xml,
    score_idea_candidate,
)

# ---------------------------------------------------------------------------
# Curated Evergreen Rabbit-Hole Pools & Benchmark Channels (Zero Uncle News)
# ---------------------------------------------------------------------------

EVERGREEN_WIKI_SEEDS: dict[str, list[str]] = {
    "space": [
        "Great Attractor",
        "Boötes Void",
        "Wow! signal",
        "Tabby's Star",
        "Oumuamua",
        "Rogue planet",
        "False vacuum",
        "Kugelblitz (astrophysics)",
        "Fermi paradox",
        "Magnetar",
        "Black hole information paradox",
        "Sputnik 1",
    ],
    "football": [
        "Tottenham Hotspur Stadium",
        "Stadium 974",
        "Veltins-Arena",
        "Sapporo Dome",
        "Santiago Bernabéu",
        "Mercedes-Benz Stadium",
        "Allianz Arena",
        "Wembley Stadium",
        "Rungrado 1st of May Stadium",
        "Maracanã",
        "Estadio Azteca",
        "Camp Nou",
        "Goal-line technology",
        "Back-pass rule",
        "Battle of Santiago (1962 FIFA World Cup)",
        "Barbados 4–2 Grenada",
        "Penalty card",
        "Disgrace of Gijón",
    ],
    "dark_anime": [
        "Electric Soldier Porygon",
        "Berserk (1997 TV series)",
        "Serial Experiments Lain",
        "Neon Genesis Evangelion",
        "Perfect Blue",
        "Akira (1988 film)",
        "Grave of the Fireflies",
        "Paranoia Agent",
        "Monster (manga)",
        "Texhnolyze",
    ],
    "geopolitics_jh": [
        "Falklands War",
        "Winter War",
        "Six-Day War",
        "Suez Crisis",
        "Battle of Dien Bien Phu",
        "Operation Praying Mantis",
        "Korean Demilitarized Zone",
        "Panama Canal",
        "Ferdinand Magellan",
        "Baarle-Hertog",
        "Bir Tawil",
        "Strait of Hormuz",
        "Strait of Malacca",
        "Suez Canal",
        "Diomede Islands",
        "Kaliningrad",
        "Sykes–Picot Agreement",
        "Diego Garcia",
        "Svalbard Treaty",
    ],
    "sarcastic_cartoon": [
        "Dancing plague of 1518",
        "Ten Cent Beer Night",
        "Disco Demolition Night",
        "War of the Bucket",
        "Kettle War",
        "Action Park",
        "Vasa (ship)",
        "Juicero",
        "Max Headroom signal hijacking",
        "Great Stink",
        "Tarrare",
        "Emperor Norton",
        "Timothy Dexter",
        "Toynbee tiles",
        "Cottingley Fairies",
        "Emu War",
        "1904 Summer Olympics marathon",
        "Pepsi, Where's My Jet?",
        "London Beer Flood",
        "Great Molasses Flood",
        "Operation Paul Bunyan",
        "Pig War (1859)",
        "Balloonfest '86",
        "Battle of Karánsebes",
        "New Coke",
    ],
    "internet_drama": [
        "Billy Mitchell (gamer)",
        "Logan Paul",
        "Twitch",
        "Rooster Teeth",
        "Dream (YouTuber)",
        "Cicada 3301",
        "Fyre Festival",
        "Bitconnect",
        "Theranos",
        "Google Stadia",
        "Quibi",
        "Clubhouse (app)",
        "MySpace",
        "Vine (service)",
        "FTX",
    ],
}

REDDIT_VAULTS: dict[str, list[tuple[str, int, str]]] = {
    "space": [("space", 2000, "timely"), ("todayilearned", 5000, "evergreen")],
    "football": [("HobbyDrama", 1200, "evergreen")],
    "dark_anime": [("anime", 1500, "timely"), ("HobbyDrama", 1200, "evergreen")],
    "geopolitics_jh": [("geopolitics", 1500, "timely"), ("todayilearned", 5000, "evergreen")],
    "sarcastic_cartoon": [("HobbyDrama", 1500, "evergreen"), ("todayilearned", 5000, "evergreen")],
    "internet_drama": [("HobbyDrama", 1500, "evergreen"), ("InternetMysteries", 800, "evergreen"), ("youtubedrama", 1500, "timely")],
}

INVESTIGATIVE_RSS: dict[str, list[tuple[str, str]]] = {
    "geopolitics_jh": [
        ("OCCRP", "https://www.occrp.org/en/feed"),
        ("Bellingcat", "https://www.bellingcat.com/feed/"),
        ("ProPublica", "https://www.propublica.org/feeds/propublica/main"),
    ],
    "internet_drama": [
        ("ProPublica", "https://www.propublica.org/feeds/propublica/main"),
    ],
}

# Benchmark YouTube channel IDs (free public RSS to spot proven high-CTR topic framing)
BENCHMARK_YT_CHANNELS: dict[str, list[str]] = {
    "space": ["UC-9b7aDP6ZN0coj9-xFnrtw"],
    "geopolitics_jh": ["UCmGSJVG3mCRXVOP4yZrU1Dw"],  # Johnny Harris
    "internet_drama": ["UCu6P_V9hP0L1P9pZ6B3wU7Q"],  # fallback-safe if unavailable
}

STOP_WORDS = {
    "the", "and", "for", "that", "this", "with", "from", "into", "over",
    "after", "before", "when", "where", "what", "why", "how", "who",
    "was", "were", "are", "is", "his", "her", "its", "their", "about",
    "how", "a", "an", "of", "in", "on", "to", "by", "at",
}

NICHE_RELEVANCE_TERMS: dict[str, tuple[str, ...]] = {
    "space": (
        "space", "planet", "star", "galaxy", "nebula", "cosmos", "cosmic", "black hole",
        "neutron", "pulsar", "supernova", "exoplanet", "orbit", "gravity", "telescope",
        "webb", "jwst", "hubble", "nasa", "moon", "mars", "jupiter", "saturn", "sun",
        "solar", "asteroid", "comet", "universe", "light-year", "light year", "voyager",
        "apollo", "rocket", "astronaut", "quasar", "void", "magnetar", "earth core",
    ),
    "football": (
        "football", "soccer", "fifa", "world cup", "uefa", "premier league", "stadium",
        "pitch", "goal", "goalkeeper", "striker", "referee", "red card", "yellow card",
        "penalty", "offside", "champions league", "match", "tournament", "bernabeu",
        "wembley", "tottenham", "maracana", "derby", "turf", "var", "back-pass",
    ),
    "geopolitics_jh": (
        "border", "country", "countries", "nation", "treaty", "strait", "canal", "island",
        "enclave", "exclave", "territory", "sovereignty", "geopolitics", "map", "colony",
        "shipping", "trade route", "expedition", "maritime", "bridge", "railway", "diplomacy",
        "sanction", "conflict", "war", "battle", "invasion", "siege", "blockade", "fleet",
        "army", "frontline", "naval", "airstrike", "ceasefire", "military", "dmz",
        "egypt", "sudan", "panama",
    ),
    "dark_anime": (
        "anime", "manga", "studio", "episode", "shonen", "seinen", "ghibli", "evangelion",
        "berserk", "death note", "attack on titan", "jujutsu", "sukuna", "naruto",
        "bleach", "chainsaw", "akira", "lain", "miyazaki", "otaku", "arc", "protagonist",
    ),
    "internet_drama": (
        "youtube", "youtuber", "creator", "streamer", "twitch", "kick", "tiktok", "twitter", "crypto",
        "scam", "fraud", "festival", "startup", "ceo", "lawsuit", "exposed", "drama",
        "internet", "online", "platform", "ftx", "theranos", "ban", "hack", "minecraft",
        "speedrun", "allegations", "downfall", "disgraced", "cancelled", "canceled",
    ),
    "sarcastic_cartoon": (
        "absurd", "ridiculous", "bizarre", "backfired", "war", "pepsi", "flood", "olympic",
        "balloon", "lottery", "sued", "stunt", "oops", "disaster", "weird", "hilarious",
        "mistake", "government", "company", "soda", "jet",
    ),
}

TRUSTED_NICHE_SOURCES: dict[str, tuple[str, ...]] = {
    "space": ("wikipedia vault", "reddit r/space", "nasa", "youtube benchmark"),
    "football": ("wikipedia vault", "fifa", "uefa", "stadiumdb", "real madrid"),
    "geopolitics_jh": ("wikipedia vault", "reddit r/geopolitics", "bellingcat", "occrp", "youtube benchmark"),
    "dark_anime": ("wikipedia vault", "reddit r/anime", "anime news network", "kodansha"),
    "internet_drama": ("wikipedia vault", "reddit r/youtubedrama", "reddit r/internetmysteries", "propublica", "hacker news"),
    "sarcastic_cartoon": ("wikipedia vault", "reddit r/hobbydrama"),
}


_CLIPD_NON_DRAMA_TECH_RE = re.compile(
    r"\b(?:anacron|openssh|systemd|linux kernel|ubuntu|debian|cve-\d+|xz utils|upstream|firmware patch|buffer overflow|kernel vulnerability)\b",
    re.IGNORECASE,
)


def is_on_niche_signal(niche: str, title: str, summary: str = "", source_name: str = "") -> bool:
    """Reject cross-topic viral spikes (celebrity actors/deaths/crypto) that don't match the channel."""
    hay = f"{title} {summary}".lower()
    if niche == "internet_drama" and _CLIPD_NON_DRAMA_TECH_RE.search(hay):
        return False
    src_l = (source_name or "").strip().lower()
    if any(ts in src_l for ts in TRUSTED_NICHE_SOURCES.get(niche, ())):
        if not (niche == "geopolitics_jh" and "crypto" in hay and not any(w in hay for w in ("border", "treaty", "sanction", "russia", "china", "iran"))):
            return True
    terms = NICHE_RELEVANCE_TERMS.get(niche, ())
    if not terms:
        return True
    return any(term in hay for term in terms)


# ---------------------------------------------------------------------------
# Pydantic Schemas for Agents 2 & 3
# ---------------------------------------------------------------------------

class PackagedIdea(BaseModel):
    title: str = Field(description="Curiosity-gap creator title, max 58 chars, NO colons, NO AI slop")
    thumbnail_hook: str = Field(description="2-3 punchy uppercase words for visual hook")
    belief_shift: str = Field(description="Before: viewer believes X -> After: viewer believes Y")
    claim_text: str = Field(description="1-2 crisp verifiable factual sentences grounded in the signal")
    bucket: str = Field(description="Exactly 'evergreen' or 'timely'")
    key_numbers: list[str] = Field(default_factory=list)
    named_entities: list[str] = Field(default_factory=list)
    source_name: str
    source_url: str


class CouncilPackagedBatch(BaseModel):
    ideas: list[PackagedIdea]


class CriticScore(BaseModel):
    title: str
    ctr_curiosity: float = Field(ge=1.0, le=10.0)
    visual_fit: float = Field(ge=1.0, le=10.0)
    verifiability: float = Field(ge=1.0, le=10.0)
    not_uncle_news: float = Field(ge=1.0, le=10.0)
    reason: str = Field(description="Short ruthless verdict")


class CouncilCritiqueBatch(BaseModel):
    verdicts: list[CriticScore]


# ---------------------------------------------------------------------------
# Agent 1: High-Signal Harvester
# ---------------------------------------------------------------------------

def _fetch_wiki_article_summary(title: str) -> dict[str, Any] | None:
    slug = quote(title.replace(" ", "_"), safe="")
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        data = json.loads(_fetch_text(url, timeout=8))
    except Exception:
        return None
    extract = _strip_html(str(data.get("extract") or ""))
    page_url = str(((data.get("content_urls") or {}).get("desktop") or {}).get("page") or f"https://en.wikipedia.org/wiki/{slug}")
    if len(extract) < 60:
        return None
    return {
        "title": str(data.get("title") or title),
        "summary": extract[:460],
        "url": page_url,
        "source_name": "Wikipedia Vault",
        "upvotes": 4000,
        "is_timely": False,
        "bucket": "evergreen",
    }


def _fetch_hn_high_bar(limit: int = 8, min_score: int = 200) -> list[dict[str, Any]]:
    try:
        ids = json.loads(_fetch_text("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=8))[:25]
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for iid in ids:
        if len(out) >= limit:
            break
        try:
            it = json.loads(_fetch_text(f"https://hacker-news.firebaseio.com/v0/item/{iid}.json", timeout=5))
        except Exception:
            continue
        score = int((it or {}).get("score") or 0)
        if score < min_score:
            continue
        title = _strip_html(str((it or {}).get("title") or ""))
        url = str((it or {}).get("url") or f"https://news.ycombinator.com/item?id={iid}").strip()
        if title and not is_blocked_uncle_source(url, "Hacker News", title):
            out.append({
                "title": title,
                "summary": f"{title} (HN {score} pts).",
                "url": url,
                "source_name": "Hacker News",
                "upvotes": score,
                "is_timely": True,
                "bucket": "timely",
            })
    return out


def fetch_youtube_benchmark_signals(niche: str, limit: int = 4) -> list[dict[str, Any]]:
    """Pull latest public uploads from curated benchmark channels via free XML RSS."""
    out: list[dict[str, Any]] = []
    for cid in BENCHMARK_YT_CHANNELS.get(niche, []):
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={quote(cid)}"
        try:
            items = parse_rss_xml(_fetch_text(url, timeout=8), source_fallback="YouTube Benchmark")
            for it in items[:limit]:
                it["bucket"] = "evergreen"
                it["upvotes"] = 3500
                out.append(it)
        except (HTTPError, URLError, TimeoutError, OSError):
            continue
    return out


def harvest_high_signal_candidates(
    niche: str,
    max_candidates: int = 18,
    *,
    exclude_titles: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Agent 1: Gemini-first discovery + curated Wikipedia/investigative vaults (zero uncle news)."""
    candidates: list[dict[str, Any]] = []
    seen_existing = [t.lower() for t in (exclude_titles or [])]

    # 0) Gemini-First Primary Idea Engine (powered by 3 rotated Gemini API keys)
    if get_gemini_api_keys():
        try:
            from app.fact_fetcher import generate_viral_ideas

            gem_ideas = generate_viral_ideas(niche, count=max(6, min(10, max_candidates // 2)))
            for gi in gem_ideas:
                if not isinstance(gi, dict) or gi.get("error"):
                    continue
                gt = _strip_html(str(gi.get("title") or ""))
                gs = _strip_html(str(gi.get("claim_text") or ""))
                gurl = str(gi.get("source_url") or "").strip()
                gsrc = str(gi.get("source_name") or "Gemini Idea Engine").strip()
                if not gt or not gs:
                    continue
                if seen_existing and (
                    any(gt.lower() in ex for ex in seen_existing)
                    or is_near_duplicate(gt, seen_existing, threshold=0.55)
                ):
                    continue
                if not gurl.startswith("http"):
                    gurl = f"https://en.wikipedia.org/wiki/{quote(gt.replace(' ', '_'), safe='')}"
                candidates.append({
                    "title": gt,
                    "summary": gs[:460],
                    "url": gurl,
                    "source_name": gsrc,
                    "upvotes": 9500,
                    "is_timely": False,
                    "bucket": "evergreen",
                })
        except Exception:
            pass

    # 1) Evergreen Wikipedia Rabbit-Hole Vaults (optional / strictly filtered supplement)
    wiki_limit = max(3, int(max_candidates * 0.40))
    wiki_count = 0
    for seed in EVERGREEN_WIKI_SEEDS.get(niche, []):
        if wiki_count >= wiki_limit:
            break
        seed_toks = _title_tokens(seed)
        if seen_existing and (
            any(seed.lower() in ex for ex in seen_existing)
            or (seed_toks and is_near_duplicate(seed, seen_existing, threshold=0.5))
        ):
            continue
        art = _fetch_wiki_article_summary(seed)
        if art:
            candidates.append(art)
            wiki_count += 1

    # 2) Investigative RSS (OCCRP / Bellingcat / ProPublica)
    for src_name, rss_url in INVESTIGATIVE_RSS.get(niche, []):
        try:
            items = parse_rss_xml(_fetch_text(rss_url, timeout=10), source_fallback=src_name)
            for it in items[:5]:
                it["bucket"] = "timely" if it.get("is_timely") else "evergreen"
                it["upvotes"] = 3000
                candidates.append(it)
        except (HTTPError, URLError, TimeoutError, OSError):
            continue

    # 3) High-Bar Reddit Vaults (strict upvote floors)
    for sub, min_up, default_bucket in REDDIT_VAULTS.get(niche, []):
        r_url = f"https://www.reddit.com/r/{sub}/top.json?t=month&limit=15"
        try:
            posts = parse_reddit_json(_fetch_text(r_url, timeout=10), sub)
            for p in posts:
                if int(p.get("upvotes") or 0) < min_up:
                    continue
                p["bucket"] = default_bucket
                candidates.append(p)
        except (HTTPError, URLError, TimeoutError, OSError):
            continue

    # 4) YouTube Benchmark RSS (framing signals)
    candidates.extend(fetch_youtube_benchmark_signals(niche, limit=3))

    # 5) Major Timely Spikes (HN >= 200 pts for internet_drama / space / geopolitics)
    if niche in ("internet_drama", "space", "geopolitics_jh"):
        candidates.extend(_fetch_hn_high_bar(limit=4, min_score=200))

    # 6) Wikimedia Top Viewed Yesterday — NEVER inject random trending/match news into football (stadium/mystery channel!)
    if niche in ("space", "geopolitics_jh", "internet_drama"):
        try:
            for wk in fetch_wiki_trending_topics(limit=12):
                t = wk["title"]
                if not is_anti_slop_clean(f"Why everyone is searching {t} right now"):
                    continue
                if not is_on_niche_signal(niche, t, t, "Wikimedia Trending"):
                    continue
                candidates.append({
                    "title": f"{t} ({wk['views']:,} Wiki views yesterday)",
                    "summary": f"{t} spiked to {wk['views']:,} Wikipedia views in 24 hours.",
                    "url": wk["url"],
                    "source_name": "Wikimedia Trending",
                    "upvotes": min(25000, wk["views"] // 50),
                    "is_timely": True,
                    "bucket": "timely",
                })
        except Exception:
            pass

    # Filter out uncle news, slop, and off-niche noise + deduplicate by URL/title
    clean: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_keys: set[str] = set()
    for c in candidates:
        title = _strip_html(str(c.get("title") or ""))
        summary = _strip_html(str(c.get("summary") or ""))
        url = str(c.get("url") or "").strip()
        src = str(c.get("source_name") or "")
        if not title or not url.startswith("http"):
            continue
        if is_blocked_uncle_source(url, src, title):
            continue
        if not is_anti_slop_clean(title, summary):
            continue
        if not is_on_niche_signal(niche, title, summary, src):
            continue
        key = _norm_title_key(title)
        if url in seen_urls or key in seen_keys:
            continue
        seen_urls.add(url)
        seen_keys.add(key)
        clean.append({**c, "title": title, "summary": summary, "url": url, "source_name": src})

    clean.sort(
        key=lambda x: (
            score_idea_candidate(
                x["title"],
                x["summary"],
                upvotes=int(x.get("upvotes") or 0),
                is_timely=bool(x.get("is_timely")),
            )
            + (5000.0 if (niche == "football" and any(k in f"{x['title']} {x['summary']}".lower() for k in ("stadium", "arena", "dome", "retractable", "pitch", "turf"))) else 0.0)
        ),
        reverse=True,
    )
    return clean[:max_candidates]


# ---------------------------------------------------------------------------
# Deduplication Helpers
# ---------------------------------------------------------------------------

def _norm_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _title_tokens(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 2 and w not in STOP_WORDS}


def is_near_duplicate(title: str, existing_titles: list[str], threshold: float = 0.65) -> bool:
    """Return True when normalized Jaccard token overlap exceeds threshold."""
    a = _title_tokens(title)
    if not a:
        return False
    for other in existing_titles:
        b = _title_tokens(other)
        if not b:
            continue
        overlap = len(a & b) / float(len(a | b))
        if overlap >= threshold:
            return True
    return False


# ---------------------------------------------------------------------------
# Agent 2: Packaging & Angle Strategist
# ---------------------------------------------------------------------------

CHANNEL_EDITORIAL_BRIEFS: dict[str, str] = {
    "space": "Astrophysics & cosmic What-Ifs (black holes, rogue planets, time dilation, Fermi paradox, deep time).",
    "football": "80% iconic STADIUM architecture/engineering marvels + 20% bizarre rule/World Cup mysteries. Reject mundane fixture news.",
    "geopolitics_jh": "Wars, military battles, naval blockades & border conflicts + strange enclaves/straits/treaties with clear geographic stakes.",
    "internet_drama": "Internet Anarchist style: how YouTubers, streamers, speedrunners, viral hoaxes, and online empires collapsed from peak fame to ruins. Reject dry server/CVE security news.",
    "dark_anime": "Dark psychological anime arcs (Berserk, Evangelion, Death Note, Attack on Titan, Monster, Chainsaw Man, Jujutsu Kaisen) + banned episodes / studio truths.",
    "sarcastic_cartoon": "Absurd real-life historical blunders, failed stunts, and ironic disasters told with deadpan sarcasm.",
}


def _fallback_package(candidates: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Deterministic creator-grade packaging when Gemini API key is unavailable."""
    out: list[dict[str, Any]] = []
    for c in candidates[:count]:
        raw_t = _strip_html(c["title"]).replace(":", " —")
        clean_t = raw_t[:58].strip()
        summary = _strip_html(c.get("summary") or raw_t)
        words = [w.upper() for w in re.findall(r"[A-Za-z0-9$%]+", clean_t) if len(w) > 2][:3]
        hook = " ".join(words) or "REAL STORY"
        out.append({
            "title": clean_t,
            "thumbnail_hook": hook,
            "belief_shift": f"Before: {clean_t} seems ordinary -> After: the real reason behind it",
            "claim_text": summary[:420] if len(summary) >= 24 else clean_t,
            "bucket": c.get("bucket") if c.get("bucket") in ("evergreen", "timely") else (
                "timely" if c.get("is_timely") else "evergreen"
            ),
            "key_numbers": _extract_numbers(f"{raw_t} {summary}"),
            "named_entities": _extract_entities(f"{raw_t} {summary}"),
            "source_name": c.get("source_name", "Archive"),
            "source_url": c["url"],
        })
    return out


def package_candidates_with_llm(
    niche: str,
    candidates: list[dict[str, Any]],
    *,
    count: int = 10,
    use_llm: bool = True,
) -> list[dict[str, Any]]:
    """Agent 2: Rewrite raw signals into high-CTR creator packaging (Gemini Free Tier)."""
    if not candidates:
        return []
    keys = get_gemini_api_keys() if use_llm else []
    if not keys:
        return _fallback_package(candidates, count)

    from google import genai
    from google.genai import types

    settings = get_settings()
    digest = json.dumps([
        {
            "title": c["title"],
            "summary": c["summary"][:260],
            "source_name": c["source_name"],
            "source_url": c["url"],
            "bucket": c.get("bucket", "evergreen"),
        }
        for c in candidates[:16]
    ], indent=2)

    editorial = CHANNEL_EDITORIAL_BRIEFS.get(niche, "")
    prompt = f"""You are a senior YouTube Packaging Strategist for the '{niche}' vertical channel.
CHANNEL EDITORIAL BRIEF: {editorial}
Turn the BEST {count} raw verified signals below into sharp, clickable, ZERO-AI-SLOP video pitches tailored to that exact brief.
Target mix: ~70% evergreen rabbit holes, ~30% major timely spikes.

RULES:
- Title: max 58 chars, curiosity-gap human phrasing. NO colons (:), NO "10 facts", NO "mind-blowing", NO boring news headlines.
- thumbnail_hook: 2-3 bold uppercase words.
- belief_shift: "Before: X -> After: Y".
- claim_text: 1-2 concrete factual sentences strictly grounded in the signal (preserve exact numbers & URLs!).
- Copy source_name and source_url verbatim from the input signal.

SIGNALS:
{digest}"""

    for key in keys:
        try:
            client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))
            resp = client.models.generate_content(
                model=settings.gemini_writer_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CouncilPackagedBatch,
                    temperature=0.65,
                ),
            )
            batch = resp.parsed or CouncilPackagedBatch.model_validate_json(resp.text)
            packaged = [item.model_dump() for item in batch.ideas]
            if packaged:
                return packaged
        except Exception:
            continue

    return _fallback_package(candidates, count)


# ---------------------------------------------------------------------------
# Agent 3: Ruthless Virality Critic (Hard >= 8.0 Gate)
# ---------------------------------------------------------------------------

def _fallback_critique(packaged: list[dict[str, Any]], min_score: float = 8.0, niche: str = "") -> list[dict[str, Any]]:
    """Deterministic critic scoring when Gemini API key is unavailable."""
    approved: list[dict[str, Any]] = []
    for p in packaged:
        title = p.get("title", "")
        claim = p.get("claim_text", "")
        url = p.get("source_url", "")
        src = p.get("source_name", "")
        if is_blocked_uncle_source(url, src, title) or not is_anti_slop_clean(title, claim):
            continue
        if niche and not is_on_niche_signal(niche, title, claim, src):
            continue
        has_num = 1.0 if p.get("key_numbers") else 0.0
        has_ent = 1.0 if p.get("named_entities") else 0.0
        base = 7.4 + (0.6 * has_num) + (0.4 * has_ent)
        if p.get("bucket") == "evergreen":
            base += 0.3
        if src in ("Wikipedia Vault", "OCCRP", "Bellingcat", "ProPublica", "Reddit r/HobbyDrama", "Reddit r/InternetMysteries"):
            base += 0.4
        avg = round(min(9.6, base), 2)
        if avg >= min_score:
            approved.append({
                **p,
                "council_score": avg,
                "critic_reason": "High-signal vault source with concrete hook and zero uncle-news markers.",
            })
    approved.sort(key=lambda x: x["council_score"], reverse=True)
    return approved


def critique_and_filter_ideas(
    niche: str,
    packaged: list[dict[str, Any]],
    *,
    min_score: float = 8.0,
    use_llm: bool = True,
) -> list[dict[str, Any]]:
    """Agent 3: Adversarial Virality Critic enforcing hard >= min_score (default 8.0/10) gate."""
    if not packaged:
        return []
    keys = get_gemini_api_keys() if use_llm else []
    if not keys:
        return _fallback_critique(packaged, min_score=min_score, niche=niche)

    from google import genai
    from google.genai import types

    settings = get_settings()
    payload = json.dumps([
        {
            "title": p["title"],
            "claim_text": p["claim_text"],
            "bucket": p["bucket"],
            "source_name": p["source_name"],
        }
        for p in packaged
    ], indent=2)

    editorial = CHANNEL_EDITORIAL_BRIEFS.get(niche, "")
    prompt = f"""You are a ruthless YouTube Virality Critic for '{niche}'. Be harsh — most ideas deserve 5-7.
STRICT CHANNEL FIT BRIEF: {editorial}
Score each idea 1.0-10.0 on:
- ctr_curiosity: Would a stranger immediately click this?
- visual_fit: Can our animated visual engine (3D stadiums/maps/war tables/evidence boards) make this look incredible?
- verifiability: Does it have real concrete facts, dates, or numbers?
- not_uncle_news: 10 if it matches the channel brief cleanly; 1-4 if off-tone, dry corporate/CVE news, routine politics, or boring match scores.

Return verdicts matching each title verbatim.

IDEAS:
{payload}"""

    for key in keys:
        try:
            client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))
            resp = client.models.generate_content(
                model=settings.gemini_checker_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CouncilCritiqueBatch,
                    temperature=0.2,
                ),
            )
            batch = resp.parsed or CouncilCritiqueBatch.model_validate_json(resp.text)
            verdict_map = {v.title.strip().lower(): v for v in batch.verdicts}
            kept: list[dict[str, Any]] = []
            for p in packaged:
                if is_blocked_uncle_source(p.get("source_url", ""), p.get("source_name", ""), p.get("title", "")):
                    continue
                if not is_on_niche_signal(niche, p.get("title", ""), p.get("claim_text", ""), p.get("source_name", "")):
                    continue
                v = verdict_map.get(p["title"].strip().lower())
                if not v:
                    continue
                avg = round((v.ctr_curiosity + v.visual_fit + v.verifiability + v.not_uncle_news) / 4.0, 2)
                if avg >= min_score and v.not_uncle_news >= min_score:
                    kept.append({**p, "council_score": avg, "critic_reason": v.reason})
            kept.sort(key=lambda x: x["council_score"], reverse=True)
            return kept
        except Exception:
            continue

    return _fallback_critique(packaged, min_score=min_score, niche=niche)


# ---------------------------------------------------------------------------
# Agent 4: Ratio Enforcer (70/30) & Deduplicator
# ---------------------------------------------------------------------------

def enforce_evergreen_timely_ratio(
    ideas: list[dict[str, Any]],
    count: int,
    evergreen_ratio: float = 0.70,
) -> list[dict[str, Any]]:
    """Select up to `count` ideas targeting ~70% evergreen / ~30% timely."""
    evergreen = [i for i in ideas if i.get("bucket") != "timely"]
    timely = [i for i in ideas if i.get("bucket") == "timely"]
    eg_target = round(count * evergreen_ratio)
    tm_target = max(0, count - eg_target)

    selected = evergreen[:eg_target] + timely[:tm_target]
    selected_urls = {i.get("source_url") for i in selected}
    # Backfill if one bucket had fewer items
    for pool in (evergreen[eg_target:], timely[tm_target:]):
        for item in pool:
            if len(selected) >= count:
                break
            if item.get("source_url") not in selected_urls:
                selected.append(item)
                selected_urls.add(item.get("source_url"))
    return selected[:count]


def run_idea_council(
    niche: str,
    count: int = 6,
    *,
    conn: sqlite3.Connection | None = None,
    use_llm: bool = True,
    min_score: float = 8.0,
    harvester_fn=None,
) -> list[dict[str, Any]]:
    """Run all 4 Idea Council agents for one AutoShorts channel."""
    existing_titles: list[str] = []
    if conn is not None:
        rows = conn.execute("SELECT title FROM facts WHERE niche = ?", (niche,)).fetchall()
        existing_titles = [str(r["title"]) for r in rows]

    if harvester_fn is not None:
        raw = harvester_fn(niche, max_candidates=max(14, count * 3))
    else:
        raw = harvest_high_signal_candidates(niche, max_candidates=max(14, count * 3), exclude_titles=existing_titles)
    if not raw:
        return []

    packaged = package_candidates_with_llm(niche, raw, count=max(count + 4, 8), use_llm=use_llm)
    approved = critique_and_filter_ideas(niche, packaged, min_score=min_score, use_llm=use_llm)

    deduped: list[dict[str, Any]] = []
    seen_titles = list(existing_titles)
    for item in approved:
        title = item["title"]
        if is_near_duplicate(title, seen_titles, threshold=0.65):
            continue
        seen_titles.append(title)
        deduped.append({
            "niche": niche,
            "title": title[:200],
            "claim_text": item["claim_text"][:580],
            "key_numbers": item.get("key_numbers", []),
            "named_entities": item.get("named_entities", []) or [niche.replace("_", " ").title()],
            "source_name": item.get("source_name", "Idea Council"),
            "source_url": item["source_url"],
            "bucket": item.get("bucket", "evergreen"),
            "freshness": item.get("bucket", "evergreen"),
            "trend_score": item.get("council_score", 8.0),
            "council_score": item.get("council_score", 8.0),
            "thumbnail_hook": item.get("thumbnail_hook", ""),
            "belief_shift": item.get("belief_shift", ""),
            "critic_reason": item.get("critic_reason", ""),
        })

    return enforce_evergreen_timely_ratio(deduped, count=count, evergreen_ratio=0.70)


def run_all_channels_council(
    per_channel: int = 5,
    *,
    conn: sqlite3.Connection | None = None,
    use_llm: bool = True,
    min_score: float = 8.0,
) -> dict[str, list[dict[str, Any]]]:
    """Run the 4-Agent Idea Council across all 6 English AutoShorts channels."""
    return {
        niche: run_idea_council(niche, count=per_channel, conn=conn, use_llm=use_llm, min_score=min_score)
        for niche in ALL_NICHES
    }
