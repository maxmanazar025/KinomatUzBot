"""Ombor kanal: admin kino yuborsa bot uni bazaga yozadi va kod beradi.

  • Video / fayl yuborilsa                 -> yangi kino, bot kodni reply qiladi
  • Izoh `#serial` bilan boshlansa          -> yangi serial (poster sifatida)
  • Serial postiga (yoki uning qismiga) reply qilib video yuborilsa -> keyingi qism
  • Post tahrirlansa                       -> nom va izoh bazada ham yangilanadi
"""
from __future__ import annotations

import asyncio
import html
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from .. import runtime
from ..db import db

log = logging.getLogger(__name__)
router = Router(name="storage")
_lock = asyncio.Lock()

SERIAL_TAG = re.compile(r"#serial\b", re.IGNORECASE)
FILE_TYPES = {"video", "document", "animation"}

# Nomdan olib tashlanadigan "axlat": sayt manzillari, @username, sifat belgisi
_SITE = r"(?:https?://)?(?:www\.)?[\w-]+\.(?:net|com|org|uz|ru|tv|me|io|cc|xyz|club|site|online)\b\S*"
_JUNK = [
    re.compile(rf"[(\[]\s*(?:{_SITE}|@\w+)\s*[)\]]", re.IGNORECASE),   # (uzmedia.net) [@kanal]
    re.compile(_SITE, re.IGNORECASE),
    re.compile(r"@\w{3,}"),
    re.compile(r"\b(?:240|360|480|540|720|1080|1440|2160)p\b", re.IGNORECASE),
    re.compile(r"\b(?:HD|FHD|UHD|4K|HDRip|WEB-?DL|WEBRip|BDRip|DVDRip|x264|x265|HEVC)\b",
               re.IGNORECASE),
]
_LABEL = re.compile(r"^(?:kino\s+nomi|film\s+nomi|nomi|nom|name|title|название)\s*[:\-–—]\s*",
                    re.IGNORECASE)


def clean_title(text: str, from_file: bool = False) -> str:
    """'🎬 Nomi: Avatar (2009)' -> 'Avatar (2009)'; 'boylik_480p (uzmedia.net)' -> 'boylik'."""
    if from_file:
        text = re.sub(r"\.\w{2,4}$", "", text)              # .mp4
        text = text.replace("_", " ")
    for rx in _JUNK:
        text = rx.sub(" ", text)
    if from_file:
        text = text.replace(".", " ")                       # Avatar.2.2022 -> Avatar 2 2022
    text = re.sub(r"^[\W_]+", "", text)                      # boshidagi emoji va belgilar
    text = _LABEL.sub("", text)
    text = re.sub(r"\(\s*\)|\[\s*\]", " ", text)             # bo'sh qavslar
    text = re.sub(r"\s{2,}", " ", text).strip(" -–—|•:")
    return text[:1].upper() + text[1:] if from_file else text


def _is_storage(message: Message) -> bool:
    return runtime.config is not None and message.chat.id == runtime.config.storage_channel_id


def extract_media(m: Message) -> tuple[str | None, str | None, str]:
    """(turi, file_id, fayl nomi). Animation'da document ham bo'ladi, shuning uchun avval tekshiriladi."""
    if m.video:
        return "video", m.video.file_id, m.video.file_name or ""
    if m.animation:
        return "animation", m.animation.file_id, m.animation.file_name or ""
    if m.document:
        return "document", m.document.file_id, m.document.file_name or ""
    if m.photo:
        return "photo", m.photo[-1].file_id, ""
    return None, None, ""


def split_caption(m: Message, strip_serial: bool) -> tuple[str, str]:
    """(nom, HTML izoh). Nom — izohning birinchi bo'sh bo'lmagan qatori."""
    plain = m.caption or ""
    caption_html = m.html_text if m.caption else ""
    if strip_serial:
        plain = SERIAL_TAG.sub("", plain, count=1)
        caption_html = SERIAL_TAG.sub("", caption_html, count=1).strip()
    title = next((t for t in (clean_title(line) for line in plain.splitlines()) if t), "")
    return title[:200], caption_html


async def _backup(bot: Bot, m: Message) -> None:
    backup = runtime.config.backup_channel_id
    if not backup:
        return
    try:
        await bot.copy_message(backup, m.chat.id, m.message_id)
    except TelegramAPIError as e:
        log.warning("Zaxira kanalga nusxa olinmadi: %s", e)


@router.channel_post(_is_storage)
async def on_storage_post(message: Message, bot: Bot) -> None:
    ftype, file_id, file_name = extract_media(message)
    if not ftype:
        return  # oddiy matnli postlar e'tiborsiz qoldiriladi
    is_serial_post = bool(message.caption and SERIAL_TAG.search(message.caption))

    async with _lock:
        # 1) Serial qismi: serial postiga yoki uning qismiga reply
        reply = message.reply_to_message
        if reply and not is_serial_post:
            parent = await db.get_content_by_msg(reply.message_id)
            if not parent:
                ep = await db.get_episode_by_msg(reply.message_id)
                parent = await db.get_content(ep["content_id"]) if ep else None
            if parent and parent["kind"] == "serial":
                if ftype not in FILE_TYPES:
                    await message.reply("⚠️ Qism sifatida video yoki fayl yuboring.")
                    return
                _, caption_html = split_caption(message, strip_serial=False)
                num = await db.add_episode(
                    parent["id"], file_id, ftype, caption_html, message.message_id
                )
                await message.reply(
                    f"✅ <b>{html.escape(parent['title'])}</b> → <b>{num}-qism</b> qo'shildi\n"
                    f"📺 Kod: <code>{parent['code']}</code>"
                )
                await _backup(bot, message)
                return

        # 2) Yangi serial
        if is_serial_post:
            title, caption_html = split_caption(message, strip_serial=True)
            content = await db.create_content(
                "serial", title or "Nomsiz serial", caption_html,
                file_id, ftype, message.message_id,
            )
            await message.reply(
                f"✅ Serial yaratildi: <b>{html.escape(content['title'])}</b>\n"
                f"📺 Kod: <code>{content['code']}</code>\n"
                f"🔗 {runtime.deep_link(content['code'])}\n\n"
                "Qismlarni qo'shish uchun <b>shu postga reply qilib</b> video yuboring "
                "(1-qismdan boshlab, tartib bilan)."
            )
            await _backup(bot, message)
            return

        # 3) Oddiy kino
        if ftype not in FILE_TYPES:
            return  # rasm (serial bo'lmasa) kino emas
        title, caption_html = split_caption(message, strip_serial=False)
        title = title or clean_title(file_name, from_file=True) or "Nomsiz kino"
        content = await db.create_content(
            "movie", title, caption_html, file_id, ftype, message.message_id
        )
        await message.reply(
            f"✅ Kino saqlandi: <b>{html.escape(content['title'])}</b>\n"
            f"🎬 Kod: <code>{content['code']}</code>\n"
            f"🔗 {runtime.deep_link(content['code'])}"
        )
        await _backup(bot, message)


@router.edited_channel_post(_is_storage)
async def on_storage_edit(message: Message) -> None:
    content = await db.get_content_by_msg(message.message_id)
    if content:
        title, caption_html = split_caption(message, strip_serial=content["kind"] == "serial")
        await db.update_content_text(content["id"], title or content["title"], caption_html)
        return
    ep = await db.get_episode_by_msg(message.message_id)
    if ep:
        _, caption_html = split_caption(message, strip_serial=False)
        await db.set_episode_caption(ep["id"], caption_html)
