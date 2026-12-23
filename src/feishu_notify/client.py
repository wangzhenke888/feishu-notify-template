"""Async transport for outbound Feishu notifications."""

import asyncio
import json
import logging
import math
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Literal

import httpx

from feishu_notify.config import Settings, load_settings
from feishu_notify.errors import ConfigError, FeishuClientError

ReceiveIdType = Literal["open_id", "user_id", "union_id", "email", "chat_id"]
MessageType = Literal["text", "post", "interactive"]

# Documented temporary system/rate-limit errors.
RETRYABLE_CODES = {99991400, 10500, 230020, 230049}
# Monthly API quota exhaustion cannot be fixed by a short retry.
PERMANENT_CODES = {99991403}
logger = logging.getLogger(__name__)


def retry_after_seconds(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            seconds = (when - datetime.now(UTC)).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return 0
    return max(0, seconds) if math.isfinite(seconds) else 0


def response_data(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    code = body.get("code")
    code = code if type(code) is int else None
    status = response.status_code
    if not response.is_success or code != 0:
        retryable = code not in PERMANENT_CODES and (
            status == 429 or status >= 500 or code in RETRYABLE_CODES
        )
        raise FeishuClientError(
            status_code=status,
            error_code=code,
            retryable=retryable,
            retry_after=retry_after_seconds(response.headers.get("Retry-After", "")),
        )
    return body


class FeishuClient:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self.settings.require_credentials()
        self._http = httpx.AsyncClient(
            base_url=self.settings.api_base_url,
            timeout=self.settings.timeout,
            transport=transport,
            follow_redirects=False,
        )
        self._token: str | None = None
        self._expires_at = 0.0
        self._token_lock = asyncio.Lock()

    async def __aenter__(self) -> "FeishuClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(
        self, path: str, *, body: dict, params: dict | None = None, token: str | None = None
    ) -> dict:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = await self._http.post(path, json=body, params=params, headers=headers)
        except httpx.RequestError:
            raise FeishuClientError("Feishu network failure", retryable=True) from None
        return response_data(response)

    async def get_tenant_access_token(self) -> str:
        async with self._token_lock:
            if self._token and time.monotonic() < self._expires_at:
                return self._token
            started = time.monotonic()
            data = await self._request(
                "auth/v3/tenant_access_token/internal",
                body={
                    "app_id": self.settings.app_id,
                    "app_secret": self.settings.app_secret.get_secret_value(),
                },
            )
            token = data.get("tenant_access_token")
            expires = data.get("expire")
            if (
                not isinstance(token, str)
                or not token.strip()
                or type(expires) is not int
                or expires <= 0
            ):
                raise FeishuClientError("Invalid Feishu token response")
            self._token = token
            self._expires_at = started + max(0, expires - 300)
            return token

    async def _authenticated_request(self, path: str, *, body: dict, params: dict) -> dict:
        # A single retry budget covers token acquisition and the API operation.
        for attempt in range(1, 4):
            try:
                token = await self.get_tenant_access_token()
                return await self._request(path, body=body, params=params, token=token)
            except FeishuClientError as error:
                if not error.retryable or attempt == 3:
                    raise
                delay = max(2 ** (attempt - 1), error.retry_after)
                logger.warning(
                    json.dumps(
                        {
                            "event": "feishu_retry",
                            "attempt": attempt,
                            "status_code": error.status_code,
                            "error_code": error.error_code,
                            "delay_seconds": delay,
                        }
                    )
                )
                await asyncio.sleep(delay)
        raise AssertionError("Unreachable retry loop")

    async def get_open_id_by_email(self, email: str) -> str:
        data = await self._authenticated_request(
            "contact/v3/users/batch_get_id",
            body={"emails": [email]},
            params={"user_id_type": "open_id"},
        )
        result = data.get("data")
        users = result.get("user_list") if isinstance(result, dict) else None
        if isinstance(users, list) and len(users) == 1 and isinstance(users[0], dict):
            open_id = users[0].get("user_id")
            if isinstance(open_id, str) and open_id.startswith("ou_") and len(open_id) > 3:
                return open_id
        raise FeishuClientError("Email could not be resolved to a Feishu open_id")

    async def send(
        self,
        receive_id_type: ReceiveIdType,
        receive_id: str,
        msg_type: MessageType,
        content: dict,
        *,
        uuid: str | None = None,
    ) -> dict:
        if receive_id_type not in {"open_id", "user_id", "union_id", "email", "chat_id"}:
            raise ConfigError("Unsupported receive_id_type")
        if not receive_id.strip():
            raise ConfigError("Recipient ID is required")
        if msg_type not in {"text", "post", "interactive"}:
            raise ConfigError("Unsupported msg_type")
        body = {
            "receive_id": receive_id,
            "msg_type": msg_type,
            "content": json.dumps(content, ensure_ascii=False, allow_nan=False),
        }
        if uuid is not None:
            if not 1 <= len(uuid) <= 50:
                raise ConfigError("Message uuid must contain 1 to 50 characters")
            body["uuid"] = uuid
        return await self._authenticated_request(
            "im/v1/messages", body=body, params={"receive_id_type": receive_id_type}
        )

    async def send_text(
        self, receive_id_type: ReceiveIdType, receive_id: str, text: str, *, uuid: str | None = None
    ) -> dict:
        return await self.send(receive_id_type, receive_id, "text", {"text": text}, uuid=uuid)

    async def send_post(
        self,
        receive_id_type: ReceiveIdType,
        receive_id: str,
        post: dict,
        *,
        uuid: str | None = None,
    ) -> dict:
        return await self.send(receive_id_type, receive_id, "post", post, uuid=uuid)

    async def send_card(
        self,
        receive_id_type: ReceiveIdType,
        receive_id: str,
        card: dict,
        *,
        uuid: str | None = None,
    ) -> dict:
        return await self.send(receive_id_type, receive_id, "interactive", card, uuid=uuid)
