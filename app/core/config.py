"""Налаштування застосунку: окремі класи для dev / test / prod.

Клас обирається за змінною ENVIRONMENT (змінна процесу має пріоритет над .env).
Порядок джерел значень (від нижчого пріоритету до вищого):
значення за замовчуванням -> .env -> .env.<environment> -> змінні середовища.
Prod валідується при старті: небезпечна конфігурація = застосунок не запуститься.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "prod"]

DEFAULT_DEV_PASSWORD = "olp_password"


class _EnvironmentProbe(BaseSettings):
    """Лише визначає, яке середовище запитано, щоб обрати клас налаштувань."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Environment = "dev"


class AppSettings(BaseSettings):
    """Спільні параметри. Секрети не мають значень за замовчуванням."""

    model_config = SettingsConfigDict(env_file=(".env",), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Online Learning Platform"
    app_version: str = "0.1.0"
    environment: Environment = "dev"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    docs_enabled: bool = True

    # --- БД ---
    database_url: str
    db_echo: bool = False
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=200)
    test_database_url: str | None = None

    # --- файли ---
    upload_dir: str = "uploads"
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)

    # --- зовнішній API (oEmbed) ---
    oembed_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    oembed_max_retries: int = Field(default=2, ge=0, le=5)
    oembed_retry_backoff_seconds: float = Field(default=0.3, ge=0, le=10)
    oembed_cache_ttl_seconds: int = Field(default=3600, ge=0)
    oembed_cache_max_entries: int = Field(default=512, ge=1)

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


class DevSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.dev"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["dev"] = "dev"
    debug: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "DEBUG"


class TestingSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.test"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["test"] = "test"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "WARNING"


class ProdSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.prod"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["prod"] = "prod"
    debug: bool = False
    docs_enabled: bool = False  # Swagger UI вимкнено за замовчуванням

    @model_validator(mode="after")
    def _forbid_unsafe_production_config(self) -> "ProdSettings":
        if self.debug:
            raise ValueError("DEBUG must be false in production")
        if self.db_echo:
            raise ValueError("DB_ECHO must be false in production (SQL would leak into logs)")
        if DEFAULT_DEV_PASSWORD in self.database_url:
            raise ValueError("DATABASE_URL uses the default development password")
        return self


SETTINGS_BY_ENVIRONMENT: dict[str, type[AppSettings]] = {
    "dev": DevSettings,
    "test": TestingSettings,
    "prod": ProdSettings,
}

# зворотна сумісність із попередніми етапами
Settings = AppSettings


@lru_cache
def get_settings() -> AppSettings:
    environment = _EnvironmentProbe().environment
    return SETTINGS_BY_ENVIRONMENT[environment]()


settings = get_settings()
