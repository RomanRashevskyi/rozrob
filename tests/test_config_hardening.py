import pytest
from pydantic import ValidationError

from app.core.config import (
    MULTIPART_OVERHEAD_BYTES,
    DevSettings,
    ProdSettings,
    TestingSettings,
    normalize_hosts,
)

STRONG_URL = "postgresql+asyncpg://olp_app:S3cure-Passw0rd@db-host:5432/olp"
STRONG_SECRET = "k8Jd93Lm2Qw7Zx1Vb5Nc0Ry4Tp6Hs3Fa9Ue8Gi2Ko7Pl"


@pytest.fixture
def prod_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("JWT_SECRET_KEY", STRONG_SECRET)
    monkeypatch.setenv("ALLOWED_HOSTS", "api.example.com")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DB_ECHO", "false")
    for name in (
        "ARGON2_TIME_COST",
        "ARGON2_MEMORY_COST_KIB",
        "ARGON2_PARALLELISM",
        "CORS_ALLOWED_ORIGINS",
        "RATE_LIMIT_ENABLED",
        "GITHUB_CLIENT_ID",
        "GITHUB_CLIENT_SECRET",
        "OAUTH_REDIRECT_URL",
        "OAUTH_COOKIE_SECURE",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_normalize_hosts() -> None:
    assert normalize_hosts(" API.Example.com , *.example.org,, api.example.com") == [
        "api.example.com",
        "*.example.org",
    ]
    assert normalize_hosts("*") == ["*"]
    assert normalize_hosts("") == []


@pytest.mark.parametrize(
    "value", ["https://api.example.com", "api.example.com:8000", "api.example.com/path", "a b"]
)
def test_invalid_hosts_are_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="Invalid ALLOWED_HOSTS"):
        normalize_hosts(value)


def test_prod_requires_explicit_hosts(prod_env: pytest.MonkeyPatch) -> None:
    for value in ("*", "api.example.com,*", ""):
        prod_env.setenv("ALLOWED_HOSTS", value)
        with pytest.raises(ValidationError, match="ALLOWED_HOSTS must list explicit"):
            ProdSettings(_env_file=None)


def test_prod_requires_rate_limiting(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("RATE_LIMIT_ENABLED", "false")
    with pytest.raises(ValidationError, match="RATE_LIMIT_ENABLED"):
        ProdSettings(_env_file=None)


def test_prod_rejects_partial_oauth_configuration(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("GITHUB_CLIENT_ID", "client-id")
    with pytest.raises(ValidationError, match="partially configured"):
        ProdSettings(_env_file=None)


def test_prod_oauth_requires_https_redirect_and_secure_cookie(
    prod_env: pytest.MonkeyPatch,
) -> None:
    prod_env.setenv("GITHUB_CLIENT_ID", "client-id")
    prod_env.setenv("GITHUB_CLIENT_SECRET", "client-secret")
    prod_env.setenv("OAUTH_REDIRECT_URL", "http://api.example.com/auth/oauth/github/callback")
    with pytest.raises(ValidationError, match="OAUTH_REDIRECT_URL must use https"):
        ProdSettings(_env_file=None)

    prod_env.setenv("OAUTH_REDIRECT_URL", "https://api.example.com/auth/oauth/github/callback")
    prod_env.setenv("OAUTH_COOKIE_SECURE", "false")
    with pytest.raises(ValidationError, match="OAUTH_COOKIE_SECURE"):
        ProdSettings(_env_file=None)


def test_prod_accepts_complete_oauth_configuration(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("GITHUB_CLIENT_ID", "client-id")
    prod_env.setenv("GITHUB_CLIENT_SECRET", "client-secret")
    prod_env.setenv("OAUTH_REDIRECT_URL", "https://api.example.com/auth/oauth/github/callback")
    prod = ProdSettings(_env_file=None)
    assert prod.oauth_enabled is True
    assert prod.oauth_cookie_secure is True
    assert "client-secret" not in repr(prod)


def test_oauth_is_disabled_without_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("GITHUB_CLIENT_ID", raising=False)
    monkeypatch.delenv("GITHUB_CLIENT_SECRET", raising=False)
    dev = DevSettings(_env_file=None)
    assert dev.oauth_enabled is False
    assert dev.oauth_redirect_url is not None  # типове значення для локальної розробки


def test_rate_limiting_defaults_per_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("RATE_LIMIT_ENABLED", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "dev")
    assert DevSettings(_env_file=None).rate_limit_enabled is True
    monkeypatch.setenv("ENVIRONMENT", "test")
    assert TestingSettings(_env_file=None).rate_limit_enabled is False


def test_request_limits_are_derived_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("MAX_REQUEST_BODY_KB", "2")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "3")
    monkeypatch.setenv("ENVIRONMENT", "dev")
    dev = DevSettings(_env_file=None)
    assert dev.max_request_body_bytes == 2048
    assert dev.max_upload_request_bytes == 3 * 1024 * 1024 + MULTIPART_OVERHEAD_BYTES
