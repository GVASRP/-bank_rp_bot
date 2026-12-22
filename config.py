import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не указан в .env файле")

BOT_PROXY = os.getenv("BOT_PROXY")
KALTENGRAM_WEB_URL = os.getenv("KALTENGRAM_WEB_URL", "https://kalten-gram.vercel.app")

# Backup settings
BACKUP_CHAT_ID = os.getenv("BACKUP_CHAT_ID")  # Telegram user/chat ID to receive DB backups
try:
    BACKUP_INTERVAL_HOURS = float(os.getenv("BACKUP_INTERVAL_HOURS", "24"))
except ValueError:
    BACKUP_INTERVAL_HOURS = 24.0


def _resolve_keepalive_url() -> str:
    url = (os.getenv("SELF_KEEPALIVE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    if not url:
        host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
        if host:
            url = f"https://{host}"
    return url


# Self keepalive: free Render web services sleep after 15 min without inbound HTTP traffic.
KEEPALIVE_URL = _resolve_keepalive_url()
try:
    KEEPALIVE_INTERVAL_SECONDS = max(60, int(os.getenv("SELF_KEEPALIVE_INTERVAL_SECONDS", "240")))
except ValueError:
    KEEPALIVE_INTERVAL_SECONDS = 240


def _parse_int_set(raw: str) -> set[int]:
    values: set[int] = set()
    for part in (raw or "").replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            values.add(int(part))
    return values


# Пользователь(и) с лимитом не чаще одного действия в минуту.
LIMITED_USER_IDS = _parse_int_set(os.getenv("LIMITED_USER_IDS", "6246153336"))
try:
    USER_COOLDOWN_SECONDS = max(1, int(os.getenv("USER_COOLDOWN_SECONDS", "60")))
except ValueError:
    USER_COOLDOWN_SECONDS = 60
