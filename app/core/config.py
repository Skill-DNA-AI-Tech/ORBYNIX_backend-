import json
from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the production Supabase-backed API."""

    app_name: str = "ORBYNIX Backend"
    debug: bool = False
    cors_origins: str | list[str] = "http://localhost:3000,http://localhost:5173"
    cors_origin_regex: str | None = None
    supabase_url: str | None = None
    supabase_service_role_key: SecretStr | None = None
    tenant_id: str | None = None
    supabase_jwt_secret: SecretStr | None = None
    enable_test_auth: bool = False
    test_user_id: str = "orbynix-owner"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ORBYNIX_",
        extra="ignore",
    )

    @field_validator("cors_origins", mode="after")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(origin).strip().rstrip("/") for origin in parsed if str(origin).strip()]
                except json.JSONDecodeError:
                    pass
            return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
        return [str(origin).strip().rstrip("/") for origin in value if str(origin).strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
