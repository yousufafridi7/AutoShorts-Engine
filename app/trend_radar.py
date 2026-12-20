"""Zero-slop live Trend & Idea Radar for all 6 English AutoShorts channels.

Pulls real, up-to-date signals strictly via free public endpoints (stdlib only):
- Google News RSS, BBC RSS, NASA RSS, Anime News Network RSS
- Reddit top monthly JSON feeds (human-upvoted viral hooks)
- Hacker News top stories API
- Wikimedia Top Viewed Yesterday API
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.channels import ALL_NICHES

USER_AGENT = "AutoShorts-TrendRadar/2.0 (editorial research; +https://github.com/yousufafridi7/AutoShorts-Engine)"
_HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json, application/xml, text/xml, */*"}

BANNED_SLOP_PATTERNS = (
    r"\b10 facts\b",
    r"\btop\s+\d+\b",
    r"\byou won'?t believe\b",
    r"\bmind[- ]?blowing\b",
    r"\bbuckle up\b",
    r"\bdaily discussion\b",
    r"\bweekly discussion\b",
    r"\bmegathread\b",
    r"\bmatch thread\b",
    r"\bpost[- ]?match thread\b",
    r"\bfree talk\b",
    r"\b\[spoiler\]",
    r"\bmod announcement\b",
    r"\bmeta:\s",
    r"\bask me anything\b|\bama\b",
    r"\blive thread\b",
)
_BANNED_RE = re.compile("|".join(BANNED_SLOP_PATTERNS), re.IGNORECASE)

UNCLE_NEWS_BLOCKED_DOMAINS = (
    "ca.gov",
    "cbp.gov",
    ".gov",
    "boredpanda.com",
    "ndtv.com",
    "indiatimes.com",
    "adelaidenow.com",
    "businessupturn.com",
    "elconstitucional",
    "usmuslims",
    "dongqiudi",
    "dailymail.co.uk",
    "thesun.co.uk",
    "mirror.co.uk",
    "express.co.uk",
    "msn.com",
    "yahoo.com",
)
_BOX_SCORE_RE = re.compile(r"\b\d+\s*[-–]\s*\d+\b.*(?:win|loss|beat|stun|draw|defeat|thrash)", re.IGNORECASE)
_BOX_SCORE_ALT_RE = re.compile(r"(?:win|loss|beat|stun|draw|defeat).*\b\d+\s*[-–]\s*\d+\b", re.IGNORECASE)


def is_blocked_uncle_source(url: str = "", source_name: str = "", title: str = "") -> bool:
    """Block .gov press releases, clickbait/SEO tabloid blogs, and routine match box-scores."""
    hay = f"{url} {source_name}".lower()
    for dom in UNCLE_NEWS_BLOCKED_DOMAINS:
        if dom == ".gov":
            if re.search(r"\.gov(?:/|$|\s|\))", hay):
                return True
        elif dom in hay:
            return True
    if title and (_BOX_SCORE_RE.search(title) or _BOX_SCORE_ALT_RE.search(title)):
        return True
    return False

CONFLICT_HOOK_WORDS = (
    "banned",
    "collapsed",
    "leaked",
    "secret",
    "billion",
    "million",
    "trillion",
    "never",
    "first",
    "refused",
    "caught",
    "stole",
    "record",
    "lawsuit",
    "quietly",
    "vanished",
    "why",
    "how",
    "shock",
    "crisis",
    "exposed",
    "scandal",
    "fraud",
    "backlash",
    "fired",
    "resigned",
    "shutdown",
    "sanctions",
    "chokepoint",
    "treaty",
    "border",
    "strait",
    "war",
    "hoax",
)

STOP_ENTITIES = {
    "The", "This", "That", "These", "Those", "And", "But", "For", "With",
    "From", "Into", "Over", "Under", "After", "Before", "When", "Where",
    "What", "Why", "How", "Who", "New", "Breaking", "Report", "Watch",
    "Just", "Now", "Says", "Said", "Year", "Years", "Day", "Days", "More",
    "Here", "Their", "There", "About", "Could", "Would", "Should",
}


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    cleaned = re.sub(r"<[^>]+>", " ", unescaped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _fetch_text(url: str, timeout: int = 12) -> str:
    req = Request(url, headers=_HEADERS)
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _extract_numbers(text: str) -> list[str]:
    nums = re.findall(r"\$?\b\d[\d,]*\.?\d*\s*(?:billion|million|trillion|%|km|mph|x|B|M|K)?\b", text, re.IGNORECASE)
    out: list[str] = []
    for n in nums:
        clean = n.strip()
        if clean and clean not in out:
            out.append(clean)
    return out[:6]


def _extract_entities(text: str) -> list[str]:
    tokens = re.findall(r"\b[A-Z][A-Za-z0-9\-']{2,}(?:\s+[A-Z][A-Za-z0-9\-']{2,}){0,2}\b", text)
    out: list[str] = []
    for t in tokens:
        clean = t.strip()
        if clean in STOP_ENTITIES or clean.split()[0] in STOP_ENTITIES:
            continue
        if clean not in out:
            out.append(clean)
    return out[:8]


def _normalize_title_key(title: str) -> str:
    t = re.sub(r"\s*-\s*[A-Za-z0-9 .&|']+$", "", title).strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _clean_news_title(title: str) -> str:
    """Strip trailing ' - Source Name' from Google News RSS titles."""
    return re.sub(r"\s+-\s+[^-]{2,40}$", "", _strip_html(title)).strip()


def is_anti_slop_clean(title: str, summary: str = "") -> bool:
    """Reject generic AI-slop, forum meta threads, and empty clickbait."""
    clean_t = _strip_html(title)
    clean_s = _strip_html(summary)
    if len(clean_t) < 22 or len(clean_t) > 220:
        return False
    combined = f"{clean_t} {clean_s}"
    if _BANNED_RE.search(combined):
        return False
    has_num = bool(_extract_numbers(combined))
    has_ent = bool(_extract_entities(combined))
    return has_num or has_ent


def score_idea_candidate(
    title: str,
    summary: str = "",
    *,
    upvotes: int = 0,
    is_timely: bool = False,
) -> float:
    """Rank candidates by human interest, specificity, conflict, and freshness."""
    combined = f"{title} {summary}".lower()
    score = 0.0
    if upvotes > 0:
        score += min(40.0, (upvotes ** 0.5) * 0.45)
    nums = _extract_numbers(f"{title} {summary}")
    score += min(18.0, len(nums) * 6.0)
    ents = _extract_entities(f"{title} {summary}")
    score += min(12.0, len(ents) * 2.5)
    hits = sum(1 for w in CONFLICT_HOOK_WORDS if re.search(rf"\b{re.escape(w)}\b", combined))
    score += min(24.0, hits * 4.5)
    if is_timely:
        score += 10.0
    if "$" in f"{title} {summary}" or "billion" in combined or "million" in combined:
        score += 6.0
    return round(score, 2)


def parse_rss_xml(xml_text: str, source_fallback: str = "RSS") -> list[dict[str, Any]]:
    """Parse RSS 2.0 or Atom XML safely into raw candidate dicts."""
    items: list[dict[str, Any]] = []
    if not xml_text.strip():
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    now = datetime.now(timezone.utc)
    # RSS 2.0 <item>
    for el in root.findall(".//item"):
        title = _clean_news_title(el.findtext("title") or "")
        link = (el.findtext("link") or "").strip()
        desc = _strip_html(el.findtext("description") or "")
        pub_raw = (el.findtext("pubDate") or "").strip()
        src_el = el.find("source")
        src_name = _strip_html(src_el.text) if src_el is not None and src_el.text else source_fallback
        is_timely = False
        if pub_raw:
            try:
                dt = parsedate_to_datetime(pub_raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                is_timely = (now - dt.astimezone(timezone.utc)) <= timedelta(days=21)
            except Exception:
                pass
        if title and link.startswith("http"):
            items.append({
                "title": title,
                "summary": desc[:480] or title,
                "url": link,
                "source_name": src_name[:60],
                "upvotes": 0,
                "is_timely": is_timely,
                "freshness": "timely" if is_timely else "evergreen",
            })

    # Atom <entry> fallback
    if not items:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for el in root.findall(".//a:entry", ns) or root.findall(".//entry"):
            t_el = el.find("a:title", ns) or el.find("title")
            l_el = el.find("a:link", ns) or el.find("link")
            s_el = el.find("a:summary", ns) or el.find("summary") or el.find("a:content", ns) or el.find("content")
            title = _clean_news_title(t_el.text if t_el is not None and t_el.text else "")
            link = (l_el.attrib.get("href", "") if l_el is not None else "").strip()
            desc = _strip_html(s_el.text if s_el is not None and s_el.text else "")
            if title and link.startswith("http"):
                items.append({
                    "title": title,
                    "summary": desc[:480] or title,
                    "url": link,
                    "source_name": source_fallback,
                    "upvotes": 0,
                    "is_timely": True,
                    "freshness": "timely",
                })
    return items


def parse_reddit_json(json_text: str, subreddit: str) -> list[dict[str, Any]]:
    """Parse Reddit listing JSON into raw candidate dicts."""
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError:
        return []
    children = (data.get("data") or {}).get("children") or []
    items: list[dict[str, Any]] = []
    for ch in children:
        post = ch.get("data") or {}
        if post.get("stickied") or post.get("over_18"):
            continue
        title = _strip_html(post.get("title") or "")
        selftext = _strip_html(post.get("selftext") or "")
        permalink = post.get("permalink") or ""
        ext_url = (post.get("url") or "").strip()
        url = ext_url if ext_url.startswith("http") and "reddit.com" not in ext_url else (
            f"https://www.reddit.com{permalink}" if permalink else ""
        )
        score = int(post.get("score") or 0)
        created_utc = float(post.get("created_utc") or 0)
        is_timely = False
        if created_utc > 0:
            age_days = (datetime.now(timezone.utc).timestamp() - created_utc) / 86400.0
            is_timely = age_days <= 21
        if title and url.startswith("http"):
            items.append({
                "title": title,
                "summary": (selftext or title)[:480],
                "url": url,
                "source_name": f"Reddit r/{subreddit}",
                "upvotes": score,
                "is_timely": is_timely,
                "freshness": "timely" if is_timely else "evergreen",
            })
    return items


def _google_news_rss(query: str) -> str:
    return f"https://news.google.com/rss/search?q={quote(query)}&hl=en-US&gl=US&ceid=US:en"


NICHE_SOURCES: dict[str, dict[str, Any]] = {
    "space": {
        "rss": [
            ("Google News Space", _google_news_rss('NASA OR "black hole" OR exoplanet OR SpaceX OR "James Webb" when:14d')),
            ("NASA Breaking", "https://www.nasa.gov/rss/dyn/breaking_news.rss"),
        ],
        "reddit": ["space"],
    },
    "football": {
        "rss": [
            ("Google News Football", _google_news_rss('"Champions League" OR FIFA OR "Premier League" record OR scandal OR tactical when:14d')),
            ("BBC Sport Football", "https://feeds.bbci.co.uk/sport/football/rss.xml"),
        ],
        "reddit": ["soccer"],
    },
    "dark_anime": {
        "rss": [
            ("Anime News Network", "https://www.animenewsnetwork.com/all/rss.xml?ann-edition=us"),
            ("Google News Anime", _google_news_rss('anime studio OR manga controversy OR "dark anime" record when:30d')),
        ],
        "reddit": ["anime"],
    },
    "geopolitics_jh": {
        "rss": [
            ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
            ("Google News Geopolitics", _google_news_rss('geopolitics OR chokepoint OR sanctions OR border OR strait OR "central bank" when:14d')),
        ],
        "reddit": ["geopolitics", "Economics"],
    },
    "sarcastic_cartoon": {
        "rss": [
            ("Google News Bizarre", _google_news_rss('bizarre OR "turns out" OR absurd corporate blunder when:30d')),
        ],
        "reddit": ["nottheonion", "todayilearned"],
    },
    "internet_drama": {
        "rss": [
            ("Google News Creator Drama", _google_news_rss('YouTuber OR streamer controversy OR backlash OR downfall when:14d')),
        ],
        "reddit": ["youtubedrama", "SubredditDrama"],
        "hn": True,
    },
}


def _fetch_hn_drama_candidates(limit: int = 12) -> list[dict[str, Any]]:
    """Pull Hacker News top stories filtered for creator/platform/tech blowups."""
    keywords = ("youtube", "tiktok", "twitch", "openai", "google", "meta", "scam", "lawsuit", "ban", "leak", "crash", "fraud", "down", "backlash")
    try:
        ids = json.loads(_fetch_text("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=10))[:25]
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for item_id in ids:
        if len(out) >= limit:
            break
        try:
            it = json.loads(_fetch_text(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json", timeout=6))
        except Exception:
            continue
        title = _strip_html(str((it or {}).get("title") or ""))
        url = str((it or {}).get("url") or f"https://news.ycombinator.com/item?id={item_id}").strip()
        score = int((it or {}).get("score") or 0)
        if title and any(k in title.lower() for k in keywords):
            out.append({
                "title": title,
                "summary": f"{title} (Hacker News score: {score}).",
                "url": url,
                "source_name": "Hacker News",
                "upvotes": score,
                "is_timely": True,
                "freshness": "timely",
            })
    return out


def fetch_wiki_trending_topics(limit: int = 20) -> list[dict[str, Any]]:
    """Fetch yesterday's top English Wikipedia pages to spot real search spikes."""
    day = datetime.now(timezone.utc).date() - timedelta(days=1)
    url = (
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
        f"en.wikipedia/all-access/{day.year:04d}/{day.month:02d}/{day.day:02d}"
    )
    skip = {"Main_Page", "Special:Search", "Wikipedia:Featured_pictures"}
    try:
        data = json.loads(_fetch_text(url, timeout=10))
        articles = data["items"][0]["articles"]
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for art in articles:
        name = str(art.get("article") or "")
        if not name or name in skip or ":" in name:
            continue
        title = name.replace("_", " ")
        out.append({
            "title": title,
            "views": int(art.get("views") or 0),
            "url": f"https://en.wikipedia.org/wiki/{quote(name)}",
        })
        if len(out) >= limit:
            break
    return out


