"""Resolve configured recipient aliases without exposing recipient values."""

import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from feishu_notify.client import FeishuClient, ReceiveIdType
from feishu_notify.config import configured, env_value, read_json_object
from feishu_notify.errors import ConfigError


class TargetConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    receive_id_type: ReceiveIdType
    receive_id: str | None = None
    receive_id_env: str | None = None

    @field_validator("receive_id_env")
    @classmethod
    def validate_env_name(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Z_][A-Z0-9_]*", value):
            raise ValueError("Invalid environment variable name")
        return value


@dataclass(frozen=True, repr=False)
class Target:
    receive_id_type: ReceiveIdType
    receive_id: str

    async def resolve_email(self, client: FeishuClient) -> "Target":
        if self.receive_id_type == "email":
            return Target("open_id", await client.get_open_id_by_email(self.receive_id))
        return self


def load_targets(path: Path) -> dict[str, TargetConfig]:
    data = read_json_object(path, "targets.json")
    if not data:
        raise ConfigError("targets.json must define at least one alias")
    targets = {}
    for alias, value in data.items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", alias):
            raise ConfigError("Target aliases must contain only letters, digits, - or _")
        try:
            target = TargetConfig.model_validate(value)
        except ValidationError:
            raise ConfigError(f"Invalid target configuration for alias {alias}") from None
        if target.receive_id is not None and target.receive_id_type != "chat_id":
            raise ConfigError(f"Target {alias} must use an environment variable for private IDs")
        if not target.receive_id_env and not target.receive_id:
            raise ConfigError(f"Target {alias} requires receive_id or receive_id_env")
        targets[alias] = target
    return targets


def resolve_target(targets: dict[str, TargetConfig], alias: str) -> Target:
    config = targets.get(alias)
    if config is None:
        raise ConfigError("Unknown target alias")
    value = env_value(config.receive_id_env) if config.receive_id_env else None
    if value is None:
        value = config.receive_id
    if not configured(value):
        raise ConfigError(f"Target {alias} is missing its recipient environment variable or ID")
    assert value is not None
    value = value.strip()
    if not valid_id(config.receive_id_type, value):
        raise ConfigError(f"Target {alias} has an invalid recipient ID")
    return Target(config.receive_id_type, value)


def valid_id(kind: ReceiveIdType, value: str) -> bool:
    if not value or any(char.isspace() for char in value):
        return False
    prefixes = {"open_id": "ou_", "union_id": "on_", "chat_id": "oc_"}
    if kind in prefixes:
        return bool(re.fullmatch(prefixes[kind] + r"[A-Za-z0-9_-]+", value))
    if kind == "email":
        return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value))
    return True
