"""Диалог настроек: форма + валидация pydantic, ошибки под полями."""
from __future__ import annotations
import copy
from loguru import logger
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
                               QLineEdit, QSpinBox, QCheckBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QDialogButtonBox)
from pydantic import ValidationError
from app.config import AppConfig, save_config, save_secrets


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.resize(700, 600)
        self._cfg = copy.deepcopy(config)
        self._init_ui()

    def _init_ui(self) -> None:
        v = QVBoxLayout(self)
        form = QFormLayout()
        self._thr = QSpinBox()
        self._thr.setRange(1, 100)
        self._thr.setValue(self._cfg.disk.threshold_percent)
        self._thr_lbl = QLabel()
        form.addRow("Порог дисков %", self._thr)
        form.addRow("", self._thr_lbl)
        self._throttle = QSpinBox()
        self._throttle.setRange(0, 1440)
        self._throttle.setValue(self._cfg.notifications.throttle_minutes)
        form.addRow("Throttle, мин", self._throttle)
        self._tg_en = QCheckBox("Telegram")
        self._tg_en.setChecked(self._cfg.notifications.telegram.enabled)
        self._tg_token = QLineEdit(self._cfg.notifications.telegram.bot_token)
        self._tg_token.setEchoMode(QLineEdit.EchoMode.Password)
        self._tg_chat = QLineEdit(self._cfg.notifications.telegram.chat_id)
        self._em_en = QCheckBox("Email")
        self._em_en.setChecked(self._cfg.notifications.email.enabled)
        self._em_host = QLineEdit(self._cfg.notifications.email.host)
        self._em_user = QLineEdit(self._cfg.notifications.email.user)
        self._em_pass = QLineEdit(self._cfg.notifications.email.password)
        self._em_pass.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(self._tg_en)
        form.addRow("TG token", self._tg_token)
        form.addRow("TG chat_id", self._tg_chat)
        form.addRow(self._em_en)
        form.addRow("SMTP host", self._em_host)
        form.addRow("SMTP user", self._em_user)
        form.addRow("SMTP pass", self._em_pass)
        v.addLayout(form)
        v.addWidget(QLabel("Серверы (name | host | port | user | key | paths;через;)"))
        self._srv = QTableWidget(0, 6)
        self._srv.setHorizontalHeaderLabels(["name", "host", "port", "user", "key", "paths"])
        self._srv.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for s in self._cfg.servers:
            r = self._srv.rowCount()
            self._srv.insertRow(r)
            for c, val in enumerate([s.name, s.host, str(s.port), s.user,
                                     s.key_path or "", ";".join(s.paths)]):
                self._srv.setItem(r, c, QTableWidgetItem(val))
        v.addWidget(self._srv)
        self._err = QLabel("")
        self._err.setStyleSheet("color:#F44336;")
        self._err.setWordWrap(True)
        v.addWidget(self._err)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText("💾 Сохранить")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _collect(self) -> AppConfig:
        cfg = copy.deepcopy(self._cfg)
        cfg.disk.threshold_percent = self._thr.value()
        cfg.notifications.throttle_minutes = self._throttle.value()
        cfg.notifications.telegram.enabled = self._tg_en.isChecked()
        cfg.notifications.telegram.bot_token = self._tg_token.text()
        cfg.notifications.telegram.chat_id = self._tg_chat.text()
        cfg.notifications.email.enabled = self._em_en.isChecked()
        cfg.notifications.email.host = self._em_host.text()
        cfg.notifications.email.user = self._em_user.text()
        cfg.notifications.email.password = self._em_pass.text()
        servers = []
        for r in range(self._srv.rowCount()):
            def g(c):
                it = self._srv.item(r, c)
                return it.text() if it else ""
            if not g(0):
                continue
            servers.append({"name": g(0), "host": g(1), "port": int(g(2) or 22),
                            "user": g(3), "key_path": g(4) or None,
                            "paths": [p for p in g(5).split(";") if p]})
        cfg.servers = servers
        return cfg

    def _save(self) -> None:
        try:
            cfg = self._collect()
            cfg = AppConfig.model_validate(cfg.model_dump())
        except ValidationError as e:
            self._err.setText("Ошибки валидации:\n" +
                              "\n".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}"
                                        for x in e.errors()))
            self._thr_lbl.setText("проверьте порог")
            return
        except Exception as e:
            self._err.setText(str(e))
            return
        self._cfg = cfg
        save_config(cfg)
        save_secrets(cfg)
        logger.info("настройки сохранены")
        self._err.setText("")
        self.accept()

    def get_config(self) -> AppConfig:
        return self._cfg
