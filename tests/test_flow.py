"""Kredit / obuna / referal mantig'ini Telegram'siz tekshirish.

Ishga tushirish:  python tests/test_flow.py
"""
import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram.enums import ChatMemberStatus  # noqa: E402

from bot import runtime  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.db import db  # noqa: E402
from tests._dbtarget import connect_test_db  # noqa: E402
from bot.services import access  # noqa: E402

A, B, C = 1001, 1002, 1003          # foydalanuvchilar
CH1, CH2, CH3 = -101, -102, -103    # homiy kanallar


class FakeBot:
    def __init__(self):
        self.members: set[tuple[int, int]] = set()
        self.sent: list[tuple[str, int, str]] = []

    async def get_chat_member(self, chat_id, user_id):
        ok = (chat_id, user_id) in self.members
        return SimpleNamespace(status=ChatMemberStatus.MEMBER if ok else ChatMemberStatus.LEFT)

    def _rec(kind):
        async def f(self, chat_id, *args, **kw):
            text = kw.get("caption") or (args[0] if args and kind == "message" else "")
            self.sent.append((kind, chat_id, str(text)))
            return SimpleNamespace(message_id=len(self.sent))
        return f

    send_message = _rec("message")
    send_video = _rec("video")
    send_document = _rec("document")
    send_animation = _rec("animation")
    send_photo = _rec("photo")

    def last(self, user_id):
        return next((s for s in reversed(self.sent) if s[1] == user_id), None)

    def videos(self, user_id):
        return sum(1 for s in self.sent if s[1] == user_id and s[0] == "video")


def check(cond, name):
    print(("  ✅ " if cond else "  ❌ ") + name)
    if not cond:
        raise SystemExit(1)


async def credits(uid):
    return (await db.get_user(uid))["credits"]


