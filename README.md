---
title: Bank RP Bot
emoji: 🏦
colorFrom: indigo
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# Bank RP Bot

Telegram RP-банк бот на Python + aiogram 3 (long polling).

- Внешняя БД: PostgreSQL (Neon) через `DATABASE_URL`
- Авто-бэкап БД в ЛС: `BACKUP_CHAT_ID`, `BACKUP_INTERVAL_HOURS`
- Статус-страница: `/`, `/health`, `/status`
- Команды в Telegram: `/версия`, `/myid`, `/backup`
- Авто-анонс версии и изменений после каждого обновления в активные чаты
- Автомобили и дома берутся с вики Greenville (Fandom) вместе с фото
- Кулдаун для пользователя `6246153336`: не чаще одного действия в минуту
- Настройка: `python setup.py`
