"""Botni ishga tushirish: python -m bot"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from . import runtime
from .config import load_config
from .db import db
from .handlers import admin, channel_events, storage, user
from .keepalive import self_ping, start_http_server
from .middlewares import ThrottleMiddleware, UserMiddleware
from .services.access import notify_finished_channels

log = logging.getLogger("kino-bot")


async def channel_watcher(bot: Bot) -> None:
    """Har 10 daqiqada muddati/maqsadi tugagan homiy kanallarni o'chiradi."""
    while True:
        try:
            await notify_finished_channels(bot)
        except Exception:  # noqa: BLE001
            log.exception("Kanal kuzatuvchisida xatolik")
        await asyncio.sleep(600)


async def setup_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [BotCommand(command="start", description="Botni ishga tushirish"),
         BotCommand(command="help", description="Yordam")],
        scope=BotCommandScopeDefault(),
    )
    admin_cmds = [BotCommand(command="start", description="Botni ishga tushirish"),
                  BotCommand(command="admin", description="Admin panel"),
                  BotCommand(command="cancel", description="Amalni bekor qilish")]
    ids = [runtime.config.super_admin_id] + [a["user_id"] for a in await db.list_admins()]
    for uid in ids:
        try:
            await bot.set_my_commands(admin_cmds, scope=BotCommandScopeChat(chat_id=uid))
        except Exception:  # noqa: BLE001 — admin botga hali /start bosmagan bo'lishi mumkin
            pass


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    config = load_config()
    runtime.config = config
    http = await start_http_server()   # Render bepul tarifi uchun (PORT bo'lsa)
    await db.connect(config.db_target)
    log.info("Baza: %s", "PostgreSQL" if config.database_url else config.db_path)

    bot = Bot(config.bot_token, default=DefaultBotProperties(
        parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    me = await bot.get_me()
    runtime.bot_username = me.username or ""
    log.info("Bot: @%s", runtime.bot_username)

    dp = Dispatcher(storage=MemoryStorage())
    for observer in (dp.message, dp.callback_query):
        observer.outer_middleware(UserMiddleware())
        observer.outer_middleware(ThrottleMiddleware())

    # Tartib muhim: admin holatlari foydalanuvchi qidiruvidan oldin tekshiriladi
    dp.include_routers(
        storage.router,
        channel_events.router,
        admin.build_router(),
        user.router,
    )

    await setup_commands(bot)
    watcher = asyncio.create_task(channel_watcher(bot))
    pinger = asyncio.create_task(self_ping())
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        watcher.cancel()
        pinger.cancel()
        if http:
            await http.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
