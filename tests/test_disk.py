"""Тесты модуля дисков (без сети)."""
from modules.disk import DiskInfo, check_local_disk


def test_status_thresholds():
    assert DiskInfo("s", "/", 10, 1, 9, 50).status == "OK"
    assert DiskInfo("s", "/", 10, 8, 2, 80).status == "WARN"
    assert DiskInfo("s", "/", 10, 9, 1, 95).status == "CRITICAL"


def test_check_local_disk():
    d = check_local_disk("/")
    assert d.total_gb > 0
    assert 0 <= d.percent <= 100
    assert d.server == "localhost"
