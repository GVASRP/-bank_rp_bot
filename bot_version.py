"""Версия бота и список изменений для авто-анонса после обновлений."""

from __future__ import annotations

BOT_VERSION = "2.1.1"
BOT_VERSION_DATE = "2026-12-22"

BOT_CHANGELOG = [
    "🩺 Исправлено периодическое «молчание» бота: на бесплатном Render сервис засыпал через 15 минут без входящих запросов.",
    "📡 Бот теперь сам пингует свой /health каждые 4 минуты, поэтому остаётся онлайн постоянно.",
    "⏰ Резервный keep-alive в GitHub Actions теперь работает непрерывно, а не только когда срабатывает расписание.",
    "🗄 Бэкапы БД, авто-анонсы версий и кулдаун для 6246153336 сохранены без изменений.",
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
