"""Вкладка Диски: таблица, прогресс, фильтр, экспорт. Логика — в modules+workers."""
from __future__ import annotations
import csv
import json
from typing import Callable, List
from loguru import logger
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableView, QPushButton,
                               QProgressBar, QCheckBox, QFileDialog, QHeaderView,
                               QAbstractItemView)
from PySide6.QtGui import QColor, QBrush, QStandardItemModel, QStandardItem
from app.config import AppConfig
from app.notifier import Notifier
from app.workers import DiskCheckWorker
from modules.disk import check_local_disk, check_remote_disk, DiskInfo


class DiskTab(QWidget):
    def __init__(self, config: AppConfig, notifier: Notifier,
                 alert_cb: Callable[[str, str, str], None]):
        super().__init__()
        self._cfg = config
        self._notifier = notifier
        self._alert = alert_cb
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(10)
        self._results: List[DiskInfo] = []
        self._workers: List[DiskCheckWorker] = []
        self._init_ui()

    def _init_ui(self) -> None:
        v = QVBoxLayout(self)
        bar = QHBoxLayout()
        self._btn_refresh = QPushButton("🔄 Обновить")
        self._btn_refresh.clicked.connect(self.refresh)
        self._btn_csv = QPushButton("Экспорт в CSV")
        self._btn_csv.clicked.connect(self._export_csv)
        self._btn_json = QPushButton("Экспорт в JSON")
        self._btn_json.clicked.connect(self._export_json)
        self._cb_problems = QCheckBox("Только проблемные")
        self._cb_problems.stateChanged.connect(self._filter)
        bar.addWidget(self._btn_refresh)
        bar.addWidget(self._btn_csv)
        bar.addWidget(self._btn_json)
        bar.addWidget(self._cb_problems)
        bar.addStretch()
        v.addLayout(bar)
        self._model = QStandardItemModel()
        self._model.setHorizontalHeaderLabels(
            ["Сервер", "Путь", "Всего ГБ", "Занято ГБ", "Свободно ГБ", "%", "Статус"])
        self._view = QTableView()
        self._view.setModel(self._model)
        self._view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._view.setAlternatingRowColors(True)
        v.addWidget(self._view)
        self._progress = QProgressBar()
        self._progress.setVisible(False)
        v.addWidget(self._progress)

    def update_config(self, config: AppConfig) -> None:
        self._cfg = config

    def refresh(self) -> None:
        """Запустить проверку всех локальных и удалённых разделов в пуле."""
        self._results.clear()
        self._workers.clear()
        self._model.removeRows(0, self._model.rowCount())
        total = 0
        for path in self._cfg.disk.paths:
            w = DiskCheckWorker(check_local_disk, path)
            w.signals.result.connect(self._on_result)
            w.signals.error.connect(lambda e: logger.error(f"local disk: {e}"))
            w.signals.finished.connect(self._on_done)
            self._workers.append(w)
            self._pool.start(w)
            total += 1
        for s in self._cfg.servers:
            for path in s.paths:
                w = DiskCheckWorker(check_remote_disk, s.host, s.port, s.user,
                                    path, s.key_path, s.name)
                w.signals.result.connect(self._on_result)
                w.signals.error.connect(lambda e, h=s.host: logger.error(f"remote {h}: {e}"))
                w.signals.finished.connect(self._on_done)
                self._workers.append(w)
                self._pool.start(w)
                total += 1
        if total:
            self._progress.setMaximum(total)
            self._progress.setValue(0)
            self._progress.setVisible(True)
            self._btn_refresh.setEnabled(False)

    def _on_result(self, d: DiskInfo) -> None:
        self._results.append(d)
        self._filter()
        if d.percent >= self._cfg.disk.threshold_percent:
            key = f"disk_{d.server}_{d.path}"
            subj = f"Диск {d.path} на {d.server}"
            body = f"Занято {d.percent:.1f}% (порог {self._cfg.disk.threshold_percent}%)"
            self._notifier.send_alert(key, subj, body)
            self._alert(key, subj, body)

    def _on_done(self) -> None:
        self._progress.setValue(self._progress.value() + 1)
        if self._progress.value() >= self._progress.maximum():
            self._progress.setVisible(False)
            self._btn_refresh.setEnabled(True)

    def _filter(self) -> None:
        self._model.removeRows(0, self._model.rowCount())
        thr = self._cfg.disk.threshold_percent
        for d in self._results:
            if self._cb_problems.isChecked() and d.percent < thr:
                continue
            self._add_row(d)

    def _add_row(self, d: DiskInfo) -> None:
        row = [QStandardItem(d.server), QStandardItem(d.path),
               QStandardItem(f"{d.total_gb:.1f}"), QStandardItem(f"{d.used_gb:.1f}"),
               QStandardItem(f"{d.free_gb:.1f}"), QStandardItem(f"{d.percent:.1f}%"),
               QStandardItem(d.status)]
        color = "#4CAF50" if d.percent < 70 else ("#FFC107" if d.percent < 85 else "#F44336")
        for it in row:
            it.setBackground(QBrush(QColor(color)))
            it.setEditable(False)
            it.setForeground(QBrush(QColor("#1a1d22")))
        self._model.appendRow(row)

    def _export_csv(self) -> None:
        if not self._results:
            return
        fn, _ = QFileDialog.getSaveFileName(self, "Экспорт CSV", "disks.csv", "CSV (*.csv)")
        if not fn:
            return
        with open(fn, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Сервер", "Путь", "Всего", "Занято", "Свободно", "%", "Статус"])
            for d in self._results:
                w.writerow([d.server, d.path, round(d.total_gb, 1), round(d.used_gb, 1),
                            round(d.free_gb, 1), round(d.percent, 1), d.status])
        logger.info(f"CSV: {fn}")

    def _export_json(self) -> None:
        if not self._results:
            return
        fn, _ = QFileDialog.getSaveFileName(self, "Экспорт JSON", "disks.json", "JSON (*.json)")
        if not fn:
            return
        data = [{"server": d.server, "path": d.path, "total_gb": round(d.total_gb, 1),
                 "used_gb": round(d.used_gb, 1), "free_gb": round(d.free_gb, 1),
                 "percent": round(d.percent, 1), "status": d.status} for d in self._results]
        json.dump(data, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        logger.info(f"JSON: {fn}")

    def cleanup(self) -> None:
        for w in self._workers:
            w.cancel()
        self._pool.waitForDone(3000)
