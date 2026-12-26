"""Phase 4: Auto-discover draft facts from NASA API and Wikipedia REST API."""

import json
import re
import sqlite3
import time
from typing import Any
from urllib.parse import quote
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
from app.db import insert_fact


USER_AGENT = "AutoShorts-Engine/1.0 (educational fact videos; contact@autoshorts.dev)"
_HEADERS = {"User-Agent": USER_AGENT}


def _fetch_json(url: str, timeout: int = 15) -> Any:
    """Fetch JSON from URL with User-Agent header."""
    req = Request(url, headers=_HEADERS)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# NASA APOD (Astronomy Picture of the Day) — free, no key required
# ---------------------------------------------------------------------------

def fetch_nasa_apod_facts(count: int = 5, api_key: str = "DEMO_KEY") -> list[dict[str, Any]]:
    """
    Fetch recent Astronomy Picture of the Day entries from NASA.
    Uses DEMO_KEY (30 req/hr, 50 req/day) which is enough for draft discovery.
    Returns list of draft fact dicts ready for insert.
    """
    url = f"https://api.nasa.gov/planetary/apod?count={count}&api_key={api_key}"
    try:
        data = _fetch_json(url, timeout=20)
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return [{"error": str(exc)}]

    facts = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        title = entry.get("title", "").strip()
        explanation = entry.get("explanation", "").strip()
        date = entry.get("date", "")
        if not title or not explanation:
            continue

        # Extract numbers from explanation
        numbers = re.findall(r'\b\d[\d,]*\.?\d*\b', explanation)
        # Filter to interesting numbers (> 2 digits or decimal)
        key_numbers = [n for n in numbers if len(n.replace(",", "").replace(".", "")) > 2][:5]

        # Extract capitalized proper nouns (simple heuristic)
        words = explanation.split()
        entities = []
        for w in words:
            clean = w.strip(".,!?;:\"'()")
            if clean and clean[0].isupper() and len(clean) > 2 and clean not in {
                "The", "This", "That", "These", "Those", "And", "But", "For",
                "Its", "Each", "Some", "Many", "All", "One", "Two", "Three",
            }:
                if clean not in entities:
                    entities.append(clean)
        entities = entities[:8]

        facts.append({
            "niche": "space",
            "title": title[:200],
            "claim_text": explanation[:500],
            "key_numbers": key_numbers,
            "named_entities": entities,
            "source_name": "NASA APOD",
            "source_url": f"https://apod.nasa.gov/apod/ap{date.replace('-', '')[2:]}.html" if date else "https://apod.nasa.gov/",
        })

    return facts


# ---------------------------------------------------------------------------
# Wikipedia REST API — free, no key required
# ---------------------------------------------------------------------------

