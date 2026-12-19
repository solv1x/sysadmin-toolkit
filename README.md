# sysadmin-toolkit

GUI (PySide6, тёмная тема) для мониторинга серверов: **Диски**, **Бэкапы**,
**Active Directory**, **Uptime**. Логика в `modules/` (без Qt, тестируется из CLI),
обёртки-потоки в `app/workers.py`, виджеты в `app/ui/` (MVP: виджет не содержит бизнес-логики).

## Структура вкладки Диски
Таблица Сервер/Путь/ГБ/%/Статус с цветовой индикацией порога, прогресс-бар,
фильтр «только проблемные», экспорт CSV/JSON. Опрос — в QThreadPool.

## Структура вкладки Бэкапы
Список jobs слева, детали справа, запуск выбранного/всех, ротация (хранить дней,
валидация >=1), прогресс, красная строка + алерт в трее при ошибке.

## Структура вкладки Active Directory
На не-Windows — заглушка. Иначе кнопки отчётов (просроченные/истекающие пароли,
неактивные учётки, без групп, оффлайн-ПК), таблица с сортировкой, сводка,
экспорт HTML (Jinja2) и XLSX (openpyxl).

## Структура вкладки Uptime
Таблица состояния (Target/Тип/Статус/Latency/Uptime%/Последняя проверка),
демон в QThread с anti-flap, график matplotlib внутри окна (24ч/7д), SQLite.

## Запуск
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python main.py
При первом старте создаются `config.yaml` и `.env` из примеров. Секреты — только в `.env`.

## Сборка
    pip install pyinstaller
    pyinstaller pyinstaller.spec

## Тесты
    pytest tests/
