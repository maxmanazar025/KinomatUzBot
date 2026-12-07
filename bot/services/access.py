"""Asosiy biznes mantiq: qat'iy kanallar, kredit, obuna, referal va kontent yetkazish.

Kontent so'ralganda tartib:
  1. Qat'iy (🔒) kanallardan chiqib ketganmi? -> bloklanadi, qayta obuna so'raladi
  2. Kontent avval ochilganmi? -> bepul yuboriladi
  3. Kredit yetadimi? -> yechiladi, ochiladi, yuboriladi
  4. Yetmaydi -> hali kredit bermagan kanal bo'lsa obuna so'raladi,
     bo'lmasa referal (do'st taklif qilish) taklif qilinadi
"""
from __future__ import annotations

import html
import logging

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup, Message

from .. import keyboards, runtime, texts
from ..db import db

log = logging.getLogger(__name__)

CAPTION_LIMIT = 1024
MEMBER_STATUSES = {
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.CREATOR,
}


# ---------------------------------------------------------------- obuna tekshiruvi
async def is_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError as e:
        # Bot kanalda admin emas yoki kanal o'chgan: foydalanuvchini bekorga bloklamaymiz
        log.warning("Obunani tekshirib bo'lmadi (chat %s): %s", chat_id, e)
        return True
    status = member.status
    if status in MEMBER_STATUSES:
        return True
    if status == ChatMemberStatus.RESTRICTED and getattr(member, "is_member", False):
        return True
    # Yopiq kanal: qo'shilish so'rovi yuborgan bo'lsa obuna deb hisoblaymiz
    return await db.has_join_request(user_id, chat_id)


async def strict_missing(bot: Bot, user_id: int) -> list[dict]:
    """Foydalanuvchi chiqib ketgan qat'iy kanallar."""
    missing = []
    for ch in await db.user_strict_channels(user_id):
        if not await is_member(bot, ch["chat_id"], user_id):
            missing.append(ch)
    return missing


# ---------------------------------------------------------------- yordamchilar
def _fit(caption_html: str, extra: str, fallback_title: str) -> str:
    if len(caption_html) + len(extra) <= CAPTION_LIMIT:
        return caption_html + extra
    return html.escape(fallback_title[:200]) + extra


async def send_file(
    bot: Bot,
    chat_id: int,
    file_type: str | None,
    file_id: str | None,
    caption: str,
    markup: InlineKeyboardMarkup | None = None,
    protect: bool = True,
) -> Message:
    kwargs = dict(caption=caption, reply_markup=markup, protect_content=protect)
    if file_type == "video":
        return await bot.send_video(chat_id, file_id, supports_streaming=True, **kwargs)
    if file_type == "document":
        return await bot.send_document(chat_id, file_id, **kwargs)
    if file_type == "animation":
        return await bot.send_animation(chat_id, file_id, **kwargs)
    if file_type == "photo":
        return await bot.send_photo(chat_id, file_id, **kwargs)
    return await bot.send_message(chat_id, caption, reply_markup=markup, protect_content=protect)


async def _safe(coro) -> Message | None:
    try:
        return await coro
    except TelegramForbiddenError:
        return None
    except TelegramBadRequest as e:
        log.warning("Xabar yuborilmadi: %s", e)
        return None


# ---------------------------------------------------------------- referal
async def confirm_referral(bot: Bot, user_id: int) -> None:
    referrer_id = await db.confirm_referral(user_id)
    if not referrer_id:
        return
    reward = await db.get_int("referral_reward")
    credits = await db.add_credits(referrer_id, reward)
    if not await db.credit_mode():
        return  # kreditsiz rejimda kredit haqida xabar yuborilmaydi
    user = await db.get_user(user_id)
    name = html.escape((user or {}).get("full_name") or "Do'stingiz")
    try:
        await bot.send_message(
            referrer_id, texts.REF_CONFIRMED.format(name=name, reward=reward, credits=credits)
        )
    except TelegramForbiddenError:
        await db.set_bot_blocked(referrer_id)
    except TelegramAPIError as e:
        log.warning("Referal xabari yuborilmadi: %s", e)


