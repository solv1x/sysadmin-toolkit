"""Точка входа в sysadmin-toolkit."""
from __future__ import annotations
import sys
from pathlib import Path
from loguru import logger
from PySide6.QtWidgets import QApplication
from app.config import load_config, CONFIG_PATH, CONFIG_EXAMPLE
from app.ui.main_window import MainWindow


def get_resource_path(relative: str) -> str:
    """Путь к ресурсу с учётом onefile-режима PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        return str(Path(sys._MEIPASS) / relative)
    return str(Path(__file__).parent / relative)


def setup_logging() -> None:
    """Настроить логирование с ротацией."""
    Path("logs").mkdir(exist_ok=True)
    logger.remove()
    if sys.stderr is not None:
        logger.add(sys.stderr, level="INFO",
                   format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
    logger.add("logs/app.log", rotation="10 MB", retention="7 days",
               level="DEBUG", encoding="utf-8")


def main() -> int:
    """Инициализировать конфиг, лог, окно и запустить цикл событий."""
    setup_logging()
    logger.info("Запуск sysadmin-toolkit")
    if not CONFIG_PATH.exists():
        if CONFIG_EXAMPLE.exists():
            CONFIG_PATH.write_text(CONFIG_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            CONFIG_PATH.write_text("servers: []\n", encoding="utf-8")
        logger.warning("Создан config.yaml из примера — проверьте настройки.")
    cfg = load_config()
    app = QApplication(sys.argv)
    app.setApplicationName("sysadmin-toolkit")
    app.setQuitOnLastWindowClosed(False)
    w = MainWindow(cfg)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
