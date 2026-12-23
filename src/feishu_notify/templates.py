"""Pure renderers registered under product-facing template names."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from feishu_notify.cards import build_daily_report, build_post, required_text, text_list
from feishu_notify.errors import ConfigError


@dataclass(frozen=True)
class Message:
    msg_type: Literal["text", "post", "interactive"]
    content: dict

    def as_dict(self) -> dict:
        return {"msg_type": self.msg_type, "content": self.content}


Renderer = Callable[[dict], Message]
TEMPLATES: dict[str, Renderer] = {}


def register_template(name: str) -> Callable[[Renderer], Renderer]:
    def register(renderer: Renderer) -> Renderer:
        if name in TEMPLATES:
            raise ValueError("Duplicate template registration")
        TEMPLATES[name] = renderer
        return renderer

    return register


def render(template: str, payload: dict) -> Message:
    renderer = TEMPLATES.get(template)
    if renderer is None:
        raise ConfigError("Unknown message template")
    return renderer(payload)


@register_template("text")
def render_text(payload: dict) -> Message:
    return Message("text", {"text": required_text(payload, "text")})


@register_template("post")
def render_post(payload: dict) -> Message:
    return Message(
        "post", build_post(required_text(payload, "title"), text_list(payload, "paragraphs"))
    )


@register_template("daily_report")
def render_daily_report(payload: dict) -> Message:
    return Message("interactive", build_daily_report(payload))
