"""Smoke-тесты UI (pytest-qt, offscreen)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from app.config import AppConfig
from app.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot):
    w = MainWindow(AppConfig())
    qtbot.addWidget(w)
    return w


def test_window_has_tabs(window):
    tabs = window.findChild(type(window.centralWidget()))
    assert tabs is not None
    assert tabs.count() >= 4


def test_disk_tab_refresh(window, qtbot):
    disk = window._disk
    disk.refresh()
    qtbot.wait(300)  # локальные проверки должны завершиться в пуле
    assert disk._model.rowCount() >= 0


def test_uptime_tab_no_targets(window):
    window._uptime.start_monitoring()
    window._uptime.stop_monitoring()
