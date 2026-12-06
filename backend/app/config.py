from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Secrets are read only from the environment."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "staging", "production"] = "development"
    app_name: str = "Vocalic API"
    api_prefix: str = "/api"

    database_url: str | None = None
    database_url_unpooled: str | None = None
    auto_create_schema: bool = True

    assemblyai_api_key: SecretStr | None = None
    assemblyai_default_voice_id: str = Field(
        default="aai-kyla", validation_alias=AliasChoices("ASSEMBLYAI_DEFAULT_VOICE_ID", "ASSEMBLY_VOICE_ID")
    )
    assemblyai_llm_model: str = "qwen3.5-4b-32k-fast"
    assemblyai_llm_endpoint: str = "https://llm-gateway.assemblyai.com/v1/chat/completions"

    clerk_jwks_url: str | None = None
    clerk_issuer: str | None = None
    clerk_authorized_parties: str = "http://localhost:5173"
    auth_bypass_enabled: bool = False

    cors_origins: str = "http://localhost:5173"
    public_base_url: str | None = None

    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    max_knowledge_file_bytes: int = 10 * 1024 * 1024
    tesseract_cmd: str | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def authorized_parties(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.clerk_authorized_parties.split(",") if origin.strip()]

    @property
    def assembly_key(self) -> str | None:
        return self.assemblyai_api_key.get_secret_value() if self.assemblyai_api_key else None

    @property
    def twilio_token(self) -> str | None:
        return self.twilio_auth_token.get_secret_value() if self.twilio_auth_token else None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
