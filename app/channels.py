"""Registry of all 6 English AutoShorts channels and their locked style presets & palettes."""

from __future__ import annotations

from typing import Any

CHANNELS: dict[str, dict[str, Any]] = {
    "space": {
        "id": "space",
        "label": "Space Archive",
        "pill_text": "SPACE ARCHIVE",
        "style_preset": "space_3d",
        "voice_preset": "am_michael",
        "voice_speed": 1.06,
        "daily_quota": 2,
        "oauth_env_prefix": "SPACE",
        "default_tags": ["space", "astronomy", "universe", "science", "shorts"],
    },
    "football": {
        "id": "football",
        "label": "Football Archive",
        "pill_text": "FOOTBALL ARCHIVE",
        "style_preset": "football_3d",
        "voice_preset": "am_michael",
        "voice_speed": 1.06,
        "daily_quota": 2,
        "oauth_env_prefix": "FOOTBALL",
        "default_tags": ["football", "soccer", "futbol", "footballanalysis", "shorts"],
    },
    "dark_anime": {
        "id": "dark_anime",
        "label": "YAMI",
        "pill_text": "YAMI",
        "tagline": "the dark side of anime.",
        "style_preset": "anime_25d",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.96,
        "daily_quota": 2,
        "oauth_env_prefix": "DARK_ANIME",
        "palette": {
            "background": "#0A0614",
            "surface": "#1B1035",
            "accent": "#A855F7",
            "secondary": "#38BDF8",
            "ink": "#F1F5F9",
        },
        "default_tags": ["anime", "darkanime", "animefacts", "manga", "shorts"],
    },
    "geopolitics_jh": {
        "id": "geopolitics_jh",
        "label": "MAPIT",
        "pill_text": "MAPIT",
        "tagline": "every border has a story.",
        "style_preset": "johnny_harris",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.96,
        "daily_quota": 2,
        "oauth_env_prefix": "GEOPOLITICS_JH",
        "palette": {
            "background": "#0F2421",
            "card": "#E9DFC8",
            "accent": "#F97316",
            "ink": "#0F2421",
        },
        "default_tags": ["geopolitics", "maps", "history", "economics", "shorts"],
    },
    "sarcastic_cartoon": {
        "id": "sarcastic_cartoon",
        "label": "SNARK.",
        "pill_text": "SNARK.",
        "tagline": "true stories. terrible decisions.",
        "style_preset": "cartoon_sarcastic",
        "voice_preset": "am_michael",
        "voice_speed": 1.08,
        "daily_quota": 2,
        "oauth_env_prefix": "SARCASTIC_CARTOON",
        "palette": {
            "background": "#FACC15",
            "card": "#FFFDF5",
            "accent": "#F43F5E",
            "ink": "#111111",
        },
        "default_tags": ["sarcasm", "comedy", "animation", "storytime", "shorts"],
    },
    "internet_drama": {
        "id": "internet_drama",
        "label": "CLIPD",
        "pill_text": "CLIPD",
        "tagline": "internet receipts in 60 seconds.",
        "style_preset": "sunnyv2_kinetic",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.98,
        "daily_quota": 2,
        "oauth_env_prefix": "INTERNET_DRAMA",
        "palette": {
            "background": "#090B10",
            "card": "#FFFFFF",
            "accent": "#FF2E43",
            "secondary": "#3B82F6",
            "ink": "#111111",
        },
        "default_tags": ["internetdrama", "youtubedrama", "creators", "documentary", "shorts"],
    },
}

ALL_NICHES: tuple[str, ...] = tuple(CHANNELS.keys())


def get_channel(niche: str) -> dict[str, Any]:
    """Return channel configuration dict, raising KeyError on unknown niche."""
    key = (niche or "").strip().lower()
    if key not in CHANNELS:
        raise KeyError(f"Unknown channel niche: {niche}")
    return CHANNELS[key]


def get_style_preset(niche: str) -> str:
    """Return visual style preset ID for a niche."""
    return str(get_channel(niche)["style_preset"])
