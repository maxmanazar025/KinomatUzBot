# 🎰 Kinomat — [@KinomatUzBot](https://t.me/KinomatUzBot)

*Kodni tashla — kinoni ol!*

Foydalanuvchi kino kodini yuboradi va bot kinoni darhol jo'natadi. Kinolar yopiq ombor kanaldan olinadi. Kirish kredit tizimi bilan boshqariladi: homiy kanallarga majburiy obuna va do'st taklif qilish orqali kredit yig'iladi.

**Texnologiyalar:** Python 3.11+, aiogram 3, SQLite (aiosqlite).

---

## 1. Tayyorgarlik (bir marta)

1. **Bot yaratish.** @BotFather → `/newbot` → **tokenni** saqlab qo'ying.
2. **Ombor kanal.** Yangi **yopiq kanal** oching (masalan, «Kino ombor») va botni unga **admin** qilib qo'shing.
3. **Zaxira kanal** (ixtiyoriy, lekin tavsiya qilinadi). Yana bitta yopiq kanal oching va botni u yerga ham admin qiling.
4. **Reklama kanali.** Ochiq kanalingizga botni «post joylash» huquqi bilan admin qiling.
5. **Kanal ID sini bilish.** Botni ishga tushiring (3-bo'lim), kanaldan istalgan postni botga **forward** qiling. Bot kanal ID sini yozib beradi (bu faqat admin uchun ishlaydi).

## 2. Sozlash

`.env.example` faylidan nusxa olib, `.env` deb nomlang va to'ldiring:

```
BOT_TOKEN=...                       # BotFather bergan token
SUPER_ADMIN_ID=123456789            # bosh admin (sizning Telegram ID ingiz)
STORAGE_CHANNEL_ID=-100...          # ombor kanal
BACKUP_CHANNEL_ID=-100...           # zaxira kanal (bo'sh qoldirish mumkin)
DB_PATH=data/bot.db
```

> Birinchi marta ishga tushirishda `STORAGE_CHANNEL_ID` ni hali bilmasangiz, vaqtincha `-1` yozing. Ishga tushirib, ombor kanaldan postni botga forward qiling, chiqqan ID ni `.env` ga yozing va botni qayta ishga tushiring.

## 3. Ishga tushirish

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m bot
```

Linux serverda: `.venv/bin/python -m bot`. 24/7 ishlashi uchun `systemd` yoki `pm2` dan foydalaning (pastda namuna bor).

---

## 4. Kino qo'shish (ombor kanalda)

| Nima qilasiz | Natija |
|---|---|
| Video yoki fayl yuborasiz, izohning **birinchi qatori — kino nomi** | Bot kanalga «✅ Kod: 125» deb javob yozadi va havola beradi |
| Rasm (poster) yuborasiz, izoh `#serial Serial nomi` bilan boshlanadi | Serial yaratiladi va kod beriladi |
| Serial postiga (yoki uning istalgan qismiga) **reply qilib** video yuborasiz | Keyingi qism qo'shiladi (1, 2, 3…) |
| Post izohini tahrirlaysiz | Botdagi nom va izoh ham yangilanadi |

- Kinolarni **bittadan** yuboring (albom qilib emas).
- Bot `file_id` ni saqlaydi, shuning uchun 2 GB gacha bo'lgan kinolar ham yuboriladi.
- Bot qo'shilishidan **oldin** yuborilgan postlarni bot ko'rmaydi. Ularni qayta yuborish kerak.

## 5. Kirish qoidalari

Bot ikki rejimda ishlaydi. Rejim ⚙️ Sozlamalar → **🔁 Kredit tizimi** tugmasi bilan almashtiriladi.

### Kreditsiz rejim (standart)
Foydalanuvchi «kredit» so'zini ko'rmaydi, menyuda balans va referal tugmalari bo'lmaydi.
1. Birinchi kino bepul.
2. Keyingi har bir kino (yoki butun serial) uchun bot **bitta yangi** homiy kanalga obuna bo'lishni so'raydi.
3. Barcha homiy kanallarga obuna bo'lib bo'lgan foydalanuvchiga kinolar bepul beriladi, yangi kanal qo'shilguncha.
4. 🔒 qat'iy va 🔓 oddiy kanallar quyida yozilganidek ishlaydi.

### Kredit rejimi
Qiymatlarning hammasini ⚙️ Sozlamalardan o'zgartirish mumkin.

| Qoida | Standart |
|---|---|
| Yangi foydalanuvchi | 1 kredit |
| Kino | 1 kredit |
| Serial (barcha qismlar) | 2 kredit |
| Bir marta ochilgan kino yoki serial | keyin bepul |
| Homiy kanalga obuna | +2 kredit (har bir kanal bitta odamga faqat **1 marta** kredit beradi) |
| Do'st taklif qilish | taklif qilgan odamga +3, do'stga +1 bonus |

**Kredit tugaganda:**
1. Foydalanuvchi hali kredit olmagan homiy kanal bo'lsa, obuna so'raladi.
2. Bunday kanal qolmagan bo'lsa, do'st taklif qilish taklif etiladi.

**Do'st qachon hisobga olinadi?** Do'st botga yangi kirgan bo'lishi va **birinchi homiy kanalga obuna bo'lishi** kerak. Bu soxta akkauntlardan himoya qiladi. Agar botda umuman homiy kanal bo'lmasa, do'st birinchi kinoni olganda hisobga olinadi.

**Kanal turlari:**
- 🔒 **Qat'iy.** Foydalanuvchi kanaldan chiqib ketsa, qayta obuna bo'lmaguncha kino olmaydi. Qayta obuna yangi kredit bermaydi.
- 🔓 **Oddiy.** Chiqib ketsa ham kino beriladi.
- Kanal maqsadiga (masalan, 1000 obunachi) yetganda yoki muddati tugaganda u avtomatik o'chadi va bosh adminga xabar keladi.

**Yopiq homiy kanal.** Kanal qo'shayotganda «So'rov bilan qo'shiladigan havola»ni tanlasangiz, qo'shilish so'rovini yuborgan foydalanuvchi obuna bo'lgan deb hisoblanadi.

> ⚠️ Har bir homiy kanalda bot **admin** bo'lishi shart, aks holda obunani tekshirib bo'lmaydi. Bot tekshira olmasa, foydalanuvchini to'xtatmaydi va xatoni logga yozadi.

## 6. Admin panel: `/admin`

| Bo'lim | Imkoniyatlar |
|---|---|
| 📊 Statistika | Foydalanuvchilar (jami, bugun, faol), ko'rishlar, obunalar, referallar, TOP-10 kinolar |
| 🎬 Kinolar | Ro'yxat, kod bo'yicha topish, ko'rish, nom va izohni o'zgartirish, **🔢 kodni o'zgartirish** (eski kod o'chadi), yashirish, o'chirish, serialning oxirgi qismini o'chirish, **📣 reklama posti** |
| 📢 Homiy kanallar | Qo'shish (havolani avtomatik yaratish bilan), qat'iy yoki oddiy, maqsad 🎯, muddat ⏳, yoqish va o'chirish |
| ✉️ Xabar yuborish | Har qanday xabar, oldindan ko'rish, oxirida hisobot (yetkazildi, bloklangan) |
| ⚙️ Sozlamalar | Kredit qiymatlari, har bosqichdagi kanallar soni, reklama kanali |
| 🚫 Foydalanuvchilar | ID bo'yicha topish, kredit qo'shish yoki ayirish, bloklash |
| 👥 Adminlar | **Faqat bosh admin uchun:** admin qo'shish va olib tashlash |
| 📜 Jurnal | Adminlarning oxirgi harakatlari |

