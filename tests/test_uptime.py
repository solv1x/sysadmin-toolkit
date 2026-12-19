"""Тесты uptime: БД, anti-flap, разовая проверка."""
from datetime import datetime
from modules.uptime import UptimeDB, UptimeCheck, FlapGuard


def test_db_roundtrip(tmp_path):
    db = UptimeDB(str(tmp_path / "u.db"))
    ck = UptimeCheck("t1", "n1", "ping", True, 12.3, datetime.now())
    db.save(ck)
    h = db.history("t1", 1)
    assert len(h) == 1
    assert h[0].is_up and abs(h[0].latency_ms - 12.3) < 1e-6
    assert db.uptime_percent("t1", 1) == 100.0


def test_flap_guard():
    g = FlapGuard(3)
    assert g.apply("x", True) is True
    assert g.apply("x", False) is True   # 1 fail
    assert g.apply("x", False) is True   # 2 fail
    assert g.apply("x", False) is False  # 3 fail -> down
    assert g.apply("x", True) is True    # восстановление
