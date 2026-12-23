from datetime import date
from zoneinfo import ZoneInfo

from feishu_notify import idempotency


def test_uuid_stability_and_boundaries():
    day = date(2026, 12, 23)
    key = idempotency.make_uuid("report", "default", "key", day=day)
    assert len(key) == 43
    assert key == idempotency.make_uuid("report", "default", "key", day=day)
    assert key != idempotency.make_uuid("other", "default", "key", day=day)
    assert key != idempotency.make_uuid("report", "other", "key", day=day)
    assert key != idempotency.make_uuid("report", "default", "new", day=day)
    assert key != idempotency.make_uuid("report", "default", "key", day=date(2026, 12, 24))
    assert idempotency.make_uuid("a", "b:c", "d", day=day) != idempotency.make_uuid(
        "a:b", "c", "d", day=day
    )


def test_default_day_uses_shanghai(monkeypatch):
    class FakeDatetime:
        @staticmethod
        def now(tz):
            assert tz == ZoneInfo("Asia/Shanghai")
            return type("Now", (), {"date": lambda self: date(2026, 12, 23)})()

    monkeypatch.setattr(idempotency, "datetime", FakeDatetime)
    assert idempotency.make_uuid("t", "a") == idempotency.make_uuid(
        "t", "a", day=date(2026, 12, 23)
    )
