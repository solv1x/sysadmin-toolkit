"""Вкладка Active Directory. Заглушка на не-Windows, отчёты на Windows."""
from __future__ import annotations
from typing import Callable, List
from loguru import logger
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QSpinBox,
                               QLabel, QTableWidget, QTableWidgetItem, QHeaderView,
                               QAbstractItemView, QFileDialog)
from app.config import AppConfig
from app.workers import ADReportWorker
from modules.ad import ADModule, ADUser, ADComputer


class ADTab(QWidget):
    def __init__(self, config: AppConfig, alert_cb: Callable[[str, str, str], None]):
        super().__init__()
        self._cfg = config
        self._alert = alert_cb
        self._pool = QThreadPool()
        self._ad = ADModule(config.ad.domain)
        self._workers: list = []
        self._init_ui()

    def _init_ui(self) -> None:
        v = QVBoxLayout(self)
        if not self._ad.is_available():
            msg = QLabel("Модуль доступен только на Windows\n"
                         "(нужен ADsProvider / win32com).")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setStyleSheet("color:#FFC107; font-size:16px; padding:40px;")
            v.addWidget(msg)
            self._stub = True
            return
        self._stub = False
        top = QHBoxLayout()
        self._btn_expired = QPushButton("Просроченные пароли")
        self._btn_expired.clicked.connect(lambda: self._run("expired"))
        self._btn_exp_soon = QPushButton("Скоро истекут")
        self._btn_exp_soon.clicked.connect(lambda: self._run("expiring"))
        self._spin_exp = QSpinBox()
        self._spin_exp.setRange(1, 365)
        self._spin_exp.setValue(self._cfg.ad.password_expiry_warn_days)
        self._btn_inactive = QPushButton("Неактивные учётки")
        self._btn_inactive.clicked.connect(lambda: self._run("inactive"))
        self._spin_inact = QSpinBox()
        self._spin_inact.setRange(1, 3650)
        self._spin_inact.setValue(self._cfg.ad.inactive_days)
        self._btn_nogroups = QPushButton("Без групп")
        self._btn_nogroups.clicked.connect(lambda: self._run("nogroups"))
        self._btn_offline = QPushButton("ПК не в сети")
        self._btn_offline.clicked.connect(lambda: self._run("offline"))
        self._spin_off = QSpinBox()
        self._spin_off.setRange(1, 3650)
        self._spin_off.setValue(30)
        for b, s in [(self._btn_expired, None), (self._btn_exp_soon, self._spin_exp),
                     (self._btn_inactive, self._spin_inact), (self._btn_nogroups, None),
                     (self._btn_offline, self._spin_off)]:
            top.addWidget(b)
            if s:
                top.addWidget(s)
        top.addStretch()
        v.addLayout(top)
        self._summary = QLabel("Найдено проблем: 0")
        self._summary.setStyleSheet("color:#4CAF50; font-weight:bold;")
        v.addWidget(self._summary)
        self._table = QTableWidget()
        self._table.setSortingEnabled(True)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v.addWidget(self._table)
        bot = QHBoxLayout()
        self._btn_refresh = QPushButton("🔄 Обновить")
        self._btn_refresh.clicked.connect(lambda: self._run(self._last_kind))
        self._btn_html = QPushButton("📄 Экспорт HTML")
        self._btn_html.clicked.connect(self._export_html)
        self._btn_xlsx = QPushButton("📊 Экспорт XLSX")
        self._btn_xlsx.clicked.connect(self._export_xlsx)
        bot.addWidget(self._btn_refresh)
        bot.addWidget(self._btn_html)
        bot.addWidget(self._btn_xlsx)
        bot.addStretch()
        v.addLayout(bot)
        self._last_kind = "inactive"
        self._last_rows: List = []

    def update_config(self, config: AppConfig) -> None:
        self._cfg = config
        self._ad = ADModule(config.ad.domain)

    def _run(self, kind: str) -> None:
        if self._stub:
            return
        self._last_kind = kind
        funcs = {
            "expired": self._ad.get_expired_passwords,
            "expiring": lambda: self._ad.get_expiring_passwords(self._spin_exp.value()),
            "inactive": lambda: self._ad.get_inactive_users(self._spin_inact.value()),
            "nogroups": self._ad.get_users_without_groups,
            "offline": lambda: self._ad.get_offline_computers(self._spin_off.value()),
        }
        w = ADReportWorker(funcs[kind])
        w.signals.result.connect(self._on_result)
        w.signals.error.connect(lambda e: logger.error(f"ad {kind}: {e}"))
        self._workers.append(w)
        self._pool.start(w)

    def _on_result(self, rows: List) -> None:
        self._last_rows = rows
        is_users = bool(rows) and isinstance(rows[0], ADUser)
        headers = (["Имя", "SAM", "Email", "Пароль задан", "Последний вход", "Группы", "Вкл"]
                   if is_users else ["Имя", "ОС", "Последний вход", "Вкл"])
        self._table.setSortingEnabled(False)
        self._table.clear()
        self._table.setColumnCount(len(headers))
        self._table.setHorizontalHeaderLabels(headers)
        self._table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            if is_users:
                vals = [r.name, r.sam_account, r.email or "", str(r.password_last_set or ""),
                        str(r.last_logon or ""), ", ".join(r.groups), str(r.enabled)]
            else:
                vals = [r.name, r.os or "", str(r.last_logon or ""), str(r.enabled)]
            for c, val in enumerate(vals):
                self._table.setItem(i, c, QTableWidgetItem(val))
        self._table.setSortingEnabled(True)
        n = len(rows)
        self._summary.setText(f"Найдено проблем: {n}")
        self._summary.setStyleSheet("color:#F44336; font-weight:bold;" if n > 0
                                    else "color:#4CAF50; font-weight:bold;")

    def _export_html(self) -> None:
        from jinja2 import Template
        from pathlib import Path
        tpl = Path("templates/ad_report.html.j2").read_text(encoding="utf-8")
        html = Template(tpl).render(rows=[r.__dict__ for r in self._last_rows])
        fn, _ = QFileDialog.getSaveFileName(self, "HTML", "ad_report.html", "HTML (*.html)")
        if fn:
            Path(fn).write_text(html, encoding="utf-8")
            logger.info(f"HTML: {fn}")

    def _export_xlsx(self) -> None:
        from openpyxl import Workbook
        fn, _ = QFileDialog.getSaveFileName(self, "XLSX", "ad_report.xlsx", "Excel (*.xlsx)")
        if not fn:
            return
        wb = Workbook()
        ws = wb.active
        ws.append([self._table.horizontalHeaderItem(i).text() for i in range(self._table.columnCount())])
        for r in range(self._table.rowCount()):
            ws.append([self._table.item(r, c).text() if self._table.item(r, c) else ""
                       for c in range(self._table.columnCount())])
        wb.save(fn)
        logger.info(f"XLSX: {fn}")

    def cleanup(self) -> None:
        for w in self._workers:
            w.cancel()
        self._pool.waitForDone(3000)
