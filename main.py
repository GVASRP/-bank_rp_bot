import asyncio
import logging
import os
from datetime import datetime, timezone

import aiohttp
from aiohttp import web

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BufferedInputFile

from config import (
    BOT_TOKEN,
    BOT_PROXY,
    BACKUP_CHAT_ID,
    BACKUP_INTERVAL_HOURS,
    KEEPALIVE_URL,
    KEEPALIVE_INTERVAL_SECONDS,
)
from database import set_config, get_or_create_user, set_balance, get_db_backup_bytes
from database import init_db, close_conn, get_known_chat_ids
from handlers import router
from auto_poster import auto_poster_loop
from announcements import announcement_loop, send_update_announcement
from middlewares import ChatTrackingMiddleware, LimitedUserCooldownMiddleware
from bot_version import BOT_VERSION

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(name)s - %(message)s")
logger = logging.getLogger(__name__)


async def health_check(request):
    return web.Response(text="OK", headers={"Cache-Control": "no-store"})


async def keepalive_loop(url: str, interval: int):
    """Пингует собственный публичный /health, чтобы Render не усыплял сервис.

    Бесплатные web-сервисы Render засыпают после 15 минут без входящего HTTP.
    Запрос идёт на публичный URL сервиса (RENDER_EXTERNAL_URL), поэтому для Render
    это обычный входящий трафик, а уникальный query-параметр исключает кэширование.
    """
    target = url.rstrip("/") + "/health"
    timeout = aiohttp.ClientTimeout(total=45, connect=15)
    headers = {"User-Agent": "GVBankBot-SelfKeepalive/1.0", "Cache-Control": "no-cache"}
    failures = 0
    logger.info("Self-keepalive запущен: %s каждые %d сек.", target, interval)
    while True:
        request_url = f"{target}?ka={int(datetime.now(timezone.utc).timestamp())}"
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                async with session.get(request_url) as resp:
                    await resp.read()
                    if resp.status == 200:
                        if failures:
                            logger.info("Self-keepalive восстановился: HTTP 200")
                        failures = 0
                    else:
                        failures += 1
                        logger.warning("Self-keepalive получил HTTP %s от %s", resp.status, target)
        except Exception as exc:  # noqa: BLE001
            failures += 1
            logger.warning("Self-keepalive ошибка #%d: %r", failures, exc)
        await asyncio.sleep(interval)


