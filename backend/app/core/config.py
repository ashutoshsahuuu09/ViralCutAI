from functools import lru_cache
import tempfile
from typing import Literal
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ViralCut AI"
    environment: str = "development"
    api_prefix: str = "/api"
    cors_origins: list[str] = ["http://localhost:5173"]
    mongodb_url: SecretStr
    database_name: str = "viralcut_ai"
    mongodb_transactions_enabled: bool = True
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    redis_url: str = "redis://redis:6379/0"
    aws_region: str = "us-east-1"
    aws_access_key_id: str | None = None
    aws_secret_access_key: SecretStr | None = None
    s3_bucket: str | None = None
    storage_backend: Literal["s3", "local"] = "s3"
    local_storage_directory: str = ".local-storage"
    max_upload_bytes: int = 2 * 1024 * 1024 * 1024
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen2.5-coder:3b"
    whisper_model: str = "base"
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    temporary_directory: str = Field(default_factory=lambda: str(Path(tempfile.gettempdir()) / "viralcut"))

    @property
    def s3_configured(self) -> bool:
        return bool(self.s3_bucket)

    @model_validator(mode="after")
    def validate_local_storage_mode(self) -> "Settings":
        if self.storage_backend == "local" and self.environment != "development":
            raise ValueError("Local file storage is allowed only in development")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
