"""Admin panel: barcha bo'limlar faqat adminlar uchun, faqat shaxsiy chatda."""
from aiogram import F, Router

from . import broadcast, channels, contents, panel
from .common import IsAdmin


def build_router() -> Router:
    router = Router(name="admin")
    router.message.filter(F.chat.type == "private", IsAdmin())
    router.callback_query.filter(IsAdmin())
    router.include_routers(panel.router, contents.router, channels.router, broadcast.router)
    return router
