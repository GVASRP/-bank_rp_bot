import logging
from datetime import datetime, timezone

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, BufferedInputFile

from config import BACKUP_CHAT_ID
from database import get_db_backup_bytes
from bot_version import format_update_announcement

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("версия", "version", prefix="!/"))
async def cmd_version(message: Message):
    await message.reply(format_update_announcement(), parse_mode="HTML", disable_web_page_preview=True)


@router.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.reply(
        f"🆔 Твой Telegram ID: <code>{message.from_user.id}</code>\n"
        f"Чат: <code>{message.chat.id}</code>",
        parse_mode="HTML",
    )


@router.message(Command("backup"))
async def cmd_backup(message: Message):
    allowed = False
    if BACKUP_CHAT_ID:
        try:
            allowed = int(BACKUP_CHAT_ID) == message.from_user.id
        except ValueError:
            allowed = False
    if not allowed:
        await message.reply("❌ Нет доступа")
        return

    try:
        data = await get_db_backup_bytes()
        if not data:
            await message.reply("⚠️ Бэкап пустой (БД ещё не создана?)")
            return
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        await message.reply_document(
            BufferedInputFile(data, filename=f"bank_rp_bot_backup_{ts}.sql"),
            caption=f"🗄 Бэкап БД\nUTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}",
        )
    except Exception:
        logger.exception("manual backup failed")
        await message.reply("❌ Не удалось сделать бэкап")
