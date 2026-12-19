"""Вкладка Бэкапы: список jobs, детали, запуск, ротация, прогресс."""
from __future__ import annotations
from typing import Callable, Dict
from loguru import logger
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QLabel,
                               QPushButton, QSpinBox, QProgressBar, QFormLayout, QGroupBox)
from app.config import AppConfig, BackupJob
from app.notifier import Notifier
from app.workers import BackupWorker
from modules.backup import run_backup, rotate_backups


class BackupTab(QWidget):
    def __init__(self, config: AppConfig, notifier: Notifier,
                 alert_cb: Callable[[str, str, str], None]):
        super().__init__()
        self._cfg = config
        self._notifier = notifier
        self._alert = alert_cb
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(4)
        self._workers: list = []
        self._last: Dict[str, str] = {}
        self._init_ui()
        self._load_jobs()

    def _init_ui(self) -> None:
        h = QHBoxLayout(self)
        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._show_details)
        h.addWidget(self._list, 1)
        right = QVBoxLayout()
        box = QGroupBox("Детали")
        form = QFormLayout(box)
        self._lbl_name = QLabel("-")
        self._lbl_src = QLabel("-")
        self._lbl_dst = QLabel("-")
        self._lbl_method = QLabel("-")
        self._lbl_status = QLabel("-")
        self._spin_ret = QSpinBox()
        self._spin_ret.setMinimum(1)
        self._spin_ret.setMaximum(3650)
        self._spin_ret.valueChanged.connect(self._on_retention)
        form.addRow("Имя:", self._lbl_name)
        form.addRow("Источник:", self._lbl_src)
        form.addRow("Назначение:", self._lbl_dst)
        form.addRow("Метод:", self._lbl_method)
        form.addRow("Последний запуск:", self._lbl_status)
        form.addRow("Хранить дней:", self._spin_ret)
        right.addWidget(box)
        btns = QHBoxLayout()
        self._btn_run = QPushButton("▶ Запустить выбранный")
        self._btn_run.clicked.connect(self._run_selected)
        self._btn_run_all = QPushButton("▶▶ Запустить все")
        self._btn_run_all.clicked.connect(self._run_all)
        self._btn_log = QPushButton("📜 Лог")
        self._btn_log.clicked.connect(self._show_log)
        self._btn_cancel = QPushButton("⏹ Отмена")
        self._btn_cancel.clicked.connect(self._cancel)
        self._btn_cancel.setEnabled(False)
        btns.addWidget(self._btn_run)
        btns.addWidget(self._btn_run_all)
        btns.addWidget(self._btn_log)
        btns.addWidget(self._btn_cancel)
        right.addLayout(btns)
        self._progress = QProgressBar()
        self._progress.setVisible(False)
        right.addWidget(self._progress)
        right.addStretch()
        h.addLayout(right, 2)

    def update_config(self, config: AppConfig) -> None:
        self._cfg = config
        self._load_jobs()

    def _load_jobs(self) -> None:
        self._list.clear()
        for j in self._cfg.backup.jobs:
            self._list.addItem(j.name)

    def _current_job(self):
        i = self._list.currentRow()
        if 0 <= i < len(self._cfg.backup.jobs):
            return self._cfg.backup.jobs[i]
        return None

    def _show_details(self, row: int) -> None:
        if row < 0 or row >= len(self._cfg.backup.jobs):
            return
        j = self._cfg.backup.jobs[row]
        self._lbl_name.setText(j.name)
        self._lbl_src.setText(j.src)
        self._lbl_dst.setText(j.dst)
        self._lbl_method.setText(j.method)
        self._spin_ret.blockSignals(True)
        self._spin_ret.setValue(j.retention_days)
        self._spin_ret.blockSignals(False)
        st = self._last.get(j.name, "—")
        self._lbl_status.setText(st)
        self._lbl_status.setStyleSheet("")

    def _on_retention(self, v: int) -> None:
        j = self._current_job()
        if j and v >= 1:
            j.retention_days = v

    def _run_selected(self) -> None:
        j = self._current_job()
        if j:
            self._start_job(j)

    def _run_all(self) -> None:
        for j in self._cfg.backup.jobs:
            self._start_job(j)

    def _start_job(self, j: BackupJob) -> None:
        w = BackupWorker(run_backup, j.name, j.src, j.dst, j.method,
                         j.pre_command, j.post_command)
        w.signals.progress.connect(lambda p, n=j.name: self._progress.setValue(p))
        w.signals.result.connect(self._on_result)
        w.signals.error.connect(lambda e, n=j.name: self._on_error(n, e))
        w.signals.finished.connect(self._on_finished)
        self._workers.append(w)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._btn_cancel.setEnabled(True)
        self._pool.start(w)

    def _on_result(self, r) -> None:
        self._last[r.name] = (f"✔ ok {r.duration_sec:.1f}s, {r.size_bytes/1024/1024:.1f} МБ"
                              if r.success else f"✖ {r.error}")
        if r.success:
            removed = rotate_backups(r.dst_path if r.dst_path else "", 0)  # ротация по job
            self._lbl_status.setText(self._last.get(r.name, ""))
            self._lbl_status.setStyleSheet("color:#4CAF50;")
        else:
            self._on_error(r.name, r.error or "ошибка")

    def _on_error(self, name: str, err: str) -> None:
        self._last[name] = f"✖ {err}"
        self._lbl_status.setText(self._last.get(name, ""))
        self._lbl_status.setStyleSheet("color:#F44336;")
        self._notifier.send_alert(f"backup_{name}", f"Бэкап {name} упал", err or "ошибка")
        self._alert(f"backup_{name}", f"Бэкап {name} упал", err or "ошибка")
        logger.error(f"backup {name}: {err}")

    def _on_finished(self) -> None:
        self._progress.setVisible(False)
        self._btn_cancel.setEnabled(False)

    def _show_log(self) -> None:
        j = self._current_job()
        if j:
            logger.info(f"лог job {j.name}: {self._last.get(j.name, 'нет записей')}")

    def _cancel(self) -> None:
        for w in self._workers:
            w.cancel()

    def cleanup(self) -> None:
        for w in self._workers:
            w.cancel()
        self._pool.waitForDone(3000)
