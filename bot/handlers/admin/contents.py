"""🎬 Kinolar bo'limi va 📣 reklama posti."""
from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from ... import runtime
from ...db import db
from ...services.access import send_file
from .common import BACK_HOME, CANCEL, CANCEL_KB, ContentSG, PromoSG, btn, kb, parse_int, show

router = Router(name="admin_contents")
PAGE = 10


# ---------------------------------------------------------------- ro'yxat
@router.callback_query(F.data.startswith("a:cont:"))
async def cb_list(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    page = int(call.data.split(":")[2])
    total = await db.count_contents()
    items = await db.list_contents(page * PAGE, PAGE)
    rows = []
    for c in items:
        icon = "📺" if c["kind"] == "serial" else "🎬"
        hidden = " 🙈" if c["is_hidden"] else ""
        rows.append([btn(f"{icon} {c['code']} · {c['title'][:35]}{hidden}", f"ac:v:{c['id']}")])
    nav = []
    if page > 0:
        nav.append(btn("◀️", f"a:cont:{page - 1}"))
    if (page + 1) * PAGE < total:
        nav.append(btn("▶️", f"a:cont:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([btn("🔎 Kod bo'yicha topish", "ac:find")])
    rows.append([BACK_HOME])
    text = (
        f"🎬 <b>Kinolar va seriallar</b> — jami {total}\n\n"
        "Yangi kino qo'shish uchun uni <b>ombor kanalga</b> yuboring — bot kodni o'zi beradi.\n"
        "Serial uchun izohni <code>#serial</code> bilan boshlang, qismlarni o'sha postga reply qiling."
    )
    await call.answer()
    await show(call, text, kb(*rows))


@router.callback_query(F.data == "ac:find")
async def cb_find(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ContentSG.find_code)
    await call.answer()
    await show(call, "🔎 Kino kodini yuboring:", CANCEL_KB)


@router.message(ContentSG.find_code)
async def on_find(message: Message, state: FSMContext) -> None:
    code = parse_int(message.text)
    content = await db.get_content_by_code(code) if code else None
    if not content:
        await message.answer("😕 Topilmadi. Boshqa kod yuboring:", reply_markup=CANCEL_KB)
        return
    await state.clear()
    text, markup = await card(content["id"])
    await message.answer(text, reply_markup=markup)


# ---------------------------------------------------------------- kartochka
async def card(content_id: int) -> tuple[str, InlineKeyboardMarkup]:
    c = await db.get_content(content_id)
    if not c:
        return "😕 Kontent topilmadi.", kb([btn("⬅️ Ro'yxat", "a:cont:0")])
    is_serial = c["kind"] == "serial"
    unlocks = await db.scalar("SELECT COUNT(*) FROM unlocks WHERE content_id = ?", (c["id"],))
    lines = [
        f"{'📺 Serial' if is_serial else '🎬 Kino'}: <b>{html.escape(c['title'])}</b>",
        f"Kod: <code>{c['code']}</code>",
        f"🔗 {runtime.deep_link(c['code'])}",
        f"👁 Ko'rishlar: <b>{c['views']}</b> · 🔓 Ochganlar: <b>{unlocks}</b>",
    ]
    if is_serial:
        lines.append(f"🎞 Qismlar: <b>{len(await db.episode_nums(c['id']))}</b>")
    lines.append("Holat: " + ("🙈 Yashirilgan" if c["is_hidden"] else "✅ Ko'rinadi"))
    lines.append(f"📅 {c['created_at']}")
    cid = c["id"]
    rows = [
        [btn("👀 Ko'rish", f"ac:prev:{cid}"), btn("📣 Reklama posti", f"ac:promo:{cid}")],
        [btn("✏️ Nomi", f"ac:t:{cid}"), btn("📝 Izoh", f"ac:c:{cid}")],
        [btn("🔢 Kodni o'zgartirish", f"ac:code:{cid}")],
        [btn("✅ Ko'rsatish" if c["is_hidden"] else "🙈 Yashirish", f"ac:h:{cid}")],
    ]
    if is_serial:
        rows.append([btn("➖ Oxirgi qismni o'chirish", f"ac:dle:{cid}")])
    rows.append([btn("🗑 O'chirish", f"ac:del:{cid}")])
    rows.append([btn("⬅️ Ro'yxat", "a:cont:0"), BACK_HOME])
    return "\n".join(lines), kb(*rows)


@router.callback_query(F.data.startswith("ac:v:"))
async def cb_card(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, markup = await card(int(call.data.split(":")[2]))
    await call.answer()
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ac:prev:"))
async def cb_preview(call: CallbackQuery, bot: Bot) -> None:
    c = await db.get_content(int(call.data.split(":")[2]))
    await call.answer()
    if not c:
        return
    caption = c["caption"][:1000] or html.escape(c["title"])
    await send_file(bot, call.from_user.id, c["file_type"], c["file_id"], caption, protect=False)
    if c["kind"] == "serial":
        first = await db.get_episode(c["id"], 1)
        if first:
            await send_file(bot, call.from_user.id, first["file_type"], first["file_id"],
                            "1-qism", protect=False)


@router.callback_query(F.data.startswith("ac:h:"))
async def cb_hide(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    c = await db.get_content(cid)
    if c:
        await db.set_content_hidden(cid, not c["is_hidden"])
        action = "ko'rsatdi" if c["is_hidden"] else "yashirdi"
        await db.log_admin(call.from_user.id, f"{action} {c['code']}")
    text, markup = await card(cid)
    await call.answer("✅ Bajarildi")
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ac:dle:"))
async def cb_delete_episode(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    num = await db.delete_last_episode(cid)
    if num:
        c = await db.get_content(cid)
        await db.log_admin(call.from_user.id, f"{c['code']} serialidan {num}-qismni o'chirdi")
    text, markup = await card(cid)
    await call.answer(f"✅ {num}-qism o'chirildi" if num else "Qismlar yo'q")
    await show(call, text, markup)


@router.callback_query(F.data.startswith("ac:del:"))
async def cb_delete_ask(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    await call.answer()
    await show(call, "🗑 <b>Rostdan o'chirilsinmi?</b>\nKod ishlamay qoladi, buni qaytarib bo'lmaydi.\n"
                     "<i>Vaqtincha olib qo'yish uchun «Yashirish»dan foydalaning.</i>",
               kb([btn("🗑 Ha, o'chirish", f"ac:delok:{cid}"), btn("⬅️ Yo'q", f"ac:v:{cid}")]))


@router.callback_query(F.data.startswith("ac:delok:"))
async def cb_delete(call: CallbackQuery) -> None:
    cid = int(call.data.split(":")[2])
    c = await db.get_content(cid)
    if c:
        await db.delete_content(cid)
        await db.log_admin(call.from_user.id, f"o'chirdi {c['code']} ({c['title'][:40]})")
    await call.answer("🗑 O'chirildi")
    await show(call, "🗑 O'chirildi.", kb([btn("⬅️ Ro'yxat", "a:cont:0"), BACK_HOME]))


# ---------------------------------------------------------------- kod
@router.callback_query(F.data.startswith("ac:code:"))
async def cb_code(call: CallbackQuery, state: FSMContext) -> None:
    cid = int(call.data.split(":")[2])
    c = await db.get_content(cid)
    if not c:
        await call.answer()
        return
    await state.set_state(ContentSG.code)
    await state.update_data(cid=cid)
    await call.answer()
    await show(call, f"🔢 Hozirgi kod: <code>{c['code']}</code>\n\n"
                     "Yangi kodni yuboring (faqat raqam, masalan <code>777</code>).\n"
                     "⚠️ Eski kod va uning havolasi ishlamay qoladi.", CANCEL_KB)


@router.message(ContentSG.code, F.text)
async def on_code(message: Message, state: FSMContext) -> None:
    cid = (await state.get_data())["cid"]
    new = parse_int(message.text)
    if not new:
        await message.answer("⚠️ Faqat musbat raqam yuboring (masalan: 777).", reply_markup=CANCEL_KB)
        return
    taken = await db.get_content_by_code(new)
    if taken and taken["id"] != cid:
        await message.answer(
            f"⛔ <code>{new}</code> kodi band: <b>{html.escape(taken['title'])}</b>.\n"
            "Boshqa kod yuboring:", reply_markup=CANCEL_KB)
        return
    c = await db.get_content(cid)
    if not c:
        await state.clear()
        await message.answer("😕 Kontent topilmadi.")
        return
    await db.set_content_code(cid, new)
    await db.log_admin(message.from_user.id, f"kodni o'zgartirdi {c['code']} → {new}")
    await state.clear()
    text, markup = await card(cid)
    await message.answer(f"✅ Kod o'zgardi: {c['code']} → <b>{new}</b>\n\n" + text, reply_markup=markup)


# ---------------------------------------------------------------- nom va izoh
@router.callback_query(F.data.startswith("ac:t:"))
async def cb_title(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ContentSG.title)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "✏️ Yangi nomni yuboring (qidiruv shu nom bo'yicha ishlaydi):", CANCEL_KB)


@router.message(ContentSG.title, F.text)
async def on_title(message: Message, state: FSMContext) -> None:
    cid = (await state.get_data())["cid"]
    await db.set_content_title(cid, message.text.strip()[:200])
    await db.log_admin(message.from_user.id, f"nomini o'zgartirdi #{cid}")
    await state.clear()
    text, markup = await card(cid)
    await message.answer("✅ Saqlandi\n\n" + text, reply_markup=markup)


@router.callback_query(F.data.startswith("ac:c:"))
async def cb_caption(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ContentSG.caption)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "📝 Yangi izohni yuboring (formatlash saqlanadi):", CANCEL_KB)


@router.message(ContentSG.caption, F.text)
async def on_caption(message: Message, state: FSMContext) -> None:
    cid = (await state.get_data())["cid"]
    await db.set_content_caption(cid, message.html_text[:900])
    await db.log_admin(message.from_user.id, f"izohini o'zgartirdi #{cid}")
    await state.clear()
    text, markup = await card(cid)
    await message.answer("✅ Saqlandi\n\n" + text, reply_markup=markup)


# ---------------------------------------------------------------- 📣 reklama posti
def promo_button(content: dict) -> InlineKeyboardMarkup:
    label = "▶️ Serialni ko'rish" if content["kind"] == "serial" else "▶️ Kinoni ko'rish"
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=label, url=runtime.deep_link(content["code"]))
    ]])


@router.callback_query(F.data.startswith("ac:promo:"))
async def cb_promo(call: CallbackQuery, state: FSMContext) -> None:
    if not await db.get_setting("promo_channel"):
        await call.answer("Avval ⚙️ Sozlamalarda reklama kanalini kiriting.", show_alert=True)
        return
    await state.set_state(PromoSG.media)
    await state.update_data(cid=int(call.data.split(":")[2]))
    await call.answer()
    await show(call, "📣 <b>Reklama posti</b>\n\n1/2. Rasm yoki qisqa video parcha yuboring:",
               kb([btn("⏭ Mediasiz (faqat matn)", "ac:pnomedia")], [CANCEL]))


async def _ask_promo_text(target, state: FSMContext) -> None:
    await state.set_state(PromoSG.text)
    markup = kb([btn("📄 Standart matn (kino izohi)", "ac:pdefault")], [CANCEL])
    text = "2/2. Post matnini yuboring yoki standart matndan foydalaning:"
    if isinstance(target, CallbackQuery):
        await show(target, text, markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.message(PromoSG.media, F.photo | F.video | F.animation)
async def on_promo_media(message: Message, state: FSMContext) -> None:
    if message.photo:
        media = ("photo", message.photo[-1].file_id)
    elif message.video:
        media = ("video", message.video.file_id)
    else:
        media = ("animation", message.animation.file_id)
    await state.update_data(mtype=media[0], mid=media[1])
    await _ask_promo_text(message, state)


@router.callback_query(PromoSG.media, F.data == "ac:pnomedia")
async def cb_promo_nomedia(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(mtype=None, mid=None)
    await call.answer()
    await _ask_promo_text(call, state)


async def _promo_preview(bot: Bot, chat_id: int, state: FSMContext, text: str) -> None:
    data = await state.get_data()
    content = await db.get_content(data["cid"])
    if not content:
        await state.clear()
        await bot.send_message(chat_id, "😕 Kontent topilmadi.")
        return
    limit = 1024 if data.get("mtype") else 4096
    text = text[:limit]
    await state.update_data(text=text)
    await state.set_state(PromoSG.confirm)
    await send_file(bot, chat_id, data.get("mtype"), data.get("mid"), text,
                    promo_button(content), protect=False)
    await bot.send_message(chat_id, "👆 Post shunday ko'rinadi. Kanalga joylansinmi?",
                           reply_markup=kb([btn("✅ Kanalga joylash", "ac:ppublish")], [CANCEL]))


@router.message(PromoSG.text, F.text)
async def on_promo_text(message: Message, state: FSMContext, bot: Bot) -> None:
    await _promo_preview(bot, message.chat.id, state, message.html_text)


@router.callback_query(PromoSG.text, F.data == "ac:pdefault")
async def cb_promo_default(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    content = await db.get_content((await state.get_data())["cid"])
    await call.answer()
    text = (content or {}).get("caption") or f"🎬 <b>{html.escape((content or {}).get('title', ''))}</b>"
    await _promo_preview(bot, call.from_user.id, state, text)


@router.callback_query(PromoSG.confirm, F.data == "ac:ppublish")
async def cb_promo_publish(call: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    content = await db.get_content(data["cid"])
    channel = await db.get_setting("promo_channel")
    await state.clear()
    if not content or not channel:
        await call.answer("Xatolik: kontent yoki kanal topilmadi", show_alert=True)
        return
    try:
        await send_file(bot, int(channel), data.get("mtype"), data.get("mid"), data["text"],
                        promo_button(content), protect=False)
    except TelegramAPIError as e:
        await call.answer()
        await show(call, f"⚠️ Joylab bo'lmadi: {html.escape(str(e))}", kb([BACK_HOME]))
        return
    await db.log_admin(call.from_user.id, f"reklama posti {content['code']}")
    await call.answer("✅ Joylandi")
    text, markup = await card(content["id"])
    await show(call, "✅ Post kanalga joylandi!\n\n" + text, markup)
