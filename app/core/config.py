from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the production Supabase-backed API."""

    app_name: str = "ORBYNIX Backend"
    debug: bool = False
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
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

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip().rstrip("/") for origin in value if str(origin).strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
