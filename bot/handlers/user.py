"""Oddiy foydalanuvchi uchun handlerlar."""
from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import keyboards, runtime, texts
from ..db import db
from ..services import access

router = Router(name="user")
router.message.filter(F.chat.type == "private")


async def _send_by_code(bot: Bot, user_id: int, code: int) -> None:
    content = await db.get_content_by_code(code)
    if not content or content["is_hidden"]:
        await bot.send_message(user_id, texts.NOT_FOUND_CODE.format(code=code))
        return
    if content["kind"] == "serial":
        await access.show_serial(bot, user_id, content)
    else:
        await access.open_content(bot, user_id, content)


# ---------------------------------------------------------------- /start
@router.message(CommandStart())
async def cmd_start(
    message: Message, command: CommandObject, bot: Bot, state: FSMContext, is_new_user: bool
) -> None:
    await state.clear()
    user_id = message.from_user.id
    arg = (command.args or "").strip()
    bonus_text = ""

    credit_mode = await db.credit_mode()
    if arg.startswith("ref_") and is_new_user and credit_mode:
        try:
            referrer_id = int(arg[4:])
        except ValueError:
            referrer_id = 0
        if referrer_id and referrer_id != user_id and await db.get_user(referrer_id):
            bonus = await db.get_int("referral_bonus")
            await db.set_referrer(user_id, referrer_id, bonus)
            if bonus:
                bonus_text = texts.WELCOME_REF_BONUS.format(bonus=bonus)

    user = await db.get_user(user_id)
    name = html.escape(message.from_user.first_name or "")
    welcome = (texts.WELCOME.format(name=name, credits=user["credits"]) + bonus_text
               if credit_mode else texts.WELCOME_FREE.format(name=name))
    await message.answer(welcome, reply_markup=keyboards.main_menu(credit_mode))
    if arg.isdigit():
        await _send_by_code(bot, user_id, int(arg))


# ---------------------------------------------------------------- menyu
@router.message(Command("help"))
@router.message(F.text == texts.BTN_HELP)
async def cmd_help(message: Message) -> None:
    if not await db.credit_mode():
        await message.answer(texts.HELP_FREE, reply_markup=keyboards.main_menu(False))
        return
    await message.answer(texts.HELP.format(
        movie=await db.get_int("movie_price"),
        serial=await db.get_int("serial_price"),
        step=await db.get_int("credits_per_step"),
        reward=await db.get_int("referral_reward"),
        balance=texts.BTN_BALANCE,
    ))


@router.message(F.text == texts.BTN_BALANCE)
async def cmd_balance(message: Message) -> None:
    if not await db.credit_mode():  # eski menyudagi tugma: yangi menyuni beramiz
        await message.answer(texts.HELP_FREE, reply_markup=keyboards.main_menu(False))
        return
    user =await db.get_user(message.from_user.id)
    ok, wait = await db.referral_counts(message.from_user.id)
    reward = await db.get_int("referral_reward")
    await message.answer(texts.BALANCE.format(
        credits=user["credits"], serial=await db.get_int("serial_price"),
        total=ok + wait, ok=ok, wait=wait, earned=ok * reward,
    ))


@router.message(F.text == texts.BTN_INVITE)
async def cmd_invite(message: Message) -> None:
    if not await db.credit_mode():
        await message.answer(texts.HELP_FREE, reply_markup=keyboards.main_menu(False))
        return
    uid = message.from_user.id
    await message.answer(
        texts.INVITE.format(
            reward=await db.get_int("referral_reward"),
            bonus=await db.get_int("referral_bonus"),
            link=runtime.deep_link(f"ref_{uid}"),
        ),
        reply_markup=keyboards.invite_kb(uid),
    )


@router.message(F.text == texts.BTN_SEARCH)
async def cmd_search(message: Message) -> None:
    await message.answer(texts.ASK_QUERY)


# ---------------------------------------------------------------- kod va qidiruv
@router.message(F.text.regexp(r"^\s*\d{1,9}\s*$"))
async def by_code(message: Message, bot: Bot) -> None:
    await _send_by_code(bot, message.from_user.id, int(message.text.strip()))


@router.message(F.text & ~F.text.startswith("/"))
async def by_name(message: Message) -> None:
    query = message.text.strip()[:64]
    results = await db.search_contents(query)
    q = html.escape(query)
    if not results:
        await message.answer(texts.NOT_FOUND_SEARCH.format(q=q))
        return
    await message.answer(
        texts.SEARCH_RESULTS.format(q=q), reply_markup=keyboards.search_results_kb(results)
    )


# ---------------------------------------------------------------- callbacklar
@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery) -> None:
    await call.answer()


@router.callback_query(F.data.startswith("open:"))
async def cb_open(call: CallbackQuery, bot: Bot) -> None:
    await call.answer()
    await _send_by_code(bot, call.from_user.id, int(call.data.split(":")[1]))


@router.callback_query(F.data.startswith("ep:"))
async def cb_episode(call: CallbackQuery, bot: Bot) -> None:
    _, cid, num = call.data.split(":")
    content = await db.get_content(int(cid))
    if not content or content["is_hidden"]:
        await call.answer("😕 Serial topilmadi", show_alert=True)
        return
    await call.answer()
    await access.open_content(bot, call.from_user.id, content, int(num))


@router.callback_query(F.data.startswith("eppg:"))
async def cb_episode_page(call: CallbackQuery) -> None:
    _, cid, page = call.data.split(":")
    nums = await db.episode_nums(int(cid))
    try:
        await call.message.edit_reply_markup(
            reply_markup=keyboards.serial_kb(int(cid), nums, int(page))
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("eplist:"))
async def cb_episode_list(call: CallbackQuery, bot: Bot) -> None:
    _, cid, page = call.data.split(":")
    content = await db.get_content(int(cid))
    await call.answer()
    if content and not content["is_hidden"]:
        await access.show_serial(bot, call.from_user.id, content, int(page))


async def _retry_pending(bot: Bot, user_id: int, cid: int, ep: int) -> None:
    if not cid:
        return
    content = await db.get_content(cid)
    if content and not content["is_hidden"]:
        await access.open_content(bot, user_id, content, ep or None)


@router.callback_query(F.data.startswith("sub:"))
async def cb_check_sub(call: CallbackQuery, bot: Bot) -> None:
    _, cid, ep = call.data.split(":")
    status, added, credits = await access.claim_subscription(bot, call.from_user.id)
    if status == "not_joined":
        await call.answer(texts.SUB_NOT_YET, show_alert=True)
        return
    await call.answer()
    try:
        await call.message.delete()
    except TelegramBadRequest:
        pass
    if status == "ok" and added:
        text = (texts.SUB_OK.format(step=added, credits=credits) if await db.credit_mode()
                else texts.SUB_OK_FREE)
        await bot.send_message(call.from_user.id, text)
    await _retry_pending(bot, call.from_user.id, int(cid), int(ep))


@router.callback_query(F.data.startswith("strict:"))
async def cb_check_strict(call: CallbackQuery, bot: Bot) -> None:
    _, cid, ep = call.data.split(":")
    if await access.strict_missing(bot, call.from_user.id):
        await call.answer(texts.STRICT_NOT_YET, show_alert=True)
        return
    await call.answer("✅ Rahmat!")
    try:
        await call.message.delete()
    except TelegramBadRequest:
        pass
    await _retry_pending(bot, call.from_user.id, int(cid), int(ep))
