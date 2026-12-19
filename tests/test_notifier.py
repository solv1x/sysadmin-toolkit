"""Тесты throttling и отправки (без реальной сети)."""
import app.notifier as n
from app.config import NotificationsConfig, TelegramConfig


def test_throttle_blocks_second(monkeypatch):
    sent = []
    monkeypatch.setattr(n.requests, "post", lambda *a, **k: sent.append(1))
    cfg = NotificationsConfig(telegram=TelegramConfig(enabled=True, bot_token="t", chat_id="c"),
                              throttle_minutes=30)
    notif = n.Notifier(cfg)
    notif.send_alert("k", "s", "b")
    notif.send_alert("k", "s", "b")  # throttled
    assert len(sent) == 1


def test_throttle_cache_lru():
    t = n.ThrottleCache(max_size=2)
    assert t.should_send("a", 100)
    assert t.should_send("b", 100)
    assert t.should_send("c", 100)  # вытеснит a
    assert not t.should_send("b", 100)
