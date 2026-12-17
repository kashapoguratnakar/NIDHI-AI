"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_SQLITE_PATH = (BACKEND_DIR / "nidhi_ai.db").as_posix()


class Settings(BaseSettings):
    """Typed runtime configuration for NIDHI AI backend.

    Reads values from the project root `.env` file and process environment.
    Never exposes secret values in serialized summaries or logs.
    """

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "NIDHI AI"
    APP_TAGLINE: str = "Discover Hidden Value. Unlock Business Growth."
    APP_VERSION: str = "0.2.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    SECRET_KEY: str = "dev-insecure-change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_PATH}"
    ALEMBIC_DATABASE_URL: str | None = None

    GROQ_API_KEY: str = ""
    GROQ_DEFAULT_MODEL: str = "llama-3.3-70b-versatile"
    LLM_TIMEOUT_SECONDS: float = 30.0

    HINDSIGHT_API_URL: str = "http://localhost:8888"
    HINDSIGHT_API_KEY: str = ""
    HINDSIGHT_TIMEOUT_SECONDS: float = 5.0

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Support comma-separated CORS_ORIGINS strings as well as JSON lists."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def database_backend(self) -> str:
        """Return normalized database dialect family ('sqlite' or 'postgresql')."""
        url = self.DATABASE_URL.lower()
        if url.startswith("postgresql"):
            return "postgresql"
        if url.startswith("sqlite"):
            return "sqlite"
        return "other"

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous SQLAlchemy URL suitable for Alembic migrations."""
        if self.ALEMBIC_DATABASE_URL:
            return self.ALEMBIC_DATABASE_URL
        url = self.DATABASE_URL
        if url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        if url.startswith("postgresql+asyncpg://"):
            return url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        return url

    @property
    def groq_configured(self) -> bool:
        """True when a non-empty Groq API key is present."""
        return bool(self.GROQ_API_KEY and self.GROQ_API_KEY.strip())

    @property
    def hindsight_configured(self) -> bool:
        """True when a non-empty Hindsight base URL is configured."""
        return bool(self.HINDSIGHT_API_URL and self.HINDSIGHT_API_URL.strip())


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


settings = get_settings()
