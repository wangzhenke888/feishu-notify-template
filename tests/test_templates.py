import copy

import pytest

from feishu_notify.errors import ConfigError
from feishu_notify.templates import render


def test_text():
    assert render("text", {"text": "你好"}).as_dict() == {
        "msg_type": "text",
        "content": {"text": "你好"},
    }


def test_post():
    message = render("post", {"title": "标题", "paragraphs": ["第一段", "第二段"]})
    assert message.msg_type == "post"
    assert message.content["zh_cn"]["content"][1] == [{"tag": "text", "text": "第二段"}]


def test_card_pure_and_optional_link():
    payload = {
        "title": "简报",
        "items": ["第一项", "第二项"],
        "link": {"text": "查看", "url": "https://example.invalid"},
    }
    original = copy.deepcopy(payload)
    message = render("daily_report", payload)
    assert message.msg_type == "interactive"
    assert message.content["header"]["title"]["content"] == "简报"
    assert len(message.content["elements"]) == 3
    assert message.content["elements"][2]["actions"][0]["url"] == "https://example.invalid"
    assert payload == original
    del payload["link"]
    assert len(render("daily_report", payload).content["elements"]) == 2


@pytest.mark.parametrize(
    ("template", "payload"),
    [
        ("missing", {}),
        ("text", {"text": ""}),
        ("post", {"title": "Title", "paragraphs": [1]}),
        ("daily_report", {"title": "Title", "items": []}),
        (
            "daily_report",
            {"title": "Title", "items": ["a"], "link": {"url": "http://x", "text": "x"}},
        ),
    ],
)
def test_invalid_payload(template, payload):
    with pytest.raises(ConfigError):
        render(template, payload)
