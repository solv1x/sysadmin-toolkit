"""Проверка дисков: локально (psutil) и удалённо (paramiko). Без Qt."""
from __future__ import annotations
import os
from dataclasses import dataclass
from typing import Optional
import psutil
try:
    import paramiko
    HAS_PARAMIKO = True
except ImportError:
    HAS_PARAMIKO = False


@dataclass
class DiskInfo:
    """Снимок состояния раздела."""
    server: str
    path: str
    total_gb: float
    used_gb: float
    free_gb: float
    percent: float

    @property
    def status(self) -> str:
        if self.percent < 70:
            return "OK"
        if self.percent < 85:
            return "WARN"
        return "CRITICAL"


def check_local_disk(path: str) -> DiskInfo:
    """Проверить локальный раздел через psutil."""
    if os.name == "nt" and not path.endswith("\\"):
        path = path.rstrip("/") + "\\"
    u = psutil.disk_usage(path)
    return DiskInfo("localhost", path, u.total / 1024**3, u.used / 1024**3,
                    u.free / 1024**3, float(u.percent))


def check_remote_disk(host: str, port: int, user: str, path: str,
                      key_path: Optional[str] = None,
                      server_name: Optional[str] = None) -> DiskInfo:
    """Проверить удалённый раздел по SSH (df -B1)."""
    if not HAS_PARAMIKO:
        raise RuntimeError("paramiko не установлен")
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        kw = {"hostname": host, "port": port, "username": user, "timeout": 10}
        if key_path:
            kw["key_filename"] = os.path.expanduser(key_path)
        c.connect(**kw)
        out = c.exec_command(f"df -B1 {path} | tail -1", timeout=10)[1].read().decode().strip()
        p = out.split()
        if len(p) < 5:
            raise RuntimeError(f"некорректный df output: {out}")
        return DiskInfo(server_name or host, path, int(p[1]) / 1024**3,
                        int(p[2]) / 1024**3, int(p[3]) / 1024**3, float(p[4].rstrip("%")))
    finally:
        c.close()
