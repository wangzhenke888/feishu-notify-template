import json
import logging
from pathlib import Path

import httpx
import pytest

from feishu_notify import cli
from feishu_notify.client import FeishuClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("FEISHU_APP_ID", "cli_test")
    monkeypatch.setenv("FEISHU_APP_SECRET", "fake-secret")
    monkeypatch.setenv("FEISHU_TARGET_OPEN_ID", "ou_test")
    monkeypatch.setenv("FEISHU_CONFIG_DIR", str(ROOT / "config"))
    monkeypatch.setenv("FEISHU_API_BASE_URL", "https://feishu.invalid/open-apis")


def test_check_config_and_missing(monkeypatch):
    assert cli.main(["check-config"]) == 0
    monkeypatch.setenv("FEISHU_APP_SECRET", "")
    assert cli.main(["check-config"]) == 1


def test_preview_and_dry_run_offline(monkeypatch, capsys, caplog):
    caplog.set_level(logging.INFO)

    def reject(request):
        pytest.fail("Dry run must not send any request")

    monkeypatch.setattr(
        cli,
        "FeishuClient",
        lambda settings: FeishuClient(settings, transport=httpx.MockTransport(reject)),
    )
    monkeypatch.setenv("FEISHU_APP_SECRET", "")
    args = ["--template", "daily_report", "--target", "default"]
    assert cli.main(["preview", *args]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["msg_type"] == "interactive"
    assert "receive_id" not in preview
    assert cli.main(["push", *args, "--dry-run"]) == 0
    assert capsys.readouterr().out == ""
    assert "fake-secret" not in caplog.text


def test_direct_payload_and_send(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    requests = []

    def handler(request):
        requests.append(request)
        if "tenant_access_token" in request.url.path:
            return httpx.Response(
                200, json={"code": 0, "tenant_access_token": "secret-token", "expire": 7200}
            )
        assert json.loads(json.loads(request.content)["content"]) == {"text": "private message"}
        assert len(json.loads(request.content)["uuid"]) == 43
        return httpx.Response(200, json={"code": 0})

    monkeypatch.setattr(
        cli,
        "FeishuClient",
        lambda settings: FeishuClient(settings, transport=httpx.MockTransport(handler)),
    )
    payload = tmp_path / "payload.json"
    payload.write_text('{"text":"private message"}')
    assert (
        cli.main(
            ["push", "--template", "text", "--target", "default", "--payload-file", str(payload)]
        )
        == 0
    )
    assert len(requests) == 2
    for private in ("fake-secret", "secret-token", "private message", "ou_test"):
        assert private not in caplog.text


def test_missing_target_returns_nonzero(monkeypatch):
    monkeypatch.setenv("FEISHU_TARGET_OPEN_ID", "")
    assert cli.main(["preview", "--template", "daily_report", "--target", "default"]) == 1


def test_payload_file_bypasses_provider(monkeypatch, tmp_path, capsys):
    def fail(path):
        pytest.fail("Direct payload must bypass provider")

    monkeypatch.setattr(cli, "load_providers", fail)
    payload = tmp_path / "payload.json"
    payload.write_text('{"text":"sample"}')
    assert (
        cli.main(
            ["preview", "--template", "text", "--target", "default", "--payload-file", str(payload)]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["content"] == {"text": "sample"}
