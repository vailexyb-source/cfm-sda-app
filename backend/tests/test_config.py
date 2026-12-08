"""Settings that end up inside SQL or shell commands must be validated."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_db_app_host_defaults_to_localhost(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_APP_HOST", raising=False)
    assert Settings(_env_file=None).db_app_host == "localhost"  # type: ignore[call-arg]


@pytest.mark.parametrize("host", ["localhost", "%", "127.0.0.1", "10.0.%", "::1", "app-1.lan"])
def test_db_app_host_accepts_hosts_and_wildcards(host: str) -> None:
    assert Settings(_env_file=None, db_app_host=host).db_app_host == host  # type: ignore[call-arg]


@pytest.mark.parametrize("host", ["", "x' IDENTIFIED BY 'p", "a b", "local`host", "h;DROP"])
def test_db_app_host_rejects_sql_metacharacters(host: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, db_app_host=host)  # type: ignore[call-arg]


def _settings(**values: str) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("db_user", "migrate_user", "privileged"),
    [("cfm_app", "cfm_migrate", False), ("root", "root", True), ("dev", "dev", True)],
)
def test_app_privileged_when_app_uses_root_or_the_migration_account(
    db_user: str, migrate_user: str, privileged: bool
) -> None:
    settings = _settings(db_user=db_user, db_migrate_user=migrate_user, app_env="development")
    assert settings.app_privileged is privileged


@pytest.mark.parametrize("env", ["staging", "production"])
def test_root_as_app_account_is_refused_outside_development(env: str) -> None:
    with pytest.raises(ValidationError, match="limited runtime account"):
        _settings(db_user="root", app_env=env)
