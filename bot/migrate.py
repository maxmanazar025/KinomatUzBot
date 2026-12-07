"""Lokal SQLite bazasini PostgreSQL'ga ko'chirish (bir marta).

Ishlatish (.env da DATABASE_URL bo'lishi kerak):
    python -m bot.migrate data/bot.db

Kinolar, seriallar, foydalanuvchilar, kanallar va sozlamalar ko'chiriladi.
Qayta ishga tushirsa xavfsiz: bor yozuvlar takrorlanmaydi.
"""
from __future__ import annotations

import asyncio
import os
import sys

import aiosqlite
from dotenv import load_dotenv

from .db import db

# Tartib muhim: tashqi kalitlar (contents -> episodes, channels -> user_channels)
TABLES = [
    "users", "contents", "episodes", "unlocks", "deliveries", "channels",
    "user_channels", "join_requests", "admins", "settings", "admin_log",
]
SERIAL_TABLES = ["contents", "episodes", "deliveries", "channels", "admin_log"]


async def main(sqlite_path: str) -> None:
    load_dotenv()
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("DATABASE_URL .env faylida ko'rsatilmagan")
    if not os.path.exists(sqlite_path):
        raise SystemExit(f"{sqlite_path} topilmadi")

    await db.connect(url)
    src = await aiosqlite.connect(sqlite_path)
    src.row_factory = aiosqlite.Row
    try:
        for table in TABLES:
            async with src.execute(f"SELECT * FROM {table}") as cur:
                rows = await cur.fetchall()
            if not rows:
                print(f"  {table}: bo'sh")
                continue
            cols = list(rows[0].keys())
            placeholders = ", ".join("?" for _ in cols)
            sql = f"INSERT INTO {table}({', '.join(cols)}) VALUES ({placeholders})"
            if table == "settings":
                sql += " ON CONFLICT(key) DO UPDATE SET value = excluded.value"
            else:
                sql = sql.replace("INSERT INTO", "INSERT OR IGNORE INTO", 1)
            added = 0
            for row in rows:
                added += (await db.execute(sql, tuple(row[c] for c in cols))).rowcount
            print(f"  {table}: {added}/{len(rows)} ko'chirildi")
        for table in SERIAL_TABLES:
            await db.pg.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'),"
                f" COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
            )
        # Avtomatik kod hisoblagichi ko'chirilgan kodlardan orqada qolmasin
        await db.pg.execute(
            "UPDATE settings SET value = (SELECT CAST(MAX(code) AS TEXT) FROM contents)"
            " WHERE key = 'code_seq' AND EXISTS (SELECT 1 FROM contents)"
            " AND CAST(value AS BIGINT) < (SELECT MAX(code) FROM contents)"
        )
        print("✅ Tayyor")
    finally:
        await src.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "data/bot.db"))
