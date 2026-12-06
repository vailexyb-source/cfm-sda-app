"""Application settings, read from environment variables and the repo-root .env file."""

import base64
import binascii
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_base_url: str = "http://localhost:5173"
    tz: str = "Africa/Dar_es_Salaam"

    # --- Database ---
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "cfm"
    db_user: str = "cfm_app"
    db_password: SecretStr = SecretStr("")
    db_migrate_user: str = "cfm_migrate"
    db_migrate_password: SecretStr = SecretStr("")

    # --- Security ---
    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = 15
    refresh_token_hours: int = 8
    encryption_key: SecretStr = SecretStr("")

    # --- Files ---
    upload_dir: Path = Path("./data/uploads")
    max_upload_mb: int = 5

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def secure_cookies(self) -> bool:
        """Cookies need HTTPS; plain-HTTP localhost development cannot use the Secure flag."""
        return self.app_env in ("staging", "production")

    def jwt_key(self) -> str:
        key = self.jwt_secret.get_secret_value()
        if len(key) < 32:
            raise RuntimeError("JWT_SECRET must be set to at least 32 characters")
        return key

    def aes_key(self) -> bytes:
        try:
            key = base64.b64decode(self.encryption_key.get_secret_value(), validate=True)
        except binascii.Error as exc:
            raise RuntimeError("ENCRYPTION_KEY must be base64") from exc
        if len(key) != 32:
            raise RuntimeError("ENCRYPTION_KEY must decode to 32 bytes (AES-256)")
        return key

    def _db_url(self, user: str, password: SecretStr) -> URL:
        return URL.create(
            drivername="mysql+asyncmy",
            username=user,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )

    @property
    def database_url(self) -> URL:
        """Runtime account: DML only (Security §8)."""
        return self._db_url(self.db_user, self.db_password)

    @property
    def migrate_database_url(self) -> URL:
        """DDL account, used only by Alembic during deployment."""
        return self._db_url(self.db_migrate_user, self.db_migrate_password)


@lru_cache
def get_settings() -> Settings:
    return Settings()
