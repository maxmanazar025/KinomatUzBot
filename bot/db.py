"""Baza bilan ishlash: SQLite (lokal, testlar) yoki PostgreSQL (server, DATABASE_URL).

SQL bir marta SQLite uslubida yoziladi. Postgres uchun kichik adapter tarjima qiladi:
`?` -> `$1`, `INSERT OR IGNORE` -> `ON CONFLICT DO NOTHING`, INTEGER -> BIGINT,
`datetime('now', ...)` esa Postgres'da yaratilgan shu nomli funksiya orqali ishlaydi.
Barcha vaqtlar UTC, 'YYYY-MM-DD HH:MM:SS' matn ko'rinishida.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import aiosqlite

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY,
    full_name    TEXT,
    username     TEXT,
    credits      INTEGER NOT NULL DEFAULT 0,
    referred_by  INTEGER,
    ref_status   TEXT,                       -- NULL | pending | confirmed
    is_banned    INTEGER NOT NULL DEFAULT 0,
    bot_blocked  INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    last_active  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_users_ref ON users(referred_by);

CREATE TABLE IF NOT EXISTS contents (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    code           INTEGER NOT NULL UNIQUE,
    kind           TEXT NOT NULL,            -- movie | serial
    title          TEXT NOT NULL DEFAULT '',
    title_norm     TEXT NOT NULL DEFAULT '',
    caption        TEXT NOT NULL DEFAULT '', -- HTML
    file_id        TEXT,                     -- kino fayli yoki serial posteri
    file_type      TEXT,                     -- video | document | animation | photo
    storage_msg_id INTEGER,
    is_hidden      INTEGER NOT NULL DEFAULT 0,
    views          INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_contents_msg ON contents(storage_msg_id);

CREATE TABLE IF NOT EXISTS episodes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id     INTEGER NOT NULL REFERENCES contents(id) ON DELETE CASCADE,
    num            INTEGER NOT NULL,
    file_id        TEXT NOT NULL,
    file_type      TEXT NOT NULL,
    caption        TEXT NOT NULL DEFAULT '',
    storage_msg_id INTEGER,
    UNIQUE(content_id, num)
);
CREATE INDEX IF NOT EXISTS ix_episodes_msg ON episodes(storage_msg_id);

CREATE TABLE IF NOT EXISTS unlocks (
    user_id    INTEGER NOT NULL,
    content_id INTEGER NOT NULL REFERENCES contents(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, content_id)
);

CREATE TABLE IF NOT EXISTS deliveries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    content_id INTEGER NOT NULL,
    episode    INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_deliveries_time ON deliveries(created_at);

CREATE TABLE IF NOT EXISTS channels (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id      INTEGER NOT NULL UNIQUE,
    title        TEXT NOT NULL DEFAULT '',
    invite_link  TEXT NOT NULL,
    is_strict    INTEGER NOT NULL DEFAULT 0,
    is_active    INTEGER NOT NULL DEFAULT 1,
    target       INTEGER,                    -- NULL = cheksiz
    expires_at   TEXT,                       -- NULL = muddatsiz
    joined_count INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Foydalanuvchi shu kanal uchun kredit olgan (har kanal faqat 1 marta)
CREATE TABLE IF NOT EXISTS user_channels (
    user_id    INTEGER NOT NULL,
    channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE IF NOT EXISTS join_requests (
    user_id    INTEGER NOT NULL,
    chat_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, chat_id)
);

CREATE TABLE IF NOT EXISTS admins (
    user_id    INTEGER PRIMARY KEY,
    added_by   INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id   INTEGER NOT NULL,
    action     TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# Admin paneldan o'zgartiriladigan sozlamalar: kalit -> (standart qiymat, tavsif)
DEFAULT_SETTINGS: dict[str, tuple[str, str]] = {
    # 0: kredit ko'rinmaydi — 1-kino bepul, keyin har kino uchun 1 ta yangi kanal,
    #    kanallar tugasa bepul. 1: to'liq kredit tizimi (narxlar, balans, referal).
    "credit_mode": ("0", "Kredit tizimi"),
    "start_credits": ("1", "Yangi foydalanuvchiga beriladigan kredit"),
    "movie_price": ("1", "Bitta kino narxi (kredit)"),
    "serial_price": ("2", "Butun serial narxi (kredit)"),
    "channels_per_step": ("1", "Har bosqichda nechta kanalga obuna so'raladi"),
    "credits_per_step": ("2", "Bosqichdagi obunalar uchun beriladigan kredit"),
    "referral_reward": ("3", "Do'st taklif qilgan odamga kredit"),
    "referral_bonus": ("1", "Taklif qilingan do'stga bonus kredit"),
    "promo_channel": ("", "Reklama kanali (@username yoki -100... ID)"),
}

# Kanal "tirik" (kredit beradi va qat'iy tekshiriladi) shartlari
LIVE = (
    "c.is_active = 1"
    " AND (c.expires_at IS NULL OR c.expires_at > datetime('now'))"
    " AND (c.target IS NULL OR c.joined_count < c.target)"
)

# Postgres'da SQLite'ning datetime('now'[, modifikator]) funksiyasi o'rnini bosadi
PG_FUNCTIONS = """
CREATE OR REPLACE FUNCTION datetime(t text, m text DEFAULT NULL) RETURNS text
LANGUAGE sql STABLE AS $f$
  SELECT to_char(
    CASE WHEN m = 'start of day' THEN date_trunc('day', now() AT TIME ZONE 'UTC')
         ELSE (now() AT TIME ZONE 'UTC') + COALESCE(m, '0 seconds')::interval END,
    'YYYY-MM-DD HH24:MI:SS')
