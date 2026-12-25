"""Free media fetchers: Cloudflare Flux (cached), Esri satellite tiles, Carto labels, Wikimedia photos."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

CF_FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_SDXL_MODEL = "@cf/lykon/dreamshaper-8-lcm"
DEFAULT_UA = "AutoShortsEngine/1.0 (https://github.com/yousufafridi7/AutoShorts-Engine)"


class FluxQuotaExceededError(RuntimeError):
    """Raised when Cloudflare Workers AI returns HTTP 429 (daily 10,000 neuron limit reached)."""


def _get_cf_accounts(
    account_id: str | None = None,
    api_token: str | None = None,
) -> list[tuple[str, str]]:
    """Return ordered (account_id, api_token) pairs from args, CF_ACCOUNTS, or CF_ACCOUNT_ID/CF_API_TOKEN."""
    if account_id is not None or api_token is not None:
        a = (account_id or "").strip()
        t = (api_token or "").strip()
        return [(a, t)] if (a and t) else []

    raw_multi = os.environ.get("CF_ACCOUNTS", "").strip()
    accounts: list[tuple[str, str]] = []
    if raw_multi:
        for pair in raw_multi.split(","):
            if ":" not in pair:
                continue
            a, t = pair.split(":", 1)
            a, t = a.strip(), t.strip()
            if a and t:
                accounts.append((a, t))
    if accounts:
        return accounts

    a = os.environ.get("CF_ACCOUNT_ID", "").strip()
    t = os.environ.get("CF_API_TOKEN", "").strip()
    return [(a, t)] if (a and t) else []


def _is_valid_image_bytes(data: bytes) -> bool:
    if not data or len(data) < 2048:
        return False
    return (
        data[:2] == b"\xff\xd8"  # JPEG
        or data[:8] == b"\x89PNG\r\n\x1a\n"  # PNG
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")  # WebP
    )


def is_image_pure_for_channel(
    image_bytes: bytes,
    niche: str,
    query: str = "",
    *,
    shot_type: str = "auto",
    use_llm: bool = True,
    cache_dir: Path | None = None,
) -> tuple[bool, str]:
    """
    Pre-render binary image purity gate (rejects tiny/corrupt files, text infographics,
    watermarks, unrelated objects, and—for ground_photo queries—orbital/space shots & map diagrams).
    Verdicts are cached by content hash + niche + shot_type so each image is checked once.
    """
    if not _is_valid_image_bytes(image_bytes):
        return False, "invalid_or_tiny_image"

    cdir = cache_dir if cache_dir is not None else MEDIA_CACHE_DIR
    digest = hashlib.sha256(image_bytes + f"|v2|{niche}|{shot_type}".encode("utf-8")).hexdigest()[:16]
    cache_path = cdir / f"purity_{digest}.json"
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            return bool(cached.get("is_pure", True)), str(cached.get("reason", "cached"))
        except Exception:
            pass

    if not use_llm:
        return True, "deterministic_ok"

    try:
        from app.config import get_gemini_api_keys
        keys = get_gemini_api_keys()
        if not keys:
            return True, "purity_check_skipped_no_key"

        from google import genai
        from google.genai import types
        from pydantic import BaseModel

        class PurityVerdict(BaseModel):
            is_pure: bool
            has_text_or_infographic: bool
            has_watermark: bool
            is_unrelated_object: bool
            is_space_or_orbital_view: bool = False
            is_map_diagram: bool = False
            reason: str

        mime = "image/png" if image_bytes[:8] == b"\x89PNG\r\n\x1a\n" else (
            "image/webp" if image_bytes[:4] == b"RIFF" else "image/jpeg"
        )
        require_ground = (
            shot_type == "ground_photo"
            or (niche in ("geopolitics_jh", "football", "internet_drama") and shot_type != "space_photo")
        )
        ground_clause = (
            " ALSO set is_space_or_orbital_view=true if the image shows Earth from space/ISS/orbit/planet horizon, "
            "and is_map_diagram=true if it is a map, flag graphic, coat of arms, or diagram overlay."
            if require_ground
            else ""
        )
        prompt = (
            f"Inspect this candidate image for a '{niche}' documentary Short "
            f"(search query: '{query}', shot_type: '{shot_type}'). "
            "IMPORTANT: Real portraits, news photos, stadiums, or street scenes that naturally have incidental background text "
            "(such as a press conference logo wall behind a speaker, jersey sponsors, or street signs) ARE VALID (has_text_or_infographic=false, is_pure=true). "
            "ONLY set has_text_or_infographic=true if the image IS a text-only slide, infographic chart, tweet screenshot, meme caption, or book page. "
            "Set has_watermark=true for visible stock watermarks, and is_unrelated_object=true for totally off-topic objects (e.g. socks for a space query)."
            + ground_clause
        )
        last_err: Exception | None = None
        for key in keys:
            try:
                client = genai.Client(api_key=key)
                resp = client.models.generate_content(
                    model=os.environ.get("GEMINI_CHECKER_MODEL", "gemini-3.5-flash-lite"),
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type=mime),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=PurityVerdict,
                        temperature=0.0,
                    ),
                )
                verdict = resp.parsed or PurityVerdict.model_validate_json(resp.text)
                ok = bool(
                    verdict.is_pure
                    and not verdict.has_text_or_infographic
                    and not verdict.has_watermark
                    and not verdict.is_unrelated_object
                    and not (require_ground and (verdict.is_space_or_orbital_view or verdict.is_map_diagram))
                )
                reason = str(verdict.reason or ("ok" if ok else "rejected_by_vision"))[:200]
                try:
                    cdir.mkdir(parents=True, exist_ok=True)
                    cache_path.write_text(
                        json.dumps({"is_pure": ok, "reason": reason}),
                        encoding="utf-8",
                    )
                except OSError:
                    pass
                return ok, reason
            except Exception as exc:
                last_err = exc
                continue
        if last_err is not None:
            print(f"[Purity] skipped after error: {last_err}", flush=True)
        return True, "purity_check_skipped"
    except Exception as exc:
        print(f"[Purity] skipped non-fatal: {exc}", flush=True)
        return True, "purity_check_skipped"
_ROOT = Path(__file__).resolve().parent.parent
FLUX_CACHE_DIR = _ROOT / "output" / "flux_cache"
MAP_CACHE_DIR = _ROOT / "output" / "map_cache"
MEDIA_CACHE_DIR = _ROOT / "output" / "media_cache"


def _build_offline_anime_svg_uri(prompt: str) -> str:
    """Return a crisp dark moody anime rain-sky SVG data URI for offline/CI renders."""
    seed = sum(ord(ch) for ch in (prompt or "anime"))
    moon_x = 240 + (seed % 580)
    moon_y = 320 + ((seed * 3) % 240)
    accent = "#a855f7" if seed % 2 == 0 else "#38bdf8"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">'
        "<defs>"
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#05070d"/>'
        '<stop offset="55%" stop-color="#1b1035"/>'
        f'<stop offset="100%" stop-color="{accent}" stop-opacity="0.32"/>'
        "</linearGradient>"
        "</defs>"
        '<rect width="1080" height="1920" fill="url(#sky)"/>'
        f'<circle cx="{moon_x}" cy="{moon_y}" r="145" fill="{accent}" opacity="0.22"/>'
        f'<circle cx="{moon_x}" cy="{moon_y}" r="96" fill="#f8fafc" opacity="0.88"/>'
        '<path d="M0,1360 L140,1180 L230,1260 L370,1040 L520,1220 L690,1020 L840,1210 L960,1120 L1080,1280 L1080,1920 L0,1920 Z" fill="#090d16"/>'
        '<rect x="468" y="1090" width="144" height="310" rx="68" fill="#020617"/>'
        '<circle cx="540" cy="1028" r="64" fill="#020617"/>'
        f'<circle cx="540" cy="1028" r="66" fill="none" stroke="{accent}" stroke-width="4" opacity="0.55"/>'
        "</svg>"
    )
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _cache_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _http_get_bytes(url: str, timeout: int = 12) -> tuple[bytes, str]:
    req = Request(url, headers={"User-Agent": DEFAULT_UA})
    with urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        return resp.read(), ctype


def generate_anime_keyframe_uri(
    prompt: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
    model: str = CF_FLUX_MODEL,
    width: int = 768,
    height: int = 1152,
    fallback_to_sdxl: bool = True,
) -> str:
    """
    Generate a moody dark anime keyframe via Cloudflare Workers AI (multi-account
    rotation + optional SDXL fallback) cached under output/flux_cache/dark_anime/.
    Falls back cleanly to a deterministic SVG backdrop when CF credentials are unset.
    """
    style = (
        "dark cinematic seinen anime film still, moody high contrast chiaroscuro, "
        "deep indigo violet and eerie cyan rim lighting, detailed atmospheric background, "
        "vertical 9:16 composition, no text, no watermark, no speech bubbles"
    )
    uri = generate_themed_keyframe_uri(
        prompt,
        style,
        account_id=account_id,
        api_token=api_token,
        timeout=timeout,
        cache_dir=cache_dir if cache_dir is not None else (FLUX_CACHE_DIR / "dark_anime"),
        raise_on_429=raise_on_429,
        model=model,
        width=width,
        height=height,
        fallback_to_sdxl=fallback_to_sdxl,
    )
    return uri or _build_offline_anime_svg_uri(prompt)


def generate_themed_keyframe_uri(
    prompt: str,
    style_prefix: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
    model: str = CF_FLUX_MODEL,
    width: int = 768,
    height: int = 1152,
    fallback_to_sdxl: bool = False,
) -> str:
    """
    Generate a themed 9:16 keyframe via Cloudflare Workers AI with disk caching,
    multi-account rotation (CF_ACCOUNTS), and optional whole-video SDXL fallback.
    """
    accounts = _get_cf_accounts(account_id, api_token)
    if not accounts:
        return ""

    cdir = cache_dir if cache_dir is not None else FLUX_CACHE_DIR
    styled_prompt = f"{style_prefix}: {prompt[:320]}"
    model_chain = [model]
    if fallback_to_sdxl and model != CF_SDXL_MODEL:
        model_chain.append(CF_SDXL_MODEL)

    import time as _time
    hit_429 = False
    last_429_msg = ""

    for active_model in model_chain:
        ck = _cache_key(f"{active_model}|{width}x{height}|{styled_prompt}")
        cache_file = cdir / f"{ck}.jpg"
        legacy_file = cdir / f"{_cache_key(styled_prompt)}.jpg"
        if cache_file.exists() and cache_file.stat().st_size > 2048:
            b64 = base64.b64encode(cache_file.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        if active_model == CF_FLUX_MODEL and legacy_file.exists() and legacy_file.stat().st_size > 2048:
            b64 = base64.b64encode(legacy_file.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"

        payload_body: dict[str, Any] = {
            "prompt": styled_prompt,
            "steps": 4,
        }
        if active_model != CF_FLUX_MODEL and active_model != CF_SDXL_MODEL:
            payload_body["width"] = width
            payload_body["height"] = height
        body = json.dumps(payload_body).encode("utf-8")

        for acct, token in accounts:
            url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{active_model}"
            req = Request(
                url,
                data=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "User-Agent": DEFAULT_UA,
                },
                method="POST",
            )
            for attempt in range(2):
                try:
                    with urlopen(req, timeout=timeout) as resp:
                        raw = resp.read()
                    img_bytes: bytes | None = None
                    try:
                        payload = json.loads(raw.decode("utf-8"))
                        b64_img = (payload.get("result") or {}).get("image")
                        if b64_img:
                            img_bytes = base64.b64decode(b64_img)
                    except Exception:
                        if raw[:2] == b"\xff\xd8":
                            img_bytes = raw
                    if img_bytes and len(img_bytes) > 1024:
                        try:
                            cdir.mkdir(parents=True, exist_ok=True)
                            cache_file.write_bytes(img_bytes)
                        except OSError:
                            pass
                        return "data:image/jpeg;base64," + base64.b64encode(img_bytes).decode("ascii")
                except HTTPError as exc:
                    err_body = ""
                    try:
                        err_body = exc.read().decode("utf-8", errors="ignore")[:200]
                    except Exception:
                        pass
                    print(f"[Flux] {active_model} attempt {attempt+1} HTTP {exc.code}: {err_body}", flush=True)
                    if exc.code == 429:
                        hit_429 = True
                        last_429_msg = err_body
                        break  # immediately rotate to next account / model
                    if attempt < 1:
                        _time.sleep(2.0)
                except (URLError, TimeoutError, OSError) as exc:
                    print(f"[Flux] {active_model} attempt {attempt+1} net error: {exc}", flush=True)
                    if attempt < 1:
                        _time.sleep(2.0)

    if hit_429 and raise_on_429:
        raise FluxQuotaExceededError(f"Cloudflare Flux HTTP 429: {last_429_msg}")
    return ""


def generate_space_keyframe_uri(
    prompt: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
) -> str:
    """Generate photorealistic deep-space astrophotography keyframe for ORBX."""
    style = (
        "photorealistic NASA deep space astrophotography, cinematic IMAX cosmic scale, "
        "razor sharp starfield, volumetric nebula glow, dramatic cyan and molten amber lighting, "
        "vertical 9:16 composition, no text, no watermark"
    )
    return generate_themed_keyframe_uri(
        prompt,
        style,
        account_id=account_id,
        api_token=api_token,
        timeout=timeout,
        cache_dir=cache_dir if cache_dir is not None else (FLUX_CACHE_DIR / "space"),
        raise_on_429=raise_on_429,
    )


def generate_football_backdrop_uri(
    prompt: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
) -> str:
    """Generate moody floodlit dark football stadium backdrop for MatchMystery."""
    style = (
        "cinematic dark night football stadium documentary still, dramatic emerald turf floodlights "
        "cutting through stadium mist, shallow depth of field, moody high contrast broadcast photography, "
        "vertical 9:16 composition, no text, no logos, no watermark"
    )
    return generate_themed_keyframe_uri(
        prompt,
        style,
        account_id=account_id,
        api_token=api_token,
        timeout=timeout,
        cache_dir=cache_dir if cache_dir is not None else (FLUX_CACHE_DIR / "football"),
        raise_on_429=raise_on_429,
    )


def generate_comic_panel_uri(
    prompt: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
) -> str:
    """Generate bold satirical flat-vector comic panel illustration for SNARK."""
    style = (
        "bold flat-vector satirical comic illustration, thick black ink outlines, vibrant hazard yellow "
        "coral red and teal pop-art print style, expressive cartoon scene, vertical 9:16, "
        "no text, no speech bubbles, no watermark"
    )
    return generate_themed_keyframe_uri(
        prompt,
        style,
        account_id=account_id,
        api_token=api_token,
        timeout=timeout,
        cache_dir=cache_dir if cache_dir is not None else (FLUX_CACHE_DIR / "sarcastic_cartoon"),
        raise_on_429=raise_on_429,
    )


def _data_uri_to_bytes(uri: str) -> bytes:
    if not uri or "," not in uri:
        return b""
    try:
        return base64.b64decode(uri.split(",", 1)[1])
    except Exception:
        return b""


def fetch_anilist_anime_assets(
    anime_title: str,
    character_names: list[str] | None = None,
    *,
    timeout: int = 12,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Fetch free, unlimited official anime cover, banner, and character portraits
    from AniList GraphQL (0 Cloudflare neurons). Cached under output/media_cache/.
    """
    clean_title = (anime_title or "").strip()
    if not clean_title:
        return {"banner": "", "cover": "", "characters": {}}
    cdir = cache_dir if cache_dir is not None else MEDIA_CACHE_DIR
    want_chars = [c.strip() for c in (character_names or []) if c.strip()]

    meta_cache = cdir / f"anilist_v2_{_cache_key(clean_title.lower() + '|' + ','.join(want_chars).lower())}.json"
    meta: dict[str, Any] | None = None
    if meta_cache.exists():
        try:
            meta = json.loads(meta_cache.read_text(encoding="utf-8"))
        except Exception:
            meta = None

    if meta is None:
        gql = {
            "query": (
                "query ($search: String) { "
                "Media(search: $search, type: ANIME) { "
                "title { romaji } bannerImage coverImage { extraLarge large } "
                "streamingEpisodes { title thumbnail } "
                "characters(sort: ROLE, perPage: 16) { "
                "nodes { name { full } image { large } } } } }"
            ),
            "variables": {"search": clean_title},
        }
        try:
            req = Request(
                "https://graphql.anilist.co",
                data=json.dumps(gql).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 AutoShorts/1.0"},
                method="POST",
            )
            with urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            media = (raw.get("data") or {}).get("Media") or {}
            char_urls: dict[str, str] = {}
            for ch in ((media.get("characters") or {}).get("nodes") or []):
                nm = str(((ch.get("name") or {}).get("full") or "")).strip()
                iu = str(((ch.get("image") or {}).get("large") or "")).strip()
                if nm and iu:
                    char_urls[nm] = iu

            # Explicitly query any requested character missing from top 16
            for w in want_chars:
                if any(w.lower() in k.lower() for k in char_urls):
                    continue
                cq = {
                    "query": "query ($s: String) { Character(search: $s) { name { full } image { large } } }",
                    "variables": {"s": w},
                }
                try:
                    creq = Request(
                        "https://graphql.anilist.co",
                        data=json.dumps(cq).encode("utf-8"),
                        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 AutoShorts/1.0"},
                        method="POST",
                    )
                    with urlopen(creq, timeout=timeout) as cresp:
                        cres = json.loads(cresp.read().decode("utf-8"))
                    cnode = (cres.get("data") or {}).get("Character") or {}
                    iu = str(((cnode.get("image") or {}).get("large") or "")).strip()
                    if iu:
                        char_urls[w] = iu
                except Exception:
                    pass

            ep_urls: list[str] = []
            for ep in (media.get("streamingEpisodes") or []):
                tu = str((ep or {}).get("thumbnail") or "").strip()
                if tu and tu not in ep_urls:
                    ep_urls.append(tu)
                if len(ep_urls) >= 6:
                    break

            meta = {
                "banner_url": str(media.get("bannerImage") or ""),
                "cover_url": str(((media.get("coverImage") or {}).get("extraLarge") or (media.get("coverImage") or {}).get("large") or "")),
                "char_urls": char_urls,
                "ep_urls": ep_urls,
            }
            try:
                cdir.mkdir(parents=True, exist_ok=True)
                meta_cache.write_text(json.dumps(meta), encoding="utf-8")
            except OSError:
                pass
        except Exception:
            return {"banner": "", "cover": "", "characters": {}}

    banner_uri = _download_image_as_data_uri(meta.get("banner_url", ""), cdir, timeout) if meta.get("banner_url") else ""
    cover_uri = _download_image_as_data_uri(meta.get("cover_url", ""), cdir, timeout) if meta.get("cover_url") else ""
    chars_out: dict[str, str] = {}
    for nm, u in (meta.get("char_urls") or {}).items():
        uri = _download_image_as_data_uri(u, cdir, timeout)
        if uri:
            chars_out[nm] = uri
    episodes_out: list[str] = []
    for eu in (meta.get("ep_urls") or [])[:6]:
        uri = _download_image_as_data_uri(eu, cdir, timeout)
        if uri:
            episodes_out.append(uri)
    return {"banner": banner_uri, "cover": cover_uri, "characters": chars_out, "episodes": episodes_out}


