import asyncio

from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import (
    ChannelInvalid,
    ChannelPrivate,
    ChatAdminRequired,
    InviteRequestSent,
    PeerIdInvalid,
    RPCError,
    UserAlreadyParticipant,
    UserNotParticipant,
)
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ShrutixMusic import LOGGER, YouTube, nand
from ShrutixMusic.misc import SUDOERS
from ShrutixMusic.utils.database import (
    get_assistant,
    get_cmode,
    get_lang,
    get_playmode,
    get_playtype,
    is_active_chat,
    is_maintenance,
)
from ShrutixMusic.utils.inline import botplaylist_markup
from config import PLAYLIST_IMG_URL, SUPPORT_CHAT, adminlist
from strings import get_string

links = {}

def _write_forbidden(error, chat_id):
    if getattr(error, "ID", None) != "CHAT_WRITE_FORBIDDEN":
        return False
    LOGGER(__name__).warning(
        "Cannot send messages in chat %s (CHAT_WRITE_FORBIDDEN); ignoring the command.",
        chat_id,
    )
    return True



async def _prime_peer(userbot):
    username = getattr(userbot, "username", None)
    if not username:
        return
    try:
        await nand.get_users(username)
    except Exception:
        pass


async def _assistant_member(userbot, chat_id):
    for attempt in range(2):
        try:
            return await nand.get_chat_member(chat_id, userbot.id)
        except (PeerIdInvalid, KeyError):
            if attempt == 0:
                await _prime_peer(userbot)
    try:
        return await userbot.get_chat_member(chat_id, "me")
    except (PeerIdInvalid, KeyError, ChannelInvalid, ChannelPrivate):
        raise UserNotParticipant()


PENDING_TRACKS = {}


async def _silent_delete(message):
    try:
        await message.delete()
    except Exception:
        pass


async def _track_then_prefetch(source, video, prefetch):
    result = await YouTube.track(source)
    if prefetch:
        YouTube.prefetch(result[1], video)
    return result


def _drop_pending(key):
    PENDING_TRACKS.pop(key, None)


def _consume(task):
    if not task.cancelled():
        task.exception()