def fetch_live_trending_ideas(niche: str, count: int = 8) -> list[dict[str, Any]]:
    """Fetch, filter, score, and deduplicate real live trending ideas for one channel."""
    cfg = NICHE_SOURCES.get(niche)
    if not cfg:
        return []

    raw_candidates: list[dict[str, Any]] = []

    for src_name, url in cfg.get("rss", []):
        try:
            xml_text = _fetch_text(url, timeout=12)
            raw_candidates.extend(parse_rss_xml(xml_text, source_fallback=src_name))
        except (HTTPError, URLError, TimeoutError, OSError):
            continue

    for sub in cfg.get("reddit", []):
        r_url = f"https://www.reddit.com/r/{sub}/top.json?t=month&limit=15"
        try:
            raw_candidates.extend(parse_reddit_json(_fetch_text(r_url, timeout=12), sub))
        except (HTTPError, URLError, TimeoutError, OSError):
            continue

    if cfg.get("hn"):
        raw_candidates.extend(_fetch_hn_drama_candidates(limit=10))

    seen_titles: set[str] = set()
    seen_urls: set[str] = set()
    ranked: list[dict[str, Any]] = []

    for c in raw_candidates:
        title = _strip_html(c.get("title", ""))[:200]
        summary = _strip_html(c.get("summary", ""))[:580]
        url = str(c.get("url") or "").strip()
        if not title or not url.startswith("http"):
            continue
        if not is_anti_slop_clean(title, summary):
            continue
        if is_blocked_uncle_source(url, str(c.get("source_name") or ""), title):
            continue
        tk = _normalize_title_key(title)
        if not tk or tk in seen_titles or url in seen_urls:
            continue
        seen_titles.add(tk)
        seen_urls.add(url)

        score = score_idea_candidate(
            title,
            summary,
            upvotes=int(c.get("upvotes") or 0),
            is_timely=bool(c.get("is_timely")),
        )
        ranked.append({
            "niche": niche,
            "title": title,
            "claim_text": summary if len(summary) >= 24 else title,
            "key_numbers": _extract_numbers(f"{title} {summary}"),
            "named_entities": _extract_entities(f"{title} {summary}") or [niche.replace("_", " ").title()],
            "source_name": c.get("source_name", "Live Radar"),
            "source_url": url,
            "trend_score": score,
            "freshness": c.get("freshness", "evergreen"),
        })

    ranked.sort(key=lambda x: x["trend_score"], reverse=True)
    return ranked[:count]


def fetch_all_channels_radar(per_channel: int = 5) -> dict[str, list[dict[str, Any]]]:
    """Scan live trending ideas across all 6 English AutoShorts channels."""
    return {niche: fetch_live_trending_ideas(niche, count=per_channel) for niche in ALL_NICHES}
