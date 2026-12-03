"""✉️ Barcha foydalanuvchilarga xabar yuborish."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ...db import db
from .common import BACK_HOME, CANCEL, CANCEL_KB, BroadcastSG, btn, kb, show

log = logging.getLogger(__name__)
router = Router(name="admin_broadcast")
_running = False
RATE = 0.05  # ~20 ta xabar/soniya, Telegram limiti 30 ta


@router.callback_query(F.data == "a:bc")
async def cb_broadcast(call: CallbackQuery, state: FSMContext) -> None:
    if _running:
        await call.answer("⏳ Oldingi xabar hali yuborilmoqda.", show_alert=True)
        return
    await state.set_state(BroadcastSG.message)
    await call.answer()
    await show(call, "✉️ <b>Xabar yuborish</b>\n\n"
                     "Foydalanuvchilarga yubormoqchi bo'lgan xabarni shu yerga yuboring: "
                     "matn, rasm, video — har qanday turdagi xabar bo'lishi mumkin.", CANCEL_KB)


@router.message(BroadcastSG.message)
async def on_message(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.update_data(chat_id=message.chat.id, message_id=message.message_id)
    await state.set_state(BroadcastSG.confirm)
    total = len(await db.broadcast_targets())
    await message.answer("👆 Xabar shunday ko'rinadi:")
    await bot.copy_message(message.chat.id, message.chat.id, message.message_id)
    await message.answer(f"📨 <b>{total}</b> ta foydalanuvchiga yuborilsinmi?",
                         reply_markup=kb([btn("✅ Yuborish", "ab:go")], [CANCEL]))


@router.callback_query(BroadcastSG.confirm, F.data == "ab:go")
async def cb_go(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    global _running
    if _running:
        await call.answer("⏳ Oldingi xabar hali yuborilmoqda.", show_alert=True)
        return
    data = await state.get_data()
    await state.clear()
    _running = True
    await call.answer()
    await show(call, "🚀 Yuborish boshlandi. Tugagach hisobot keladi.", kb([BACK_HOME]))
    await db.log_admin(call.from_user.id, "ommaviy xabar yubordi")
    asyncio.create_task(_run(bot, call.from_user.id, data["chat_id"], data["message_id"]))


async def _run(bot: Bot, admin_id: int, from_chat: int, msg_id: int) -> None:
    global _running
    sent = blocked = failed = 0
    try:
        for uid in await db.broadcast_targets():
            for _ in range(3):
                try:
                    await bot.copy_message(uid, from_chat, msg_id)
                    sent += 1
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 1)
                except TelegramForbiddenError:
                    await db.set_bot_blocked(uid)
                    blocked += 1
                    break
                except TelegramAPIError:
                    failed += 1
                    break
            await asyncio.sleep(RATE)
    except Exception:  # noqa: BLE001 — hisobot baribir kelishi kerak
        log.exception("Ommaviy xabarda xatolik")
    finally:
        _running = False
    try:
        await bot.send_message(
            admin_id,
            "✅ <b>Xabar yuborish tugadi</b>\n\n"
            f"📨 Yetkazildi: <b>{sent}</b>\n"
            f"🚫 Botni bloklagan: <b>{blocked}</b>\n"
            f"⚠️ Xatolik: <b>{failed}</b>",
        )
    except TelegramAPIError:
        pass
