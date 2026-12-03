"""Foydalanuvchini ro'yxatga olish, bloklanganlarni to'xtatish va anti-spam."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from . import runtime, texts
from .db import db

Handler = Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]]


def _private_user(event: TelegramObject):
    if isinstance(event, Message):
        if event.chat.type != "private" or not event.from_user:
            return None
        return event.from_user
    if isinstance(event, CallbackQuery):
        return event.from_user
    return None


class UserMiddleware(BaseMiddleware):
    """Har bir xabarda foydalanuvchini bazaga yozadi; ban bo'lsa to'xtatadi."""

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user = _private_user(event)
        if user is None:
            return await handler(event, data)
        data["is_new_user"] = await db.upsert_user(user.id, user.full_name, user.username)
        is_admin = runtime.is_super(user.id) or await db.is_admin(user.id)
        data["is_admin"] = is_admin
        if not is_admin:
            row = await db.get_user(user.id)
            if row and row["is_banned"]:
                if isinstance(event, CallbackQuery):
                    await event.answer(texts.BANNED, show_alert=True)
                else:
                    await event.answer(texts.BANNED)
                return None
        return await handler(event, data)


class ThrottleMiddleware(BaseMiddleware):
    """Oddiy foydalanuvchi uchun: 1 daqiqada `per_minute` tadan ko'p so'rov o'tkazilmaydi,
    ketma-ket so'rovlar orasida kamida `min_interval` soniya bo'lishi kerak."""

    def __init__(self, per_minute: int = 30, min_interval: float = 0.4) -> None:
        self.per_minute = per_minute
        self.min_interval = min_interval
        self.hits: dict[int, deque[float]] = defaultdict(deque)
        self.warned: dict[int, float] = {}

    async def __call__(self, handler: Handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        user = _private_user(event)
        if user is None or data.get("is_admin"):
            return await handler(event, data)
        now = time.monotonic()
        q = self.hits[user.id]
        while q and now - q[0] > 60:
            q.popleft()
        too_fast = (q and now - q[-1] < self.min_interval) or len(q) >= self.per_minute
        if too_fast:
            if isinstance(event, CallbackQuery):
                await event.answer(texts.TOO_FAST)
            elif now - self.warned.get(user.id, 0) > 10:
                self.warned[user.id] = now
                await event.answer(texts.TOO_FAST)
            return None
        q.append(now)
        return await handler(event, data)
