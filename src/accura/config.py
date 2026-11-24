from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["dev", "test", "prod"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

_PLACEHOLDER_SECRETS = frozenset({"", "CHANGE_ME", "CHANGE_ME_TO_A_LONG_RANDOM_SECRET", "secret"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    app_env: AppEnv = Field(default="dev", alias="APP_ENV")
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=6543, alias="APP_PORT", ge=1, le=65535)
    log_level: LogLevel = Field(default="INFO", alias="LOG_LEVEL")

    database_url: str = Field(alias="DATABASE_URL")
    db_echo: bool = Field(default=False, alias="DB_ECHO")
    db_pool_size: int = Field(default=5, alias="DB_POOL_SIZE", ge=1)
    db_max_overflow: int = Field(default=10, alias="DB_MAX_OVERFLOW", ge=0)

    secret_key: str = Field(alias="SECRET_KEY")
    session_cookie_secure: bool = Field(default=False, alias="SESSION_COOKIE_SECURE")
    session_ttl_hours: int = Field(default=12, alias="SESSION_TTL_HOURS", ge=1)

    max_request_body_bytes: int = Field(default=1_048_576, alias="MAX_REQUEST_BODY_BYTES", ge=1024)
    default_jurisdiction: str = Field(default="CM", alias="DEFAULT_JURISDICTION")
    default_reporting_framework: str = Field(default="SYCEBNL", alias="DEFAULT_REPORTING_FRAMEWORK")
    default_currency_code: str = Field(default="XAF", alias="DEFAULT_CURRENCY_CODE")
    default_decimal_places: int = Field(default=0, alias="DEFAULT_DECIMAL_PLACES", ge=0)

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.app_env == "prod":
            if self.secret_key in _PLACEHOLDER_SECRETS or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be a long random value in production")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in production")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production requires postgresql+psycopg:// DATABASE_URL")
        return self


def load_settings(**overrides: Any) -> Settings:
    return Settings(**overrides)
