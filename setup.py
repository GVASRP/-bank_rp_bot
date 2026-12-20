#!/usr/bin/env python3
"""Простой помощник первичной настройки Bank RP Bot.

Запуск:
    python setup.py

Скрипт спросит BOT_TOKEN, твой Telegram ID (для бэкапов в ЛС) и
(необязательно) DATABASE_URL, после чего создаст/обновит файл .env.
"""
from __future__ import annotations

import os
from pathlib import Path

ENV_PATH = Path(__file__).with_name(".env")


def ask(prompt: str, default: str | None = None, required: bool = False) -> str:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        value = input(f"{prompt}{suffix}: ").strip()
        if not value and default is not None:
            return default
        if value or not required:
            return value
        print("  Поле обязательно, попробуй ещё раз.")


def main() -> None:
    print("=" * 50)
    print("Bank RP Bot — простая первичная настройка")
    print("=" * 50)

    token = ask("1) BOT_TOKEN от @BotFather (обязательно)", required=True)
    chat_id = ask("2) Твой Telegram ID для бэкапов в ЛС (можно пусто)", default="")
    interval = ask("3) Как часто слать бэкап, часов", default="24")
    db_url = ask("4) DATABASE_URL PostgreSQL (можно пусто = SQLite)", default="")

    lines = [
        f"BOT_TOKEN={token}",
        f"BACKUP_CHAT_ID={chat_id}",
        f"BACKUP_INTERVAL_HOURS={interval}",
        f"DATABASE_URL={db_url}",
    ]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(ENV_PATH, 0o600)

    print()
    print(f"✅ Файл {ENV_PATH} создан.")
    if not db_url:
        print("ℹ️  DATABASE_URL не задан — будет использоваться локальный SQLite (bank.db).")
    if not chat_id:
        print("ℹ️  BACKUP_CHAT_ID не задан — бэкапы в ЛС отключены.")
    print("Дальше: python main.py")


if __name__ == "__main__":
    main()
