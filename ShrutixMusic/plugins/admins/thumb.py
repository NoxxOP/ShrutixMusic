from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType
from pyrogram.errors import MessageNotModified
from pyrogram.types import InlineKeyboardMarkup, Message

from ShrutixMusic import nand
from ShrutixMusic.misc import SUDOERS
from ShrutixMusic.utils.database import (
    get_lang,
    is_thumb_enabled,
    thumb_off,
    thumb_on,
)
from ShrutixMusic.utils.inline.settings import setting_markup
from config import BANNED_USERS
from strings import get_string

ON_WORDS = {"on", "enable", "enabled", "yes", "y", "true", "1"}
OFF_WORDS = {"off", "disable", "disabled", "no", "n", "false", "0"}


async def _strings(chat_id):
    try:
        return get_string(await get_lang(chat_id))
    except Exception:
        return get_string("en")


async def _is_group_admin(chat_id, user_id):
    if user_id in SUDOERS:
        return True
    try:
        member = await nand.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)


def _state(_, enabled):
    return _["THUMB_STATE_ON"] if enabled else _["THUMB_STATE_OFF"]


@nand.on_message(
    filters.command(["thumb", "thumbnail"]) & filters.group & ~BANNED_USERS
)
async def thumb_command(client, message: Message):
    chat_id = message.chat.id
    _ = await _strings(chat_id)
    current = await is_thumb_enabled(chat_id)
    args = [arg.lower() for arg in message.command[1:]]
    word = args[0] if args else ""
    if word in ON_WORDS:
        wanted = True
    elif word in OFF_WORDS:
        wanted = False
    else:
        return await message.reply_text(_["THUMB_USAGE"].format(_state(_, current)))

    anonymous = bool(message.sender_chat and message.sender_chat.id == chat_id)
    user_id = message.from_user.id if message.from_user else None
    if not anonymous and not (user_id and await _is_group_admin(chat_id, user_id)):
        return await message.reply_text(_["THUMB_ADMIN_ONLY"])

    if wanted == current:
        return await message.reply_text(_["THUMB_ALREADY"].format(_state(_, current)))
    try:
        if wanted:
            await thumb_on(chat_id)
        else:
            await thumb_off(chat_id)
    except Exception:
        return await message.reply_text(_["THUMB_DB_ERROR"])
    await message.reply_text(_["THUMB_SET_ON"] if wanted else _["THUMB_SET_OFF"])


@nand.on_callback_query(filters.regex(r"^THUMBTOGGLE$") & ~BANNED_USERS)
async def thumb_toggle(client, CallbackQuery):
    chat = CallbackQuery.message.chat
    _ = await _strings(chat.id)
    if chat.type == ChatType.PRIVATE:
        return await CallbackQuery.answer()
    if not await _is_group_admin(chat.id, CallbackQuery.from_user.id):
        return await CallbackQuery.answer(_["THUMB_ADMIN_ONLY"], show_alert=True)
    current = await is_thumb_enabled(chat.id)
    try:
        if current:
            await thumb_off(chat.id)
        else:
            await thumb_on(chat.id)
    except Exception:
        return await CallbackQuery.answer(_["THUMB_DB_ERROR"], show_alert=True)
    new = not current
    await CallbackQuery.answer(_["THUMB_TOAST_ON"] if new else _["THUMB_TOAST_OFF"])
    try:
        await CallbackQuery.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup(setting_markup(_, new))
        )
    except MessageNotModified:
        return
