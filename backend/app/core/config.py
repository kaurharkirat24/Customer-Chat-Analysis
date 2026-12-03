"""All backend settings, read from the environment / the project-root .env; nothing else reads env vars.
Credentials, hosts and URLs have no defaults; secrets are SecretStr so they never print."""
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Optional

from pydantic import EmailStr, Field, PositiveInt, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
# Single .env for the whole project. Absent inside the Docker image, where compose injects the vars.
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Required ---
    database_url: SecretStr
    secret_key: SecretStr = Field(min_length=32)
    gemini_api_key: SecretStr

    # --- Auth ---
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: PositiveInt = 60 * 24
    # Google sign-in web client id (public value). Removed in Phase 1.
    google_client_id: Optional[str] = None

    # --- HTTP ---
    # Comma-separated; empty by default since the frontend calls the API via a same-origin proxy.
    cors_origins: Annotated[list[str], NoDecode] = []

    # --- LLM ---
    gemini_model: str = "gemini-2.5-flash"

    # --- Gmail ingestion ---
    gmail_enabled: bool = True
    gmail_poll_interval_seconds: PositiveInt = 60
    gmail_token_path: Path = BACKEND_DIR / "token.json"
    gmail_credentials_path: Path = BACKEND_DIR / "credentials.json"
    # Mail from this address is ignored to avoid reply loops; read from the Gmail profile if unset.
    system_email_address: Optional[EmailStr] = None

    # --- Attachment storage (optional; attachments are skipped when unset) ---
    aws_access_key_id: Optional[SecretStr] = None
    aws_secret_access_key: Optional[SecretStr] = None
    aws_default_region: Optional[str] = None
    aws_s3_bucket_name: Optional[str] = None

    # --- Logging ---
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("gmail_token_path", "gmail_credentials_path")
    @classmethod
    def _resolve_from_backend_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else BACKEND_DIR / value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @property
    def storage_enabled(self) -> bool:
        return bool(self.aws_s3_bucket_name)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
