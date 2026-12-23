import asyncio
import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from feishu_notify import client as module
from feishu_notify.client import FeishuClient, retry_after_seconds
from feishu_notify.errors import FeishuClientError


def token_response(expire=7200):
    return httpx.Response(
        200, json={"code": 0, "tenant_access_token": "test-token-only", "expire": expire}
    )


def success_response():
    return httpx.Response(200, json={"code": 0, "data": {"message_id": "test-message"}})


def test_token_cache_and_early_refresh(settings, monkeypatch):
    calls = []
    clock = [1000.0]
    monkeypatch.setattr(
        module, "time", type("Clock", (), {"monotonic": staticmethod(lambda: clock[0])})
    )

    def handler(request):
        calls.append(request.url.path)
        assert json.loads(request.content) == {
            "app_id": "cli_test_only",
            "app_secret": "test-secret-only",
        }
        return token_response(expire=600)

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            assert await client.get_tenant_access_token() == "test-token-only"
            clock[0] = 1299
            assert await client.get_tenant_access_token() == "test-token-only"
            clock[0] = 1300
            assert await client.get_tenant_access_token() == "test-token-only"

    asyncio.run(run())
    assert calls == ["/open-apis/auth/v3/tenant_access_token/internal"] * 2


@pytest.mark.parametrize(
    ("method", "kind", "content"),
    [
        ("send_text", "text", "hello"),
        ("send_post", "post", {"zh_cn": {"title": "hi", "content": []}}),
        ("send_card", "interactive", {"elements": []}),
    ],
)
def test_send_content_uuid_and_auth(settings, method, kind, content):
    requests = []

    def handler(request):
        requests.append(request)
        if "tenant_access_token" in request.url.path:
            return token_response()
        assert request.url.path == "/open-apis/im/v1/messages"
        assert request.url.params["receive_id_type"] == "chat_id"
        assert request.headers["Authorization"] == "Bearer test-token-only"
        body = json.loads(request.content)
        assert body["receive_id"] == "oc_test"
        assert body["uuid"] == "stable-test-uuid"
        assert body["msg_type"] == kind
        assert json.loads(body["content"]) == ({"text": content} if kind == "text" else content)
        return success_response()

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            result = await getattr(client, method)(
                "chat_id", "oc_test", content, uuid="stable-test-uuid"
            )
            assert result["code"] == 0

    asyncio.run(run())
    assert len(requests) == 2


@pytest.mark.parametrize(("status", "code"), [(429, 0), (503, None), (200, 230020), (400, 10500)])
def test_retry_success(settings, monkeypatch, status, code):
    delays = []
    uuids = []

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(module.asyncio, "sleep", sleep)

    def handler(request):
        if "tenant_access_token" in request.url.path:
            return token_response()
        uuids.append(json.loads(request.content)["uuid"])
        if len(uuids) <= 2:
            return httpx.Response(status, json={"code": code}, headers={"Retry-After": "4"})
        return success_response()

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            await client.send_text("open_id", "ou_test", "private", uuid="same")

    asyncio.run(run())
    assert delays == [4, 4]
    assert uuids == ["same"] * 3


def test_exhausts_retry_budget_including_token(settings, monkeypatch):
    delays = []
    calls = []

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(module.asyncio, "sleep", sleep)

    def handler(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(503)
        if len(calls) == 2:
            return token_response()
        raise httpx.ReadTimeout("private token and payload", request=request)

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(FeishuClientError) as caught:
                await client.send_text("user_id", "test", "secret payload", uuid="same")
            assert caught.value.retryable
            assert "private" not in str(caught.value)

    asyncio.run(run())
    assert delays == [1, 2]
    assert len(calls) == 4


@pytest.mark.parametrize(
    ("status", "code"), [(302, 0), (200, 230001), (400, 230027), (429, 99991403), (200, None)]
)
def test_permanent_error_is_safe(settings, status, code, caplog):
    calls = []

    def handler(request):
        if "tenant_access_token" in request.url.path:
            return token_response()
        calls.append(request)
        return httpx.Response(status, json={"code": code, "msg": "private secret payload"})

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(FeishuClientError) as caught:
                await client.send_text("union_id", "on_test", "secret payload")
            error = caught.value
            assert error.status_code == status
            assert error.error_code == code
            assert not error.retryable
            assert "private" not in str(error)

    asyncio.run(run())
    assert len(calls) == 1
    assert "test-secret-only" not in caplog.text
    assert "test-token-only" not in caplog.text
    assert "secret payload" not in caplog.text


def test_retry_after_date_and_invalid():
    future = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
    assert 28 <= retry_after_seconds(future) <= 30
    assert retry_after_seconds("2.5") == 2.5
    for value in ("", "bad", "-2", "nan", "inf"):
        assert retry_after_seconds(value) == 0


def test_email_resolution_and_token_reuse(settings):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if "tenant_access_token" in request.url.path:
            return token_response()
        if "batch_get_id" in request.url.path:
            assert request.url.params["user_id_type"] == "open_id"
            assert json.loads(request.content) == {"emails": ["fake@example.invalid"]}
            return httpx.Response(
                200, json={"code": 0, "data": {"user_list": [{"user_id": "ou_test"}]}}
            )
        return success_response()

    async def run():
        async with FeishuClient(settings, transport=httpx.MockTransport(handler)) as client:
            from feishu_notify.targets import Target

            target = await Target("email", "fake@example.invalid").resolve_email(client)
            assert target.receive_id_type == "open_id"
            assert target.receive_id == "ou_test"
            await client.send_text(target.receive_id_type, target.receive_id, "hello")

    asyncio.run(run())
    assert paths == [
        "/open-apis/auth/v3/tenant_access_token/internal",
        "/open-apis/contact/v3/users/batch_get_id",
        "/open-apis/im/v1/messages",
    ]
