"""Channel-specific V3 rendering engines (one dedicated studio engine per channel)."""

from __future__ import annotations

CHANNEL_ENGINES: dict[str, str] = {
    "space": "app.engines.orbx_engine",
    "football": "app.engines.matchmystery_engine",
    "geopolitics_jh": "app.engines.mapit_engine",
    "internet_drama": "app.engines.clipd_engine",
    "dark_anime": "app.engines.yami_engine",
    "sarcastic_cartoon": "app.engines.snark_engine",
}
