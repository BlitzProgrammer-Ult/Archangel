"""Application configuration for Archangel."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Archangel"
    APP_VERSION: str = "0.1.0"

    DATABASE_URL: str = (
        "postgresql+psycopg://archangel:changeme@localhost:5432/archangel"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
    )

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


settings = Settings()