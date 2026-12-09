import pytest
from pydantic import ValidationError

from app.core.config import DevSettings, ProdSettings, normalize_origins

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
        "SECURITY_HEADERS_ENABLED",
        "HSTS_ENABLED",
        "RATE_LIMIT_ENABLED",
        "GITHUB_CLIENT_ID",
        "GITHUB_CLIENT_SECRET",
        "OAUTH_REDIRECT_URL",
        "OAUTH_COOKIE_SECURE",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_normalize_origins_trims_lowercases_and_dedupes() -> None:
    raw = " https://A.example.com , http://localhost:3000,, https://a.example.com"
    parsed = normalize_origins(raw)
    assert parsed == ["https://a.example.com", "http://localhost:3000"]
    assert normalize_origins("") == []


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://a.example.com/",
        "https://a.example.com/path",
        "localhost:3000",
        "ftp://a.example.com",
        "https://",
        "https://a b.example.com",
    ],
)
def test_invalid_origins_are_rejected(origin: str) -> None:
    with pytest.raises(ValueError, match="Invalid CORS origin"):
        normalize_origins(origin)


def test_settings_reject_wildcard_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")
    with pytest.raises(ValidationError, match="Invalid CORS origin"):
        DevSettings(_env_file=None)


def test_dev_has_local_frontend_origins_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    dev = DevSettings(_env_file=None)
    assert "http://localhost:3000" in dev.cors_origins


def test_prod_has_no_cors_by_default_and_enables_hsts(prod_env: pytest.MonkeyPatch) -> None:
    prod = ProdSettings(_env_file=None)
    assert prod.cors_origins == []
    assert prod.hsts_enabled is True
    assert prod.security_headers_enabled is True


def test_prod_accepts_https_origins(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("CORS_ALLOWED_ORIGINS", "https://app.example.com, https://admin.example.com")
    prod = ProdSettings(_env_file=None)
    assert prod.cors_origins == ["https://app.example.com", "https://admin.example.com"]


def test_prod_rejects_plain_http_origins(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("CORS_ALLOWED_ORIGINS", "http://app.example.com")
    with pytest.raises(ValidationError, match="only https://"):
        ProdSettings(_env_file=None)


def test_prod_requires_security_headers(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("SECURITY_HEADERS_ENABLED", "false")
    with pytest.raises(ValidationError, match="SECURITY_HEADERS_ENABLED"):
        ProdSettings(_env_file=None)
