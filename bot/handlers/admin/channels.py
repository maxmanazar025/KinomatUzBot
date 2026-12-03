"""📢 Homiy kanallar: qo'shish, qat'iy/oddiy, maqsad, muddat."""
from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, MessageOriginChannel

from ...db import db
from .common import BACK_HOME, CANCEL, CANCEL_KB, ChannelSG, btn, kb, parse_int, show

router = Router(name="admin_channels")


# ---------------------------------------------------------------- ro'yxat
async def list_view() -> tuple[str, object]:
    channels = await db.list_channels()
    per_step = await db.get_int("channels_per_step")
    credits = await db.get_int("credits_per_step")
    lines = [
        "📢 <b>Homiy kanallar</b>\n",
        f"Har bosqichda: <b>{per_step}</b> ta kanal → <b>+{credits}</b> kredit",
        "🟢 faol · ⚪ o'chiq · 🔒 qat'iy · 🔓 oddiy\n",
    ]
    rows = []
    for ch in channels:
        dot = "🟢" if ch["live"] else "⚪"
        lock = "🔒" if ch["is_strict"] else "🔓"
        target = f"/{ch['target']}" if ch["target"] else ""
        rows.append([btn(f"{dot}{lock} {ch['title'][:28]} · {ch['joined_count']}{target}",
                         f"ak:v:{ch['id']}")])
    if not channels:
        lines.append("Hali homiy kanal yo'q.")
    rows.append([btn("➕ Kanal qo'shish", "ak:add")])
    rows.append([BACK_HOME])
    return "\n".join(lines), kb(*rows)


