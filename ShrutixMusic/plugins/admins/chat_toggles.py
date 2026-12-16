import asyncio
import re
import time

from pyrogram import errors, filters
from pyrogram.enums import ChatType
from pyrogram.types import InlineKeyboardMarkup, Message

from ShrutixMusic import nand
from ShrutixMusic.utils.chatadmin import is_group_admin
from ShrutixMusic.utils.database import (
    chat_toggles,
    get_lang,
    is_clean_mode,
    is_cmddelete,
    is_thumb_enabled,
    set_clean_mode,
    set_cmddelete,
    set_thumb,
)
from ShrutixMusic.utils.inline.settings import setting_markup
from config import BANNED_USERS
from strings import get_string

ON_WORDS = {"on", "enable", "enabled", "yes", "y", "true", "1"}
OFF_WORDS = {"off", "disable", "disabled", "no", "n", "false", "0"}

TOGGLES = (
    {
        "commands": ["thumb", "thumbnail"],
        "callback": "THUMBTOGGLE",
        "get": is_thumb_enabled,
        "set": set_thumb,
        "usage": "THUMB_USAGE",
        "on": "THUMB_SET_ON",
        "off": "THUMB_SET_OFF",
        "already": "THUMB_ALREADY",
        "toast_on": "THUMB_TOAST_ON",
        "toast_off": "THUMB_TOAST_OFF",
    },
    {
        "commands": ["cleanmode"],
        "callback": "CLEANTOGGLE",
        "get": is_clean_mode,
        "set": set_clean_mode,
        "usage": "CLEAN_USAGE",
        "on": "CLEAN_SET_ON",
        "off": "CLEAN_SET_OFF",
        "already": "CLEAN_ALREADY",
        "toast_on": "CLEAN_TOAST_ON",
        "toast_off": "CLEAN_TOAST_OFF",
    },
    {
        "commands": ["commanddelete", "cmddelete"],
        "callback": "CMDDELTOGGLE",
        "get": is_cmddelete,
        "set": set_cmddelete,
        "usage": "CMDDEL_USAGE",
        "on": "CMDDEL_SET_ON",
        "off": "CMDDEL_SET_OFF",
        "already": "CMDDEL_ALREADY",
        "toast_on": "CMDDEL_TOAST_ON",
        "toast_off": "CMDDEL_TOAST_OFF",
    },
)


async def _strings(chat_id):
    try:
        return get_string(await get_lang(chat_id))
    except Exception:
        return get_string("en")


def _state(_, enabled):
    return _["THUMB_STATE_ON"] if enabled else _["THUMB_STATE_OFF"]


def _register(spec):
    @nand.on_message(filters.command(spec["commands"]) & filters.group & ~BANNED_USERS)
    async def toggle_command(client, message: Message):
        chat_id = message.chat.id
        _ = await _strings(chat_id)
        current = await spec["get"](chat_id)
        args = [arg.lower() for arg in message.command[1:]]
        word = args[0] if args else ""
        if word in ON_WORDS:
            wanted = True
        elif word in OFF_WORDS:
            wanted = False
        else:
            return await message.reply_text(
                _[spec["usage"]].format(_state(_, current))
            )

        anonymous = bool(message.sender_chat and message.sender_chat.id == chat_id)
        user_id = message.from_user.id if message.from_user else None
        if not anonymous and not (user_id and await is_group_admin(chat_id, user_id)):
            return await message.reply_text(_["THUMB_ADMIN_ONLY"])

        if wanted == current:
            return await message.reply_text(
                _[spec["already"]].format(_state(_, current))
            )
        try:
            await spec["set"](chat_id, wanted)
        except Exception:
            return await message.reply_text(_["THUMB_DB_ERROR"])
        await message.reply_text(_[spec["on"]] if wanted else _[spec["off"]])

    @nand.on_callback_query(filters.regex(f"^{spec['callback']}$") & ~BANNED_USERS)
    async def toggle_callback(client, CallbackQuery):
        chat = CallbackQuery.message.chat
        _ = await _strings(chat.id)
        if chat.type == ChatType.PRIVATE:
            return await CallbackQuery.answer()
        if not await is_group_admin(chat.id, CallbackQuery.from_user.id):
            return await CallbackQuery.answer(_["THUMB_ADMIN_ONLY"], show_alert=True)
        current = await spec["get"](chat.id)
        try:
            await spec["set"](chat.id, not current)
        except Exception:
            return await CallbackQuery.answer(_["THUMB_DB_ERROR"], show_alert=True)
        new = not current
        await CallbackQuery.answer(_[spec["toast_on"]] if new else _[spec["toast_off"]])
        try:
            await CallbackQuery.edit_message_reply_markup(
                reply_markup=InlineKeyboardMarkup(
                    setting_markup(_, *await chat_toggles(chat.id))
                )
            )
        except errors.MessageNotModified:
            return


for _spec in TOGGLES:
    _register(_spec)


_SPECS = {"count": -1, "items": [], "prefixes": set()}
_NO_RIGHTS = {}
NO_RIGHTS_COOLDOWN = 600


def _collect(flt, found):
    if flt is None:
        return
    commands = getattr(flt, "commands", None)
    prefixes = getattr(flt, "prefixes", None)
    if commands is not None and prefixes is not None:
        found.append((commands, prefixes, getattr(flt, "case_sensitive", False)))
    for attr in ("base", "other"):
        _collect(getattr(flt, attr, None), found)


def _command_specs(client):
    handlers = [h for group in list(client.dispatcher.groups.values()) for h in group]
    if len(handlers) != _SPECS["count"]:
        found = []
        for handler in handlers:
            _collect(getattr(handler, "filters", None), found)
        _SPECS["items"] = found
        _SPECS["prefixes"] = {p for _c, prefixes, _s in found for p in prefixes if p}
        _SPECS["count"] = len(handlers)
    return _SPECS


def _is_own_command(text, username, specs):
    username = re.escape(username or "")
    for commands, prefixes, case_sensitive in specs:
        for prefix in prefixes:
            if not prefix or not text.startswith(prefix):
                continue
            body = text[len(prefix):]
            for command in commands:
                pattern = rf"^(?:{re.escape(command)}(?:@?{username})?)(?:\s|$)"
                if re.match(pattern, body, flags=0 if case_sensitive else re.IGNORECASE):
                    return True
    return False


async def _own_command_filter(_, client, message):
    text = message.text or message.caption
    if not text:
        return False
    specs = _command_specs(client)
    if not any(text.startswith(prefix) for prefix in specs["prefixes"]):
        return False
    return _is_own_command(text, client.me.username if client.me else nand.username, specs["items"])


async def _delete_command(message):
    chat_id = message.chat.id
    try:
        await message.delete()
    except (errors.Forbidden, errors.ChatAdminRequired):
        _NO_RIGHTS[chat_id] = time.monotonic() + NO_RIGHTS_COOLDOWN
    except Exception:
        return


@nand.on_message(filters.group & filters.create(_own_command_filter), group=-1)
async def delete_own_commands(client, message: Message):
    chat_id = message.chat.id
    if time.monotonic() < _NO_RIGHTS.get(chat_id, 0):
        return
    if not await is_cmddelete(chat_id):
        return
    asyncio.ensure_future(_delete_command(message))
