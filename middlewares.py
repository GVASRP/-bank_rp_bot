"""Глобальные middleware: учёт чатов и кулдаун для отдельных пользователей."""

from __future__ import annotations

import logging
import math
import time

from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from config import LIMITED_USER_IDS, USER_COOLDOWN_SECONDS
from database import register_bot_chat

logger = logging.getLogger(__name__)


class ChatTrackingMiddleware(BaseMiddleware):
    """Запоминает чаты, в которых бот получает сообщения, для авто-анонсов."""

    def __init__(self) -> None:
        super().__init__()
        self._seen: set[tuple[int, str, str]] = set()

    async def __call__(self, handler, event, data):
        chat = None
        if isinstance(event, Message):
            chat = event.chat
        elif isinstance(event, CallbackQuery):
            msg = getattr(event, "message", None)
            chat = getattr(msg, "chat", None) if msg is not None else None
        if chat is not None:
            chat_type = getattr(chat, "type", "") or ""
            title = getattr(chat, "title", "") or ""
            key = (int(chat.id), str(chat_type), str(title))
            if key not in self._seen:
                try:
                    await register_bot_chat(int(chat.id), str(chat_type), str(title))
                    self._seen.add(key)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Не удалось сохранить чат %s: %s", chat.id, exc)
        return await handler(event, data)


class LimitedUserCooldownMiddleware(BaseMiddleware):
    """Не чаще одного действия в USER_COOLDOWN_SECONDS для LIMITED_USER_IDS."""

    def __init__(self) -> None:
        super().__init__()
        self._last_allowed: dict[int, float] = {}
        self._last_notice: dict[int, float] = {}
        self._limited = frozenset(LIMITED_USER_IDS)
        self._cooldown = max(1, int(USER_COOLDOWN_SECONDS))

    async def __call__(self, handler, event, data):
        if not self._limited:
            return await handler(event, data)
        user = getattr(event, "from_user", None)
        if user is None or user.id not in self._limited or getattr(user, "is_bot", False):
            return await handler(event, data)

        now = time.monotonic()
        last = self._last_allowed.get(user.id)
        if last is not None and now - last < self._cooldown:
            wait = max(1, int(math.ceil(self._cooldown - (now - last))))
            if isinstance(event, CallbackQuery):
                try:
                    await event.answer(
                        f"⏳ Кулдаун: подожди ещё {wait} сек.", show_alert=True
                    )
                except Exception:  # noqa: BLE001
                    pass
            elif isinstance(event, Message) and self._last_notice.get(user.id, 0.0) < last:
                self._last_notice[user.id] = now
                try:
                    await event.reply(
                        f"⏳ <b>Кулдаун:</b> подожди ещё <b>{wait} сек.</b> "
                        f"(лимит — 1 действие в минуту).",
                        parse_mode="HTML",
                    )
                except Exception:  # noqa: BLE001
                    pass
            return None

        self._last_allowed[user.id] = now
        # Новое разрешённое действие открывает новое окно кулдауна:
        # следующее уведомление о блокировке снова будет отправлено один раз.
        return await handler(event, data)
