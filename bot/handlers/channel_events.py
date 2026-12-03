"""Homiy kanallardagi hodisalar: qo'shilish so'rovlari va kanaldan chiqish."""
from aiogram import Router
from aiogram.enums import ChatMemberStatus
from aiogram.types import ChatJoinRequest, ChatMemberUpdated

from ..db import db

router = Router(name="channel_events")


@router.chat_join_request()
async def on_join_request(request: ChatJoinRequest) -> None:
    # Yopiq homiy kanal: so'rov yuborgan foydalanuvchi obuna bo'lgan deb hisoblanadi
    if await db.get_channel_by_chat(request.chat.id):
        await db.add_join_request(request.from_user.id, request.chat.id)


@router.chat_member()
async def on_member_update(event: ChatMemberUpdated) -> None:
    # Kanaldan chiqsa yoki chetlatilsa, eski so'rov endi obuna hisoblanmaydi
    if event.new_chat_member.status in (ChatMemberStatus.LEFT, ChatMemberStatus.KICKED):
        await db.remove_join_request(event.new_chat_member.user.id, event.chat.id)
