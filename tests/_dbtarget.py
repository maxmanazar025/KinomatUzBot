"""Testlar qaysi bazada ishlashi: standart — SQLite xotirada.

Postgres'da sinash uchun TEST_DATABASE_URL bering (diqqat: u bazadagi BARCHA jadvallar o'chiriladi,
faqat test uchun alohida baza ishlating):
    TEST_DATABASE_URL=postgresql://test@localhost:55432/kinotest python tests/test_flow.py
"""
import os

from bot.db import db


async def connect_test_db() -> str:
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        await db.connect(":memory:")
        return "SQLite"
    import asyncpg
    con = await asyncpg.connect(url)
    try:
        await con.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    finally:
        await con.close()
    await db.connect(url)
    return "PostgreSQL"