@router.callback_query(F.data == "a:ch")
async def cb_list(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, markup = await list_view()
    await call.answer()
    await show(call, text, markup)


# ---------------------------------------------------------------- kartochka
async def card(channel_id: int) -> tuple[str, object]:
    ch = await db.get_channel(channel_id)
    if not ch:
        return "😕 Kanal topilmadi.", kb([btn("⬅️ Kanallar", "a:ch")])
    if ch["live"]:
        status = "🟢 Faol"
    elif not ch["is_active"]:
        status = "⚪ O'chirilgan"
    elif ch["target"] and ch["joined_count"] >= ch["target"]:
        status = "🎯 Maqsadga yetgan"
    else:
        status = "⏳ Muddati tugagan"
    lines = [
        f"📢 <b>{html.escape(ch['title'])}</b>",
        f"ID: <code>{ch['chat_id']}</code>",
        f"🔗 {html.escape(ch['invite_link'])}",
        f"Holat: {status}",
        "Turi: " + ("🔒 Qat'iy — chiqib ketsa kino berilmaydi" if ch["is_strict"]
                    else "🔓 Oddiy — chiqib ketsa ham kino beriladi"),
        f"👥 Bot orqali kelgan: <b>{ch['joined_count']}</b>"
        + (f" / {ch['target']} 🎯" if ch["target"] else " (maqsad yo'q)"),
        f"⏳ Muddat: {ch['expires_at'] + ' (UTC)' if ch['expires_at'] else 'cheksiz'}",
        f"📅 Qo'shilgan: {ch['created_at']}",
    ]
    cid = ch["id"]
    markup = kb(
        [btn("🔓 Oddiy qilish" if ch["is_strict"] else "🔒 Qat'iy qilish", f"ak:ts:{cid}"),
         btn("⚪ O'chirish" if ch["is_active"] else "🟢 Yoqish", f"ak:ta:{cid}")],
        [btn("🎯 Maqsad", f"ak:tg:{cid}"), btn("⏳ Muddat", f"ak:dy:{cid}"),
         btn("🔗 Havola", f"ak:ln:{cid}")],
        [btn("🗑 Butunlay o'chirish", f"ak:del:{cid}")],
        [btn("⬅️ Kanallar", "a:ch"), BACK_HOME],
    )
    return "\n".join(lines), markup


@router.callback_query(F.data.startswith("ak:v:"))
async def cb_card(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, markup = await card(int(call.data.split(":")[2]))
    await call.answer()
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ak:ts:"))
async def cb_toggle_strict(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    ch = await db.get_channel(cid)
    if ch:
        await db.update_channel(cid, is_strict=0 if ch["is_strict"] else 1)
        kind = "oddiy" if ch["is_strict"] else "qat'iy"
        await db.log_admin(call.from_user.id, f"kanal {ch['title'][:30]}: {kind}")
    text, markup = await card(cid)
    await call.answer("✅")
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ak:ta:"))
async def cb_toggle_active(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    ch = await db.get_channel(cid)
    if ch:
        await db.update_channel(cid, is_active=0 if ch["is_active"] else 1)
        action = "o'chirdi" if ch["is_active"] else "yoqdi"
        await db.log_admin(call.from_user.id, f"kanal {ch['title'][:30]}: {action}")
    text, markup = await card(cid)
    await call.answer("✅")
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ak:del:"))
async def cb_delete_ask(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    await call.answer()
    await show(call, "🗑 <b>Kanal butunlay o'chirilsinmi?</b>\nUning statistikasi ham o'chadi.\n"
                     "<i>Vaqtincha to'xtatish uchun «⚪ O'chirish» tugmasidan foydalaning.</i>",
               kb([btn("🗑 Ha", f"ak:delok:{cid}"), btn("⬅️ Yo'q", f"ak:v:{cid}")]))


@router.callback_query(F.data.startswith("ak:delok:"))
async def cb_delete(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    ch = await db.get_channel(cid)
    if ch:
        await db.delete_channel(cid)
        await db.log_admin(call.from_user.id, f"kanalni o'chirdi {ch['title'][:30]}")
    text, markup = await list_view()
    await call.answer("🗑 O'chirildi")
    await show(call, text, markup)


# ---------------------------------------------------------------- maqsad / muddat / havola
@router.callback_query(F.data.startswith("ak:tg:"))
async def cb_target(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ChannelSG.edit_target)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "🎯 Nechta obunachi olib kelinsin? Maqsadga yetgach kanal avtomatik o'chadi.\n"
                     "<code>0</code> — cheksiz.", CANCEL_KB)


@router.message(ChannelSG.edit_target)
async def on_target(message: Message, state: FSMContext) -> None:
    num = parse_int(message.text)
    if num is None:
        await message.answer("⚠️ Son yuboring.", reply_markup=CANCEL_KB)
        return
    cid = (await state.get_data())["cid"]
    await db.update_channel(cid, target=num or None)
    await db.log_admin(message.from_user.id, f"kanal #{cid} maqsad = {num or 'cheksiz'}")
    await state.clear()
    text, markup = await card(cid)
    await message.answer("✅ Saqlandi\n\n" + text, reply_markup=markup)


@router.callback_query(F.data.startswith("ak:dy:"))
async def cb_days(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ChannelSG.edit_days)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "⏳ Kanal bugundan boshlab necha kun tursin?\n<code>0</code> — muddatsiz.",
               CANCEL_KB)


@router.message(ChannelSG.edit_days)
async def on_days(message: Message, state: FSMContext) -> None:
    num = parse_int(message.text)
    if num is None:
        await message.answer("⚠️ Son yuboring.", reply_markup=CANCEL_KB)
        return
    cid = (await state.get_data())["cid"]
    await db.set_channel_days(cid, num or None)
    await db.log_admin(message.from_user.id, f"kanal #{cid} muddat = {num or 'cheksiz'} kun")
    await state.clear()
    text, markup = await card(cid)
    await message.answer("✅ Saqlandi\n\n" + text, reply_markup=markup)


@router.callback_query(F.data.startswith("ak:ln:"))
async def cb_link(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ChannelSG.edit_link)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "🔗 Yangi taklif havolasini yuboring (https://t.me/...):", CANCEL_KB)


@router.message(ChannelSG.edit_link, F.text)
async def on_link(message: Message, state: FSMContext) -> None:
    link = message.text.strip()
    if not link.startswith("https://t.me/"):
        await message.answer("⚠️ Havola https://t.me/ bilan boshlanishi kerak.", reply_markup=CANCEL_KB)
        return
    cid = (await state.get_data())["cid"]
    await db.update_channel(cid, invite_link=link)
    await state.clear()
    text, markup = await card(cid)
    await message.answer("✅ Saqlandi\n\n" + text, reply_markup=markup)


# ---------------------------------------------------------------- yangi kanal qo'shish
@router.callback_query(F.data == "ak:add")
async def cb_add(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ChannelSG.chat)
    await call.answer()
    await show(call,
               "➕ <b>Yangi homiy kanal</b>\n\n"
               "1. Botni kanalga <b>admin</b> qilib qo'shing (a'zolarni ko'rish va havola yaratish huquqi bilan).\n"
               "2. Keyin shu yerga kanal <b>@username</b> ini, <b>-100...</b> ID sini yuboring "
               "yoki kanaldan istalgan postni <b>forward</b> qiling.",
               CANCEL_KB)


@router.message(ChannelSG.chat)
async def on_add_chat(message: Message, state: FSMContext, bot: Bot) -> None:
    origin = message.forward_origin
    try:
        if isinstance(origin, MessageOriginChannel):
            chat = await bot.get_chat(origin.chat.id)
        elif message.text:
            ref = message.text.strip()
            ref = ref.replace("https://t.me/", "@") if ref.startswith("https://t.me/") else ref
            chat = await bot.get_chat(int(ref) if ref.lstrip("-").isdigit() else ref)
        else:
            raise ValueError
        me = await bot.get_chat_member(chat.id, bot.id)
    except (TelegramAPIError, ValueError):
        await message.answer("⚠️ Kanal topilmadi yoki bot unga qo'shilmagan. Qayta urinib ko'ring:",
                             reply_markup=CANCEL_KB)
        return
    if me.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR):
        await message.answer("⚠️ Bot bu kanalda <b>admin emas</b>. Avval admin qiling, keyin qayta yuboring.",
                             reply_markup=CANCEL_KB)
        return
    await state.update_data(chat_id=chat.id, title=chat.title or str(chat.id),
                            username=chat.username)
    await state.set_state(ChannelSG.link)
    rows = [[btn("🔗 Oddiy havola yaratish", "ak:al:0")],
            [btn("📝 So'rov bilan qo'shiladigan havola", "ak:al:1")]]
    if chat.username:
        rows.insert(0, [btn(f"🌐 https://t.me/{chat.username}", "ak:al:pub")])
    rows.append([CANCEL])
    await message.answer(
        f"✅ Kanal: <b>{html.escape(chat.title or '')}</b>\n\n"
        "Endi foydalanuvchilar bosadigan <b>havolani</b> tanlang yoki o'zingiz yuboring.\n"
        "<i>Bot yaratgan havola orqali kelganlarni Telegram statistikasida ham ko'rasiz.</i>",
        reply_markup=kb(*rows),
    )


async def _ask_strict(target, state: FSMContext) -> None:
    await state.set_state(ChannelSG.strict)
    markup = kb([btn("🔒 Qat'iy", "ak:as:1"), btn("🔓 Oddiy", "ak:as:0")], [CANCEL])
    text = ("Kanal turi qanday bo'lsin?\n\n"
            "🔒 <b>Qat'iy</b> — foydalanuvchi chiqib ketsa, qayta obuna bo'lmaguncha kino olmaydi.\n"
            "🔓 <b>Oddiy</b> — chiqib ketsa ham kino beraveriladi.")
    if isinstance(target, CallbackQuery):
        await show(target, text, markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.callback_query(ChannelSG.link, F.data.startswith("ak:al:"))
async def cb_auto_link(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    mode = call.data.split(":")[2]
    data = await state.get_data()
    if mode == "pub":
        link = f"https://t.me/{data['username']}"
    else:
        try:
            invite = await bot.create_chat_invite_link(
                data["chat_id"], name="Kino bot", creates_join_request=(mode == "1"))
        except TelegramAPIError as e:
            await call.answer(f"Havola yaratilmadi: {e.message}"[:190], show_alert=True)
            return
        link = invite.invite_link
    await state.update_data(link=link)
    await call.answer()
    await _ask_strict(call, state)


@router.message(ChannelSG.link, F.text)
async def on_add_link(message: Message, state: FSMContext) -> None:
    link = message.text.strip()
    if not link.startswith("https://t.me/"):
        await message.answer("⚠️ Havola https://t.me/ bilan boshlanishi kerak.", reply_markup=CANCEL_KB)
        return
    await state.update_data(link=link)
    await _ask_strict(message, state)


@router.callback_query(ChannelSG.strict, F.data.startswith("ak:as:"))
async def cb_add_strict(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(strict=call.data.endswith("1"))
    await state.set_state(ChannelSG.target)
    await call.answer()
    await show(call, "🎯 Nechta obunachi olib kelinsin? (masalan: <code>1000</code>)\n"
                     "Maqsadga yetgach kanal avtomatik o'chadi va sizga xabar keladi.",
               kb([btn("⏭ Cheksiz", "ak:at:0")], [CANCEL]))


async def _ask_days(target, state: FSMContext) -> None:
    await state.set_state(ChannelSG.days)
    markup = kb([btn("⏭ Muddatsiz", "ak:ad:0")], [CANCEL])
    text = "⏳ Kanal necha kun tursin? (masalan: <code>7</code>)"
    if isinstance(target, CallbackQuery):
        await show(target, text, markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.callback_query(ChannelSG.target, F.data == "ak:at:0")
async def cb_add_target_skip(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(target=None)
    await call.answer()
    await _ask_days(call, state)


@router.message(ChannelSG.target)
async def on_add_target(message: Message, state: FSMContext) -> None:
    num = parse_int(message.text)
    if num is None:
        await message.answer("⚠️ Son yuboring yoki «Cheksiz»ni bosing.")
        return
    await state.update_data(target=num or None)
    await _ask_days(message, state)


async def _finish_add(target, state: FSMContext, days: int | None) -> None:
    data = await state.get_data()
    await db.add_channel(data["chat_id"], data["title"], data["link"],
                         data["strict"], data.get("target"), days)
    ch = await db.get_channel_by_chat(data["chat_id"])
    await db.log_admin(target.from_user.id, f"homiy kanal qo'shdi {data['title'][:30]}")
    await state.clear()
    text, markup = await card(ch["id"])
    text = "✅ <b>Kanal qo'shildi!</b>\n\n" + text
    if isinstance(target, CallbackQuery):
        await show(target, text, markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.callback_query(ChannelSG.days, F.data == "ak:ad:0")
async def cb_add_days_skip(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await _finish_add(call, state, None)


@router.message(ChannelSG.days)
async def on_add_days(message: Message, state: FSMContext) -> None:
    num = parse_int(message.text)
    if num is None:
        await message.answer("⚠️ Son yuboring yoki «Muddatsiz»ni bosing.")
        return
    await _finish_add(message, state, num or None)