# ---------------------------------------------------------------- kontent ko'rsatish
async def deliver_movie(bot: Bot, user_id: int, content: dict) -> None:
    extra = (
        f"\n\n🎬 Kod: <code>{content['code']}</code>"
        + (f"\n🤖 @{runtime.bot_username}" if runtime.bot_username else "")
    )
    caption = _fit(content["caption"], extra, content["title"])
    sent = await _safe(send_file(bot, user_id, content["file_type"], content["file_id"], caption))
    if sent:
        await db.log_delivery(user_id, content["id"], None)


async def deliver_episode(bot: Bot, user_id: int, content: dict, num: int) -> None:
    ep = await db.get_episode(content["id"], num)
    if not ep:
        await _safe(bot.send_message(user_id, "😕 Bu qism topilmadi."))
        return
    head = texts.EPISODE_CAPTION.format(title=html.escape(content["title"]), num=num)
    caption = head + (f"\n\n{ep['caption']}" if ep["caption"] else "")
    if len(caption) > CAPTION_LIMIT:
        caption = head
    has_next = await db.get_episode(content["id"], num + 1) is not None
    markup = keyboards.episode_kb(content["id"], num, has_next)
    sent = await _safe(send_file(bot, user_id, ep["file_type"], ep["file_id"], caption, markup))
    if sent:
        await db.log_delivery(user_id, content["id"], num)


async def serial_card_text(user_id: int, content: dict) -> str:
    nums = await db.episode_nums(content["id"])
    extra = f"\n\n📺 Kod: <code>{content['code']}</code> · {len(nums)} ta qism"
    if await db.is_unlocked(user_id, content["id"]):
        extra += texts.SERIAL_CARD_OPEN
    elif await db.credit_mode():
        extra += texts.SERIAL_CARD_PRICE.format(price=await db.get_int("serial_price"))
    extra += texts.SERIAL_CHOOSE if nums else texts.SERIAL_EMPTY
    return _fit(content["caption"] or html.escape(content["title"]), extra, content["title"])


async def show_serial(bot: Bot, user_id: int, content: dict, page: int = 0) -> None:
    nums = await db.episode_nums(content["id"])
    text = await serial_card_text(user_id, content)
    markup = keyboards.serial_kb(content["id"], nums, page) if nums else None
    # Poster himoyalanmaydi, shunda uni do'stlarga ulashish mumkin
    await _safe(send_file(
        bot, user_id, content["file_type"], content["file_id"], text, markup, protect=False
    ))


# ---------------------------------------------------------------- asosiy oqim
async def open_content(bot: Bot, user_id: int, content: dict, episode: int | None = None) -> None:
    """Kino yoki serial qismini so'rash: tekshiruvlar, kredit, yetkazish."""
    if await is_free_admin(user_id):
        pass  # admin bepul rejimda: kredit va obuna tekshirilmaydi
    else:
        if not await _check_and_pay(bot, user_id, content, episode):
            return

    if content["kind"] == "serial":
        await deliver_episode(bot, user_id, content, episode or 1)
    else:
        await deliver_movie(bot, user_id, content)


async def is_free_admin(user_id: int) -> bool:
    if not (runtime.is_super(user_id) or await db.is_admin(user_id)):
        return False
    return await db.admin_free(user_id)


async def _check_and_pay(bot: Bot, user_id: int, content: dict, episode: int | None) -> bool:
    """Qat'iy kanallar va kredit. Kontent berilsa True."""
    async with runtime.user_lock(user_id):
        missing = await strict_missing(bot, user_id)
        if missing:
            listing = "\n".join(f"📢 <b>{html.escape(c['title'] or 'Kanal')}</b>" for c in missing)
            await _safe(bot.send_message(
                user_id,
                texts.STRICT.format(list=listing),
                reply_markup=keyboards.channels_kb(
                    missing, f"strict:{content['id']}:{episode or 0}"),
            ))
            return False

        if not await db.is_unlocked(user_id, content["id"]):
            credit_mode = await db.credit_mode()
            if credit_mode:
                key = "serial_price" if content["kind"] == "serial" else "movie_price"
                price = await db.get_int(key)
            else:
                price = 1  # kreditsiz rejim: kino ham, serial ham 1 obuna turadi
            if not await db.spend_and_unlock(user_id, content["id"], price):
                if not credit_mode and not await db.available_channels(user_id, 1):
                    # Kreditsiz rejim: obuna bo'ladigan kanal qolmagan -> bepul
                    await db.spend_and_unlock(user_id, content["id"], 0)
                else:
                    await prompt_need_credits(bot, user_id, content, episode, price)
                    return False
            elif credit_mode and price > 0:
                user = await db.get_user(user_id)
                await _safe(bot.send_message(
                    user_id, texts.UNLOCKED_SPENT.format(price=price, credits=user["credits"])
                ))
            # Kanallar umuman bo'lmasa, referal birinchi ko'rishda tasdiqlanadi
            if await db.count_live_channels() == 0:
                await confirm_referral(bot, user_id)
    return True


