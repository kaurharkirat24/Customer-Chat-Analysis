"""Central, typed application configuration.

Every setting the backend reads from the environment is declared here, and
nothing else in the codebase should call ``os.getenv`` directly.

Rules:
* Credentials, hostnames and URLs have **no defaults**. They must come from the
  environment (or ``backend/.env``), so none of them live in source control.
* Only non-sensitive tuning values (timeouts, model name, log level, ...) have
  defaults.
* Secrets are ``SecretStr``: they print as ``**********`` in reprs, logs and
  tracebacks. Use ``.get_secret_value()`` only at the point of use.
"""
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Optional

from pydantic import EmailStr, Field, PositiveInt, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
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
    # Origins allowed to call the API cross-origin, comma-separated in the env.
    # Empty by default: the frontend reaches the API through a same-origin proxy
    # (Vite in development, nginx in Docker), so CORS is normally not needed.
    cors_origins: Annotated[list[str], NoDecode] = []

    # --- LLM ---
    gemini_model: str = "gemini-2.5-flash"

    # --- Gmail ingestion ---
    gmail_enabled: bool = True
    gmail_poll_interval_seconds: PositiveInt = 60
    gmail_token_path: Path = BACKEND_DIR / "token.json"
    gmail_credentials_path: Path = BACKEND_DIR / "credentials.json"
    # Mailbox the system sends from; mail from it is ignored to avoid reply loops.
    # Read from the authenticated Gmail profile when unset.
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
        # Relative paths are relative to backend/, not to the working directory.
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
