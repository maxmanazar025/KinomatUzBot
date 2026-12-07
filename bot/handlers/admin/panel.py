"""Bosh menyu, statistika, jurnal, sozlamalar, foydalanuvchilar va adminlar."""
from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from ... import runtime
from ...db import DEFAULT_SETTINGS, db
from .common import (
    BACK_HOME, CANCEL_KB, AdminSG, IsSuper, SettingSG, UserSG,
    btn, home_kb, home_text, kb, parse_int, show,
)

router = Router(name="admin_panel")


# ---------------------------------------------------------------- bosh menyu
async def home_view(user_id: int) -> tuple[str, object]:
    free = await db.admin_free(user_id)
    return home_text(user_id, free), home_kb(user_id, free)


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    text, markup = await home_view(message.from_user.id)
    await message.answer(text, reply_markup=markup)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    text, markup = await home_view(message.from_user.id)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data == "a:free")
async def cb_free(call: CallbackQuery) -> None:
    uid = call.from_user.id
    free = not await db.admin_free(uid)
    await db.set_admin_free(uid, free)
    await call.answer("🆓 Kredit siz uchun o'chirildi" if free else "🎟 Kredit siz uchun yoqildi")
    await show(call, *(await home_view(uid)))


@router.message(StateFilter(None), F.forward_origin.chat)
async def on_forward_id(message: Message) -> None:
    """Admin kanal postini forward qilsa — kanal ID sini aytadi (.env sozlash uchun qulay)."""
    chat = message.forward_origin.chat
    await message.answer(f"📢 <b>{html.escape(chat.title or '')}</b>\nID: <code>{chat.id}</code>")


