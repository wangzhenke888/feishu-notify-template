"""Pure Feishu card and rich-text post builders."""

from feishu_notify.config import is_https_url
from feishu_notify.errors import ConfigError


def required_text(payload: dict, key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Payload field {key} must be a non-empty string")
    return value


def text_list(payload: dict, key: str) -> list[str]:
    values = payload.get(key)
    if (
        not isinstance(values, list)
        or not values
        or not all(isinstance(value, str) and value.strip() for value in values)
    ):
        raise ConfigError(f"Payload field {key} must be a non-empty array of strings")
    return values


def plain_text(content: str) -> dict:
    return {"tag": "plain_text", "content": content}


def build_post(title: str, paragraphs: list[str]) -> dict:
    return {
        "zh_cn": {
            "title": title,
            "content": [[{"tag": "text", "text": paragraph}] for paragraph in paragraphs],
        }
    }


def build_daily_report(payload: dict) -> dict:
    title = required_text(payload, "title")
    items = text_list(payload, "items")
    elements = [{"tag": "div", "text": plain_text(f"• {item}")} for item in items]
    if "link" in payload:
        link = payload["link"]
        if not isinstance(link, dict):
            raise ConfigError("Payload field link must be an object")
        url = required_text(link, "url")
        label = required_text(link, "text")
        if not is_https_url(url):
            raise ConfigError("Card link URL must use HTTPS")
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {"tag": "button", "text": plain_text(label), "url": url, "type": "primary"}
                ],
            }
        )
    return {
        "config": {"wide_screen_mode": True},
        "header": {"template": "blue", "title": plain_text(title)},
        "elements": elements,
    }
