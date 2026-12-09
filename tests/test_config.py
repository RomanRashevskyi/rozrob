import pytest
from pydantic import ValidationError

from app.core.config import (
    DEV_JWT_SECRET,
    TEST_JWT_SECRET,
    DevSettings,
    ProdSettings,
    TestingSettings,
    get_settings,
)

STRONG_URL = "postgresql+asyncpg://olp_app:S3cure-Passw0rd@db-host:5432/olp"
STRONG_SECRET = "k8Jd93Lm2Qw7Zx1Vb5Nc0Ry4Tp6Hs3Fa9Ue8Gi2Ko7Pl"


@pytest.fixture
def fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def prod_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Мінімально коректне prod-оточення; тести змінюють по одному параметру."""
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
        "RATE_LIMIT_ENABLED",
        "GITHUB_CLIENT_ID",
        "GITHUB_CLIENT_SECRET",
        "OAUTH_REDIRECT_URL",
        "OAUTH_COOKIE_SECURE",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_prod_settings_are_safe_by_default(prod_env: pytest.MonkeyPatch) -> None:
    prod = ProdSettings(_env_file=None)
    assert prod.environment == "prod"
    assert prod.debug is False
    assert prod.docs_enabled is False
    assert prod.db_echo is False


def test_prod_rejects_debug(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("DEBUG", "true")
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        ProdSettings(_env_file=None)


def test_prod_rejects_sql_echo(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("DB_ECHO", "true")
    with pytest.raises(ValidationError, match="DB_ECHO"):
        ProdSettings(_env_file=None)


def test_prod_rejects_default_database_password(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("DATABASE_URL", "postgresql+asyncpg://olp_user:olp_password@h:5432/olp")
    with pytest.raises(ValidationError, match="default development password"):
        ProdSettings(_env_file=None)


def test_prod_requires_database_url(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.delenv("DATABASE_URL")
    with pytest.raises(ValidationError):
        ProdSettings(_env_file=None)


def test_prod_requires_jwt_secret(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.delenv("JWT_SECRET_KEY")
    with pytest.raises(ValidationError, match="jwt_secret_key"):
        ProdSettings(_env_file=None)


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, TEST_JWT_SECRET])
def test_prod_rejects_insecure_default_jwt_secret(
    prod_env: pytest.MonkeyPatch, secret: str
) -> None:
    prod_env.setenv("JWT_SECRET_KEY", secret)
    with pytest.raises(ValidationError, match="insecure default"):
        ProdSettings(_env_file=None)


def test_prod_rejects_short_jwt_secret(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("JWT_SECRET_KEY", "too-short")
    with pytest.raises(ValidationError, match="at least 32 characters"):
        ProdSettings(_env_file=None)


def test_prod_rejects_weak_argon2_parameters(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("ARGON2_MEMORY_COST_KIB", "1024")
    with pytest.raises(ValidationError, match="Argon2 parameters are too weak"):
        ProdSettings(_env_file=None)


def test_secret_is_masked_in_repr(prod_env: pytest.MonkeyPatch) -> None:
    prod = ProdSettings(_env_file=None)
    assert STRONG_SECRET not in repr(prod)


def test_dev_and_test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("DEBUG", raising=False)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)

    monkeypatch.setenv("ENVIRONMENT", "dev")
    dev = DevSettings(_env_file=None)
    assert (dev.environment, dev.debug, dev.docs_enabled) == ("dev", True, True)
    assert dev.jwt_secret_key.get_secret_value() == DEV_JWT_SECRET

    monkeypatch.setenv("ENVIRONMENT", "test")
    test = TestingSettings(_env_file=None)
    assert (test.environment, test.debug, test.log_level) == ("test", False, "WARNING")
    assert test.argon2_memory_cost_kib < 65536  # у тестах хешування дешеве


def test_get_settings_selects_class_by_environment(
    prod_env: pytest.MonkeyPatch, fresh_settings: None
) -> None:
    assert isinstance(get_settings(), ProdSettings)

    get_settings.cache_clear()
    prod_env.setenv("ENVIRONMENT", "dev")
    assert isinstance(get_settings(), DevSettings)


def test_unknown_environment_is_rejected(
    monkeypatch: pytest.MonkeyPatch, fresh_settings: None
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "staging")
    with pytest.raises(ValidationError):
        get_settings()