def fetch_nasa_space_photo_uri(
    query: str,
    *,
    timeout: int = 12,
    cache_dir: Path | None = None,
    verify_purity: bool = True,
) -> str:
    """
    Fetch a real, free, unlimited NASA Hubble/JWST/mission JPEG from images-api.nasa.gov (0 CF neurons).
    Optionally runs the cached binary purity gate to skip infographics/unrelated photos.
    """
    clean_q = (query or "").strip()
    if not clean_q:
        return ""
    cdir = cache_dir if cache_dir is not None else MEDIA_CACHE_DIR
    meta_cache = cdir / f"nasa_query_{_cache_key(clean_q.lower())}.txt"
    if meta_cache.exists():
        cached_url = meta_cache.read_text(encoding="utf-8").strip()
        if cached_url:
            uri = _download_image_as_data_uri(cached_url, cdir, timeout)
            if uri and (not verify_purity or is_image_pure_for_channel(_data_uri_to_bytes(uri), "space", clean_q, cache_dir=cdir)[0]):
                return uri

    api_url = f"https://images-api.nasa.gov/search?q={quote(clean_q)}&media_type=image&page_size=6"
    try:
        raw, _ = _http_get_bytes(api_url, timeout=timeout)
        data = json.loads(raw.decode("utf-8"))
        items = (data.get("collection") or {}).get("items") or []
        for item in items:
            links = item.get("links") or []
            for lnk in links:
                href = str(lnk.get("href") or "")
                low = href.lower().split("?")[0]
                if href and (low.endswith(".jpg") or low.endswith(".jpeg") or low.endswith(".png")):
                    uri = _download_image_as_data_uri(href, cdir, timeout)
                    if not uri:
                        continue
                    if verify_purity:
                        ok, reason = is_image_pure_for_channel(_data_uri_to_bytes(uri), "space", clean_q, cache_dir=cdir)
                        if not ok:
                            print(f"[Purity] NASA skipped '{clean_q}' candidate: {reason}", flush=True)
                            continue
                    try:
                        cdir.mkdir(parents=True, exist_ok=True)
                        meta_cache.write_text(href, encoding="utf-8")
                    except OSError:
                        pass
                    return uri
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return ""