async def main():
    runtime.config = Config("x", 999, -1, None, ":memory:")
    runtime.bot_username = "test_bot"
    print("Baza:", await connect_test_db())
    await db.set_setting("credit_mode", "1")   # 1–14: to'liq kredit tizimi
    bot = FakeBot()

    m1 = await db.create_content("movie", "O'tkan kunlar", "<b>O'tkan kunlar</b>", "f1", "video", 1)
    m2 = await db.create_content("movie", "Avatar", "Avatar", "f2", "video", 2)
    m3 = await db.create_content("movie", "Titanik", "Titanik", "f3", "video", 3)
    s1 = await db.create_content("serial", "Kurtlar vodiysi", "Kurtlar", "p", "photo", 4)
    for i in range(3):
        await db.add_episode(s1["id"], f"e{i}", "video", "", 10 + i)

    print("1. Kodlar avtomatik")
    check((m1["code"], m2["code"], s1["code"]) == (101, 102, 104), "kodlar 101, 102, 104")

    print("2. Yangi foydalanuvchi: 1 bepul kino")
    await db.upsert_user(A, "Ali", None)
    check(await credits(A) == 1, "yangi foydalanuvchida 1 kredit")
    await access.open_content(bot, A, m1)
    check(bot.videos(A) == 1 and await credits(A) == 0, "kino keldi, kredit 0")

    print("3. Kredit tugadi, homiy kanal yo'q: referal taklifi")
    await access.open_content(bot, A, m2)
    check("do'stlaringizni taklif" in bot.last(A)[2], "referal xabari ko'rsatildi")

    print("4. Kanal qo'shildi: obuna so'raladi")
    await db.add_channel(CH1, "Kanal 1", "https://t.me/+a", True, None, None)    # qat'iy
    await db.add_channel(CH2, "Kanal 2", "https://t.me/+b", False, None, None)   # oddiy
    await access.open_content(bot, A, m2)
    check("obuna bo'ling" in bot.last(A)[2], "obuna xabari ko'rsatildi")
    status, _, _ = await access.claim_subscription(bot, A)
    check(status == "not_joined", "obuna bo'lmasdan Tekshirish -> rad")
    bot.members.add((CH1, A))
    status, added, cr = await access.claim_subscription(bot, A)
    check(status == "ok" and added == 2 and cr == 2, "obunadan keyin +2 kredit")
    status, added, _ = await access.claim_subscription(bot, A)
    check(added == 0, "ikki marta bosish qo'shimcha kredit bermaydi")
    await access.open_content(bot, A, m2)
    check(bot.videos(A) == 2 and await credits(A) == 1, "kino keldi, kredit 1")

    print("5. Ochilgan kino qayta bepul")
    await access.open_content(bot, A, m1)
    check(bot.videos(A) == 3 and await credits(A) == 1, "kredit yechilmadi")

    print("6. Qat'iy kanaldan chiqish -> blok")
    bot.members.discard((CH1, A))
    await access.open_content(bot, A, m1)
    check("chiqib ketgansiz" in bot.last(A)[2] and bot.videos(A) == 3, "kino berilmadi")
    bot.members.add((CH1, A))
    await access.open_content(bot, A, m1)
    check(bot.videos(A) == 4 and await credits(A) == 1, "qayta obunadan keyin beriladi, yangi kredit yo'q")

    print("7. Serial = 2 kredit, barcha qismlar")
    await access.open_content(bot, A, s1, 1)
    check("obuna bo'ling" in bot.last(A)[2], "1 kredit yetmaydi -> Kanal 2 so'raldi")
    bot.members.add((CH2, A))
    await access.claim_subscription(bot, A)
    check(await credits(A) == 3, "+2 -> 3 kredit")
    await access.open_content(bot, A, s1, 1)
    check(await credits(A) == 1, "serial ochildi, -2 kredit")
    await access.open_content(bot, A, s1, 2)
    await access.open_content(bot, A, s1, 3)
    check(await credits(A) == 1 and bot.videos(A) == 7, "2- va 3-qism bepul")

    print("8. Oddiy kanaldan chiqish -> blok yo'q")
    bot.members.discard((CH2, A))
    await access.open_content(bot, A, m2)
    check(bot.videos(A) == 8, "kino berildi")

    print("9. Aldovdan himoya: chiqib qayta kirish kredit bermaydi")
    bot.members.add((CH2, A))
    status, added, _ = await access.claim_subscription(bot, A)
    check(status == "none" and added == 0, "kanal qayta kredit bermaydi")

    print("10. Referal: +1 bonus, obunadan keyin +3")
    await db.upsert_user(B, "Bek", None)
    await db.set_referrer(B, A, await db.get_int("referral_bonus"))
    check(await credits(B) == 2, "do'st 1 + 1 bonus = 2 kredit")
    before = await credits(A)
    await access.open_content(bot, B, m1)
    check(await credits(A) == before, "faqat kino ko'rish referalni tasdiqlamaydi")
    bot.members.add((CH1, B))
    await access.claim_subscription(bot, B)
    check(await credits(A) == before + 3, "taklif qilganga +3")
    check("Do'stingiz" in bot.last(A)[2], "taklif qilganga xabar bordi")
    await access.claim_subscription(bot, B)
    check(await credits(A) == before + 3, "referal ikki marta hisoblanmaydi")

    print("11. Maqsadga yetgan kanal o'chadi va tekshirilmaydi")
    await db.add_channel(CH3, "Kanal 3", "https://t.me/+c", True, 1, None)
    await db.upsert_user(C, "Cho'lpon", None)
    await db.add_credits(C, -1)
    bot.members.update({(CH1, C), (CH3, C)})
    await access.claim_subscription(bot, C)   # CH1 uchun
    await db.add_credits(C, -2)
    await access.claim_subscription(bot, C)   # CH2? a'zo emas -> not_joined
    ch3 = await db.get_channel_by_chat(CH3)
    await db.reward_channel(C, ch3["id"])
    await access.notify_finished_channels(bot)
    check(not (await db.get_channel(ch3["id"]))["live"], "1/1 -> kanal o'chdi")
    check("maqsadga yetdi" in bot.last(999)[2], "bosh adminga xabar")
    bot.members.discard((CH3, C))
    check(not any(c["chat_id"] == CH3 for c in await access.strict_missing(bot, C)),
          "o'chgan qat'iy kanal endi tekshirilmaydi")

    print("12. Nom bo'yicha qidiruv")
    r = await db.search_contents("otkan")
    check(r and r[0]["code"] == 101, "«otkan» -> O'tkan kunlar")
    r = await db.search_contents("O‘TKAN kun")
    check(r and r[0]["code"] == 101, "boshqa apostrof va katta harf")

    print("13. Admin bepul rejimi")
    await db.upsert_user(999, "Boss", None)
    before = bot.videos(999)
    for m in (m1, m2, m3):
        await access.open_content(bot, 999, m)
    check(bot.videos(999) == before + 3 and await credits(999) == 1, "admin kreditsiz 3 kino oldi")
    await db.set_admin_free(999, False)
    await access.open_content(bot, 999, m1)
    check(await credits(999) == 0, "rejim o'chsa kredit yechiladi")
    await access.open_content(bot, 999, m2)
    check(bot.videos(999) == before + 4, "kredit tugasa oddiy foydalanuvchidek to'xtaydi")
    await db.set_admin_free(999, True)

    print("14. Nomni tozalash")
    from bot.handlers.storage import clean_title
    check(clean_title("boylik mojarosi 480p (uzmedia.net).mp4", from_file=True) == "Boylik mojarosi",
          "fayl nomidan sayt va sifat olib tashlandi")
    check(clean_title("Avatar_2_720p_@asilmedia.mkv", from_file=True) == "Avatar 2", "@kanal olib tashlandi")
    check(clean_title("🎬 Nomi: Boylik mojarosi (2017)") == "Boylik mojarosi (2017)", "«🎬 Nomi:» prefiksi")
    check(clean_title("O'tkan kunlar") == "O'tkan kunlar", "oddiy nom o'zgarmaydi")

    print("15. Kreditsiz rejim: 1-kino bepul, keyin har kino = 1 yangi kanal")
    await db.set_setting("credit_mode", "0")
    ch3 = await db.get_channel_by_chat(CH3)
    D = 1004
    await db.upsert_user(D, "Dilshod", None)
    await access.open_content(bot, D, m1)
    check(bot.videos(D) == 1, "1-kino bepul")
    await access.open_content(bot, D, m2)
    msg = bot.last(D)[2]
    check("obuna bo'ling" in msg and "kredit" not in msg, "2-kino: obuna so'raldi, «kredit» so'zi yo'q")
    bot.members.add((CH1, D))
    status, added, _ = await access.claim_subscription(bot, D)
    check(status == "ok" and added == 1, "1 kanal = 1 kino")
    await access.open_content(bot, D, m2)
    check(bot.videos(D) == 2 and await credits(D) == 0, "2-kino keldi")
    await access.open_content(bot, D, s1, 1)
    check("serial" in bot.last(D)[2] and "kredit" not in bot.last(D)[2], "serial ham 1 kanal so'radi")
    bot.members.add((CH2, D))
    await access.claim_subscription(bot, D)
    await access.open_content(bot, D, s1, 1)
    await access.open_content(bot, D, s1, 2)
    check(bot.videos(D) == 4 and await credits(D) == 0, "serial ochildi, barcha qismlar")
    sent_before = len(bot.sent)
    await access.open_content(bot, D, m3)
    check(bot.videos(D) == 5, "kanallar tugadi -> keyingi kino bepul")
    check(not any("kredit" in s[2] for s in bot.sent[sent_before:]), "hech qayerda «kredit» yozilmadi")
    bot.members.discard((CH1, D))
    await access.open_content(bot, D, m1)
    check("chiqib ketgansiz" in bot.last(D)[2] and bot.videos(D) == 5, "qat'iy kanal hali ham ishlaydi")
    bot.members.add((CH1, D))
    assert ch3  # o'chgan kanal so'ralmadi (yuqorida bepul berildi)

    print("16. Kodni o'zgartirish")
    await db.set_content_code(m3["id"], 777)
    check(await db.get_content_by_code(103) is None, "eski kod 103 endi ishlamaydi")
    check((await db.get_content_by_code(777))["id"] == m3["id"], "yangi kod 777 ishlaydi")
    m5 = await db.create_content("movie", "Yangi", "Yangi", "f5", "video", 99)
    check(m5["code"] == 105, "keyingi avtomatik kod 105 (778 emas)")
    await db.set_content_code(m5["id"], 103)
    check((await db.get_content_by_code(103))["id"] == m5["id"], "bo'shagan 103 boshqa kinoga berildi")

    print("\nHammasi o'tdi ✅")
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
