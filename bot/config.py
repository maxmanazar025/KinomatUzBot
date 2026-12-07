"""Muhit sozlamalari (.env faylidan o'qiladi)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int | None = None) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    return int(raw)


@dataclass(frozen=True)
class Config:
    bot_token: str
    super_admin_id: int
    storage_channel_id: int
    backup_channel_id: int | None
    db_path: str
    database_url: str | None = None   # berilsa SQLite o'rniga Postgres ishlatiladi

    @property
    def db_target(self) -> str:
        return self.database_url or self.db_path


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN .env faylida ko'rsatilmagan")
    storage = _int("STORAGE_CHANNEL_ID")
    if storage is None:
        raise RuntimeError("STORAGE_CHANNEL_ID .env faylida ko'rsatilmagan")
    super_admin = _int("SUPER_ADMIN_ID")
    if super_admin is None:
        raise RuntimeError("SUPER_ADMIN_ID .env faylida ko'rsatilmagan")
    return Config(
        bot_token=token,
        super_admin_id=super_admin,
        storage_channel_id=storage,
        backup_channel_id=_int("BACKUP_CHANNEL_ID"),
        db_path=os.getenv("DB_PATH", "data/bot.db").strip() or "data/bot.db",
        database_url=os.getenv("DATABASE_URL", "").strip() or None,
    )