def _lonlat_to_tile_float(lon: float, lat: float, zoom: int) -> tuple[float, float]:
    n = float(2 ** zoom)
    xf = (lon + 180.0) / 360.0 * n
    lat_c = max(-85.0511, min(85.0511, lat))
    lat_rad = math.radians(lat_c)
    yf = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return xf, yf


def _fetch_cached_tile(url: str, cache_path: Path, mime: str, timeout: int) -> str:
    if cache_path.exists() and cache_path.stat().st_size > 100:
        return f"data:{mime};base64," + base64.b64encode(cache_path.read_bytes()).decode("ascii")
    try:
        data, ctype = _http_get_bytes(url, timeout=timeout)
        if data and len(data) > 100:
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_bytes(data)
            except OSError:
                pass
            use_mime = ctype if ctype.startswith("image/") else mime
            return f"data:{use_mime};base64," + base64.b64encode(data).decode("ascii")
    except (HTTPError, URLError, TimeoutError, OSError):
        pass
    return ""


def fetch_satellite_tiles(
    lon: float,
    lat: float,
    zoom: int = 6,
    grid_cols: int = 3,
    grid_rows: int = 4,
    timeout: int = 12,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Fetch Esri World Imagery satellite tiles + CartoDB dark place labels around (lon, lat).
    Pure stdlib (no Pillow); tiles are composited directly onto HTML <canvas> in stage.html.
    """
    z = max(1, min(14, int(zoom)))
    n = 2 ** z
    xf, yf = _lonlat_to_tile_float(float(lon), float(lat), z)
    cx = int(xf)
    cy = int(yf)
    cdir = cache_dir if cache_dir is not None else MAP_CACHE_DIR

    half_c = grid_cols // 2
    half_r = grid_rows // 2
    tiles: list[dict[str, Any]] = []

    for dr in range(-half_r, grid_rows - half_r):
        ty = cy + dr
        if ty < 0 or ty >= n:
            continue
        for dc in range(-half_c, grid_cols - half_c):
            tx = (cx + dc) % n
            esri_url = (
                f"https://server.arcgisonline.com/ArcGIS/rest/services/"
                f"World_Imagery/MapServer/tile/{z}/{ty}/{tx}"
            )
            img_uri = _fetch_cached_tile(
                esri_url, cdir / f"esri_{z}_{tx}_{ty}.jpg", "image/jpeg", timeout
            )
            if not img_uri:
                continue
            tiles.append({
                "tx": tx,
                "ty": ty,
                "img_uri": img_uri,
                "label_uri": "",
            })

    return {
        "zoom": z,
        "center_lon": float(lon),
        "center_lat": float(lat),
        "center_xf": xf,
        "center_yf": yf,
        "tiles": tiles,
    }


def _download_image_as_data_uri(img_url: str, cache_dir: Path, timeout: int) -> str:
    ext = "png" if img_url.lower().split("?")[0].endswith(".png") else "jpg"
    mime = "image/png" if ext == "png" else "image/jpeg"
    cfile = cache_dir / f"wiki_{_cache_key(img_url)}.{ext}"
    if cfile.exists() and cfile.stat().st_size > 1024:
        return f"data:{mime};base64," + base64.b64encode(cfile.read_bytes()).decode("ascii")
    try:
        data, ctype = _http_get_bytes(img_url, timeout=timeout)
        if not data or len(data) < 1024 or len(data) > 2_500_000:
            return ""
        if ctype.startswith("image/"):
            mime = ctype
            if "png" in ctype:
                cfile = cache_dir / f"wiki_{_cache_key(img_url)}.png"
            elif "webp" in ctype:
                cfile = cache_dir / f"wiki_{_cache_key(img_url)}.webp"
            elif "svg" in ctype:
                return ""  # prefer raster photos/logos
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cfile.write_bytes(data)
        except OSError:
            pass
        return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    except (HTTPError, URLError, TimeoutError, OSError):
        return ""


def _wiki_summary_image_url(title: str, timeout: int) -> str:
    slug = quote(title.strip().replace(" ", "_"), safe="()_,.-")
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        raw, _ = _http_get_bytes(url, timeout=timeout)
        data = json.loads(raw.decode("utf-8"))
        # Prefer thumbnail for clean fast sizing; fall back to originalimage
        thumb = (data.get("thumbnail") or {}).get("source") or ""
        orig = (data.get("originalimage") or {}).get("source") or ""
        for candidate in (orig, thumb):
            low = candidate.lower().split("?")[0]
            if candidate and not low.endswith(".svg") and not low.endswith(".gif"):
                return candidate
        if thumb:
            return thumb
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return ""


def _wiki_search_image_url(query: str, timeout: int) -> str:
    q = quote(query.strip())
    search_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={q}&limit=3&format=json"
    try:
        raw, _ = _http_get_bytes(search_url, timeout=timeout)
        arr = json.loads(raw.decode("utf-8"))
        titles = arr[1] if len(arr) >= 2 and isinstance(arr[1], list) else []
        for title in titles:
            img_api = (
                "https://en.wikipedia.org/w/api.php?action=query&prop=pageimages"
                f"&piprop=thumbnail&pithumbsize=900&format=json&titles={quote(str(title))}"
            )
            try:
                iraw, _ = _http_get_bytes(img_api, timeout=timeout)
                idata = json.loads(iraw.decode("utf-8"))
                pages = (idata.get("query") or {}).get("pages") or {}
                for pg in pages.values():
                    src = ((pg.get("thumbnail") or {}).get("source") or "")
                    if src and not src.lower().split("?")[0].endswith(".svg"):
                        return src
            except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
                continue
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return ""


def _commons_search_image_urls(
    query: str,
    timeout: int,
    *,
    limit: int = 8,
    shot_type: str = "ground_photo",
) -> list[str]:
    """Search Wikimedia Commons File namespace (6) for crisp ground-level raster photos."""
    q = quote(query.strip())
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrnamespace=6&gsrsearch={q}&gsrlimit={limit}"
        "&prop=imageinfo&iiprop=url|mime&iiurlwidth=800&format=json"
    )
    bad_tokens = ("map", "location", "locator", "diagram", "coat_of_arms", "flag_of", "blank", "chart", "logo", "iss0", "from_space", "orbit")
    out: list[str] = []
    try:
        raw, _ = _http_get_bytes(url, timeout=timeout)
        data = json.loads(raw.decode("utf-8"))
        pages = (data.get("query") or {}).get("pages") or {}
        for pg in pages.values():
            title = str(pg.get("title") or "").lower()
            if shot_type == "ground_photo" and any(tok in title for tok in bad_tokens):
                continue
            ii_list = pg.get("imageinfo") or []
            if not ii_list:
                continue
            ii = ii_list[0]
            mime = str(ii.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            cand = str(ii.get("thumburl") or ii.get("url") or "")
            low = cand.lower().split("?")[0]
            if cand and not any(low.endswith(ext) for ext in (".svg", ".gif", ".tif", ".tiff", ".pdf")):
                out.append(cand)
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return out


def fetch_wikimedia_photo_uri(
    query: str,
    *,
    timeout: int = 12,
    cache_dir: Path | None = None,
    verify_purity: bool = True,
    niche: str = "general",
    shot_type: str = "ground_photo",
    exclude_uris: set[str] | None = None,
) -> str:
    """
    Fetch a real crisp raster photo from Wikimedia Commons + Wikipedia REST / pageimages API.
    Cached under output/media_cache/. Runs the binary purity gate (blocking orbital/map photos
    on ground_photo queries) and honors exclude_uris so beats never recycle duplicate photos.
    """
    clean_q = (query or "").strip()
    if not clean_q:
        return ""
    excluded = exclude_uris or set()
    cdir = cache_dir if cache_dir is not None else MEDIA_CACHE_DIR
    meta_cache = cdir / f"query_{shot_type}_{_cache_key(f'{niche}|{clean_q.lower()}')}.txt"
    if meta_cache.exists():
        cached_url = meta_cache.read_text(encoding="utf-8").strip()
        if cached_url:
            uri = _download_image_as_data_uri(cached_url, cdir, timeout)
            if (
                uri
                and uri not in excluded
                and (
                    not verify_purity
                    or is_image_pure_for_channel(
                        _data_uri_to_bytes(uri),
                        niche,
                        clean_q,
                        shot_type=shot_type,
                        cache_dir=cdir,
                    )[0]
                )
            ):
                return uri

    candidates: list[str] = []
    # 1. Try exact Wikipedia article lead portrait/photo FIRST (best hit rate for people, landmarks, cities, stadiums!)
    summary_url = _wiki_summary_image_url(clean_q, timeout)
    if summary_url and summary_url not in candidates:
        candidates.append(summary_url)
    search_url = _wiki_search_image_url(clean_q, timeout)
    if search_url and search_url not in candidates:
        candidates.append(search_url)
    # 2. Fall back to Wikimedia Commons ground-level File search
    for cu in _commons_search_image_urls(clean_q, timeout, limit=8, shot_type=shot_type):
        if cu not in candidates:
            candidates.append(cu)

    for img_url in candidates:
        uri = _download_image_as_data_uri(img_url, cdir, timeout)
        if not uri or uri in excluded:
            continue
        if verify_purity:
            ok, reason = is_image_pure_for_channel(
                _data_uri_to_bytes(uri),
                niche,
                clean_q,
                shot_type=shot_type,
                cache_dir=cdir,
            )
            if not ok:
                print(f"[Purity] Wikimedia skipped '{clean_q}' ({shot_type}): {reason}", flush=True)
                continue
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            meta_cache.write_text(img_url, encoding="utf-8")
        except OSError:
            pass
        return uri
    return ""


def fetch_subject_visual_uri(
    query: str,
    *,
    niche: str = "general",
    narration: str = "",
    exclude_uris: set[str] | None = None,
    allow_flux_fallback: bool = True,
) -> str:
    """
    Guarantee a subject-accurate image for a beat:
      1) Wikipedia REST / PageImages + Wikimedia Commons ground photo
      2) Short simplified entity retry (first 2 capitalized words)
      3) Cloudflare Flux editorial keyframe ONLY if Wikimedia missed (zero random '?')
    """
    clean_q = (query or "").strip()
    if clean_q:
        uri = fetch_wikimedia_photo_uri(
            clean_q, verify_purity=True, niche=niche, shot_type="ground_photo", exclude_uris=exclude_uris
        )
        if uri:
            return uri
        short_q = " ".join(clean_q.split()[:2])
        if short_q and short_q.lower() != clean_q.lower():
            uri = fetch_wikimedia_photo_uri(
                short_q, verify_purity=True, niche=niche, shot_type="ground_photo", exclude_uris=exclude_uris
            )
            if uri:
                return uri

    if not allow_flux_fallback:
        return ""
    subject = clean_q or (narration[:90] if narration else "")
    if not subject:
        return ""
    style_map = {
        "internet_drama": "dramatic dark investigative documentary editorial photography, spotlight lighting, razor sharp, no text, no watermark",
        "geopolitics_jh": "cinematic documentary travel photojournalism, realistic daylight or dusk, crisp atmosphere, no text, no watermark",
        "football": "dramatic architectural stadium or football documentary photo, floodlights, crisp detail, no text, no watermark",
        "sarcastic_cartoon": "bold ink outlines pop art satirical editorial illustration, vibrant flat color, clean framing, no text, no speech bubbles",
    }
    style_prefix = style_map.get(niche, "cinematic documentary photography, sharp subject focus, no text, no watermark")
    return generate_themed_keyframe_uri(
        f"{subject}. {narration[:140]}".strip(),
        style_prefix,
        cache_dir=FLUX_CACHE_DIR / niche,
    )
