"""Environment settings and JSON configuration loading."""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from feishu_notify.errors import ConfigError

MAX_JSON_BYTES = 1024 * 1024


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FEISHU_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    app_id: str = Field(default="", repr=False)
    app_secret: SecretStr = SecretStr("")
    api_base_url: str = "https://open.feishu.cn/open-apis"
    timeout: float = Field(default=15, gt=0, allow_inf_nan=False)
    config_dir: Path = Path("config")

    @field_validator("api_base_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if not is_https_url(value):
            raise ValueError("API base URL must use HTTPS")
        parts = urlsplit(value)
        if parts.query or parts.fragment:
            raise ValueError("API base URL must omit query and fragment")
        return value.rstrip("/")

    def require_credentials(self) -> None:
        if not configured(self.app_id) or not configured(self.app_secret.get_secret_value()):
            raise ConfigError("FEISHU_APP_ID and FEISHU_APP_SECRET are required")


def configured(value: str | None) -> bool:
    return bool(value and value.strip() and value.strip().lower() != "replace_me")


def is_https_url(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return bool(
            parts.scheme == "https"
            and parts.hostname
            and not parts.username
            and not parts.password
            and not any(char.isspace() for char in value)
        )
    except ValueError:
        return False


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        raise ConfigError("Invalid FEISHU_ environment settings") from None


def env_value(name: str) -> str | None:
    # Match the settings precedence: an explicitly set environment variable wins.
    if name in os.environ:
        return os.environ[name]
    from dotenv import dotenv_values

    return dotenv_values(".env").get(name)


def decode_json_object(raw: bytes, label: str) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise ConfigError(f"{label} must contain valid JSON") from None
    if not isinstance(value, dict):
        raise ConfigError(f"{label} must be a JSON object")
    return value


def read_json_object(path: Path, label: str) -> dict:
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_JSON_BYTES + 1)
    except OSError:
        raise ConfigError(f"Cannot read {label}") from None
    if len(raw) > MAX_JSON_BYTES:
        raise ConfigError(f"{label} exceeds the 1 MiB size limit")
    return decode_json_object(raw, label)
