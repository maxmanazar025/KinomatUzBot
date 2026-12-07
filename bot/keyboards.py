"""Foydalanuvchi tugmalari."""
from urllib.parse import quote

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from . import texts
from .runtime import deep_link

EPISODES_PER_PAGE = 20


def main_menu(credit_mode: bool = True) -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.button(text=texts.BTN_SEARCH)
    if credit_mode:
        kb.button(text=texts.BTN_BALANCE)
        kb.button(text=texts.BTN_INVITE)
    kb.button(text=texts.BTN_HELP)
    kb.adjust(2, 2)
    return kb.as_markup(resize_keyboard=True, input_field_placeholder="Kino kodi yoki nomi...")


def share_url(user_id: int) -> str:
    link = deep_link(f"ref_{user_id}")
    return f"https://t.me/share/url?url={quote(link)}&text={quote(texts.SHARE_TEXT)}"


def invite_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Do'stlarga ulashish", url=share_url(user_id))],
    ])


def channels_kb(channels: list[dict], check_cb: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, ch in enumerate(channels, 1):
        label = ch["title"] or f"{i}-kanal"
        kb.row(InlineKeyboardButton(text=f"📢 {label}", url=ch["invite_link"]))
    kb.row(InlineKeyboardButton(text="✅ Tekshirish", callback_data=check_cb))
    return kb.as_markup()


def search_results_kb(items: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for it in items:
        icon = "📺" if it["kind"] == "serial" else "🎬"
        kb.row(InlineKeyboardButton(
            text=f"{icon} {it['title'][:40] or 'Nomsiz'} · {it['code']}",
            callback_data=f"open:{it['code']}",
        ))
    return kb.as_markup()


def serial_kb(content_id: int, nums: list[int], page: int) -> InlineKeyboardMarkup:
    pages = max(1, (len(nums) + EPISODES_PER_PAGE - 1) // EPISODES_PER_PAGE)
    page = min(max(0, page), pages - 1)
    chunk = nums[page * EPISODES_PER_PAGE:(page + 1) * EPISODES_PER_PAGE]
    kb = InlineKeyboardBuilder()
    for n in chunk:
        kb.button(text=str(n), callback_data=f"ep:{content_id}:{n}")
    kb.adjust(5)
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="◀️", callback_data=f"eppg:{content_id}:{page - 1}"))
        nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="noop"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton(text="▶️", callback_data=f"eppg:{content_id}:{page + 1}"))
        kb.row(*nav)
    return kb.as_markup()


def episode_kb(content_id: int, num: int, has_next: bool) -> InlineKeyboardMarkup:
    row = []
    if has_next:
        row.append(InlineKeyboardButton(
            text=f"▶️ Keyingi qism ({num + 1})", callback_data=f"ep:{content_id}:{num + 1}"))
    row.append(InlineKeyboardButton(
        text="📋 Qismlar", callback_data=f"eplist:{content_id}:{(num - 1) // EPISODES_PER_PAGE}"))
    return InlineKeyboardMarkup(inline_keyboard=[row])