def _status_html():
    bot_name = os.getenv("BOT_NAME", "Bank RP Bot")
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{bot_name} — status</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:#0b1020; color:#e8eefc; margin:0; }}
    .wrap {{ max-width: 760px; margin: 40px auto; padding: 0 16px; }}
    .card {{ background:#141b33; border:1px solid #263055; border-radius:16px; padding:24px; box-shadow:0 10px 30px rgba(0,0,0,.25); }}
    h1 {{ margin:0 0 8px; font-size:28px; }}
    p {{ color:#b8c4e3; line-height:1.5; }}
    code {{ background:#0f1630; padding:2px 6px; border-radius:6px; }}
    .ok {{ display:inline-block; padding:6px 10px; border-radius:999px; background:#12361f; color:#7dffb0; border:1px solid #1f6a3a; font-weight:600; }}
    .grid {{ display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-top:16px; }}
    .item {{ background:#0f1630; border:1px solid #263055; border-radius:12px; padding:12px; }}
    .label {{ color:#8ea0cc; font-size:12px; margin-bottom:4px; }}
    .value {{ font-size:14px; word-break:break-word; }}
    @media (max-width:640px) {{ .grid {{ grid-template-columns:1fr; }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div class="ok">● ONLINE</div>
      <h1>{bot_name}</h1>
      <p>Telegram RP-бот работает. Эта страница нужна для проверки хостинга и health-check.</p>
      <div class="grid">
        <div class="item"><div class="label">Health</div><div class="value"><code>/health</code> → OK</div></div>
        <div class="item"><div class="label">Status JSON</div><div class="value"><code>/status</code></div></div>
        <div class="item"><div class="label">Mode</div><div class="value">aiogram long polling</div></div>
        <div class="item"><div class="label">Time (UTC)</div><div class="value">{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}</div></div>
      </div>
    </div>
  </div>
</body>
</html>"""


async def index_page(request):
    return web.Response(text=_status_html(), content_type="text/html")


async def status_json(request):
    return web.json_response({
        "ok": True,
        "bot": os.getenv("BOT_NAME", "Bank RP Bot"),
        "time": datetime.now(timezone.utc).isoformat(),
        "mode": "long-polling",
    })


async def run_web_server():
    app = web.Application()
    app.router.add_get("/", index_page)
    app.router.add_get("/health", health_check)
    app.router.add_get("/status", status_json)
    port = int(os.getenv("PORT", "7860"))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Веб-сервер для хелс-чеков запущен на порту %d", port)


async def backup_loop(bot: Bot):
    if not BACKUP_CHAT_ID:
        logger.info("DB backup loop disabled: BACKUP_CHAT_ID not set")
        return
    try:
        chat_id = int(BACKUP_CHAT_ID)
    except ValueError:
        logger.error("DB backup loop disabled: BACKUP_CHAT_ID must be integer, got %r", BACKUP_CHAT_ID)
        return

    interval = max(1.0, float(BACKUP_INTERVAL_HOURS)) * 3600
    logger.info("DB backup loop enabled: chat_id=%s interval=%.1fh", chat_id, interval / 3600)
    while True:
        try:
            data = await get_db_backup_bytes()
            if not data:
                logger.warning("DB backup skipped: no data")
            else:
                ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                filename = f"bank_rp_bot_backup_{ts}.sql"
                caption = (
                    "🗄 Backup БД\n"
                    f"Время (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"Режим: {'PostgreSQL' if os.getenv('DATABASE_URL') else 'SQLite'}"
                )
                await bot.send_document(chat_id, BufferedInputFile(data, filename=filename), caption=caption)
                logger.info("DB backup sent: %s (%d bytes)", filename, len(data))
        except Exception:
            logger.exception("DB backup failed")
        await asyncio.sleep(interval)


async def on_startup(bot):
    logger.info("Старт бота (version=%s)", BOT_VERSION)
    await set_config("container_min_boost", "0")

    # Сначала анонс версии/обновления в известные чаты (по одному разу на версию),
    # затем запускаем авто-постер, бэкапы и фоновую проверку новых анонсов.
    try:
        for chat_id in await get_known_chat_ids():
            try:
                await send_update_announcement(bot, chat_id)
            except Exception:
                logger.exception("Не удалось отправить анонс обновления в чат %s", chat_id)
    except Exception:
        logger.exception("Не удалось получить список чатов для анонса")

    asyncio.create_task(announcement_loop(bot))
    asyncio.create_task(auto_poster_loop(bot))
    asyncio.create_task(backup_loop(bot))

    bot_me = await bot.get_me()
    bot_id = bot_me.id
    existing = await get_or_create_user(bot_id, bot_me.username or "", bot_me.first_name or "", 0)
    if existing and existing.get("balance", 0) == 0:
        await set_balance(bot_id, 50000, 0)
        logger.info("Bot user @%s (id=%d) registered with starting balance", bot_me.username, bot_id)
    else:
        logger.info("Bot user @%s (id=%d) already registered, balance=%s", bot_me.username, bot_id, existing.get("balance", 0) if existing else "?")


async def main(skip_web=False):
    logger.info("Инициализация базы данных...")
    await init_db()

    kwargs = {"token": BOT_TOKEN, "default": DefaultBotProperties(parse_mode=ParseMode.HTML)}
    if BOT_PROXY:
        logger.info("Используется прокси: %s", BOT_PROXY)
        kwargs["proxy"] = BOT_PROXY
    bot = Bot(**kwargs)
    dp = Dispatcher()
    dp.include_router(router)
    dp.startup.register(on_startup)

    chat_tracker = ChatTrackingMiddleware()
    limiter = LimitedUserCooldownMiddleware()
    dp.message.outer_middleware(chat_tracker)
    dp.message.outer_middleware(limiter)
    dp.callback_query.outer_middleware(chat_tracker)
    dp.callback_query.outer_middleware(limiter)

    if not skip_web:
        await run_web_server()
        if KEEPALIVE_URL.startswith(("http://", "https://")):
            asyncio.create_task(keepalive_loop(KEEPALIVE_URL, KEEPALIVE_INTERVAL_SECONDS))
        elif KEEPALIVE_URL:
            logger.warning("Self-keepalive отключён: некорректный URL %r", KEEPALIVE_URL)
        else:
            logger.info("Self-keepalive отключён: не задан RENDER_EXTERNAL_URL/SELF_KEEPALIVE_URL")

    logger.info("Бот запущен! Версия %s", BOT_VERSION)
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        await bot.session.close()
        await close_conn()


if __name__ == "__main__":
    asyncio.run(main())
