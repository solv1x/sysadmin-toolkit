"""Бэкапы: copy/tar/rsync + ротация. Без Qt."""
from __future__ import annotations
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional


@dataclass
class BackupResult:
    name: str
    success: bool
    duration_sec: float
    size_bytes: int
    dst_path: str
    error: Optional[str] = None


def _run(cmd: str) -> None:
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or f"exit {r.returncode}")


def _size(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def run_backup(name: str, src: str, dst: str, method: str = "copy",
               pre_command: Optional[str] = None, post_command: Optional[str] = None,
               progress_callback: Optional[Callable[[int], None]] = None) -> BackupResult:
    """Выполнить бэкап. progress_callback(0..100) вызывается из потока."""
    t0 = datetime.now()
    try:
        if pre_command:
            _run(pre_command)
        if progress_callback:
            progress_callback(10)
        s, d = Path(src), Path(dst)
        d.mkdir(parents=True, exist_ok=True)
        stamp = t0.strftime("%Y%m%d_%H%M%S")
        bn = f"{name}_{stamp}"
        if method == "copy":
            shutil.copytree(s, d / bn) if s.is_dir() else shutil.copy2(s, d / bn)
        elif method == "tar":
            with tarfile.open(d / f"{bn}.tar.gz", "w:gz") as t:
                t.add(s, arcname=s.name)
        elif method == "rsync":
            (d / bn).mkdir(parents=True, exist_ok=True)
            _run(f"rsync -a {src}/ {d / bn}/")
        else:
            raise ValueError(f"неизвестный метод: {method}")
        if progress_callback:
            progress_callback(90)
        if post_command:
            _run(post_command)
        if progress_callback:
            progress_callback(100)
        size = _size(d / f"{bn}.tar.gz") if method == "tar" else _size(d / bn)
        return BackupResult(name, True, (datetime.now() - t0).total_seconds(), size, str(d / bn))
    except Exception as e:
        return BackupResult(name, False, (datetime.now() - t0).total_seconds(), 0, "", str(e))


def rotate_backups(dst: str, retention_days: int) -> int:
    """Удалить старше retention_days. Возвращает число удалённых."""
    d = Path(dst)
    if not d.exists() or retention_days < 1:
        return 0
    cutoff = datetime.now() - timedelta(days=retention_days)
    n = 0
    for it in d.iterdir():
        if datetime.fromtimestamp(it.stat().st_mtime) < cutoff:
            shutil.rmtree(it) if it.is_dir() else it.unlink()
            n += 1
    return n
