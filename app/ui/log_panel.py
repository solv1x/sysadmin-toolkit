"""Встроенная панель логов: sink для loguru + цвет по уровню."""
from __future__ import annotations
from pathlib import Path
from loguru import logger
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
                               QPushButton, QFileDialog, QCheckBox)


class _LogBridge(QObject):
    line = Signal(str, str)  # текст, уровень


class LogPanel(QWidget):
    """Виджет логов. Подключается к loguru как sink."""
    MAX_LINES = 5000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LogPanel")
        self._bridge = _LogBridge()
        self._bridge.line.connect(self._append)
        self._sink_id = None
        v = QVBoxLayout(self)
        bar = QHBoxLayout()
        self._autoscroll = QCheckBox("Автоскролл")
        self._autoscroll.setChecked(True)
        bar.addWidget(self._autoscroll)
        bar.addStretch()
        b_clear = QPushButton("🗑 Очистить")
        b_clear.clicked.connect(self.clear)
        b_save = QPushButton("💾 Сохранить")
        b_save.clicked.connect(self.save_to_file)
        bar.addWidget(b_clear)
        bar.addWidget(b_save)
        v.addLayout(bar)
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setMaximumBlockCount(self.MAX_LINES)
        v.addWidget(self._view)
        self.install_sink()

    def install_sink(self) -> None:
        """Подключить sink к loguru (эмитит через сигнал — поток-безопасно)."""
        bridge = self._bridge

        def sink(message):
            rec = message.record
            bridge.line.emit(f"{rec['time']:HH:mm:ss} | {rec['level']: <8} | {rec['message']}",
                             rec["level"].name)
        self._sink_id = logger.add(sink, level="DEBUG", format="{message}")

    def _append(self, text: str, level: str) -> None:
        color = {"ERROR": "#f44336", "CRITICAL": "#ff1744", "WARNING": "#ffc107"}.get(level, "#c8ccd4")
        self._view.appendHtml(f'<span style="color:{color}">{text}</span>')
        if self._autoscroll.isChecked():
            self._view.moveCursor(QTextCursor.End)

    def clear(self) -> None:
        self._view.clear()

    def save_to_file(self) -> None:
        fn, _ = QFileDialog.getSaveFileName(self, "Сохранить лог", "app.log", "Logs (*.log)")
        if fn:
            Path(fn).write_text(self._view.toPlainText(), encoding="utf-8")

    def uninstall_sink(self) -> None:
        if self._sink_id is not None:
            logger.remove(self._sink_id)
            self._sink_id = None
