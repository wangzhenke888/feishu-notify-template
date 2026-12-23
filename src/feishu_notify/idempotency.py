"""Deterministic Feishu request IDs."""

import base64
import hashlib
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo


def shanghai_date() -> date:
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def make_uuid(template: str, target: str, biz_key: str = "", *, day: date | None = None) -> str:
    values = [(day or shanghai_date()).isoformat(), template, target, biz_key]
    raw = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    # The API permits 50 characters. Base64url preserves all 256 digest bits in 43.
    return base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