def PlayWrapper(command):
    async def run(client, message):
        language = await get_lang(message.chat.id)
        _ = get_string(language)
        if message.sender_chat:
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="ʜᴏᴡ ᴛᴏ ғɪx ?",
                            callback_data="AnonymousAdmin",
                        ),
                    ]
                ]
            )
            return await message.reply_text(_["general_3"], reply_markup=upl)

        if await is_maintenance() is False:
            if message.from_user.id not in SUDOERS:
                return await message.reply_text(
                    text=f"{nand.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ <a href={SUPPORT_CHAT}>sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a> ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                )

        asyncio.ensure_future(_silent_delete(message))

        audio_telegram = (
            (message.reply_to_message.audio or message.reply_to_message.voice)
            if message.reply_to_message
            else None
        )
        video_telegram = (
            (message.reply_to_message.video or message.reply_to_message.document)
            if message.reply_to_message
            else None
        )
        url = await YouTube.url(message)
        if (
            url
            and message.command[0][0] != "c"
            and "playlist" not in url
            and not await is_active_chat(message.chat.id)
        ):
            YouTube.prefetch(url, message.command[0][0] == "v")
        if audio_telegram is None and video_telegram is None:
            source = None
            if url:
                if "playlist" not in url and await YouTube.exists(url):
                    source = url
            else:
                parts = (message.text or "").split(None, 1)
                if len(parts) > 1:
                    source = parts[1]
                    if "-v" in source:
                        source = source.replace("-v", "")
            if source:
                key = (message.chat.id, message.id)
                should_prefetch = message.command[0][0] != "c" and not await is_active_chat(
                    message.chat.id
                )
                task = asyncio.ensure_future(
                    _track_then_prefetch(
                        source, message.command[0][0] == "v", should_prefetch
                    )
                )
                task.add_done_callback(_consume)
                PENDING_TRACKS[key] = task
                asyncio.get_running_loop().call_later(120, _drop_pending, key)
        if audio_telegram is None and video_telegram is None and url is None:
            if len(message.command) < 2:
                if "stream" in message.command:
                    return await message.reply_text(_["str_1"])
                buttons = botplaylist_markup(_)
                return await message.reply_photo(
                    photo=PLAYLIST_IMG_URL,
                    caption=_["play_18"],
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
        if message.command[0][0] == "c":
            chat_id = await get_cmode(message.chat.id)
            if chat_id is None:
                return await message.reply_text(_["setting_7"])
            try:
                chat = await nand.get_chat(chat_id)
            except:
                return await message.reply_text(_["cplay_4"])
            channel = chat.title
        else:
            chat_id = message.chat.id
            channel = None
        playmode = await get_playmode(message.chat.id)
        playty = await get_playtype(message.chat.id)
        if playty != "Everyone":
            if message.from_user.id not in SUDOERS:
                admins = adminlist.get(message.chat.id)
                if not admins:
                    return await message.reply_text(_["admin_13"])
                else:
                    if message.from_user.id not in admins:
                        return await message.reply_text(_["play_4"])
        if message.command[0][0] == "v":
            video = True
        else:
            if "-v" in message.text:
                video = True
            else:
                video = True if message.command[0][1] == "v" else None
        if message.command[0][-1] == "e":
            if not await is_active_chat(chat_id):
                return await message.reply_text(_["play_16"])
            fplay = True
        else:
            fplay = None

        if not await is_active_chat(chat_id):
            userbot = await get_assistant(chat_id)
            try:
                try:
                    get = await _assistant_member(userbot, chat_id)
                except ChatAdminRequired:
                    return await message.reply_text(_["call_1"])
                if (
                    get.status == ChatMemberStatus.BANNED
                    or get.status == ChatMemberStatus.RESTRICTED
                ):
                    return await message.reply_text(
                        _["call_2"].format(
                            nand.mention, userbot.id, userbot.name, userbot.username
                        )
                    )
            except UserNotParticipant:
                if chat_id in links:
                    invitelink = links[chat_id]
                else:
                    if message.chat.username:
                        invitelink = message.chat.username
                        try:
                            await userbot.resolve_peer(invitelink)
                        except:
                            pass
                    else:
                        try:
                            invitelink = await nand.export_chat_invite_link(chat_id)
                        except ChatAdminRequired:
                            return await message.reply_text(_["call_1"])
                        except Exception as e:
                            return await message.reply_text(
                                _["call_3"].format(nand.mention, type(e).__name__)
                            )

                if invitelink.startswith("https://t.me/+"):
                    invitelink = invitelink.replace(
                        "https://t.me/+", "https://t.me/joinchat/"
                    )
                myu = await message.reply_text(_["call_4"].format(nand.mention))
                try:
                    await asyncio.sleep(1)
                    await userbot.join_chat(invitelink)
                except InviteRequestSent:
                    try:
                        await nand.approve_chat_join_request(chat_id, userbot.id)
                    except Exception as e:
                        return await message.reply_text(
                            _["call_3"].format(nand.mention, type(e).__name__)
                        )
                    await asyncio.sleep(3)
                    await myu.edit(_["call_5"].format(nand.mention))
                except UserAlreadyParticipant:
                    pass
                except Exception as e:
                    return await message.reply_text(
                        _["call_3"].format(nand.mention, type(e).__name__)
                    )

                links[chat_id] = invitelink

                try:
                    await userbot.resolve_peer(chat_id)
                except:
                    pass

        return await command(
            client,
            message,
            _,
            chat_id,
            video,
            channel,
            playmode,
            url,
            fplay,
        )

    async def wrapper(client, message):
        try:
            return await run(client, message)
        except RPCError as e:
            if not _write_forbidden(e, message.chat.id):
                raise

    return wrapper
