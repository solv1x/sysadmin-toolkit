# sysadmin-toolkit

Десктопное GUI-приложение для мониторинга и обслуживания серверов. Объединяет 4 модуля в одном окне с тёмной темой, треем и уведомлениями.

## Возможности

- **Диски** — мониторинг локальных и удалённых (SSH) разделов с цветовой индикацией загрузки и экспортом в CSV/JSON
- **Бэкапы** — управление задачами резервного копирования (copy/tar/rsync) с ротацией и прогрессом
- **Active Directory** — отчёты о пользователях и компьютерах (на Linux — заглушка)
- **Uptime** — мониторинг доступности (ping/HTTP) с графиками latency и историей в SQLite
- **Уведомления** — Telegram, Email, всплывающие в трее с throttling
- **Трей** — сворачивание, цвет иконки меняется при алертах

## Установка и запуск (Linux)

```bash
git clone https://github.com/solv1x/sysadmin-toolkit.git
cd sysadmin-toolkit

python -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

python main.py
```

При первом запуске создаются `config.yaml` и `.env` из шаблонов.

## Конфигурация

**`config.yaml`** — основные настройки (серверы, пороги, задачи бэкапов, targets uptime).

**`.env`** — секреты (токены Telegram, пароли SMTP). Никогда не коммитить!

Примеры лежат в `config.yaml.example` и `.env.example`.

## Зависимости

Python 3.11+, PySide6, pydantic, paramiko, psutil, requests, loguru, matplotlib, openpyxl, jinja2.

## Лицензия

MIT
