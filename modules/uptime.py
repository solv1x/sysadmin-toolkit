"""Мониторинг доступности: ping/HTTP + SQLite + anti-flap. Без Qt."""
from __future__ import annotations
import platform
import sqlite3
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional
import requests


@dataclass
class UptimeCheck:
    target: str
    name: str
    check_type: str
    is_up: bool
    latency_ms: float
    timestamp: datetime
    error: Optional[str] = None


class UptimeDB:
    """SQLite-хранилище истории проверок."""

    def __init__(self, db_path: str):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._c() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT, target TEXT, name TEXT,
                check_type TEXT, is_up INTEGER, latency_ms REAL, timestamp TEXT, error TEXT)""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_ts ON checks(timestamp)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_tg ON checks(target)")

    def _c(self):
        return sqlite3.connect(self.path)

    def save(self, ck: UptimeCheck) -> None:
        with self._c() as c:
            c.execute("INSERT INTO checks (target,name,check_type,is_up,latency_ms,timestamp,error)"
                      " VALUES (?,?,?,?,?,?,?)",
                      (ck.target, ck.name, ck.check_type, int(ck.is_up), ck.latency_ms,
                       ck.timestamp.isoformat(), ck.error))

    def history(self, target: str, hours: int = 24) -> List[UptimeCheck]:
        since = (datetime.now() - timedelta(hours=hours)).isoformat()
        with self._c() as c:
            rows = c.execute("SELECT target,name,check_type,is_up,latency_ms,timestamp,error"
                             " FROM checks WHERE target=? AND timestamp>=? ORDER BY timestamp",
                             (target, since)).fetchall()
        return [UptimeCheck(r[0], r[1], r[2], bool(r[3]), r[4], datetime.fromisoformat(r[5]), r[6])
                for r in rows]

    def uptime_percent(self, target: str, hours: int = 24) -> float:
        h = self.history(target, hours)
        return (sum(1 for x in h if x.is_up) / len(h) * 100) if h else 0.0


def _ping(target: str, timeout: float) -> tuple[bool, float]:
    cmd = (["ping", "-n", "1", "-w", str(int(timeout * 1000)), target]
           if platform.system() == "Windows"
           else ["ping", "-c", "1", "-W", str(int(timeout)), target])
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 1)
        return r.returncode == 0, (time.time() - t0) * 1000
    except Exception:
        return False, 0.0


def _http(url: str, timeout: float) -> tuple[bool, float]:
    t0 = time.time()
    try:
        r = requests.get(url, timeout=timeout, allow_redirects=True)
        return r.status_code < 400, (time.time() - t0) * 1000
    except Exception:
        return False, 0.0


def check_target(name: str, target: str, check_type: str = "ping",
                 timeout: float = 2.0) -> UptimeCheck:
    if check_type == "ping":
        up, lat = _ping(target, timeout)
    elif check_type in ("http", "https"):
        url = target if target.startswith("http") else f"{check_type}://{target}"
        up, lat = _http(url, timeout)
    else:
        raise ValueError(f"неизвестный тип: {check_type}")
    return UptimeCheck(target, name, check_type, up, lat, datetime.now())


class FlapGuard:
    """Anti-flap: threshold неудач подряд -> down; успех -> up сразу."""

    def __init__(self, threshold: int = 3):
        self.th = max(1, threshold)
        self._fails: dict[str, int] = {}
        self._state: dict[str, bool] = {}

    def apply(self, target: str, is_up: bool) -> bool:
        if is_up:
            self._fails[target] = 0
            self._state[target] = True
            return True
        self._fails[target] = self._fails.get(target, 0) + 1
        if self._fails[target] >= self.th:
            self._state[target] = False
        return self._state.get(target, True)
