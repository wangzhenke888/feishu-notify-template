import json

import pytest

from feishu_notify.errors import ConfigError
from feishu_notify.targets import load_targets, resolve_target


def write_targets(tmp_path, config):
    path = tmp_path / "targets.json"
    path.write_text(json.dumps({"default": config}))
    return load_targets(path)


def test_env_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPIENT", "oc_env")
    targets = write_targets(
        tmp_path,
        {"receive_id_type": "chat_id", "receive_id": "oc_direct", "receive_id_env": "RECIPIENT"},
    )
    assert resolve_target(targets, "default").receive_id == "oc_env"
    monkeypatch.delenv("RECIPIENT")
    monkeypatch.chdir(tmp_path)
    assert resolve_target(targets, "default").receive_id == "oc_direct"


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("open_id", "ou_test"),
        ("user_id", "test"),
        ("union_id", "on_test"),
        ("email", "fake@example.invalid"),
        ("chat_id", "oc_test"),
    ],
)
def test_supported_types(tmp_path, monkeypatch, kind, value):
    monkeypatch.setenv("RECIPIENT", value)
    targets = write_targets(tmp_path, {"receive_id_type": kind, "receive_id_env": "RECIPIENT"})
    assert resolve_target(targets, "default").receive_id == value


def test_missing_invalid_and_dotenv(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RECIPIENT", raising=False)
    targets = write_targets(tmp_path, {"receive_id_type": "open_id", "receive_id_env": "RECIPIENT"})
    with pytest.raises(ConfigError, match="missing"):
        resolve_target(targets, "default")
    (tmp_path / ".env").write_text("RECIPIENT=ou_dotenv\n")
    assert resolve_target(targets, "default").receive_id == "ou_dotenv"
    monkeypatch.setenv("RECIPIENT", "invalid")
    with pytest.raises(ConfigError, match="invalid"):
        resolve_target(targets, "default")
    with pytest.raises(ConfigError, match="Unknown"):
        resolve_target(targets, "unknown")


def test_reject_direct_personal_id(tmp_path):
    with pytest.raises(ConfigError, match="environment"):
        write_targets(tmp_path, {"receive_id_type": "open_id", "receive_id": "ou_test"})