$f$;
"""


def _pg_schema(schema: str) -> str:
    schema = schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    return re.sub(r"\bINTEGER\b", "BIGINT", schema)   # Telegram ID'lar 32 bitga sig'maydi


@functools.lru_cache(maxsize=512)
def _pg_sql(sql: str) -> str:
    if "INSERT OR IGNORE INTO" in sql:
        sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO") + " ON CONFLICT DO NOTHING"
    parts = sql.split("?")
    return parts[0] + "".join(f"${i}{p}" for i, p in enumerate(parts[1:], 1))


def _utc_after(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


class _Result:
    def __init__(self, rowcount: int) -> None:
        self.rowcount = rowcount


_APOS = re.compile(r"[ʻʼ’‘`´']")


def normalize(text: str) -> str:
    """Qidiruv uchun: kichik harf, apostroflarsiz, ortiqcha bo'shliqsiz."""
    text = _APOS.sub("", text.lower())
    return re.sub(r"\s+", " ", text).strip()


class Database:
    def __init__(self) -> None:
        self.conn: aiosqlite.Connection | None = None
        self.pg = None  # asyncpg.Pool (Postgres rejimida)

    # ---------- umumiy ----------
    async def connect(self, target: str) -> None:
        """target: SQLite fayl yo'li, ':memory:' yoki postgres://... manzil."""
        if target.startswith(("postgres://", "postgresql://")):
            import asyncpg
            self.pg = await asyncpg.create_pool(
                target, min_size=1, max_size=5, command_timeout=30,
                statement_cache_size=0,               # pooler (pgbouncer) bilan mos
                max_inactive_connection_lifetime=60,  # bepul baza uxlab qolsa ulanish yangilanadi
            )
            async with self.pg.acquire() as con:
                await con.execute(PG_FUNCTIONS)
                await con.execute(_pg_schema(SCHEMA))
        else:
            if os.path.dirname(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
            self.conn = await aiosqlite.connect(target, isolation_level=None)
            self.conn.row_factory = aiosqlite.Row
            await self.conn.execute("PRAGMA foreign_keys = ON")
            await self.conn.execute("PRAGMA journal_mode = WAL")
            await self.conn.executescript(SCHEMA)
        for key, (value, _) in DEFAULT_SETTINGS.items():
            await self.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (key, value)
            )
        # Avtomatik kod hisoblagichi (admin kodni qo'lda o'zgartirsa ham ketma-ketlik buzilmaydi)
        await self.execute(
            "INSERT OR IGNORE INTO settings(key, value)"
            " SELECT 'code_seq', CAST(COALESCE(MAX(code), 100) AS TEXT) FROM contents"
        )

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None
        if self.pg:
            await self.pg.close()
            self.pg = None

    async def _pg_call(self, method: str, sql: str, params: tuple) -> Any:
        import asyncpg
        args = [int(p) if isinstance(p, bool) else p for p in params]
        for attempt in range(3):
            try:
                return await getattr(self.pg, method)(_pg_sql(sql), *args)
            except (asyncpg.PostgresConnectionError, asyncpg.InterfaceError,
                    ConnectionError, OSError, asyncio.TimeoutError) as e:
                # Bepul Postgres uxlab qolganda ulanish uziladi — qayta urinib ko'ramiz
                if attempt == 2:
                    raise
                log.warning("Bazaga ulanish uzildi (%s), qayta urinilmoqda...", e)
                await asyncio.sleep(1 + attempt * 2)

    async def execute(self, sql: str, params: tuple = ()) -> _Result:
        if self.pg:
            status = await self._pg_call("execute", sql, params)
            last = status.split()[-1] if status else "0"
            return _Result(int(last) if last.isdigit() else 0)
        cur = await self.conn.execute(sql, params)
        return _Result(cur.rowcount)

    async def fetchone(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self.pg:
            row = await self._pg_call("fetchrow", sql, params)
            return dict(row) if row else None
        async with self.conn.execute(sql, params) as cur:
            row = await cur.fetchone()
        return dict(row) if row else None

    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self.pg:
            return [dict(r) for r in await self._pg_call("fetch", sql, params)]
        async with self.conn.execute(sql, params) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def scalar(self, sql: str, params: tuple = ()) -> Any:
        if self.pg:
            return await self._pg_call("fetchval", sql, params)
        async with self.conn.execute(sql, params) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    # ---------- sozlamalar ----------
    async def get_setting(self, key: str) -> str:
        val = await self.scalar("SELECT value FROM settings WHERE key = ?", (key,))
        return val if val is not None else DEFAULT_SETTINGS[key][0]

    async def get_int(self, key: str) -> int:
        try:
            return int(await self.get_setting(key))
        except ValueError:
            return int(DEFAULT_SETTINGS[key][0] or 0)

    async def credit_mode(self) -> bool:
        return await self.get_setting("credit_mode") == "1"

    async def set_setting(self, key: str, value: str) -> None:
        await self.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # ---------- foydalanuvchilar ----------
    async def upsert_user(self, user_id: int, full_name: str, username: str | None) -> bool:
        """Foydalanuvchini yaratadi yoki yangilaydi. Yangi bo'lsa True."""
        exists = await self.scalar("SELECT 1 FROM users WHERE id = ?", (user_id,))
        if exists:
            await self.execute(
                "UPDATE users SET full_name = ?, username = ?, last_active = datetime('now'),"
                " bot_blocked = 0 WHERE id = ?",
                (full_name, username, user_id),
            )
            return False
        start = await self.get_int("start_credits")
        cur = await self.execute(
            "INSERT OR IGNORE INTO users(id, full_name, username, credits) VALUES (?, ?, ?, ?)",
            (user_id, full_name, username, start),
        )
        return cur.rowcount == 1

    async def get_user(self, user_id: int) -> dict | None:
        return await self.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))

    async def add_credits(self, user_id: int, amount: int) -> int:
        await self.execute(
            "UPDATE users SET credits = CASE WHEN credits + ? < 0 THEN 0 ELSE credits + ? END"
            " WHERE id = ?", (amount, amount, user_id)
        )
        return await self.scalar("SELECT credits FROM users WHERE id = ?", (user_id,)) or 0

    async def set_banned(self, user_id: int, banned: bool) -> None:
        await self.execute("UPDATE users SET is_banned = ? WHERE id = ?", (int(banned), user_id))

    async def set_bot_blocked(self, user_id: int) -> None:
        await self.execute("UPDATE users SET bot_blocked = 1 WHERE id = ?", (user_id,))

    async def set_referrer(self, user_id: int, referrer_id: int, bonus: int) -> None:
        await self.execute(
            "UPDATE users SET referred_by = ?, ref_status = 'pending', credits = credits + ?"
            " WHERE id = ? AND referred_by IS NULL",
            (referrer_id, bonus, user_id),
        )

    async def confirm_referral(self, user_id: int) -> int | None:
        """pending -> confirmed. Muvaffaqiyatli bo'lsa taklif qilgan odam ID sini qaytaradi."""
        cur = await self.execute(
            "UPDATE users SET ref_status = 'confirmed' WHERE id = ? AND ref_status = 'pending'",
            (user_id,),
        )
        if cur.rowcount != 1:
            return None
        return await self.scalar("SELECT referred_by FROM users WHERE id = ?", (user_id,))

    async def referral_counts(self, user_id: int) -> tuple[int, int]:
        row = await self.fetchone(
            "SELECT SUM(CASE WHEN ref_status = 'confirmed' THEN 1 ELSE 0 END) AS ok,"
            " SUM(CASE WHEN ref_status = 'pending' THEN 1 ELSE 0 END) AS wait"
            " FROM users WHERE referred_by = ?",
            (user_id,),
        )
        return int(row["ok"] or 0), int(row["wait"] or 0)

    async def broadcast_targets(self) -> list[int]:
        rows = await self.fetchall(
            "SELECT id FROM users WHERE is_banned = 0 AND bot_blocked = 0 ORDER BY id"
        )
        return [r["id"] for r in rows]

    # ---------- kontent ----------
    async def next_code(self) -> int:
        """Avtomatik kod: oxirgi avtomatik koddan keyingi bo'sh raqam.

        Admin qo'lda katta kod (masalan 777) qo'ysa ham, keyingi avtomatik kodlar
        o'z ketma-ketligida davom etadi (104, 105...), 778 dan emas.
        """
        seq = await self.scalar("SELECT value FROM settings WHERE key = 'code_seq'")
        if seq is None:
            seq = await self.scalar("SELECT MAX(code) FROM contents") or 100
        code = int(seq) + 1
        while await self.scalar("SELECT 1 FROM contents WHERE code = ?", (code,)):
            code += 1
        await self.execute(
            "INSERT INTO settings(key, value) VALUES ('code_seq', ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(code),))
        return code

    async def set_content_code(self, content_id: int, code: int) -> None:
        await self.execute("UPDATE contents SET code = ? WHERE id = ?", (code, content_id))

    async def create_content(
        self,
        kind: str,
        title: str,
        caption: str,
        file_id: str | None,
        file_type: str | None,
        storage_msg_id: int | None,
    ) -> dict:
        code = await self.next_code()
        await self.execute(
            "INSERT INTO contents(code, kind, title, title_norm, caption, file_id, file_type,"
            " storage_msg_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (code, kind, title, normalize(title), caption, file_id, file_type, storage_msg_id),
        )
        return await self.get_content_by_code(code)

    async def get_content(self, content_id: int) -> dict | None:
        return await self.fetchone("SELECT * FROM contents WHERE id = ?", (content_id,))

    async def get_content_by_code(self, code: int) -> dict | None:
        return await self.fetchone("SELECT * FROM contents WHERE code = ?", (code,))

    async def get_content_by_msg(self, msg_id: int) -> dict | None:
        return await self.fetchone("SELECT * FROM contents WHERE storage_msg_id = ?", (msg_id,))

    async def update_content_text(self, content_id: int, title: str, caption: str) -> None:
        await self.execute(
            "UPDATE contents SET title = ?, title_norm = ?, caption = ? WHERE id = ?",
            (title, normalize(title), caption, content_id),
        )

    async def set_content_title(self, content_id: int, title: str) -> None:
        await self.execute(
            "UPDATE contents SET title = ?, title_norm = ? WHERE id = ?",
            (title, normalize(title), content_id),
        )

    async def set_content_caption(self, content_id: int, caption: str) -> None:
        await self.execute("UPDATE contents SET caption = ? WHERE id = ?", (caption, content_id))

    async def set_content_hidden(self, content_id: int, hidden: bool) -> None:
        await self.execute(
            "UPDATE contents SET is_hidden = ? WHERE id = ?", (int(hidden), content_id)
        )

    async def delete_content(self, content_id: int) -> None:
        await self.execute("DELETE FROM contents WHERE id = ?", (content_id,))

    async def list_contents(self, offset: int, limit: int) -> list[dict]:
        return await self.fetchall(
            "SELECT * FROM contents ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
        )

    async def count_contents(self) -> int:
        return await self.scalar("SELECT COUNT(*) FROM contents") or 0

    async def search_contents(self, query: str, limit: int = 10) -> list[dict]:
        q = normalize(query)
        if not q:
            return []
        like = "%" + q.replace("%", "").replace("_", "") + "%"
        return await self.fetchall(
            "SELECT * FROM contents WHERE is_hidden = 0 AND title_norm LIKE ?"
            " ORDER BY views DESC, id DESC LIMIT ?",
            (like, limit),
        )

    # ---------- seriallar ----------
    async def add_episode(
        self, content_id: int, file_id: str, file_type: str, caption: str, msg_id: int
    ) -> int:
        num = (await self.scalar(
            "SELECT MAX(num) FROM episodes WHERE content_id = ?", (content_id,)
        ) or 0) + 1
        await self.execute(
            "INSERT INTO episodes(content_id, num, file_id, file_type, caption, storage_msg_id)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (content_id, num, file_id, file_type, caption, msg_id),
        )
        return num

    async def get_episode(self, content_id: int, num: int) -> dict | None:
        return await self.fetchone(
            "SELECT * FROM episodes WHERE content_id = ? AND num = ?", (content_id, num)
        )

    async def get_episode_by_msg(self, msg_id: int) -> dict | None:
        return await self.fetchone("SELECT * FROM episodes WHERE storage_msg_id = ?", (msg_id,))

    async def episode_nums(self, content_id: int) -> list[int]:
        rows = await self.fetchall(
            "SELECT num FROM episodes WHERE content_id = ? ORDER BY num", (content_id,)
        )
        return [r["num"] for r in rows]

    async def set_episode_caption(self, episode_id: int, caption: str) -> None:
        await self.execute("UPDATE episodes SET caption = ? WHERE id = ?", (caption, episode_id))

    async def delete_last_episode(self, content_id: int) -> int | None:
        num = await self.scalar("SELECT MAX(num) FROM episodes WHERE content_id = ?", (content_id,))
        if num:
            await self.execute(
                "DELETE FROM episodes WHERE content_id = ? AND num = ?", (content_id, num)
            )
        return num

    # ---------- ochilgan kontent / ko'rishlar ----------
    async def is_unlocked(self, user_id: int, content_id: int) -> bool:
        return bool(await self.scalar(
            "SELECT 1 FROM unlocks WHERE user_id = ? AND content_id = ?", (user_id, content_id)
        ))

    async def spend_and_unlock(self, user_id: int, content_id: int, price: int) -> bool:
        """Kreditni yechib, kontentni ochadi. Kredit yetmasa False."""
        cur = await self.execute(
            "UPDATE users SET credits = credits - ? WHERE id = ? AND credits >= ?",
            (price, user_id, price),
        )
        if cur.rowcount != 1:
            return False
        await self.execute(
            "INSERT OR IGNORE INTO unlocks(user_id, content_id) VALUES (?, ?)",
            (user_id, content_id),
        )
        return True

    async def log_delivery(self, user_id: int, content_id: int, episode: int | None) -> None:
        await self.execute(
            "INSERT INTO deliveries(user_id, content_id, episode) VALUES (?, ?, ?)",
            (user_id, content_id, episode),
        )
        await self.execute("UPDATE contents SET views = views + 1 WHERE id = ?", (content_id,))

    async def user_delivery_count(self, user_id: int) -> int:
        return await self.scalar(
            "SELECT COUNT(*) FROM deliveries WHERE user_id = ?", (user_id,)
        ) or 0

    # ---------- homiy kanallar ----------
    async def add_channel(
        self,
        chat_id: int,
        title: str,
        invite_link: str,
        is_strict: bool,
        target: int | None,
        days: int | None,
    ) -> None:
        expires = _utc_after(days) if days else None
        await self.execute(
            "INSERT INTO channels(chat_id, title, invite_link, is_strict, target, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title,"
            " invite_link = excluded.invite_link, is_strict = excluded.is_strict,"
            " target = excluded.target, expires_at = excluded.expires_at, is_active = 1",
            (chat_id, title, invite_link, int(is_strict), target, expires),
        )

    async def get_channel(self, channel_id: int) -> dict | None:
        return await self.fetchone(
            f"SELECT c.*, ({LIVE}) AS live FROM channels c WHERE c.id = ?", (channel_id,)
        )

    async def get_channel_by_chat(self, chat_id: int) -> dict | None:
        return await self.fetchone("SELECT * FROM channels WHERE chat_id = ?", (chat_id,))

    async def list_channels(self) -> list[dict]:
        return await self.fetchall(
            f"SELECT c.*, ({LIVE}) AS live FROM channels c ORDER BY c.id"
        )

    async def count_live_channels(self) -> int:
        return await self.scalar(f"SELECT COUNT(*) FROM channels c WHERE {LIVE}") or 0

    async def available_channels(self, user_id: int, limit: int) -> list[dict]:
        """Foydalanuvchi hali kredit olmagan tirik kanallar."""
        return await self.fetchall(
            f"SELECT c.* FROM channels c WHERE {LIVE} AND c.id NOT IN"
            " (SELECT channel_id FROM user_channels WHERE user_id = ?)"
            " ORDER BY c.id LIMIT ?",
            (user_id, limit),
        )

    async def user_strict_channels(self, user_id: int) -> list[dict]:
        """Foydalanuvchi kredit olgan, qat'iy va tirik kanallar."""
        return await self.fetchall(
            f"SELECT c.* FROM channels c JOIN user_channels uc ON uc.channel_id = c.id"
            f" WHERE uc.user_id = ? AND c.is_strict = 1 AND {LIVE} ORDER BY c.id",
            (user_id,),
        )

    async def reward_channel(self, user_id: int, channel_id: int) -> bool:
        """Kanal uchun kreditni belgilaydi. Avval olingan bo'lsa False."""
        cur = await self.execute(
            "INSERT OR IGNORE INTO user_channels(user_id, channel_id) VALUES (?, ?)",
            (user_id, channel_id),
        )
        if cur.rowcount != 1:
            return False
        await self.execute(
            "UPDATE channels SET joined_count = joined_count + 1 WHERE id = ?", (channel_id,)
        )
        return True

    async def update_channel(self, channel_id: int, **fields: Any) -> None:
        allowed = {"is_strict", "is_active", "target", "title", "invite_link"}
        for key, value in fields.items():
            if key not in allowed:
                raise ValueError(key)
            await self.execute(f"UPDATE channels SET {key} = ? WHERE id = ?", (value, channel_id))

    async def set_channel_days(self, channel_id: int, days: int | None) -> None:
        if days:
            await self.execute(
                "UPDATE channels SET expires_at = ? WHERE id = ?", (_utc_after(days), channel_id)
            )
        else:
            await self.execute("UPDATE channels SET expires_at = NULL WHERE id = ?", (channel_id,))

    async def delete_channel(self, channel_id: int) -> None:
        await self.execute("DELETE FROM channels WHERE id = ?", (channel_id,))

    async def finished_channels(self) -> list[dict]:
        """Faol belgisi turgan, lekin maqsadi yoki muddati tugagan kanallar."""
        return await self.fetchall(
            "SELECT * FROM channels c WHERE c.is_active = 1 AND NOT (" + LIVE + ")"
        )

    # ---------- join request ----------
    async def add_join_request(self, user_id: int, chat_id: int) -> None:
        await self.execute(
            "INSERT OR IGNORE INTO join_requests(user_id, chat_id) VALUES (?, ?)",
            (user_id, chat_id),
        )

    async def has_join_request(self, user_id: int, chat_id: int) -> bool:
        return bool(await self.scalar(
            "SELECT 1 FROM join_requests WHERE user_id = ? AND chat_id = ?", (user_id, chat_id)
        ))

    async def remove_join_request(self, user_id: int, chat_id: int) -> None:
        await self.execute(
            "DELETE FROM join_requests WHERE user_id = ? AND chat_id = ?", (user_id, chat_id)
        )

    # ---------- adminlar ----------
    async def is_admin(self, user_id: int) -> bool:
        return bool(await self.scalar("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)))

    async def admin_free(self, user_id: int) -> bool:
        """Admin uchun kredit tizimi o'chiqmi (standart: ha, bepul)."""
        val = await self.scalar("SELECT value FROM settings WHERE key = ?", (f"free:{user_id}",))
        return val != "0"

    async def set_admin_free(self, user_id: int, free: bool) -> None:
        await self.set_setting(f"free:{user_id}", "1" if free else "0")

    async def add_admin(self, user_id: int, added_by: int) -> None:
        await self.execute(
            "INSERT OR IGNORE INTO admins(user_id, added_by) VALUES (?, ?)", (user_id, added_by)
        )

    async def remove_admin(self, user_id: int) -> None:
        await self.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))

    async def list_admins(self) -> list[dict]:
        return await self.fetchall(
            "SELECT a.user_id, a.created_at, u.full_name, u.username FROM admins a"
            " LEFT JOIN users u ON u.id = a.user_id ORDER BY a.created_at"
        )

    async def log_admin(self, admin_id: int, action: str) -> None:
        await self.execute(
            "INSERT INTO admin_log(admin_id, action) VALUES (?, ?)", (admin_id, action)
        )

    async def recent_admin_log(self, limit: int = 15) -> list[dict]:
        return await self.fetchall(
            "SELECT l.*, u.full_name FROM admin_log l LEFT JOIN users u ON u.id = l.admin_id"
            " ORDER BY l.id DESC LIMIT ?",
            (limit,),
        )

    # ---------- statistika ----------
    async def stats(self) -> dict:
        q = self.scalar
        return {
            "users": await q("SELECT COUNT(*) FROM users"),
            "users_today": await q(
                "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', 'start of day')"),
            "active_1d": await q(
                "SELECT COUNT(*) FROM users WHERE last_active >= datetime('now', '-1 day')"),
            "active_7d": await q(
                "SELECT COUNT(*) FROM users WHERE last_active >= datetime('now', '-7 days')"),
            "blocked": await q("SELECT COUNT(*) FROM users WHERE bot_blocked = 1"),
            "movies": await q("SELECT COUNT(*) FROM contents WHERE kind = 'movie'"),
            "serials": await q("SELECT COUNT(*) FROM contents WHERE kind = 'serial'"),
            "episodes": await q("SELECT COUNT(*) FROM episodes"),
            "views_total": await q("SELECT COUNT(*) FROM deliveries"),
            "views_today": await q(
                "SELECT COUNT(*) FROM deliveries WHERE created_at >= datetime('now', 'start of day')"),
            "refs_ok": await q("SELECT COUNT(*) FROM users WHERE ref_status = 'confirmed'"),
            "refs_wait": await q("SELECT COUNT(*) FROM users WHERE ref_status = 'pending'"),
            "subs_total": await q("SELECT COUNT(*) FROM user_channels"),
            "subs_today": await q(
                "SELECT COUNT(*) FROM user_channels WHERE created_at >= datetime('now', 'start of day')"),
        }

    async def top_contents(self, limit: int = 10) -> list[dict]:
        return await self.fetchall(
            "SELECT code, kind, title, views FROM contents WHERE views > 0"
            " ORDER BY views DESC LIMIT ?",
            (limit,),
        )


db = Database()
