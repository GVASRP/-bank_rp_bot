"""Автоматические объявления об обновлениях в чатах, где находится бот."""

from __future__ import annotations

import asyncio
import logging
import time

from aiogram import Bot

from bot_version import BOT_VERSION, format_update_announcement
from database import get_config, get_known_chat_ids, set_config

logger = logging.getLogger(__name__)


async def send_update_announcement(bot: Bot, chat_id: int, force: bool = False) -> bool:
    """Отправляет анонс версии в чат, если эта версия там ещё не объявлена."""
    version_key = f"announced_version:{chat_id}"
    retry_key = f"announce_retry_after:{chat_id}"
    try:
        if not force and await get_config(version_key) == BOT_VERSION:
            return False
        if not force:
            retry_raw = await get_config(retry_key)
            if retry_raw and time.time() < float(retry_raw):
                return False
    except Exception as exc:  # noqa: BLE001
        logger.debug("Announcement config read failed for %s: %s", chat_id, exc)

    try:
        await bot.send_message(
            chat_id,
            format_update_announcement(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Не удалось отправить анонс v%s в чат %s: %s", BOT_VERSION, chat_id, exc)
        try:
            await set_config(retry_key, str(time.time() + 300))
        except Exception:
            pass
        return False

    try:
        await set_config(version_key, BOT_VERSION)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Не удалось сохранить announced_version для %s: %s", chat_id, exc)
    logger.info("Анонс версии v%s отправлен в чат %s", BOT_VERSION, chat_id)
    return True


async def announcement_loop(bot: Bot) -> None:
    """Периодически проверяет известные чаты и анонсирует новую версию."""
    logger.info("Announcement loop started (version=%s)", BOT_VERSION)
    while True:
        try:
            chat_ids = await get_known_chat_ids()
            for chat_id in chat_ids:
                await send_update_announcement(bot, chat_id)
        except Exception:  # noqa: BLE001
            logger.exception("Announcement loop error")
        await asyncio.sleep(60)
