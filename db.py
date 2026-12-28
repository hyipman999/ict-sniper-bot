"""
ICT SNIPER BOT — Redis storage for licenses & user data
"""
import json
import uuid
import redis.asyncio as redis
from datetime import datetime, timezone

from config import REDIS_URL, MAX_SIGNALS_PER_DAY

pool: redis.Redis | None = None


async def get_redis() -> redis.Redis:
    global pool
    if pool is None:
        pool = redis.from_url(REDIS_URL, decode_responses=True)
    return pool


# ─── Licences ───────────────────────────────────────────────

async def generate_licenses(count: int = 200) -> list[str]:
    """Pre-generate license keys and store in Redis."""
    r = await get_redis()
    keys = []
    for _ in range(count):
        key = f"ICT-{uuid.uuid4().hex[:8].upper()}-{uuid.uuid4().hex[:4].upper()}"
        await r.hset(f"license:{key}", mapping={
            "status": "unused",
            "telegram_id": "",
            "activated_at": "",
        })
        keys.append(key)
    return keys


async def activate_license(license_key: str, telegram_id: int) -> bool:
    """Activate a license for a Telegram user. Returns True on success."""
    r = await get_redis()
    data = await r.hgetall(f"license:{license_key}")
    if not data:
        return False  # license doesn't exist
    if data["status"] == "active" and data["telegram_id"] != str(telegram_id):
        return False  # already used by someone else
    if data["status"] == "active" and data["telegram_id"] == str(telegram_id):
        return True  # already activated by this user

    await r.hset(f"license:{license_key}", mapping={
        "status": "active",
        "telegram_id": str(telegram_id),
        "activated_at": datetime.now(timezone.utc).isoformat(),
    })
    await r.set(f"user:{telegram_id}:license", license_key)
    return True


async def is_user_licensed(telegram_id: int) -> bool:
    """Check if user has an active license."""
    r = await get_redis()
    return await r.exists(f"user:{telegram_id}:license") > 0


# ─── Signal limits ──────────────────────────────────────────

async def get_signals_today(telegram_id: int) -> int:
    """Get number of signals used today."""
    r = await get_redis()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    count = await r.get(f"user:{telegram_id}:signals:{today}")
    return int(count) if count else 0


async def increment_signals(telegram_id: int) -> int:
    """Increment signal count. Returns new count."""
    r = await get_redis()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    key = f"user:{telegram_id}:signals:{today}"
    count = await r.incr(key)
    if count == 1:
        await r.expire(key, 86400 + 3600)  # expire after ~25h
    return count


async def can_generate_signal(telegram_id: int) -> tuple[bool, int]:
    """Check if user can generate a signal. Returns (allowed, remaining)."""
    used = await get_signals_today(telegram_id)
    remaining = MAX_SIGNALS_PER_DAY - used
    return remaining > 0, max(0, remaining)


# ─── User capital ───────────────────────────────────────────

async def set_capital(telegram_id: int, capital: float):
    r = await get_redis()
    await r.set(f"user:{telegram_id}:capital", str(capital))


async def get_capital(telegram_id: int) -> float | None:
    r = await get_redis()
    val = await r.get(f"user:{telegram_id}:capital")
    return float(val) if val else None


# ─── Signal history ────────────────────────────────────────

async def save_signal(telegram_id: int, signal: dict):
    r = await get_redis()
    signal["timestamp"] = datetime.now(timezone.utc).isoformat()
    await r.lpush(f"user:{telegram_id}:history", json.dumps(signal))
    await r.ltrim(f"user:{telegram_id}:history", 0, 49)  # keep last 50


# ─── User language ─────────────────────────────────────────

async def reset_user(telegram_id: int):
    """Reset all user data (for testing)."""
    r = await get_redis()
    license_key = await r.get(f"user:{telegram_id}:license")
    if license_key:
        await r.delete(f"license:{license_key}")
    keys = await r.keys(f"user:{telegram_id}:*")
    if keys:
        await r.delete(*keys)


async def set_language(telegram_id: int, lang: str):
    r = await get_redis()
    await r.set(f"user:{telegram_id}:lang", lang)


async def get_language(telegram_id: int) -> str:
    r = await get_redis()
    lang = await r.get(f"user:{telegram_id}:lang")
    return lang if lang else "en"