@router.callback_query(F.data.in_({"a:home", "a:cancel"}))
async def cb_home(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await show(call, *(await home_view(call.from_user.id)))


# ---------------------------------------------------------------- statistika
@router.callback_query(F.data == "a:stats")
async def cb_stats(call: CallbackQuery) -> None:
    s = await db.stats()
    top = await db.top_contents(10)
    lines = [
        "📊 <b>Statistika</b>\n",
        "👤 <b>Foydalanuvchilar</b>",
        f"   Jami: <b>{s['users']}</b>  ·  Bugun yangi: <b>{s['users_today']}</b>",
        f"   Faol 24 soat: <b>{s['active_1d']}</b>  ·  7 kun: <b>{s['active_7d']}</b>",
        f"   Botni bloklagan: <b>{s['blocked']}</b>\n",
        "🎬 <b>Kontent</b>",
        f"   Kinolar: <b>{s['movies']}</b>  ·  Seriallar: <b>{s['serials']}</b>"
        f" ({s['episodes']} qism)",
        f"   Ko'rishlar jami: <b>{s['views_total']}</b>  ·  Bugun: <b>{s['views_today']}</b>\n",
        "📢 <b>Obunalar (bot orqali)</b>",
        f"   Jami: <b>{s['subs_total']}</b>  ·  Bugun: <b>{s['subs_today']}</b>\n",
        "👥 <b>Referal</b>",
        f"   Tasdiqlangan: <b>{s['refs_ok']}</b>  ·  Kutilmoqda: <b>{s['refs_wait']}</b>",
    ]
    if top:
        lines.append("\n🔥 <b>Eng ko'p ko'rilgan</b>")
        for i, t in enumerate(top, 1):
            icon = "📺" if t["kind"] == "serial" else "🎬"
            lines.append(
                f"{i}. {icon} {html.escape(t['title'][:35])} · <code>{t['code']}</code>"
                f" — {t['views']}"
            )
    await call.answer()
    await show(call, "\n".join(lines), kb([btn("🔄 Yangilash", "a:stats")], [BACK_HOME]))


@router.callback_query(F.data == "a:log")
async def cb_log(call: CallbackQuery) -> None:
    rows = await db.recent_admin_log(20)
    text = "📜 <b>Admin harakatlari (oxirgi 20)</b>\n\n"
    text += "\n".join(
        f"<code>{r['created_at'][5:16]}</code> {html.escape(r['full_name'] or str(r['admin_id']))}:"
        f" {html.escape(r['action'])}"
        for r in rows
    ) or "Hali harakatlar yo'q."
    await call.answer()
    await show(call, text, kb([BACK_HOME]))


# ---------------------------------------------------------------- sozlamalar
async def settings_view() -> tuple[str, object]:
    lines = ["⚙️ <b>Sozlamalar</b>\n"]
    rows = []
    for key, (_, desc) in DEFAULT_SETTINGS.items():
        if key == "credit_mode":
            on = await db.credit_mode()
            lines.append(
                f"• {desc}: <b>{'✅ yoqilgan' if on else '❌ o‘chiq'}</b>\n"
                + ("   <i>Narxlar, balans va referal ishlaydi.</i>" if on else
                   "   <i>1-kino bepul, keyin har kino uchun 1 ta yangi kanal, "
                   "kanallar tugasa bepul. Quyidagi kredit sozlamalari ishlatilmaydi.</i>")
            )
            rows.append([btn("🔁 Kredit tizimini " + ("o'chirish" if on else "yoqish"), "as:credit_mode")])
            continue
        value = await db.get_setting(key) or "—"
        lines.append(f"• {desc}: <b>{html.escape(value)}</b>")
        rows.append([btn(f"✏️ {desc[:40]}", f"as:{key}")])
    rows.append([BACK_HOME])
    return "\n".join(lines), kb(*rows)


@router.callback_query(F.data == "a:set")
async def cb_settings(call: CallbackQuery) -> None:
    text, markup = await settings_view()
    await call.answer()
    await show(call, text, markup)


@router.callback_query(F.data.startswith("as:"))
async def cb_setting_edit(call: CallbackQuery, state: FSMContext) -> None:
    key = call.data[3:]
    if key not in DEFAULT_SETTINGS:
        await call.answer()
        return
    if key == "credit_mode":
        value = "0" if await db.credit_mode() else "1"
        await db.set_setting(key, value)
        await db.log_admin(call.from_user.id, f"kredit tizimi {'yoqildi' if value == '1' else 'o‘chirildi'}")
        await call.answer("✅ Kredit tizimi " + ("yoqildi" if value == "1" else "o'chirildi"))
        await show(call, *(await settings_view()))
        return
    await state.set_state(SettingSG.value)
    await state.update_data(key=key)
    hint = (
        "Reklama kanalining @username yoki -100... ID sini yuboring.\n"
        "Bot u kanalda post joylash huquqi bilan admin bo'lishi kerak.\n"
        "O'chirish uchun <code>-</code> yuboring."
        if key == "promo_channel"
        else "Yangi qiymatni (butun son) yuboring."
    )
    await call.answer()
    await show(call, f"✏️ <b>{DEFAULT_SETTINGS[key][1]}</b>\n"
                     f"Hozirgi qiymat: <b>{html.escape(await db.get_setting(key) or '—')}</b>\n\n{hint}",
               CANCEL_KB)


@router.message(SettingSG.value)
async def on_setting_value(message: Message, state: FSMContext, bot: Bot) -> None:
    key = (await state.get_data())["key"]
    raw = (message.text or "").strip()
    if key == "promo_channel":
        if raw == "-":
            value = ""
        else:
            try:
                chat = await bot.get_chat(raw)
                me = await bot.get_chat_member(chat.id, bot.id)
            except TelegramAPIError:
                await message.answer("⚠️ Kanal topilmadi yoki bot unga qo'shilmagan.", reply_markup=CANCEL_KB)
                return
            if me.status not in ("administrator", "creator"):
                await message.answer("⚠️ Bot bu kanalda admin emas.", reply_markup=CANCEL_KB)
                return
            value = str(chat.id)
    else:
        num = parse_int(raw)
        if num is None:
            await message.answer("⚠️ Butun son yuboring (masalan: 2).", reply_markup=CANCEL_KB)
            return
        if key == "channels_per_step" and num < 1:
            await message.answer("⚠️ Kamida 1 bo'lishi kerak.", reply_markup=CANCEL_KB)
            return
        value = str(num)
    await db.set_setting(key, value)
    await db.log_admin(message.from_user.id, f"sozlama {key} = {value or '—'}")
    await state.clear()
    text, markup = await settings_view()
    await message.answer("✅ Saqlandi.\n\n" + text, reply_markup=markup)


# ---------------------------------------------------------------- foydalanuvchilar
async def user_card(user_id: int) -> tuple[str, object] | None:
    u = await db.get_user(user_id)
    if not u:
        return None
    ok, wait = await db.referral_counts(user_id)
    views = await db.user_delivery_count(user_id)
    username = f"@{u['username']}" if u["username"] else "—"
    status = "🚫 Bloklangan" if u["is_banned"] else "✅ Faol"
    if u["bot_blocked"]:
        status += " (botni bloklagan)"
    text = (
        f"👤 <b>{html.escape(u['full_name'] or '—')}</b>\n"
        f"ID: <code>{u['id']}</code> · {html.escape(username)}\n"
        f"Holat: {status}\n\n"
        f"🎟 Kredit: <b>{u['credits']}</b>\n"
        f"🎬 Ko'rgan: <b>{views}</b>\n"
        f"👥 Taklif qilgan: <b>{ok}</b> tasdiqlangan, <b>{wait}</b> kutilmoqda\n"
        f"🔗 Kim taklif qilgan: <code>{u['referred_by'] or '—'}</code>"
        f" ({u['ref_status'] or '—'})\n"
        f"📅 Qo'shilgan: {u['created_at']}\n"
        f"🕓 Oxirgi faollik: {u['last_active']}"
    )
    ban = btn("✅ Blokdan chiqarish", f"au:ban:{user_id}") if u["is_banned"] \
        else btn("🚫 Bloklash", f"au:ban:{user_id}")
    markup = kb(
        [btn("🎟 Kredit qo'shish / ayirish", f"au:cr:{user_id}")],
        [ban],
        [btn("🔎 Boshqa foydalanuvchi", "a:usr"), BACK_HOME],
    )
    return text, markup


@router.callback_query(F.data == "a:usr")
async def cb_users(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(UserSG.find)
    await call.answer()
    await show(call, "🚫 <b>Foydalanuvchilar</b>\n\nFoydalanuvchi Telegram ID sini yuboring:", CANCEL_KB)


@router.message(UserSG.find)
async def on_user_find(message: Message, state: FSMContext) -> None:
    uid = parse_int(message.text, max_digits=15)
    card =await user_card(uid) if uid else None
    if not card:
        await message.answer("😕 Bunday foydalanuvchi topilmadi. Boshqa ID yuboring:",
                             reply_markup=CANCEL_KB)
        return
    await state.clear()
    await message.answer(card[0], reply_markup=card[1])


@router.callback_query(F.data.startswith("au:ban:"))
async def cb_user_ban(call: CallbackQuery) -> None:
    uid = int(call.data.split(":")[2])
    if runtime.is_super(uid) or await db.is_admin(uid):
        await call.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        return
    u = await db.get_user(uid)
    if not u:
        await call.answer()
        return
    await db.set_banned(uid, not u["is_banned"])
    await db.log_admin(call.from_user.id, f"{'blokdan chiqardi' if u['is_banned'] else 'blokladi'} {uid}")
    card = await user_card(uid)
    await call.answer("✅ Bajarildi")
    await show(call, card[0], card[1])


@router.callback_query(F.data.startswith("au:cr:"))
async def cb_user_credits(call: CallbackQuery, state: FSMContext) -> None:
    uid = int(call.data.split(":")[2])
    await state.set_state(UserSG.credits)
    await state.update_data(uid=uid)
    await call.answer()
    await show(call, "🎟 Qancha kredit qo'shilsin?\nAyirish uchun minus bilan yuboring (masalan: <code>-2</code>).",
               CANCEL_KB)


@router.message(UserSG.credits)
async def on_user_credits(message: Message, state: FSMContext, bot: Bot) -> None:
    amount = parse_int(message.text, allow_negative=True)
    if amount is None or amount == 0:
        await message.answer("⚠️ Son yuboring (masalan: 5 yoki -2).", reply_markup=CANCEL_KB)
        return
    uid = (await state.get_data())["uid"]
    credits = await db.add_credits(uid, amount)
    await db.log_admin(message.from_user.id, f"kredit {amount:+d} → {uid}")
    await state.clear()
    if amount > 0:
        try:
            await bot.send_message(uid, f"🎁 Sizga <b>+{amount}</b> kredit berildi! Balans: <b>{credits}</b> 🎟")
        except TelegramAPIError:
            pass
    card = await user_card(uid)
    await message.answer(f"✅ Yangi balans: <b>{credits}</b>\n\n" + card[0], reply_markup=card[1])


# ---------------------------------------------------------------- adminlar (faqat bosh admin)
async def admins_view() -> tuple[str, object]:
    admins = await db.list_admins()
    lines = ["👥 <b>Adminlar</b>\n",
             f"👑 Bosh admin: <code>{runtime.config.super_admin_id}</code>"]
    rows = []
    for a in admins:
        name = html.escape(a["full_name"] or "—")
        lines.append(f"🛡 {name} · <code>{a['user_id']}</code>")
        rows.append([btn(f"❌ {a['full_name'] or a['user_id']}", f"aa:rm:{a['user_id']}")])
    if not admins:
        lines.append("\nQo'shimcha adminlar yo'q.")
    rows.append([btn("➕ Admin qo'shish", "aa:add")])
    rows.append([BACK_HOME])
    return "\n".join(lines), kb(*rows)


@router.callback_query(F.data == "a:adm", IsSuper())
async def cb_admins(call: CallbackQuery) -> None:
    text, markup = await admins_view()
    await call.answer()
    await show(call, text, markup)


@router.callback_query(F.data == "aa:add", IsSuper())
async def cb_admin_add(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSG.add)
    await call.answer()
    await show(call, "➕ Yangi admin Telegram ID sini yuboring.\n\n"
                     "<i>U avval botga /start bosgan bo'lishi kerak.</i>", CANCEL_KB)


@router.message(AdminSG.add, IsSuper())
async def on_admin_add(message: Message, state: FSMContext, bot: Bot) -> None:
    uid = parse_int(message.text, max_digits=15)
    if not uid:
        await message.answer("⚠️ ID raqam bo'lishi kerak.", reply_markup=CANCEL_KB)
        return
    if runtime.is_super(uid):
        await message.answer("ℹ️ Bu siz — bosh adminsiz.", reply_markup=CANCEL_KB)
        return
    user = await db.get_user(uid)
    if not user:
        await message.answer(
            "⚠️ Bu foydalanuvchi hali botga /start bosmagan.\n"
            "Avval botga kirsin, keyin ID ni qayta yuboring.", reply_markup=CANCEL_KB)
        return
    await db.add_admin(uid, message.from_user.id)
    await db.set_banned(uid, False)
    await db.log_admin(message.from_user.id, f"admin qo'shdi {uid}")
    await state.clear()
    try:
        await bot.send_message(uid, "🛡 Siz botga admin qilib tayinlandingiz.\nPanel: /admin")
    except TelegramAPIError:
        pass
    text, markup = await admins_view()
    await message.answer(f"✅ {html.escape(user['full_name'] or str(uid))} admin qilindi.\n\n" + text,
                         reply_markup=markup)


@router.callback_query(F.data.startswith("aa:rm:"), IsSuper())
async def cb_admin_remove(call: CallbackQuery) -> None:
    uid = int(call.data.split(":")[2])
    await db.remove_admin(uid)
    await db.log_admin(call.from_user.id, f"adminlikdan olib tashladi {uid}")
    text, markup = await admins_view()
    await call.answer("✅ Olib tashlandi")
    await show(call, text, markup)
