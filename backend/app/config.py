"""Application configuration via environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "InvoiceGuard AI"
    environment: str = "development"
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'invoiceguard.db').as_posix()}"
    upload_dir: str = str(BASE_DIR / "uploads")
    max_file_size_mb: int = 10

    # AI extraction configuration (Gemini API)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Default verification parameters (overridable via Settings page)
    default_rounding_tolerance: float = 0.02
    default_confidence_threshold: float = 0.80
    default_currency: str = "USD"

    # Demo seeding on fresh empty database (enabled in Docker/Render free tier)
    auto_seed_on_empty: bool = False

    # CORS origins (comma-separated)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://frontend-ruby-five-86.vercel.app"

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite:///"):
        db_path = Path(settings.database_url.replace("sqlite:///", "", 1))
        db_path.parent.mkdir(parents=True, exist_ok=True)
    return settings