def _wiki_search(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Search Wikipedia via official MediaWiki Action API and return {title, description, pageid}."""
    url = (
        "https://en.wikipedia.org/w/api.php"
        f"?action=query&list=search&srsearch={quote(query)}&srlimit={limit}&format=json"
    )
    try:
        data = _fetch_json(url, timeout=15)
        pages = data.get("query", {}).get("search", [])
        results = []
        for p in pages[:limit]:
            results.append({
                "title": p.get("title", ""),
                "description": "",
                "pageid": str(p.get("pageid", "")),
            })
        return results
    except Exception:
        return []


def _wiki_extract(title: str) -> str:
    """Get plain-text extract of a Wikipedia article."""
    safe_title = quote(title.replace(" ", "_"))
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{safe_title}"
    try:
        data = _fetch_json(url, timeout=15)
        return data.get("extract", "")
    except Exception:
        return ""


def fetch_space_wiki_facts(topics: list[str] | None = None, per_topic: int = 3) -> list[dict[str, Any]]:
    """Fetch space-related facts from Wikipedia."""
    if topics is None:
        topics = [
            "Solar System", "Black hole", "Neutron star", "Exoplanet",
            "Mars exploration", "Jupiter", "Saturn rings", "Milky Way",
            "Space station", "Apollo program",
        ]

    facts = []
    for topic in topics:
        related = _wiki_search(topic, limit=per_topic)
        for page in related:
            if not page["title"]:
                continue
            extract = _wiki_extract(page["title"])
            if not extract or len(extract) < 50:
                continue

            # Extract numbers
            numbers = re.findall(r'\b\d[\d,]*\.?\d*\b', extract)
            key_numbers = [n for n in numbers if len(n.replace(",", "").replace(".", "")) > 2][:5]

            # Extract entities
            words = extract.split()
            entities = []
            for w in words:
                clean = w.strip(".,!?;:\"'()")
                if clean and clean[0].isupper() and len(clean) > 2 and clean not in {
                    "The", "This", "That", "These", "Those", "And", "But", "For",
                    "Its", "Each", "Some", "Many",
                }:
                    if clean not in entities:
                        entities.append(clean)
            entities = entities[:8]

            facts.append({
                "niche": "space",
                "title": page["title"][:200],
                "claim_text": extract[:500],
                "key_numbers": key_numbers,
                "named_entities": entities,
                "source_name": "Wikipedia",
                "source_url": f"https://en.wikipedia.org/wiki/{page['title'].replace(' ', '_')}",
            })
        time.sleep(0.5)  # Be polite to Wikipedia

    return facts


def fetch_football_wiki_facts(topics: list[str] | None = None, per_topic: int = 3) -> list[dict[str, Any]]:
    """Fetch historical football facts from Wikipedia (no current/live data)."""
    if topics is None:
        topics = [
            "1966 FIFA World Cup", "1970 FIFA World Cup Final",
            "Pelé", "Diego Maradona", "1950 FIFA World Cup",
            "Hand of God goal", "Miracle of Bern",
            "History of association football",
            "UEFA Champions League records", "FIFA World Cup records",
        ]

    facts = []
    for topic in topics:
        related = _wiki_search(topic, limit=per_topic)
        for page in related:
            if not page["title"]:
                continue
            extract = _wiki_extract(page["title"])
            if not extract or len(extract) < 50:
                continue

            numbers = re.findall(r'\b\d[\d,]*\.?\d*\b', extract)
            key_numbers = [n for n in numbers if len(n.replace(",", "").replace(".", "")) > 2][:5]

            words = extract.split()
            entities = []
            for w in words:
                clean = w.strip(".,!?;:\"'()")
                if clean and clean[0].isupper() and len(clean) > 2 and clean not in {
                    "The", "This", "That", "These", "Those", "And", "But", "For",
                    "Its", "Each", "Some", "Many",
                }:
                    if clean not in entities:
                        entities.append(clean)
            entities = entities[:8]

            facts.append({
                "niche": "football",
                "title": page["title"][:200],
                "claim_text": extract[:500],
                "key_numbers": key_numbers,
                "named_entities": entities,
                "source_name": "Wikipedia",
                "source_url": f"https://en.wikipedia.org/wiki/{page['title'].replace(' ', '_')}",
            })
        time.sleep(0.5)

    return facts


# ---------------------------------------------------------------------------
# Viral Idea Generator (Mind-bending theories, What-Ifs, Absurd Comparisons)
# ---------------------------------------------------------------------------

def generate_viral_ideas(niche: str, count: int = 6) -> list[dict[str, Any]]:
    """
    Use Gemini to generate high-CTR viral video ideas grounded in real verifiable facts:
    - Space: generational what-ifs, mind-bending cosmic theories, absurd scale comparisons
    - Football: generational what-ifs, absurd stat comparisons, forgotten World Cup/UCL stories
    """
    from pydantic import BaseModel, Field
    from google import genai
    from google.genai import types
    from app.config import get_gemini_api_keys, get_settings

    class ViralIdea(BaseModel):
        title: str = Field(description="High-curiosity short video idea title (max 120 chars)")
        claim_text: str = Field(description="2-4 concrete, factually accurate sentences with real numbers and entities backing this idea")
        key_numbers: list[str] = Field(description="Exact numbers used in claim_text")
        named_entities: list[str] = Field(description="Exact proper nouns used in claim_text")
        source_name: str = Field(description="Authoritative source name (e.g. NASA, ESA, FIFA, UEFA)")
        source_url: str = Field(description="Reference URL")

    class ViralIdeaBatch(BaseModel):
        ideas: list[ViralIdea]

    settings = get_settings()
    keys = get_gemini_api_keys(settings)
    if not keys:
        return []

    niche_guides = {
        "space": (
            "SPACE & COSMOS: Focus on generational 'What-If' scenarios, absurd cosmic scale comparisons, "
            "mind-bending astrophysics theories (time dilation, rogue planets, black hole spaghettification, "
            "heat death, cosmic voids), and paradoxical space facts. Ground every idea in real astrophysics numbers."
        ),
        "football": (
            "FOOTBALL STADIUMS (80%) & MYSTERIES (20%): Prioritize awe-inspiring stadium architecture and "
            "engineering marvels (Tottenham, Stadium 974, Sapporo Dome, Veltins-Arena, Santiago Bernabeu underground pitch, "
            "Mercedes-Benz Stadium, Rungrado May Day), plus bizarre historical rules/World Cup mysteries. "
            "NEVER generate mundane current fixture/group draw news or scores."
        ),
        "dark_anime": (
            "DARK ANIME & MANGA ARCS / LORE: Focus on grim iconic anime story arcs (Berserk, Evangelion, Death Note, "
            "Attack on Titan, Monster, Chainsaw Man, Jujutsu Kaisen, Lain), studio truths, and banned episodes."
        ),
        "geopolitics_jh": (
            "GEOPOLITICS, WARS, CONFLICTS & BORDERS (JOHNNY HARRIS STYLE): Focus on famous wars, naval blockades, "
            "military campaigns, tactical battles (Falklands War, Winter War, Six-Day War, Suez Crisis, Dien Bien Phu, "
            "DMZ), strange enclaves/borders, maritime chokepoints, and resource conflicts backed by verifiable history."
        ),
        "sarcastic_cartoon": (
            "SARCASTIC CARTOON STORYTIME: Focus on absurd real-life historical blunders, ironic corporate fails, "
            "and bizarre everyday logic gaps told with sharp, deadpan sarcasm while staying factual."
        ),
        "internet_drama": (
            "INTERNET ANARCHIST STYLE — CREATOR DOWNFALLS & SCANDALS: Focus on how famous YouTubers, Twitch/Kick "
            "streamers, speedrunners, and internet empires destroyed themselves (peak fame -> fatal mistake/leak -> "
            "community unraveling -> ruins). NO dry server/Linux security CVE stories."
        ),
    }
    niche_guide = niche_guides.get(niche, niche_guides["space"])

    prompt = f"""Generate {count} TOP-NOTCH viral YouTube Shorts / Reels video ideas for a {niche} channel.
{niche_guide}

REQUIREMENTS:
1. Do NOT write boring Wikipedia summaries. Every idea must have an irresistible curiosity angle.
2. Every claim_text must contain ONLY true, verifiable facts, exact numbers, and real entities.
3. All key_numbers and named_entities in claim_text MUST be listed in key_numbers and named_entities."""

    last_exc = None
    for key in keys:
        try:
            client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
            resp = client.models.generate_content(
                model=settings.gemini_writer_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ViralIdeaBatch,
                    temperature=0.85,
                ),
            )
            batch = resp.parsed or ViralIdeaBatch.model_validate_json(resp.text)
            return [
                {
                    "niche": niche,
                    "title": item.title[:200],
                    "claim_text": item.claim_text[:600],
                    "key_numbers": item.key_numbers,
                    "named_entities": item.named_entities,
                    "source_name": item.source_name,
                    "source_url": item.source_url,
                }
                for item in batch.ideas
            ]
        except Exception as exc:
            last_exc = exc
            continue
    return [{"error": str(last_exc)}]


# ---------------------------------------------------------------------------
# Bulk import helper
# ---------------------------------------------------------------------------

def import_discovered_facts(
    conn: sqlite3.Connection,
    facts: list[dict[str, Any]],
    *,
    skip_errors: bool = True,
    auto_verify: bool = False,
) -> dict[str, Any]:
    """
    Insert discovered facts as 'draft' (or 'verified' when auto_verify=True).
    Returns {inserted: int, skipped: int, errors: list[str]}.
    """
    inserted = 0
    skipped = 0
    errors: list[str] = []
    target_status = "verified" if auto_verify else "draft"
    verified_by = "auto" if auto_verify else None

    for f in facts:
        if "error" in f:
            errors.append(f["error"])
            continue
        try:
            # Check for duplicate by title + niche
            existing = conn.execute(
                "SELECT id FROM facts WHERE niche = ? AND title = ?",
                (f["niche"], f["title"]),
            ).fetchone()
            if existing:
                skipped += 1
                continue

            insert_fact(
                conn,
                niche=f["niche"],
                title=f["title"],
                claim_text=f["claim_text"],
                key_numbers=f.get("key_numbers", []),
                named_entities=f.get("named_entities", []),
                source_name=f["source_name"],
                source_url=f["source_url"],
                status=target_status,
                verified_by=verified_by,
                series_key=f.get("series_key"),
                part_num=f.get("part_num"),
                total_parts=f.get("total_parts"),
            )
            inserted += 1
        except Exception as exc:
            if skip_errors:
                errors.append(f"Failed to insert '{f.get('title', '?')}': {exc}")
            else:
                raise

    conn.commit()
    return {"inserted": inserted, "skipped": skipped, "errors": errors}


def fetch_player_image_data_uri(player_name: str, timeout: int = 10) -> str | None:
    """Fetch a crisp, high-res Wikipedia/Wikimedia Commons portrait as a base64 data URI."""
    import base64
    import re

    name = (player_name or "").strip()
    if not name:
        return None
    slug = quote(name.replace(" ", "_"), safe="")
    summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        req = Request(summary_url, headers={"User-Agent": "AutoShortsEngine/1.0"})
        with urlopen(req, timeout=timeout) as resp:
            summary = json.loads(resp.read().decode("utf-8"))
        orig = summary.get("originalimage") or {}
        thumb = summary.get("thumbnail") or {}

        # Reject tiny thumbnails or ultra-wide banners/SVGs so only crisp portraits are used
        w = int(orig.get("width") or thumb.get("width") or 0)
        h = int(orig.get("height") or thumb.get("height") or 0)
        if w < 300 or h < 300 or (h > 0 and (w / h) > 1.75):
            return None

        thumb_src = thumb.get("source") or ""
        orig_src = orig.get("source") or ""
        # Prefer an 800px Wikimedia thumbnail for fast crisp rendering, falling back to originalimage
        hi_thumb = re.sub(r"/\d+px-", "/800px-", thumb_src) if "/thumb/" in thumb_src else ""
        candidates = [u for u in (hi_thumb, orig_src, thumb_src) if u and not u.lower().endswith(".svg")]

        for img_url in candidates:
            try:
                img_req = Request(img_url, headers={"User-Agent": "AutoShortsEngine/1.0"})
                with urlopen(img_req, timeout=timeout) as img_resp:
                    ctype = (img_resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
                    if not ctype.startswith("image/"):
                        continue
                    raw = img_resp.read(2 * 1024 * 1024 + 1)
                if raw and 8192 <= len(raw) <= 2 * 1024 * 1024:
                    b64 = base64.b64encode(raw).decode("ascii")
                    return f"data:{ctype};base64,{b64}"
            except Exception:
                continue
        return None
    except Exception:
        return None


