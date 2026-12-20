"""Данные автомобилей и домов с вики Greenville (Fandom).

Модуль использует только стандартную библиотеку Python (urllib), а сетевые
запросы выполняет в отдельных потоках через asyncio.to_thread, чтобы не
блокировать polling Telegram-бота. Все ответы кэшируются в памяти.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
import urllib.parse
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

WIKI_BASE = "https://greenville-wisconsin.fandom.com"
WIKI_API = WIKI_BASE + "/api.php"
WIKI_USER_AGENT = (
    "BankRPBot/1.0 (Telegram RP bot; +https://github.com/GVASRP/-bank_rp_bot)"
)

# Кэш категории и картинок автомобилей
_CAR_CACHE_TTL = 12 * 3600
_CAR_FAIL_COOLDOWN = 300
_car_lock = asyncio.Lock()
_car_titles: list[str] = []
_car_titles_fetched_at = 0.0
_car_image_map: dict[str, str | None] = {}
_car_fail_until = 0.0

# Кэш домов
_HOUSE_CACHE_TTL = 6 * 3600
_HOUSE_FAIL_COOLDOWN = 300
_house_lock = asyncio.Lock()
_house_cache: list[dict] = []
_house_fetched_at = 0.0
_house_fail_until = 0.0

_MULTIWORD_MAKES = sorted(
    {
        "Marlin Motors",
        "Sir Rodgers",
        "SirRodgers",
        "Lawn King",
        "Land Rover",
        "Alfa Romeo",
        "Aston Martin",
        "Rolls-Royce",
        "Mercedes-Benz",
        "Mercedes Benz",
        "Fox Mountain Motors",
        "Audi Sport",
        "Aston Martin",
    },
    key=len,
    reverse=True,
)

# Запасные значения для домов, если на вики-странице нет части данных
# (например, у Style #13 не указано число спален, у Type #19 нет описания).
_HOUSE_FALLBACK: dict[int, dict[str, Any]] = {
    1: {"name": "Mobile Home", "bedrooms": 3, "bathrooms": 2.5, "sqft": 900,
        "description": "Мобильный дом. 3 спальни, 2.5 ванны, 3 шкафа, кухня и гостиная."},
    2: {"name": "90's 2-Story House", "bedrooms": 3, "bathrooms": 2.5, "sqft": 1600,
        "description": "Двухэтажный дом среднего класса. 3 спальни, 2.5 ванны, бильярд на втором этаже."},
    3: {"name": "Average Suburban House", "bedrooms": 3, "bathrooms": 2.5, "sqft": 1400,
        "description": "Стандартный пригородный дом. 3 спальни, 2.5 ванны, 5 шкафов."},
    4: {"name": "Modern Average Suburban House", "bedrooms": 3, "bathrooms": 2.5, "sqft": 1700,
        "description": "Современный пригородный дом. 3 спальни, 2.5 ванны, гараж на 3 машины."},
    5: {"name": "Upper-Class 90's Bungalow", "bedrooms": 2, "bathrooms": 1.5, "sqft": 1100,
        "description": "Небольшое бунгало. 2 спальни, 1.5 ванны, две столовые."},
    6: {"name": "Average 2-Story House", "bedrooms": 4, "bathrooms": 3.5, "sqft": 2200,
        "description": "Двухэтажный дом в фермерском стиле. 4 спальни, 3.5 ванны."},
    7: {"name": "Mansion #1", "bedrooms": 5, "bathrooms": 3.5, "sqft": 4000,
        "description": "Особняк! 5 спален, 3.5 ванны, две гостиные, две столовые и огромная кухня."},
    8: {"name": "Old Farmhouse", "bedrooms": 4, "bathrooms": 2.5, "sqft": 2500,
        "description": "Старый фермерский дом с камином, верандой и домашним офисом."},
    9: {"name": "Lakeside Lodges", "bedrooms": 4, "bathrooms": 3.5, "sqft": 3800,
        "description": "Дом на озере с лофтом, подвалом и собственным пирсом."},
    10: {"name": "Average 2-Story Suburban House", "bedrooms": 3, "bathrooms": 3.0, "sqft": 1800,
         "description": "Пригородный двухэтажный дом. 3 спальни, 3 ванны, офис и прачечная."},
    11: {"name": "Old Suburban House", "bedrooms": 4, "bathrooms": 4.0, "sqft": 2000,
         "description": "Старый пригородный дом. 4 спальни, 4 ванны, две гостиные."},
    12: {"name": "Original 2-Story Suburban House", "bedrooms": 3, "bathrooms": 3.0, "sqft": 1800,
         "description": "Редчайший оригинальный пригородный дом из бета-версии Greenville."},
    13: {"name": "Average 2-Story Suburban House #3", "bedrooms": 3, "bathrooms": 2.5, "sqft": 1700,
         "description": "Пригородный двухэтажный дом с гаражом, гостиной и прачечной."},
    17: {"name": "Mobile Home", "bedrooms": 1, "bathrooms": 1.0, "sqft": 500,
         "description": "Небольшой мобильный дом. 1 спальня, 1 ванная."},
    18: {"name": "Modern Triangle House", "bedrooms": 3, "bathrooms": 2.0, "sqft": 1600,
         "description": "Современный треугольный дом. 3 спальни, 2 ванны."},
    19: {"name": "Modern House", "bedrooms": 3, "bathrooms": 2.0, "sqft": 1500,
         "description": "Современный дом в минималистичном стиле."},
    20: {"name": "2-Story Modern House", "bedrooms": 3, "bathrooms": 2.5, "sqft": 1900,
         "description": "Двухэтажный современный дом."},
    21: {"name": "Mid-Century Modern House", "bedrooms": 3, "bathrooms": 2.0, "sqft": 1500,
         "description": "Дом середины века в стиле модерн, отреставрированный в 2015 году."},
    22: {"name": "Modern House", "bedrooms": 3, "bathrooms": 2.0, "sqft": 1500,
         "description": "Современный дом."},
    23: {"name": "Cozy Rustic Suburban House", "bedrooms": 3, "bathrooms": 3.0, "sqft": 2000,
         "description": "Уютный деревенский пригородный дом. 3 спальни, 3 ванны."},
    24: {"name": "Average Suburban Family House", "bedrooms": 4, "bathrooms": 3.0, "sqft": 2200,
         "description": "Средний семейный дом. 4 спальни, 3 ванны."},
    25: {"name": "Large 2-Story House", "bedrooms": 3, "bathrooms": 3.0, "sqft": 2500,
         "description": "Большой двухэтажный дом. 3 спальни, 3 ванны, две гостиные."},
    26: {"name": "2-Story Suburban House", "bedrooms": 4, "bathrooms": 3.0, "sqft": 2300,
         "description": "Двухэтажный пригородный дом. 4 спальни, 3 ванны."},
    27: {"name": "2-Story Farm-Style House", "bedrooms": 3, "bathrooms": 3.0, "sqft": 2400,
         "description": "Двухэтажный фермерский дом с лофтом над гостиной."},
}


def _api_get_sync(params: dict[str, Any], timeout: float = 25) -> dict:
    query = urllib.parse.urlencode({"format": "json", **params})
    url = f"{WIKI_API}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": WIKI_USER_AGENT,
            "Accept": "application/json",
        },
    )
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - сеть/JSON могут упасть по-разному
            last_err = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Fandom API request failed: {last_err}")


async def _api_get(params: dict[str, Any], timeout: float = 25) -> dict:
    return await asyncio.to_thread(_api_get_sync, params, timeout)


def _normalize_key(name: str) -> str:
    return name.replace("_", " ").strip().lower()


def parse_wiki_car_title(title: str) -> dict | None:
    """Преобразует '2019 Abarth 124 Spider' в год, марку, модель и ссылки."""
    title = (title or "").strip()
    match = re.match(r"^((?:19|20)\d{2})\s+(.+)$", title)
    if not match:
        return None
    year = int(match.group(1))
    rest = " ".join(match.group(2).split())
    if not rest:
        return None

    make = ""
    model = ""
    rest_lower = rest.lower()
    for known in _MULTIWORD_MAKES:
        prefix = known.lower() + " "
        if rest_lower.startswith(prefix):
            make = rest[: len(known)]
            model = rest[len(known):].strip()
            break
    if not make:
        parts = rest.split(maxsplit=1)
        make = parts[0]
        model = parts[1].strip() if len(parts) > 1 else ""

    if not model:
        return None

    return {
        "title": title,
        "year": year,
        "make": make,
        "model": model,
        "photo_url": "",
        "wiki_url": f"{WIKI_BASE}/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
    }


def _is_eligible_car_title(title: str) -> bool:
    if not re.match(r"^(?:19|20)\d{2}\s+\S", title):
        return False
    if "/" in title:
        return False
    low = title.lower()
    # Прицепы обрабатываются отдельным постером.
    if "trailer" in low:
        return False
    if any(word in low for word in ("admin vehicles", "list of all vehicles")):
        return False
    return parse_wiki_car_title(title) is not None


async def _fetch_car_titles() -> None:
    global _car_titles, _car_titles_fetched_at, _car_fail_until
    now = time.time()
    if _car_titles and now - _car_titles_fetched_at < _CAR_CACHE_TTL:
        return
    if now < _car_fail_until:
        return
    try:
        members: list[str] = []
        params: dict[str, Any] = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": "Category:Vehicles",
            "cmlimit": "500",
            "cmnamespace": "0",
        }
        cont: dict[str, Any] = {}
        for _ in range(15):
            data = await _api_get({**params, **cont})
            for item in data.get("query", {}).get("categorymembers", []):
                title = item.get("title")
                if title:
                    members.append(title)
            if "continue" in data:
                cont = data["continue"]
            else:
                break
        titles = [t for t in members if _is_eligible_car_title(t)]
        if not titles:
            raise RuntimeError("Category:Vehicles returned no eligible car titles")
        _car_titles = titles
        _car_titles_fetched_at = time.time()
        _car_fail_until = 0.0
        logger.info("Wiki: loaded %d car titles from Category:Vehicles", len(titles))
    except Exception as exc:  # noqa: BLE001
        _car_fail_until = time.time() + _CAR_FAIL_COOLDOWN
        logger.warning("Wiki: failed to load car titles: %s", exc)
        raise


async def _fetch_car_images(batch: list[str]) -> None:
    """Загружает pageimages для пачки названий и складывает в кэш."""
    global _car_fail_until
    if not batch:
        return
    try:
        data = await _api_get({
            "action": "query",
            "titles": "|".join(batch),
            "prop": "pageimages",
            "piprop": "thumbnail|original|name",
            "pithumbsize": "1024",
            "redirects": "1",
        })
        query = data.get("query", {})
        pages = query.get("pages", {})
        mapping: dict[str, str | None] = {}
        for page in pages.values():
            title = page.get("title") or ""
            image = (page.get("thumbnail") or {}).get("source") or (page.get("original") or {}).get("source")
            mapping[_normalize_key(title)] = image
            if title:
                mapping.setdefault(_normalize_key(title), image)
        # Нормализация и редиректы: API может вернуть другое написание названия.
        for alias in query.get("normalized", []):
            src, dst = alias.get("from"), alias.get("to")
            if src and dst:
                mapping[_normalize_key(src)] = mapping.get(_normalize_key(dst))
        for redirect in query.get("redirects", []):
            src, dst = redirect.get("from"), redirect.get("to")
            if src and dst:
                mapping[_normalize_key(src)] = mapping.get(_normalize_key(dst))
        for raw_title in batch:
            key = _normalize_key(raw_title)
            if key in mapping:
                _car_image_map[raw_title] = mapping[key]
            elif raw_title not in _car_image_map:
                _car_image_map[raw_title] = None
    except Exception as exc:  # noqa: BLE001
        _car_fail_until = time.time() + _CAR_FAIL_COOLDOWN
        logger.warning("Wiki: failed to load car images: %s", exc)


async def fetch_wiki_car_candidates(limit: int = 12) -> list[dict]:
    """Возвращает случайные автомобили с вики, у которых есть фото."""
    now = time.time()
    if now < _car_fail_until:
        return []
    async with _car_lock:
        try:
            await _fetch_car_titles()
        except Exception:
            return []
        if not _car_titles:
            return []

        candidates: list[dict] = []
        seen_titles: set[str] = set()
        # Сначала пробуем уже закэшированные картинки, затем добираем новые пачками.
        cached_good = [t for t, url in _car_image_map.items() if url]
        random.shuffle(cached_good)
        for title in cached_good[:limit]:
            parsed = parse_wiki_car_title(title)
            if parsed:
                parsed["photo_url"] = _car_image_map.get(title) or ""
                if parsed["photo_url"]:
                    candidates.append(parsed)
                    seen_titles.add(title)

        for _ in range(3):
            if len(candidates) >= limit:
                break
            uncached = [t for t in _car_titles if t not in _car_image_map]
            if not uncached:
                break
            batch = random.sample(uncached, k=min(20, len(uncached)))
            await _fetch_car_images(batch)
            random.shuffle(batch)
            for title in batch:
                if len(candidates) >= limit:
                    break
                if title in seen_titles:
                    continue
                url = _car_image_map.get(title)
                if not url:
                    continue
                parsed = parse_wiki_car_title(title)
                if parsed:
                    parsed["photo_url"] = url
                    candidates.append(parsed)
                    seen_titles.add(title)
        return candidates


async def _download_bytes_sync(url: str, max_bytes: int = 6 * 1024 * 1024) -> bytes | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": WIKI_USER_AGENT,
            "Referer": WIKI_BASE + "/",
            "Accept": "image/*,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read(max_bytes + 1)
    if not data or len(data) > max_bytes:
        return None
    return data


async def download_image(url: str, max_bytes: int = 6 * 1024 * 1024) -> bytes | None:
    """Скачивает фото с вики (нужно только как fallback, если Telegram не смог по URL)."""
    if not url:
        return None
    try:
        return await asyncio.to_thread(_download_bytes_sync, url, max_bytes)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Wiki: image download failed (%s): %s", url, exc)
        return None


# ── Дома ────────────────────────────────────────────────────

_HOUSE_HEADING_RE = re.compile(
    r"^==\s*House\s+(?:Style|Type)\s*#(\d+)\s*\(([^)]+)\)\s*==\s*$",
    re.MULTILINE,
)
_TOP_LEVEL_HEADING_RE = re.compile(r"^==[^=].*==\s*$", re.MULTILINE)


def _clean_wikitext(text: str) -> str:
    text = re.sub(r"<gallery[^>]*>.*?</gallery>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<ref[^>]*>.*?</ref>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<ref[^>]*/>", " ", text, flags=re.I)
    text = re.sub(r"\[\[File:[^\]]*\]\]", " ", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\{\{[^{}]*\}\}", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _shorten_text(text: str, limit: int = 300) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return cut + "…"


def parse_houses_wikitext(wikitext: str) -> list[dict]:
    """Парсит активные стили домов из страницы Houses."""
    headings = list(_TOP_LEVEL_HEADING_RE.finditer(wikitext))
    items: list[dict] = []
    for idx, match in enumerate(headings):
        heading = match.group(0)
        hm = _HOUSE_HEADING_RE.match(heading)
        if not hm:
            continue
        style_id = int(hm.group(1))
        if style_id not in _HOUSE_FALLBACK:
            continue
        raw_name = " ".join(hm.group(2).split()).strip()
        raw_name = raw_name[:1].upper() + raw_name[1:] if raw_name else raw_name
        raw_name = re.sub(r"\bhouse\b", "House", raw_name)
        body_start = match.end()
        body_end = headings[idx + 1].start() if idx + 1 < len(headings) else len(wikitext)
        body = wikitext[body_start:body_end]

        gallery = re.search(r"<gallery[^>]*>\s*([^\n|]+)", body, flags=re.I)
        file_match = gallery or re.search(r"\[\[File:([^|\]]+)", body, flags=re.I)
        image_file = file_match.group(1).strip() if file_match else ""

        text = _clean_wikitext(body)
        beds_m = re.search(r"(\d+(?:\.\d+)?)\s*bedrooms?\b", text, flags=re.I)
        baths_m = re.search(r"(\d+(?:\.\d+)?)\s*bathrooms?\b", text, flags=re.I)
        fallback = _HOUSE_FALLBACK[style_id]
        bedrooms = int(float(beds_m.group(1))) if beds_m else int(fallback["bedrooms"])
        bathrooms = float(baths_m.group(1)) if baths_m else float(fallback["bathrooms"])

        description = text
        if not description or re.search(r"\bx\s+bedrooms?\b|\by\s+bathrooms?\b", description, flags=re.I):
            description = fallback["description"]
        description = _shorten_text(description, 320)

        items.append({
            "id": style_id,
            "type_name": raw_name or fallback["name"],
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "sqft": int(fallback["sqft"]),
            "description": description,
            "wiki_description": text,
            "image_file": image_file,
            "photo_url": "",
            "wiki_url": f"{WIKI_BASE}/wiki/Houses",
        })
    # На странице могут быть дубли ID только в служебных разделах; убираем повторы.
    unique: dict[int, dict] = {}
    for item in items:
        unique.setdefault(item["id"], item)
    return sorted(unique.values(), key=lambda x: x["id"])


async def _resolve_image_urls(filenames: list[str]) -> dict[str, str]:
    filenames = [f for f in filenames if f]
    if not filenames:
        return {}
    resolved: dict[str, str] = {}
    try:
        data = await _api_get({
            "action": "query",
            "titles": "|".join(f"File:{name}" for name in filenames),
            "prop": "imageinfo",
            "iiprop": "url",
            "iiurlwidth": "1024",
            "redirects": "1",
        })
        query = data.get("query", {})
        pages = query.get("pages", {})
        mapping: dict[str, str] = {}
        for page in pages.values():
            title = page.get("title") or ""
            info = (page.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            if ":" in title:
                title = title.split(":", 1)[1]
            mapping[_normalize_key(title)] = url
        for alias in query.get("normalized", []):
            src, dst = alias.get("from"), alias.get("to")
            if src and dst:
                src_key = _normalize_key(src.split(":", 1)[1] if ":" in src else src)
                dst_key = _normalize_key(dst.split(":", 1)[1] if ":" in dst else dst)
                if dst_key in mapping:
                    mapping[src_key] = mapping[dst_key]
        for redirect in query.get("redirects", []):
            src, dst = redirect.get("from"), redirect.get("to")
            if src and dst:
                src_key = _normalize_key(src.split(":", 1)[1] if ":" in src else src)
                dst_key = _normalize_key(dst.split(":", 1)[1] if ":" in dst else dst)
                if dst_key in mapping:
                    mapping[src_key] = mapping[dst_key]
        for name in filenames:
            url = mapping.get(_normalize_key(name))
            if url:
                resolved[name] = url
    except Exception as exc:  # noqa: BLE001
        logger.warning("Wiki: failed to resolve house images: %s", exc)
    for name in filenames:
        if name not in resolved:
            safe = urllib.parse.quote(name.replace(" ", "_"))
            resolved[name] = f"{WIKI_BASE}/wiki/Special:FilePath/{safe}?width=1024"
    return resolved


async def fetch_wiki_houses(force: bool = False) -> list[dict]:
    """Возвращает дома со страницы Houses (с фото и характеристиками)."""
    global _house_cache, _house_fetched_at, _house_fail_until
    now = time.time()
    if not force and _house_cache and now - _house_fetched_at < _HOUSE_CACHE_TTL:
        return _house_cache
    if not force and now < _house_fail_until:
        return _house_cache
    async with _house_lock:
        now = time.time()
        if not force and _house_cache and now - _house_fetched_at < _HOUSE_CACHE_TTL:
            return _house_cache
        if not force and now < _house_fail_until:
            return _house_cache
        try:
            data = await _api_get({
                "action": "parse",
                "page": "Houses",
                "prop": "wikitext",
                "redirects": "1",
            })
            wikitext = data.get("parse", {}).get("wikitext", {}).get("*", "")
            items = parse_houses_wikitext(wikitext)
            if not items:
                raise RuntimeError("Houses page returned no active house styles")
            urls = await _resolve_image_urls([item["image_file"] for item in items])
            for item in items:
                item["photo_url"] = urls.get(item["image_file"], "")
            _house_cache = items
            _house_fetched_at = time.time()
            _house_fail_until = 0.0
            logger.info("Wiki: loaded %d houses from Houses page", len(items))
        except Exception as exc:  # noqa: BLE001
            _house_fail_until = time.time() + _HOUSE_FAIL_COOLDOWN
            logger.warning("Wiki: failed to load houses: %s", exc)
            return _house_cache
        return _house_cache