`/cancel` buyrug'i istalgan amalni bekor qiladi.

**Reklama posti:** 🎬 Kinolar → kinoni tanlang → 📣 Reklama posti → rasm yoki video yuboring → matnni kiriting → «Kanalga joylash». Post ostida «▶️ Kinoni ko'rish» tugmasi bo'ladi. Uni bosgan odamga bot kinoni darhol yuboradi.

## 7. Testlar

```powershell
.venv\Scripts\python tests\test_flow.py      # kredit, obuna, referal mantig'i
.venv\Scripts\python tests\test_routing.py   # handlerlar (soxta Telegram yangilanishlari bilan)
```

## 8. Serverda doimiy ishlatish (Linux, systemd)

`/etc/systemd/system/kinobot.service`:
```ini
[Unit]
Description=Kino bot
After=network.target

[Service]
WorkingDirectory=/opt/kino-bot
ExecStart=/opt/kino-bot/.venv/bin/python -m bot
Restart=always

[Install]
WantedBy=multi-user.target
```
Keyin: `sudo systemctl enable --now kinobot`

**Zaxira nusxa:** `data/bot.db` faylini muntazam nusxalab turing. Unda barcha kodlar, foydalanuvchilar va kreditlar saqlanadi.

## 9. Render'da bepul ishlatish (PostgreSQL bilan)

