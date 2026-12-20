"""Версия бота и список изменений для авто-анонса после обновлений."""

from __future__ import annotations

BOT_VERSION = "2.1.0"
BOT_VERSION_DATE = "2026-12-20"

BOT_CHANGELOG = [
    "🚗 Автомобили и 🏠 дома теперь берутся с вики Greenville (Fandom): реальные модели, характеристики и фото.",
    "🖼 Объявления машин и домов публикуются с фотографиями из вики.",
    "📣 После каждого обновления бот сам присылает в чат версию и список изменений.",
    "⏱ Для пользователя 6246153336 включён кулдаун: не чаще одного действия в минуту.",
    "🗄 Бэкапы базы данных встроены в обычный код и отправляются в ЛС без cron-скриптов.",
    "🩺 Добавлены команды !версия, /status, /myid и /backup.",
]

WIKI_VEHICLES_URL = "https://greenville-wisconsin.fandom.com/wiki/Category:Vehicles"
WIKI_HOUSES_URL = "https://greenville-wisconsin.fandom.com/wiki/Houses"


def format_update_announcement() -> str:
    """HTML-текст объявления об обновлении для отправки в чаты."""
    lines = [
        "🔄 <b>Обновление Bank RP Bot</b>",
        f"Версия: <b>v{BOT_VERSION}</b> · {BOT_VERSION_DATE}",
        "",
        "<b>Что изменилось:</b>",
    ]
    lines.extend(f"• {item}" for item in BOT_CHANGELOG)
    lines.extend([
        "",
        f'📚 <a href="{WIKI_VEHICLES_URL}">Каталог авто на вики</a> · '
        f'<a href="{WIKI_HOUSES_URL}">Дома на вики</a>',
    ])
    return "\n".join(lines)
