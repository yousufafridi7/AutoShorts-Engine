"""Environment-driven configuration for AutoShorts-Engine."""

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    flask_env: str = os.getenv("FLASK_ENV", "development")
    secret_key: str = os.getenv("SECRET_KEY", "dev-insecure-change-me")
    db_path: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "autoshorts.db")))
    output_dir: Path = Path(os.getenv("OUTPUT_DIR", str(BASE_DIR / "output")))
    assets_dir: Path = Path(os.getenv("ASSETS_DIR", str(BASE_DIR / "assets")))

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_writer_model: str = os.getenv("GEMINI_WRITER_MODEL", "gemini-3.5-flash")
    gemini_checker_model: str = os.getenv("GEMINI_CHECKER_MODEL", "gemini-3.5-flash-lite")

    default_voice: str = os.getenv("DEFAULT_VOICE", "am_michael")
    default_voice_speed: float = float(os.getenv("DEFAULT_VOICE_SPEED", "1.11"))

    safe_top_px: int = int(os.getenv("SAFE_TOP_PX", "250"))
    safe_bottom_px: int = int(os.getenv("SAFE_BOTTOM_PX", "450"))
    safe_right_px: int = int(os.getenv("SAFE_RIGHT_PX", "160"))

    halal_no_music: bool = os.getenv("HALAL_NO_MUSIC", "true").lower() == "true"


def get_gemini_api_keys(settings: Settings | None = None) -> list[str]:
    """Return ordered list of Gemini API keys (supports comma-separated GEMINI_API_KEYS or GEMINI_API_KEY)."""
    raw = os.getenv("GEMINI_API_KEYS", "").strip() or (settings.gemini_api_key if settings else os.getenv("GEMINI_API_KEY", ""))
    return [k.strip() for k in raw.split(",") if k.strip()]


def get_settings() -> Settings:
    """Return current settings loaded from environment."""
    return Settings(
        flask_env=os.getenv("FLASK_ENV", "development"),
        secret_key=os.getenv("SECRET_KEY", "dev-insecure-change-me"),
        db_path=Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "autoshorts.db"))),
        output_dir=Path(os.getenv("OUTPUT_DIR", str(BASE_DIR / "output"))),
        assets_dir=Path(os.getenv("ASSETS_DIR", str(BASE_DIR / "assets"))),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_writer_model=os.getenv("GEMINI_WRITER_MODEL", "gemini-3.5-flash"),
        gemini_checker_model=os.getenv("GEMINI_CHECKER_MODEL", "gemini-3.5-flash-lite"),
        default_voice=os.getenv("DEFAULT_VOICE", "am_michael"),
        default_voice_speed=float(os.getenv("DEFAULT_VOICE_SPEED", "1.06")),
        safe_top_px=int(os.getenv("SAFE_TOP_PX", "250")),
        safe_bottom_px=int(os.getenv("SAFE_BOTTOM_PX", "450")),
        safe_right_px=int(os.getenv("SAFE_RIGHT_PX", "160")),
        halal_no_music=os.getenv("HALAL_NO_MUSIC", "true").lower() == "true",
    )


