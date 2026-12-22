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

CF_FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"
DEFAULT_UA = "AutoShortsEngine/1.0 (https://github.com/yousufafridi7/AutoShorts-Engine)"


class FluxQuotaExceededError(RuntimeError):
    """Raised when Cloudflare Workers AI returns HTTP 429 (daily 10,000 neuron limit reached)."""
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
) -> str:
    """
    Generate a moody dark anime keyframe via Cloudflare Workers AI Flux free tier.
    Caches results on disk under output/flux_cache/ keyed by prompt hash.
    Falls back cleanly to a deterministic SVG backdrop when CF credentials are unset or fail.
    """
    acct = (account_id if account_id is not None else os.environ.get("CF_ACCOUNT_ID", "")).strip()
    token = (api_token if api_token is not None else os.environ.get("CF_API_TOKEN", "")).strip()
    if not acct or not token:
        return _build_offline_anime_svg_uri(prompt)

    cdir = cache_dir if cache_dir is not None else (FLUX_CACHE_DIR / "dark_anime")
    styled_prompt = (
        f"dark cinematic anime illustration, moody high contrast chiaroscuro, indigo violet and cyan rim lighting, "
        f"detailed manga film still, vertical composition, no text, no watermark, no speech bubbles: {prompt[:320]}"
    )
    cache_file = cdir / f"{_cache_key(styled_prompt)}.jpg"
    if cache_file.exists() and cache_file.stat().st_size > 2048:
        b64 = base64.b64encode(cache_file.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"

    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_FLUX_MODEL}"
    body = json.dumps({
        "prompt": styled_prompt,
        "steps": 4,
    }).encode("utf-8")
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
    import time as _time
    for attempt in range(3):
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
            print(f"[Flux] attempt {attempt+1} HTTP {exc.code}: {err_body}", flush=True)
            if exc.code == 429:
                if raise_on_429:
                    raise FluxQuotaExceededError(f"Cloudflare Flux HTTP 429: {err_body}") from exc
                return _build_offline_anime_svg_uri(prompt)
            if attempt < 2:
                _time.sleep(2.5)
        except (URLError, TimeoutError, OSError) as exc:
            print(f"[Flux] attempt {attempt+1} net error: {exc}", flush=True)
            if attempt < 2:
                _time.sleep(2.5)

    return _build_offline_anime_svg_uri(prompt)


def generate_themed_keyframe_uri(
    prompt: str,
    style_prefix: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 60,
    cache_dir: Path | None = None,
    raise_on_429: bool = False,
) -> str:
    """
    Generate a themed 9:16 keyframe via Cloudflare Workers AI Flux free tier with disk caching.
    Returns '' when CF credentials are unset or fail so callers can keep clean offline fallbacks.
    """
    acct = (account_id if account_id is not None else os.environ.get("CF_ACCOUNT_ID", "")).strip()
    token = (api_token if api_token is not None else os.environ.get("CF_API_TOKEN", "")).strip()
    if not acct or not token:
        return ""

    cdir = cache_dir if cache_dir is not None else FLUX_CACHE_DIR
    styled_prompt = f"{style_prefix}: {prompt[:320]}"
    cache_file = cdir / f"{_cache_key(styled_prompt)}.jpg"
    if cache_file.exists() and cache_file.stat().st_size > 2048:
        b64 = base64.b64encode(cache_file.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"

    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_FLUX_MODEL}"
    body = json.dumps({"prompt": styled_prompt, "steps": 4}).encode("utf-8")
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
    import time as _time
    for attempt in range(3):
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
            print(f"[Flux] attempt {attempt+1} HTTP {exc.code}: {err_body}", flush=True)
            if exc.code == 429:
                if raise_on_429:
                    raise FluxQuotaExceededError(f"Cloudflare Flux HTTP 429: {err_body}") from exc
                return ""
            if attempt < 2:
                _time.sleep(2.5)
        except (URLError, TimeoutError, OSError) as exc:
            print(f"[Flux] attempt {attempt+1} net error: {exc}", flush=True)
            if attempt < 2:
                _time.sleep(2.5)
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


def fetch_nasa_space_photo_uri(
    query: str,
    *,
    timeout: int = 12,
    cache_dir: Path | None = None,
) -> str:
    """
    Fetch a real, free, unlimited NASA Hubble/JWST/mission JPEG from images-api.nasa.gov (0 CF neurons).
    Cached under output/media_cache/nasa_<hash>.jpg. Returns data URI or '' on failure.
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
            if uri:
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
                    if uri:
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


def fetch_wikimedia_photo_uri(
    query: str,
    *,
    timeout: int = 12,
    cache_dir: Path | None = None,
) -> str:
    """
    Fetch a real crisp raster photo/logo from Wikipedia REST / pageimages API.
    Cached under output/media_cache/. Returns a data URI or '' on failure.
    """
    clean_q = (query or "").strip()
    if not clean_q:
        return ""
    cdir = cache_dir if cache_dir is not None else MEDIA_CACHE_DIR
    meta_cache = cdir / f"query_{_cache_key(clean_q.lower())}.txt"
    if meta_cache.exists():
        cached_url = meta_cache.read_text(encoding="utf-8").strip()
        if cached_url:
            uri = _download_image_as_data_uri(cached_url, cdir, timeout)
            if uri:
                return uri

    img_url = _wiki_summary_image_url(clean_q, timeout) or _wiki_search_image_url(clean_q, timeout)
    if not img_url:
        return ""
    uri = _download_image_as_data_uri(img_url, cdir, timeout)
    if uri:
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            meta_cache.write_text(img_url, encoding="utf-8")
        except OSError:
            pass
    return uri
