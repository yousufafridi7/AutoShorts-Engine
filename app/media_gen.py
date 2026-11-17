"""Free Cloudflare Workers AI Flux client with deterministic offline SVG fallback."""

from __future__ import annotations

import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CF_FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def _build_offline_anime_svg_uri(prompt: str) -> str:
    """Return a crisp dark moody anime rain-sky SVG data URI for offline/CI renders."""
    seed = sum(ord(ch) for ch in (prompt or "anime"))
    moon_x = 240 + (seed % 580)
    moon_y = 320 + ((seed * 3) % 240)
    accent = "#e22729" if seed % 2 == 0 else "#38bdf8"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">'
        "<defs>"
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#05070d"/>'
        '<stop offset="55%" stop-color="#111827"/>'
        f'<stop offset="100%" stop-color="{accent}" stop-opacity="0.28"/>'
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


def generate_anime_keyframe_uri(
    prompt: str,
    *,
    account_id: str | None = None,
    api_token: str | None = None,
    timeout: int = 30,
) -> str:
    """
    Generate a 9:16 moody dark anime keyframe via Cloudflare Workers AI Flux free tier.
    Falls back cleanly to a deterministic SVG backdrop when CF credentials are unset or fail.
    """
    acct = (account_id if account_id is not None else os.environ.get("CF_ACCOUNT_ID", "")).strip()
    token = (api_token if api_token is not None else os.environ.get("CF_API_TOKEN", "")).strip()
    if not acct or not token:
        return _build_offline_anime_svg_uri(prompt)

    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_FLUX_MODEL}"
    styled_prompt = (
        f"dark cinematic anime illustration, rain, high contrast chiaroscuro, crimson rim light, "
        f"vertical composition, no text, no watermark: {prompt[:280]}"
    )
    body = json.dumps({
        "prompt": styled_prompt,
        "num_steps": 4,
    }).encode("utf-8")
    req = Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        try:
            payload = json.loads(raw.decode("utf-8"))
            b64_img = (payload.get("result") or {}).get("image")
            if b64_img:
                return f"data:image/jpeg;base64,{b64_img}"
        except Exception:
            if raw[:2] == b"\xff\xd8":
                return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
    except (HTTPError, URLError, TimeoutError, OSError):
        pass

    return _build_offline_anime_svg_uri(prompt)
