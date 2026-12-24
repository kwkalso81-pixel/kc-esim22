# KC e-SIM Hi-Tech

Объединённый Telegram-бот на aiogram 3, SQLAlchemy 2 и SQLite/PostgreSQL. Активный проект — файлы в корне. Все три предоставленных ZIP и распакованные ранние исходники сохранены в `legacy_sources/`.

## Требования
- Python 3.11+
- Telegram Bot Token от BotFather
- Один постоянно работающий процесс бота

## Быстрый запуск
1. Распакуйте архив на хостинге.
2. Скопируйте `.env.example` в `.env`.
3. Укажите `BOT_TOKEN`.
4. Проверьте `ADMIN_IDS=7782128805,9193308942`.
5. Установите зависимости: `pip install -r requirements.txt`.
6. Запустите: `python main.py`.

`SELLER_ID` оставлен для совместимости со старой конфигурацией, но оба ID из `ADMIN_IDS` имеют одинаковые полные права SUPERADMIN. Не добавляйте посторонние ID в `ADMIN_IDS`.

## FadeHost
Загрузите ZIP в файловый менеджер FadeHost, распакуйте, выберите Python 3.11+, установите зависимости, задайте переменные из `.env.example` в панели окружения или `.env` и запустите `python main.py` как постоянный worker/service с автоматическим перезапуском. Убедитесь, что `data/` и `backups/` находятся на постоянном диске. Смотрите stdout/stderr процесса для логов. Для перезапуска используйте Restart в панели хостинга.

## Команды
- `/start` — клиентское меню
- `/admin` — админ-панель (только два SUPERADMIN)
- `/done` — завершить создание заявки
- `/addtemplate` — создать шаблон
- `/send_broadcast` — подтвердить подготовленную рассылку
- `/block ID`, `/unblock ID`, `/vip ID`
- `/cancel` — отменить FSM-действие

## Тесты
```bash
python -m unittest discover -v
python -m compileall -q .
```

## Важно перед production
В этой среде выполнены 8 smoke/regression-тестов и проверка компиляции, но не было реального Telegram Bot API/FadeHost запуска. FSM пока in-memory и очищается после перезапуска. SQLite backup/restore реализован; для PostgreSQL настройте provider backup/pg_dump. Графики как отдельная визуализация не входят в текущую реализацию. Подробности — `AUDIT_REPORT.md`.

Telegram Bot API не позволяет боту менять фон чата и цвета стандартных кнопок. Визуальный стиль передаётся через welcome-арт, тексты и структуру клавиатур.