Render'ning bepul Web Service'i 15 daqiqa so'rov kelmasa uxlab qoladi va fayllarni saqlamaydi. Shuning uchun:
- **baza tashqi PostgreSQL'da** turadi (masalan, [Neon](https://neon.tech) bepul tarifi);
- bot `PORT` da kichik HTTP server ochadi va **har 5 daqiqada o'z manziliga so'rov yuborib** turadi (`RENDER_EXTERNAL_URL` ni Render o'zi beradi), shuning uchun uxlamaydi.

1. **Neon:** loyiha yarating va **Connection string** ni nusxalang (`postgresql://...?sslmode=require`).
2. **Eski ma'lumotlarni ko'chirish** (ixtiyoriy). Lokal `.env` ga `DATABASE_URL=...` yozib, kompyuterda bir marta ishga tushiring:
   ```powershell
   .venv\Scripts\python -m bot.migrate data\bot.db
   ```
3. **Render:** New → **Blueprint** → shu repo. `render.yaml` hamma narsani sozlaydi. So'ralganda `BOT_TOKEN`, `SUPER_ADMIN_ID`, `STORAGE_CHANNEL_ID`, `BACKUP_CHANNEL_ID` (bo'sh bo'lishi mumkin) va `DATABASE_URL` ni kiriting.
4. Deploy tugagach, **kompyuterdagi botni o'chiring**: bitta token bilan ikki nusxa bir vaqtda ishlay olmaydi.
5. Qo'shimcha kafolat uchun (ixtiyoriy) [UptimeRobot](https://uptimerobot.com) yoki [cron-job.org](https://cron-job.org) da `https://<servis>.onrender.com/health` manzilini har 5 daqiqada tekshiradigan monitor qo'shing.

Testlarni Postgres'da yurgizish: `TEST_DATABASE_URL=postgresql://...` (diqqat: u bazadagi barcha jadvallar o'chiriladi, faqat alohida test bazasi bering).

## Tuzilma

```
bot/
  __main__.py          ishga tushirish
  config.py            .env sozlamalari
  db.py                baza (jadvallar, so'rovlar)
  services/access.py   kredit, obuna, referal, yetkazish mantig'i
  handlers/
    user.py            foydalanuvchi: /start, kod, qidiruv, seriallar
    storage.py         ombor kanal: kino va serial qo'shish
    channel_events.py  qo'shilish so'rovlari va kanaldan chiqish
    admin/             admin panel bo'limlari
  middlewares.py       ro'yxatga olish, ban, anti-spam
  texts.py             foydalanuvchiga ko'rinadigan matnlar
  keyboards.py         tugmalar
tests/
```
