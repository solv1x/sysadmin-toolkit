"""Главное окно: вкладки, трей, статус-бар, алерты."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from loguru import logger
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QPixmap, QPainter, QColor
from PySide6.QtWidgets import (QMainWindow, QTabWidget, QToolBar, QStatusBar, QLabel,
                               QSystemTrayIcon, QMenu, QMessageBox, QApplication,
                               QDockWidget)
from app.config import AppConfig
from app.notifier import Notifier
from app.ui.tab_disk import DiskTab
from app.ui.tab_backup import BackupTab
from app.ui.tab_ad import ADTab
from app.ui.tab_uptime import UptimeTab
from app.ui.tab_settings import SettingsDialog
from app.ui.log_panel import LogPanel


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig):
        super().__init__()
        self._cfg = config
        self._notifier = Notifier(config.notifications)
        self._alerts = 0
        self._really_quit = False
        self._init_ui()
        self._init_menu()
        self._init_toolbar()
        self._init_statusbar()
        self._init_tabs()
        self._init_tray()
        from main import get_resource_path
        theme = Path(get_resource_path("app/ui/theme.qss"))
        if theme.exists():
            self.setStyleSheet(theme.read_text(encoding="utf-8"))

    def _init_ui(self) -> None:
        self.setWindowTitle("sysadmin-toolkit")
        self.resize(1200, 800)

    def _init_menu(self) -> None:
        mb = self.menuBar()
        fm = mb.addMenu("Файл")
        a = QAction("Настройки", self)
        a.triggered.connect(self._open_settings)
        fm.addAction(a)
        fm.addSeparator()
        a = QAction("Выход", self)
        a.triggered.connect(self._full_quit)
        fm.addAction(a)
        vm = mb.addMenu("Вид")
        a = QAction("Показать/скрыть логи", self)
        a.triggered.connect(self._toggle_logs)
        vm.addAction(a)
        hm = mb.addMenu("Помощь")
        a = QAction("О программе", self)
        a.triggered.connect(self._about)
        hm.addAction(a)

    def _init_toolbar(self) -> None:
        tb = QToolBar("Главная")
        self.addToolBar(tb)
        a = QAction("▶ Run All", self)
        a.triggered.connect(self._run_all)
        tb.addAction(a)
        a = QAction("⚙ Настройки", self)
        a.triggered.connect(self._open_settings)
        tb.addAction(a)
        a = QAction("🔔 Alerts", self)
        a.triggered.connect(self._show_alerts)
        tb.addAction(a)

    def _init_statusbar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self._status = QLabel("Готов")
        sb.addWidget(self._status)
        self._last = QLabel("Last update: --:--")
        sb.addPermanentWidget(self._last)

    def _init_tabs(self) -> None:
        self._tabs = QTabWidget()
        self._disk = DiskTab(self._cfg, self._notifier, self._alert)
        self._tabs.addTab(self._disk, "Диски")
        self._backup = BackupTab(self._cfg, self._notifier, self._alert)
        self._tabs.addTab(self._backup, "Бэкапы")
        self._ad = ADTab(self._cfg, self._alert)
        self._tabs.addTab(self._ad, "Active Directory")
        self._uptime = UptimeTab(self._cfg, self._notifier, self._alert)
        self._tabs.addTab(self._uptime, "Uptime")
        self.setCentralWidget(self._tabs)
        self._logs = LogPanel()
        dock = QDockWidget("Логи", self)
        dock.setWidget(self._logs)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self._dock = dock

    def _init_tray(self) -> None:
        self._tray = QSystemTrayIcon(self)
        self._tray.setIcon(self._icon("green"))
        self._tray.setToolTip("sysadmin-toolkit")
        m = QMenu()
        a = QAction("Открыть", self)
        a.triggered.connect(self.show)
        m.addAction(a)
        a = QAction("Выполнить все проверки", self)
        a.triggered.connect(self._run_all)
        m.addAction(a)
        m.addSeparator()
        a = QAction("Выход", self)
        a.triggered.connect(self._full_quit)
        m.addAction(a)
        self._tray.setContextMenu(m)
        self._tray.activated.connect(self._tray_activated)
        self._tray.show()

    def _icon(self, color: str) -> QIcon:
        pm = QPixmap(32, 32)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setBrush(QColor(color))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(4, 4, 24, 24)
        p.end()
        return QIcon(pm)

    def _tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show()
                self.activateWindow()

    def _run_all(self) -> None:
        self._status.setText("● Выполнение всех проверок...")
        self._disk.refresh()
        self._uptime.start_monitoring()
        self._touch()

    def _open_settings(self) -> None:
        d = SettingsDialog(self._cfg, self)
        if d.exec():
            self._cfg = d.get_config()
            self._notifier = Notifier(self._cfg.notifications)
            self._disk.update_config(self._cfg)
            self._backup.update_config(self._cfg)
            self._ad.update_config(self._cfg)
            self._uptime.update_config(self._cfg)

    def _toggle_logs(self) -> None:
        self._dock.setVisible(not self._dock.isVisible())

    def _show_alerts(self) -> None:
        QMessageBox.information(self, "Алерты", f"Активных алертов: {self._alerts}")

    def _about(self) -> None:
        QMessageBox.about(self, "О программе",
                          "sysadmin-toolkit\nИнструмент мониторинга серверов\nВерсия 1.0.0")

    def _alert(self, key: str, subject: str, body: str) -> None:
        """Показать алерт в трее + сменить цвет иконки. Наружу шлёт notifier."""
        self._alerts += 1
        self._tray.setIcon(self._icon("red" if self._alerts > 5 else "yellow"))
        self._tray.showMessage(subject, body, QSystemTrayIcon.MessageIcon.Warning, 5000)
        logger.warning(f"ALERT {subject}")

    def _touch(self) -> None:
        self._last.setText("Last update: " + datetime.now().strftime("%H:%M"))

    def closeEvent(self, event) -> None:
        if not self._really_quit and self._tray.isVisible():
            self.hide()
            self._tray.showMessage("sysadmin-toolkit", "Свёрнуто в трей",
                                   QSystemTrayIcon.MessageIcon.Information, 2000)
            event.ignore()
        else:
            self._cleanup()
            event.accept()

    def _full_quit(self) -> None:
        self._really_quit = True
        self._cleanup()
        QApplication.quit()

    def _cleanup(self) -> None:
        try:
            self._disk.cleanup()
            self._backup.cleanup()
            self._ad.cleanup()
            self._uptime.cleanup()
            self._logs.uninstall_sink()
        except Exception as e:
            logger.error(f"cleanup: {e}")
        self._tray.hide()
