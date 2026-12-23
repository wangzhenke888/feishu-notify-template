import asyncio
import json

import httpx
import pytest

from feishu_notify.errors import ConfigError
from providers import example_provider
from providers.example_provider import ExampleProvider


def test_local_json(tmp_path):
    file = tmp_path / "payload.json"
    file.write_text(json.dumps({"text": "hello"}))
    assert asyncio.run(ExampleProvider(file=str(file)).collect({"dry_run": True})) == {
        "text": "hello"
    }


def test_http_offline_rejected(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("Offline provider must not construct an HTTP client")

    monkeypatch.setattr(example_provider.httpx, "AsyncClient", reject)
    with pytest.raises(ConfigError, match="payload-file"):
        asyncio.run(ExampleProvider(url="https://example.invalid").collect({"dry_run": True}))


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(200, json={"text": "hello"}), None),
        (httpx.Response(200, content=b"x" * (1024 * 1024 + 1)), "size limit"),
        (httpx.Response(200, json=["not", "object"]), "JSON object"),
        (httpx.Response(302, headers={"location": "https://example.invalid/other"}), "failed"),
        (httpx.Response(500), "failed"),
    ],
)
def test_http_provider(monkeypatch, response, error):
    original = httpx.AsyncClient

    def handler(request):
        assert request.url == httpx.URL("https://example.invalid/data")
        return response

    def factory(**kwargs):
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(example_provider.httpx, "AsyncClient", factory)
    provider = ExampleProvider(url="https://example.invalid/data", timeout=1)
    if error:
        with pytest.raises(ConfigError, match=error):
            asyncio.run(provider.collect({}))
    else:
        assert asyncio.run(provider.collect({})) == {"text": "hello"}


def test_http_timeout_is_sanitized(monkeypatch):
    original = httpx.AsyncClient

    def handler(request):
        raise httpx.ReadTimeout("private url", request=request)

    def factory(**kwargs):
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(example_provider.httpx, "AsyncClient", factory)
    with pytest.raises(ConfigError, match="timed out") as caught:
        asyncio.run(ExampleProvider(url="https://example.invalid").collect({}))
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"url": "http://example.invalid"},
        {"url": "https://example.invalid", "timeout": 0},
        {"file": "missing-file.json"},
        {"file": "a", "url": "https://example.invalid"},
    ],
)
def test_invalid_provider_config(params):
    with pytest.raises(ConfigError):
        ExampleProvider(**params)
