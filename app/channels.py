"""Registry of all 6 English AutoShorts channels and their locked style presets."""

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
        "label": "Dark Anime",
        "pill_text": "DARK ANIME",
        "style_preset": "anime_25d",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.96,
        "daily_quota": 2,
        "oauth_env_prefix": "DARK_ANIME",
        "default_tags": ["anime", "darkanime", "animefacts", "manga", "shorts"],
    },
    "geopolitics_jh": {
        "id": "geopolitics_jh",
        "label": "Geopolitics",
        "pill_text": "MAP BRIEF",
        "style_preset": "johnny_harris",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.96,
        "daily_quota": 2,
        "oauth_env_prefix": "GEOPOLITICS_JH",
        "default_tags": ["geopolitics", "maps", "history", "economics", "shorts"],
    },
    "sarcastic_cartoon": {
        "id": "sarcastic_cartoon",
        "label": "Sarcastic Cartoon",
        "pill_text": "HOT TAKE",
        "style_preset": "cartoon_sarcastic",
        "voice_preset": "am_michael",
        "voice_speed": 1.08,
        "daily_quota": 2,
        "oauth_env_prefix": "SARCASTIC_CARTOON",
        "default_tags": ["sarcasm", "comedy", "animation", "storytime", "shorts"],
    },
    "internet_drama": {
        "id": "internet_drama",
        "label": "Internet Drama",
        "pill_text": "CASE FILE",
        "style_preset": "sunnyv2_kinetic",
        "voice_preset": "verlo_deep",
        "voice_speed": 0.98,
        "daily_quota": 2,
        "oauth_env_prefix": "INTERNET_DRAMA",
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
