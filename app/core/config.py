"""Налаштування застосунку: окремі класи для dev / test / prod.

Клас обирається за змінною ENVIRONMENT (змінна процесу має пріоритет над .env).
Порядок джерел значень (від нижчого пріоритету до вищого):
значення за замовчуванням -> .env -> .env.<environment> -> змінні середовища.
Prod валідується при старті: небезпечна конфігурація = застосунок не запуститься.
"""

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["dev", "test", "prod"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

DEFAULT_DEV_PASSWORD = "olp_password"
DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-do-not-use-in-production-0123456789"
TEST_JWT_SECRET = "test-only-insecure-jwt-secret-for-automated-tests-0123456789"
KNOWN_INSECURE_JWT_SECRETS = frozenset({DEV_JWT_SECRET, TEST_JWT_SECRET})

DEV_CORS_ORIGINS = "http://localhost:3000,http://localhost:5173"
DEV_OAUTH_REDIRECT_URL = "http://localhost:8000/auth/oauth/github/callback"

# Мінімум за рекомендаціями OWASP для Argon2id: 19 MiB пам'яті, 2 ітерації
PROD_MIN_ARGON2_MEMORY_KIB = 19456
PROD_MIN_ARGON2_TIME_COST = 2

# Запас на службові частини multipart-запиту (межі, заголовки полів) понад розмір файлу
MULTIPART_OVERHEAD_BYTES = 1024 * 1024

# origin = scheme://host[:port]: без шляху, без "/" в кінці, без "*"
ORIGIN_PATTERN = re.compile(r"^https?://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$")
# хост без схеми та порту; допускається "*" та "*.example.com"
HOST_PATTERN = re.compile(
    r"^(\*|(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*)$"
)


def normalize_origins(value: str) -> list[str]:
    """Розбирає список origin через кому; кидає ValueError на некоректний запис."""
    origins: list[str] = []
    for raw in value.split(","):
        origin = raw.strip().lower()
        if not origin:
            continue
        if not ORIGIN_PATTERN.match(origin):
            raise ValueError(
                f"Invalid CORS origin '{raw.strip()}': expected scheme://host[:port] "
                "without path, trailing slash or wildcard"
            )
        if origin not in origins:
            origins.append(origin)
    return origins


def normalize_hosts(value: str) -> list[str]:
    """Розбирає ALLOWED_HOSTS; кидає ValueError на некоректний запис."""
    hosts: list[str] = []
    for raw in value.split(","):
        host = raw.strip().lower()
        if not host:
            continue
        if not HOST_PATTERN.match(host):
            raise ValueError(
                f"Invalid ALLOWED_HOSTS entry '{raw.strip()}': use a bare hostname "
                "(no scheme, port or path), optionally '*.example.com'"
            )
        if host not in hosts:
            hosts.append(host)
    return hosts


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

    # --- OAuth2 (GitHub) ---
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    oauth_redirect_url: str | None = None
    oauth_cookie_secure: bool = False
    oauth_state_ttl_seconds: int = Field(default=600, ge=30, le=3600)
    oauth_http_timeout_seconds: float = Field(default=5.0, gt=0, le=60)

    # --- HTTP-безпека ---
    cors_allowed_origins: str = ""  # через кому; порожньо = CORS вимкнено
    cors_max_age_seconds: int = Field(default=600, ge=0, le=86400)
    security_headers_enabled: bool = True
    hsts_enabled: bool = False
    allowed_hosts: str = "*"

    # --- захист від зловживань ---
    max_request_body_kb: int = Field(default=1024, ge=1, le=102_400)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_auth_requests: int = Field(default=10, ge=1, le=1000)
    rate_limit_login_attempts: int = Field(default=5, ge=1, le=100)
    trusted_proxy_count: int = Field(default=0, ge=0, le=5)

    # --- файли ---
    upload_dir: str = "uploads"
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)

    # --- зовнішній API (oEmbed) ---
    oembed_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    oembed_max_retries: int = Field(default=2, ge=0, le=5)
    oembed_retry_backoff_seconds: float = Field(default=0.3, ge=0, le=10)
    oembed_cache_ttl_seconds: int = Field(default=3600, ge=0)
    oembed_cache_max_entries: int = Field(default=512, ge=1)

    @field_validator("cors_allowed_origins")
    @classmethod
    def _validate_cors_origins(cls, value: str) -> str:
        return ",".join(normalize_origins(value))

    @field_validator("allowed_hosts")
    @classmethod
    def _validate_allowed_hosts(cls, value: str) -> str:
        return ",".join(normalize_hosts(value))

    @property
    def cors_origins(self) -> list[str]:
        return normalize_origins(self.cors_allowed_origins)

    @property
    def allowed_hosts_list(self) -> list[str]:
        return normalize_hosts(self.allowed_hosts)

    @property
    def oauth_enabled(self) -> bool:
        secret = self.github_client_secret.get_secret_value() if self.github_client_secret else ""
        return bool(self.github_client_id and secret and self.oauth_redirect_url)

    @property
    def max_request_body_bytes(self) -> int:
        return self.max_request_body_kb * 1024

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_upload_request_bytes(self) -> int:
        """Ліміт тіла запиту завантаження файлу: розмір файлу + службові байти multipart."""
        return self.max_upload_size_bytes + MULTIPART_OVERHEAD_BYTES


class DevSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.dev"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["dev"] = "dev"
    debug: bool = True
    log_level: LogLevel = "DEBUG"
    jwt_secret_key: SecretStr = SecretStr(DEV_JWT_SECRET)  # лише для локальної розробки
    cors_allowed_origins: str = DEV_CORS_ORIGINS  # типові адреси локального фронтенду
    oauth_redirect_url: str | None = DEV_OAUTH_REDIRECT_URL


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
    # ліміти частоти в тестах вимкнено (інакше тести заважали б одне одному);
    # тести rate limiting вмикають їх явно
    rate_limit_enabled: bool = False


class ProdSettings(AppSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.prod"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["prod"] = "prod"
    debug: bool = False
    docs_enabled: bool = False  # Swagger UI вимкнено за замовчуванням
    hsts_enabled: bool = True
    oauth_cookie_secure: bool = True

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

        if not self.security_headers_enabled:
            raise ValueError("SECURITY_HEADERS_ENABLED must be true in production")
        if any(not origin.startswith("https://") for origin in self.cors_origins):
            raise ValueError(
                "CORS_ALLOWED_ORIGINS must contain only https:// origins in production"
            )

        if not self.rate_limit_enabled:
            raise ValueError("RATE_LIMIT_ENABLED must be true in production")
        hosts = self.allowed_hosts_list
        if not hosts or "*" in hosts:
            raise ValueError("ALLOWED_HOSTS must list explicit hostnames in production")

        if self.github_client_id or self.github_client_secret:
            if not self.oauth_enabled:
                raise ValueError(
                    "GitHub OAuth is partially configured: set GITHUB_CLIENT_ID, "
                    "GITHUB_CLIENT_SECRET and OAUTH_REDIRECT_URL"
                )
            if not (self.oauth_redirect_url or "").startswith("https://"):
                raise ValueError("OAUTH_REDIRECT_URL must use https:// in production")
            if not self.oauth_cookie_secure:
                raise ValueError("OAUTH_COOKIE_SECURE must be true in production")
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
