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
