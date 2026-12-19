"""Вкладка Uptime: таблица состояния, демон, график matplotlib в окне."""
from __future__ import annotations
from typing import Callable, Dict
from loguru import logger
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QLabel)
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from app.config import AppConfig
from app.notifier import Notifier
from app.workers import UptimeMonitorThread
from modules.uptime import UptimeDB, FlapGuard, check_target


class UptimeTab(QWidget):
    def __init__(self, config: AppConfig, notifier: Notifier,
                 alert_cb: Callable[[str, str, str], None]):
        super().__init__()
        self._cfg = config
        self._notifier = notifier
        self._alert = alert_cb
        self._db = UptimeDB(config.uptime.db_path)
        self._flap = FlapGuard(config.uptime.anti_flap_failures)
        self._thread = None
        self._prev_state: Dict[str, bool] = {}
        self._init_ui()
        self._refresh_table()

    def _init_ui(self) -> None:
        v = QVBoxLayout(self)
        self._table = QTableWidget()
        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(
            ["Target", "Тип", "Статус", "Latency ms", "Uptime %", "Последняя проверка"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v.addWidget(self._table)
        bar = QHBoxLayout()
        self._btn_start = QPushButton("▶ Запустить мониторинг")
        self._btn_start.clicked.connect(self.start_monitoring)
        self._btn_stop = QPushButton("⏸ Стоп")
        self._btn_stop.clicked.connect(self.stop_monitoring)
        self._btn_24 = QPushButton("📈 24ч")
        self._btn_24.clicked.connect(lambda: self._plot(24))
        self._btn_7d = QPushButton("📈 7д")
        self._btn_7d.clicked.connect(lambda: self._plot(168))
        self._btn_once = QPushButton("🔄 Проверить сейчас")
        self._btn_once.clicked.connect(self._check_once)
        for b in (self._btn_start, self._btn_stop, self._btn_once, self._btn_24, self._btn_7d):
            bar.addWidget(b)
        bar.addStretch()
        v.addLayout(bar)
        self._fig = Figure(figsize=(6, 3), dpi=100, facecolor="#1e2126")
        self._canvas = FigureCanvasQTAgg(self._fig)
        self._ax = self._fig.add_subplot(111)
        self._style_ax()
        v.addWidget(self._canvas)

    def _style_ax(self) -> None:
        self._ax.set_facecolor("#14171b")
        self._ax.tick_params(colors="#c8ccd4")
        self._ax.spines["bottom"].set_color("#454c58")
        self._ax.spines["left"].set_color("#454c58")
        self._ax.spines["top"].set_visible(False)
        self._ax.spines["right"].set_visible(False)
        self._ax.set_ylabel("latency ms", color="#c8ccd4")

    def update_config(self, config: AppConfig) -> None:
        self._cfg = config
        self._db = UptimeDB(config.uptime.db_path)
        self._flap = FlapGuard(config.uptime.anti_flap_failures)
        self._refresh_table()

    def _refresh_table(self) -> None:
        targets = self._cfg.uptime.targets
        self._table.setRowCount(len(targets))
        for i, t in enumerate(targets):
            up = self._prev_state.get(t.target, True)
            lat = ""
            hist = self._db.history(t.target, 24)
            if hist:
                lat = f"{hist[-1].latency_ms:.0f}"
            pct = self._db.uptime_percent(t.target, 24)
            cells = [t.name, t.type, "● up" if up else "● down", lat,
                     f"{pct:.1f}%", hist[-1].timestamp.strftime("%H:%M:%S") if hist else "—"]
            for c, val in enumerate(cells):
                it = QTableWidgetItem(val)
                if c == 2:
                    it.setForeground(Qt.GlobalColor.green if up else Qt.GlobalColor.red)
                self._table.setItem(i, c, it)

    def start_monitoring(self) -> None:
        if self._thread and self._thread.isRunning():
            return
        if not self._cfg.uptime.targets:
            logger.warning("нет targets для uptime")
            return
        self._thread = UptimeMonitorThread(self._cfg.uptime.targets,
                                           self._cfg.uptime.check_interval_sec,
                                           self._flap, self._db)
        self._thread.tick.connect(self._on_tick)
        self._thread.status.connect(self._on_status)
        self._thread.start()
        logger.info("uptime мониторинг запущен")

    def stop_monitoring(self) -> None:
        if self._thread:
            self._thread.stop()
            self._thread.wait(3000)
            self._thread = None

    def _check_once(self) -> None:
        """Разовая проверка всех targets в потоке (без блокировки UI)."""
        from app.workers import DiskCheckWorker  # переиспользуем _FuncWorker-механику
        for t in self._cfg.uptime.targets:
            w = DiskCheckWorker(check_target, t.name, t.target, t.type, t.timeout_sec)
            w.signals.result.connect(self._on_tick)
            w.signals.error.connect(lambda e, n=t.name: logger.error(f"uptime {n}: {e}"))
            w.signals.finished.connect(self._refresh_table)
            self._thread_pool_once().start(w)

    def _thread_pool_once(self):
        from PySide6.QtCore import QThreadPool
        if not hasattr(self, "_once_pool"):
            self._once_pool = QThreadPool()
            self._once_pool.setMaxThreadCount(8)
        return self._once_pool

    def _on_tick(self, ck) -> None:
        pass

    def _on_status(self, target: str, is_up: bool) -> None:
        prev = self._prev_state.get(target)
        self._prev_state[target] = is_up
        self._refresh_table()
        if prev is not None and prev != is_up:
            t = next((x for x in self._cfg.uptime.targets if x.target == target), None)
            name = t.name if t else target
            state = "UP" if is_up else "DOWN"
            key = f"uptime_{target}"
            subj = f"{name}: {state}"
            body = f"Смена статуса {target} -> {state}"
            self._notifier.send_alert(key, subj, body)
            self._alert(key, subj, body)
            logger.warning(f"ALERT uptime: {subj}")

    def _plot(self, hours: int) -> None:
        self._ax.clear()
        self._style_ax()
        for t in self._cfg.uptime.targets[:5]:
            hist = self._db.history(t.target, hours)
            if hist:
                xs = [h.timestamp for h in hist]
                ys = [h.latency_ms for h in hist]
                self._ax.plot(xs, ys, marker=".", label=t.name)
        self._ax.legend(facecolor="#2b3038", labelcolor="#e6e6e6", edgecolor="#454c58")
        self._fig.autofmt_xdate()
        self._canvas.draw_idle()

    def cleanup(self) -> None:
        self.stop_monitoring()
