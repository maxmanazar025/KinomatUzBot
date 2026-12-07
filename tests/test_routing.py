"""Handlerlar to'g'ri ulanganini soxta Telegram yangilanishlari bilan tekshirish (internetsiz).

Ishga tushirish:  python tests/test_routing.py
"""
import asyncio
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot, Dispatcher  # noqa: E402
from aiogram.client.default import DefaultBotProperties  # noqa: E402
from aiogram.fsm.storage.memory import MemoryStorage  # noqa: E402
from aiogram.methods import TelegramMethod  # noqa: E402
from aiogram.types import Chat, Message, Update, User  # noqa: E402

from bot import runtime  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.db import db  # noqa: E402
from tests._dbtarget import connect_test_db  # noqa: E402
from bot.handlers import admin, channel_events, storage, user  # noqa: E402
from bot.middlewares import ThrottleMiddleware, UserMiddleware  # noqa: E402

SUPER, USER, STORE = 900000001, 5555, -100777
NOW = dt.datetime.now()


class FakeBot(Bot):
    calls: list

    async def __call__(self, method: TelegramMethod, request_timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name.startswith(("Send", "Copy", "Edit")) and name != "CopyMessage":
            chat_id = getattr(method, "chat_id", None) or 0
            return Message(message_id=len(self.calls), date=NOW,
                           chat=Chat(id=int(chat_id), type="private"),
                           text=getattr(method, "text", None))
        if name == "CopyMessage":
            from aiogram.types import MessageId
            return MessageId(message_id=1)
        return True

    def texts(self):
        return " | ".join(str(getattr(m, "text", None) or getattr(m, "caption", None) or "")
                          for m in self.calls)


def private_msg(uid, text, mid):
    u = User(id=uid, is_bot=False, first_name="Test")
    return Update(update_id=mid, message=Message(
        message_id=mid, date=NOW, chat=Chat(id=uid, type="private"), from_user=u, text=text))


def check(cond, name, bot=None):
    print(("  ✅ " if cond else "  ❌ ") + name)
    if not cond:
        if bot:
            print("     ->", bot.texts()[:600])
        raise SystemExit(1)


async def main():
    runtime.config = Config("1:x", SUPER, STORE, None, ":memory:")
    runtime.bot_username = "test_bot"
    print("Baza:", await connect_test_db())
    await db.set_setting("credit_mode", "1")
    bot = FakeBot("123:abc", default=DefaultBotProperties(parse_mode="HTML"))
    bot.calls = []
    dp = Dispatcher(storage=MemoryStorage())
    for obs in (dp.message, dp.callback_query):
        obs.outer_middleware(UserMiddleware())
        obs.outer_middleware(ThrottleMiddleware(min_interval=0))
    dp.include_routers(storage.router, channel_events.router, admin.build_router(), user.router)

    n = iter(range(1, 10_000))

    async def feed(update):
        bot.calls.clear()
        await dp.feed_update(bot, update)

    print("1. Ombor kanalga video -> kino saqlanadi va kod beriladi")
    from aiogram.types import Video
    post = Message(message_id=50, date=NOW, chat=Chat(id=STORE, type="channel"),
                   caption="Avatar 2\nJanr: fantastika",
                   video=Video(file_id="VID", file_unique_id="u", width=1, height=1, duration=1))
    await feed(Update(update_id=next(n), channel_post=post))
    c = await db.get_content_by_code(101)
    check(c and c["title"] == "Avatar 2" and c["file_id"] == "VID", "kino 101 bazada")
    check("Kod: <code>101</code>" in bot.texts(), "kanalga kod reply qilindi", bot)

    print("2. #serial va reply orqali qism")
    from aiogram.types import PhotoSize
    sp = Message(message_id=60, date=NOW, chat=Chat(id=STORE, type="channel"),
                 caption="#serial Kurtlar vodiysi",
                 photo=[PhotoSize(file_id="PH", file_unique_id="p", width=1, height=1)])
    await feed(Update(update_id=next(n), channel_post=sp))
    ep = Message(message_id=61, date=NOW, chat=Chat(id=STORE, type="channel"),
                 reply_to_message=sp,
                 video=Video(file_id="EP1", file_unique_id="e", width=1, height=1, duration=1))
    await feed(Update(update_id=next(n), channel_post=ep))
    s = await db.get_content_by_code(102)
    check(s and s["kind"] == "serial" and s["title"] == "Kurtlar vodiysi", "serial 102 yaratildi")
    check(await db.episode_nums(s["id"]) == [1], "1-qism qo'shildi", bot)

    print("3. Foydalanuvchi: /start, kod, qidiruv")
    await feed(private_msg(USER, "/start", next(n)))
    check("Assalomu alaykum" in bot.texts(), "salomlashish", bot)
    await feed(private_msg(USER, "101", next(n)))
    check(any(type(m).__name__ == "SendVideo" for m in bot.calls), "kod -> video yuborildi", bot)
    sv = next(m for m in bot.calls if type(m).__name__ == "SendVideo")
    check(sv.protect_content is True, "protect_content yoqilgan")
    await feed(private_msg(USER, "kurtlar", next(n)))
    check("topildi" in bot.texts(), "nom bo'yicha qidiruv", bot)
    await feed(private_msg(USER, "102", next(n)))
    check(any(type(m).__name__ == "SendPhoto" for m in bot.calls), "serial posteri va qismlar", bot)
    await feed(private_msg(USER, "/admin", next(n)))
    check("Admin panel" not in bot.texts(), "oddiy foydalanuvchiga admin panel yo'q")

    print("4. Referal havolasi")
    await feed(private_msg(7777, "/start ref_5555", next(n)))
    u = await db.get_user(7777)
    check(u["referred_by"] == USER and u["credits"] == 2, "do'st 2 kredit, pending")

    print("5. Bosh admin paneli")
    await feed(private_msg(SUPER, "/admin", next(n)))
    check("Bosh admin" in bot.texts(), "/admin ochildi", bot)
    markup = bot.calls[-1].reply_markup
    labels = [b.text for row in markup.inline_keyboard for b in row]
    check("👥 Adminlar" in labels, "Adminlar bo'limi bosh adminga ko'rinadi")

    from aiogram.types import CallbackQuery

    async def press(uid, data):
        msg = Message(message_id=1, date=NOW, chat=Chat(id=uid, type="private"), text="x")
        await feed(Update(update_id=next(n), callback_query=CallbackQuery(
            id=str(next(n)), from_user=User(id=uid, is_bot=False, first_name="A"),
            chat_instance="c", data=data, message=msg)))

    await press(SUPER, "a:stats")
    check("Statistika" in bot.texts(), "statistika", bot)
    await press(SUPER, "a:set")
    check("Sozlamalar" in bot.texts(), "sozlamalar", bot)
    await press(SUPER, "as:serial_price")
    await feed(private_msg(SUPER, "3", next(n)))
    check(await db.get_int("serial_price") == 3, "sozlama o'zgardi (serial narxi 3)", bot)
    await db.set_setting("serial_price", "2")

    print("6. Admin qo'shish")
    await press(SUPER, "aa:add")
    await feed(private_msg(SUPER, str(USER), next(n)))
    check(await db.is_admin(USER), "5555 admin bo'ldi", bot)
    await feed(private_msg(USER, "/admin", next(n)))
    check("🛡 Admin" in bot.texts(), "yangi admin panelni ochdi", bot)
    labels = [b.text for row in bot.calls[-1].reply_markup.inline_keyboard for b in row]
    check("👥 Adminlar" not in labels, "oddiy admin admin qo'sha olmaydi")
    await press(USER, "aa:add")
    check(not bot.calls or "ID" not in bot.texts(), "aa:add oddiy adminga ishlamaydi")

    print("6b. 10 xonali ID: topish va kredit berish")
    BIG = 9876543210
    await feed(private_msg(BIG, "/start", next(n)))
    await press(SUPER, "a:usr")
    await feed(private_msg(SUPER, str(BIG), next(n)))
    check(f"<code>{BIG}</code>" in bot.texts(), "10 xonali foydalanuvchi topildi", bot)
    await press(SUPER, f"au:cr:{BIG}")
    await feed(private_msg(SUPER, "5", next(n)))
    check((await db.get_user(BIG))["credits"] == 6, "unga +5 kredit berildi", bot)

    print("7. Kinolar ro'yxati va kartochka")
    await press(SUPER, "a:cont:0")
    check("Kinolar va seriallar" in bot.texts(), "ro'yxat", bot)
    await press(SUPER, f"ac:v:{c['id']}")
    check("Avatar 2" in bot.texts(), "kartochka", bot)
    await press(SUPER, f"ac:h:{c['id']}")
    check((await db.get_content(c["id"]))["is_hidden"] == 1, "yashirildi")

    print("8. Kodni o'zgartirish (admin panel)")
    await press(SUPER, f"ac:code:{c['id']}")
    await feed(private_msg(SUPER, "102", next(n)))
    check("band" in bot.texts(), "band kod (102 — serial) rad etildi", bot)
    await feed(private_msg(SUPER, "777", next(n)))
    check((await db.get_content(c["id"]))["code"] == 777, "kod 101 → 777", bot)

    print("9. Kreditsiz rejim: menyu va matnlar")
    await press(SUPER, "a:set")
    await press(SUPER, "as:credit_mode")
    check(not await db.credit_mode(), "sozlamadan kredit tizimi o'chirildi", bot)
    await feed(private_msg(4444, "/start", next(n)))
    labels = [b.text for row in bot.calls[-1].reply_markup.keyboard for b in row]
    check("💰 Balansim" not in labels and "kredit" not in bot.texts(), "menyuda balans yo'q", bot)

    print("\nHammasi o'tdi ✅")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