async def prompt_need_credits(
    bot: Bot, user_id: int, content: dict, episode: int | None, price: int
) -> None:
    per_step = await db.get_int("channels_per_step")
    channels = await db.available_channels(user_id, max(1, per_step))
    user = await db.get_user(user_id)
    if channels:
        count = "kanalga" if len(channels) == 1 else f"{len(channels)} ta kanalga"
        what = "serial" if content["kind"] == "serial" else "kino"
        if await db.credit_mode():
            text = texts.SUBSCRIBE.format(
                credits=user["credits"], what=what, price=price, count=count,
                step=await db.get_int("credits_per_step"),
            )
        else:
            text = texts.SUBSCRIBE_FREE.format(what=what, count=count)
        await _safe(bot.send_message(
            user_id, text,
            reply_markup=keyboards.channels_kb(channels, f"sub:{content['id']}:{episode or 0}"),
        ))
        return
    # Kredit beradigan kanallar tugagan -> referal
    await _safe(bot.send_message(
        user_id,
        texts.NO_CREDITS_ALL_DONE.format(
            reward=await db.get_int("referral_reward"),
            bonus=await db.get_int("referral_bonus"),
            link=runtime.deep_link(f"ref_{user_id}"),
        ),
        reply_markup=keyboards.invite_kb(user_id),
    ))


async def claim_subscription(bot: Bot, user_id: int) -> tuple[str, int, int]:
    """«Tekshirish» bosilganda.

    Qaytaradi: (holat, qo'shilgan kredit, yangi balans)
      holat: 'ok' | 'not_joined' | 'none' (kanal qolmagan)
    """
    async with runtime.user_lock(user_id):
        per_step = await db.get_int("channels_per_step")
        channels = await db.available_channels(user_id, max(1, per_step))
        if not channels:
            user = await db.get_user(user_id)
            return "none", 0, user["credits"]
        for ch in channels:
            if not await is_member(bot, ch["chat_id"], user_id):
                user = await db.get_user(user_id)
                return "not_joined", 0, user["credits"]
        rewarded = 0
        for ch in channels:
            if await db.reward_channel(user_id, ch["id"]):
                rewarded += 1
        step = await db.get_int("credits_per_step") if await db.credit_mode() else 1
        added = step if rewarded else 0
        credits = await db.add_credits(user_id, added)
    if rewarded:
        await confirm_referral(bot, user_id)
        await notify_finished_channels(bot)
    return "ok", added, credits


async def notify_finished_channels(bot: Bot) -> None:
    """Maqsadi yoki muddati tugagan kanallarni o'chiradi va bosh adminga xabar beradi."""
    for ch in await db.finished_channels():
        await db.update_channel(ch["id"], is_active=0)
        reason = (
            f"🎯 maqsadga yetdi ({ch['joined_count']}/{ch['target']})"
            if ch["target"] and ch["joined_count"] >= ch["target"]
            else "⏳ muddati tugadi"
        )
        try:
            await bot.send_message(
                runtime.config.super_admin_id,
                f"📢 <b>{html.escape(ch['title'])}</b> kanali {reason} va o'chirildi.\n"
                f"Bot orqali kelganlar: <b>{ch['joined_count']}</b>",
            )
        except TelegramAPIError as e:
            log.warning("Bosh adminga xabar yuborilmadi: %s", e)
