import pytest
from pydantic import ValidationError

from app.core.config import (
    DevSettings,
    ProdSettings,
    TestingSettings,
    get_settings,
)

STRONG_URL = "postgresql+asyncpg://olp_app:S3cure-Passw0rd@db-host:5432/olp"


@pytest.fixture
def fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_prod_settings_are_safe_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("DEBUG", raising=False)
    prod = ProdSettings(_env_file=None)
    assert prod.environment == "prod"
    assert prod.debug is False
    assert prod.docs_enabled is False
    assert prod.db_echo is False


def test_prod_rejects_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("DEBUG", "true")
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        ProdSettings(_env_file=None)


def test_prod_rejects_sql_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DB_ECHO", "true")
    with pytest.raises(ValidationError, match="DB_ECHO"):
        ProdSettings(_env_file=None)


def test_prod_rejects_default_database_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://olp_user:olp_password@h:5432/olp")
    with pytest.raises(ValidationError, match="default development password"):
        ProdSettings(_env_file=None)


def test_prod_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        ProdSettings(_env_file=None)


def test_dev_and_test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.delenv("DEBUG", raising=False)

    monkeypatch.setenv("ENVIRONMENT", "dev")
    dev = DevSettings(_env_file=None)
    assert (dev.environment, dev.debug, dev.docs_enabled) == ("dev", True, True)

    monkeypatch.setenv("ENVIRONMENT", "test")
    test = TestingSettings(_env_file=None)
    assert (test.environment, test.debug, test.log_level) == ("test", False, "WARNING")


def test_get_settings_selects_class_by_environment(
    monkeypatch: pytest.MonkeyPatch, fresh_settings: None
) -> None:
    monkeypatch.setenv("DATABASE_URL", STRONG_URL)
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("DB_ECHO", "false")

    monkeypatch.setenv("ENVIRONMENT", "prod")
    assert isinstance(get_settings(), ProdSettings)

    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "dev")
    assert isinstance(get_settings(), DevSettings)


def test_unknown_environment_is_rejected(
    monkeypatch: pytest.MonkeyPatch, fresh_settings: None
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "staging")
    with pytest.raises(ValidationError):
        get_settings()
