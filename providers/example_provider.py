"""Collect a JSON object from a local file or a public HTTPS endpoint."""

import asyncio
import math
from pathlib import Path

import httpx

from feishu_notify.config import MAX_JSON_BYTES, decode_json_object, is_https_url, read_json_object
from feishu_notify.errors import ConfigError
from feishu_notify.provider import PayloadProvider


class ExampleProvider(PayloadProvider):
    def __init__(
        self, *, file: str | None = None, url: str | None = None, timeout: float = 15
    ) -> None:
        if (file is None) == (url is None):
            raise ConfigError("Example provider requires exactly one file or HTTPS URL")
        if file is not None and (not isinstance(file, str) or not file.strip()):
            raise ConfigError("Example provider file must be a non-empty path")
        if url is not None and (not isinstance(url, str) or not is_https_url(url)):
            raise ConfigError("Example provider URL must use HTTPS")
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 60:
            raise ConfigError("Example provider timeout must be between 0 and 60 seconds")
        self.file = Path(file) if file is not None else None
        if self.file is not None and not self.file.is_file():
            raise ConfigError("Example provider JSON file does not exist")
        self.url = url
        self.timeout = timeout

    async def collect(self, context: dict) -> dict:
        if self.file is not None:
            return read_json_object(self.file, "provider JSON file")
        if context.get("dry_run"):
            raise ConfigError("Offline preview requires --payload-file for an HTTP provider")
        assert self.url is not None
        try:
            async with (
                asyncio.timeout(self.timeout),
                httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client,
                client.stream("GET", self.url) as response,
            ):
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(raw) + len(chunk) > MAX_JSON_BYTES:
                        raise ConfigError("Provider response exceeds the 1 MiB size limit")
                    raw.extend(chunk)
        except (httpx.HTTPError, TimeoutError):
            raise ConfigError("Provider HTTPS request failed or timed out") from None
        return decode_json_object(bytes(raw), "provider response")
