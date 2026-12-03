"""Ishga tushganda to'ldiriladigan umumiy qiymatlar."""
from __future__ import annotations

import asyncio
from collections import defaultdict

from .config import Config

config: Config | None = None
bot_username: str = ""

# Bitta foydalanuvchining parallel so'rovlari (ikki marta bosish) bir-birini buzmasligi uchun
_user_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def user_lock(user_id: int) -> asyncio.Lock:
    return _user_locks[user_id]


def is_super(user_id: int) -> bool:
    return config is not None and user_id == config.super_admin_id


def deep_link(payload: str | int) -> str:
    return f"https://t.me/{bot_username}?start={payload}"
