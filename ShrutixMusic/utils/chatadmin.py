from pyrogram.enums import ChatMemberStatus

from ShrutixMusic import nand
from ShrutixMusic.misc import SUDOERS


async def is_group_admin(chat_id, user_id):
    if user_id in SUDOERS:
        return True
    try:
        member = await nand.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
