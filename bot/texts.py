"""Foydalanuvchiga ko'rinadigan matnlar (HTML)."""

BTN_SEARCH = "🔍 Kino qidirish"
BTN_BALANCE = "💰 Balansim"
BTN_INVITE = "👥 Do'st taklif qilish"
BTN_HELP = "ℹ️ Yordam"
MENU_BUTTONS = {BTN_SEARCH, BTN_BALANCE, BTN_INVITE, BTN_HELP}

WELCOME = (
    "🎬 <b>Assalomu alaykum, {name}!</b>\n\n"
    "Kino kodini yuboring — kinoni darhol olasiz.\n"
    "Kino nomini yozib qidirishingiz ham mumkin.\n\n"
    "🎟 Sizda <b>{credits}</b> kredit bor. <i>1 kredit = 1 kino</i>"
)
WELCOME_REF_BONUS = "\n🎁 Do'stingiz taklifi uchun <b>+{bonus}</b> bonus kredit oldingiz!"

ASK_QUERY = "🔍 Kino <b>kodini</b> (masalan: <code>125</code>) yoki <b>nomini</b> yuboring."
NOT_FOUND_CODE = "😕 <b>{code}</b> kodli kino topilmadi. Kodni tekshirib qayta yuboring."
NOT_FOUND_SEARCH = "😕 «{q}» bo'yicha hech narsa topilmadi. Boshqacha yozib ko'ring yoki kodni yuboring."
SEARCH_RESULTS = "🔍 «{q}» bo'yicha topildi:"

HELP = (
    "ℹ️ <b>Bot qanday ishlaydi?</b>\n\n"
    "1️⃣ Kino kodini yoki nomini yuboring.\n"
    "2️⃣ Har bir kino <b>{movie}</b> kredit, butun serial (barcha qismlari) <b>{serial}</b> kredit.\n"
    "3️⃣ Bir marta ochilgan kino yoki serial qayta ko'rish uchun bepul.\n"
    "4️⃣ Kredit tugasa — homiy kanalga obuna bo'lib <b>+{step}</b> kredit olasiz.\n"
    "5️⃣ Do'st taklif qilsangiz — har bir do'st uchun <b>+{reward}</b> kredit.\n\n"
    "🎟 Balansingizni «{balance}» tugmasi orqali ko'rasiz."
)

BALANCE = (
    "🎟 <b>Kreditlaringiz: {credits}</b>\n"
    "<i>1 kredit = 1 kino, serial = {serial} kredit</i>\n\n"
    "👥 Taklif qilgan do'stlaringiz: <b>{total}</b>\n"
    "✅ Tasdiqlangan: <b>{ok}</b> (+{earned} kredit)\n"
    "⏳ Kutilmoqda: <b>{wait}</b>"
)

INVITE = (
    "🎁 <b>Do'stingizni taklif qiling — ikkalangiz ham yutasiz!</b>\n\n"
    "👤 Siz: <b>+{reward}</b> kredit ({reward} ta kino)\n"
    "🤝 Do'stingiz: <b>+{bonus}</b> bonus kredit\n\n"
    "Do'stingiz botga kirib, birinchi homiy kanalga obuna bo'lgach, kredit sizga avtomatik qo'shiladi.\n\n"
    "🔗 Sizning havolangiz:\n<code>{link}</code>"
)
SHARE_TEXT = "🎬 Eng sara kinolar shu botda! Kodni yuborasan — kino darhol keladi. Kirib ko'r 👇"

NO_CREDITS_ALL_DONE = (
    "😔 <b>Kreditingiz tugadi.</b>\n"
    "<i>1 kredit = 1 kino 🎬</i>\n\n"
    "Hozircha barcha homiy kanallarga obuna bo'lgansiz 👏\n"
    "Yana kino ko'rish uchun do'stlaringizni taklif qiling:\n\n"
    "👥 Har bir do'st = <b>+{reward}</b> kredit ({reward} ta kino)\n"
    "🤝 Do'stingiz ham <b>+{bonus}</b> bonus kredit oladi\n\n"
    "🔗 Havolangiz:\n<code>{link}</code>"
)

SUBSCRIBE = (
    "🎟 Kreditingiz: <b>{credits}</b>, bu {what} uchun <b>{price}</b> kredit kerak.\n\n"
    "📢 Quyidagi {count} obuna bo'ling va <b>+{step}</b> kredit oling 🎁\n"
    "<i>1 kredit = 1 kino</i>\n\n"
    "Obuna bo'lgach «✅ Tekshirish» tugmasini bosing."
)
SUB_NOT_YET = "❌ Hali barcha kanallarga obuna bo'lmadingiz."
SUB_OK = "✅ Rahmat! <b>+{step}</b> kredit qo'shildi. Balans: <b>{credits}</b> 🎟"

STRICT = (
    "⚠️ Siz quyidagi kanaldan chiqib ketgansiz:\n\n{list}\n\n"
    "Kino olishni davom ettirish uchun qayta obuna bo'ling va «✅ Tekshirish»ni bosing."
)
STRICT_NOT_YET = "❌ Hali qayta obuna bo'lmadingiz."

REF_CONFIRMED = (
    "🎉 Do'stingiz <b>{name}</b> qo'shildi!\n"
    "<b>+{reward}</b> kredit hisobingizga tushdi. Balans: <b>{credits}</b> 🎟"
)

SERIAL_CARD_PRICE = "\n\n🎟 Narxi: <b>{price}</b> kredit — barcha qismlar uchun"
SERIAL_CARD_OPEN = "\n\n✅ Bu serial siz uchun ochiq"
SERIAL_CHOOSE = "\n👇 Qismni tanlang:"
SERIAL_EMPTY = "\n\n⏳ Qismlar hali yuklanmagan."
EPISODE_CAPTION = "📺 <b>{title}</b> — {num}-qism"
UNLOCKED_SPENT = "🎟 −{price} kredit. Qoldi: <b>{credits}</b>"

# ---------- kreditsiz rejim (sozlama credit_mode = 0): kredit so'zi ko'rinmaydi ----------
WELCOME_FREE = (
    "🎬 <b>Assalomu alaykum, {name}!</b>\n\n"
    "Kino kodini yuboring — kinoni darhol olasiz.\n"
    "Kino nomini yozib qidirishingiz ham mumkin."
)
HELP_FREE = (
    "ℹ️ <b>Bot qanday ishlaydi?</b>\n\n"
    "1️⃣ Kino kodini yoki nomini yuboring.\n"
    "2️⃣ Birinchi kino — bepul 🎁\n"
    "3️⃣ Keyingi kinolar uchun bot homiy kanalga obuna bo'lishni so'raydi.\n"
    "4️⃣ Bir marta ochilgan kino yoki serial qayta ko'rish uchun bepul."
)
SUBSCRIBE_FREE = (
    "🎬 Bu {what}ni ko'rish uchun quyidagi {count} obuna bo'ling 👇\n\n"
    "Obuna bo'lgach «✅ Tekshirish» tugmasini bosing."
)
SUB_OK_FREE = "✅ Rahmat! Obunangiz tasdiqlandi."

TOO_FAST ="⏳ Juda tez! Biroz kuting."
BANNED = "🚫 Siz botdan foydalana olmaysiz."
