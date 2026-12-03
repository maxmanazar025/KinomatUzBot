"""Admin panel uchun umumiy narsalar: filtrlar, holatlar, bosh menyu."""
from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Filter
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    TelegramObject,
)

from ... import runtime


class IsAdmin(Filter):
    async def __call__(self, event: TelegramObject, is_admin: bool = False) -> bool:
        return is_admin


class IsSuper(Filter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and runtime.is_super(user.id))


class ContentSG(StatesGroup):
    find_code = State()
    title = State()
    caption = State()


class PromoSG(StatesGroup):
    media = State()
    text = State()
    confirm = State()


class ChannelSG(StatesGroup):
    chat = State()
    link = State()
    strict = State()
    target = State()
    days = State()
    edit_target = State()
    edit_days = State()
    edit_link = State()


class BroadcastSG(StatesGroup):
    message = State()
    confirm = State()


class SettingSG(StatesGroup):
    value = State()


class UserSG(StatesGroup):
    find = State()
    credits = State()


class AdminSG(StatesGroup):
    add = State()


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def kb(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows])


BACK_HOME = btn("🏠 Bosh menyu", "a:home")
CANCEL = btn("❌ Bekor qilish", "a:cancel")
CANCEL_KB = kb([CANCEL])


def home_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [btn("📊 Statistika", "a:stats"), btn("🎬 Kinolar", "a:cont:0")],
        [btn("📢 Homiy kanallar", "a:ch"), btn("✉️ Xabar yuborish", "a:bc")],
        [btn("⚙️ Sozlamalar", "a:set"), btn("🚫 Foydalanuvchilar", "a:usr")],
    ]
    last = [btn("📜 Jurnal", "a:log")]
    if runtime.is_super(user_id):
        last.insert(0, btn("👥 Adminlar", "a:adm"))
    rows.append(last)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def home_text(user_id: int) -> str:
    role = "👑 Bosh admin" if runtime.is_super(user_id) else "🛡 Admin"
    return f"⚙️ <b>Admin panel</b>\n{role}\n\nBo'limni tanlang:"


async def show(target: CallbackQuery | Message, text: str, markup=None) -> None:
    """Callback bo'lsa xabarni tahrirlaydi, bo'lmasa yangi xabar yuboradi."""
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
        await target.message.answer(text, reply_markup=markup)
        return
    await target.answer(text, reply_markup=markup)


def parse_int(text: str | None, allow_negative: bool = False) -> int | None:
    if not text:
        return None
    t = text.strip()
    neg = allow_negative and t.startswith("-")
    digits = t[1:] if neg else t
    if not digits.isdigit() or len(digits) > 9:
        return None
    return -int(digits) if neg else int(digits)
