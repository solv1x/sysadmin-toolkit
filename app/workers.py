"""QRunnable/QThread-обёртки. Логика — в modules, здесь только запуск+сигналы."""
from __future__ import annotations
import time
from typing import Callable
from loguru import logger
from PySide6.QtCore import QRunnable, QObject, QThread, Signal, Slot


class WorkerSignals(QObject):
    started = Signal()
    progress = Signal(int)
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class BaseWorker(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = WorkerSignals()
        self._cancel = False
        self.setAutoDelete(True)

    def cancel(self) -> None:
        self._cancel = True

    @property
    def is_cancelled(self) -> bool:
        return self._cancel


class _FuncWorker(BaseWorker):
    """Запуск произвольной функции в пуле."""
    def __init__(self, fn: Callable, *a, **kw):
        super().__init__()
        self._fn, self._a, self._kw = fn, a, kw

    @Slot()
    def run(self) -> None:
        self.signals.started.emit()
        try:
            r = self._fn(*self._a, **self._kw)
            if not self.is_cancelled:
                self.signals.result.emit(r)
        except Exception as e:
            logger.error(f"{self._fn.__name__}: {e}")
            self.signals.error.emit(str(e))
        finally:
            self.signals.finished.emit()


class DiskCheckWorker(_FuncWorker):
    pass


class ADReportWorker(_FuncWorker):
    pass


class BackupWorker(BaseWorker):
    """Бэкап с пробросом progress_callback."""
    def __init__(self, fn: Callable, *a, **kw):
        super().__init__()
        self._fn, self._a, self._kw = fn, a, kw

    @Slot()
    def run(self) -> None:
        self.signals.started.emit()
        try:
            kw = dict(self._kw)
            kw["progress_callback"] = lambda p: (not self.is_cancelled) and self.signals.progress.emit(p)
            r = self._fn(*self._a, **kw)
            if not self.is_cancelled:
                self.signals.result.emit(r)
        except Exception as e:
            logger.error(f"backup: {e}")
            self.signals.error.emit(str(e))
        finally:
            self.signals.finished.emit()


class UptimeMonitorThread(QThread):
    """Демон-цикл проверок. sleep только внутри потока, UI не блокируется."""
    tick = Signal(object)        # UptimeCheck
    status = Signal(str, bool)   # target, состояние после anti-flap

    def __init__(self, targets, interval: int, flap, db, parent=None):
        super().__init__(parent)
        self._targets = targets
        self._interval = max(1, interval)
        self._flap = flap
        self._db = db
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        from modules.uptime import check_target
        while not self._stop:
            for t in self._targets:
                if self._stop:
                    break
                try:
                    ck = check_target(t.name, t.target, t.type, t.timeout_sec)
                    self._db.save(ck)
                    self.tick.emit(ck)
                    self.status.emit(t.target, self._flap.apply(t.target, ck.is_up))
                except Exception as e:
                    logger.error(f"uptime {t.name}: {e}")
            slept = 0.0
            while slept < self._interval and not self._stop:
                time.sleep(0.2)
                slept += 0.2
