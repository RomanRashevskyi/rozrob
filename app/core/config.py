"""Налаштування застосунку: окремі класи для dev / test / prod.

Клас обирається за змінною ENVIRONMENT (змінна процесу має пріоритет над .env).
Порядок джерел значень (від нижчого пріоритету до вищого):
значення за замовчуванням -> .env -> .env.<environment> -> змінні середовища.
Prod валідується при старті: небезпечна конфігурація = застосунок не запуститься.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "prod"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

DEFAULT_DEV_PASSWORD = "olp_password"
DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-do-not-use-in-production-0123456789"
TEST_JWT_SECRET = "test-only-insecure-jwt-secret-for-automated-tests-0123456789"
KNOWN_INSECURE_JWT_SECRETS = frozenset({DEV_JWT_SECRET, TEST_JWT_SECRET})

# Мінімум за рекомендаціями OWASP для Argon2id: 19 MiB пам'яті, 2 ітерації
PROD_MIN_ARGON2_MEMORY_KIB = 19456
PROD_MIN_ARGON2_TIME_COST = 2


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
    log_level: LogLevel = "INFO"
    docs_enabled: bool = True

    # --- БД ---
    database_url: str
    db_echo: bool = False
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=200)
    test_database_url: str | None = None

    # --- автентифікація ---
    jwt_secret_key: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "online-learning-platform"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # --- Argon2id ---
    argon2_time_cost: int = Field(default=3, ge=1, le=10)
    argon2_memory_cost_kib: int = Field(default=65536, ge=8, le=1_048_576)
    argon2_parallelism: int = Field(default=4, ge=1, le=16)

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
    log_level: LogLevel = "DEBUG"
    jwt_secret_key: SecretStr = SecretStr(DEV_JWT_SECRET)  # лише для локальної розробки


class TestingSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.test"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["test"] = "test"
    log_level: LogLevel = "WARNING"
    jwt_secret_key: SecretStr = SecretStr(TEST_JWT_SECRET)
    # дешеве хешування, щоб автотести працювали швидко
    argon2_time_cost: int = Field(default=1, ge=1, le=10)
    argon2_memory_cost_kib: int = Field(default=8192, ge=8, le=1_048_576)
    argon2_parallelism: int = Field(default=1, ge=1, le=16)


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

        secret = self.jwt_secret_key.get_secret_value()
        if len(secret) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production")
        if secret in KNOWN_INSECURE_JWT_SECRETS:
            raise ValueError("JWT_SECRET_KEY uses an insecure default value")

        if (
            self.argon2_memory_cost_kib < PROD_MIN_ARGON2_MEMORY_KIB
            or self.argon2_time_cost < PROD_MIN_ARGON2_TIME_COST
        ):
            raise ValueError("Argon2 parameters are too weak for production")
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
