import math
import random
import re

from pyrogram import enums, errors, types

from ShrutixMusic.logging import LOGGER
from ShrutixMusic.misc import db
from ShrutixMusic.utils.database import (
    get_lang,
    is_autoplay,
    is_clean_mode,
    is_thumb_enabled,
)
from ShrutixMusic.utils.formatters import seconds_to_min, small_caps, time_to_seconds
from strings import get_string

_TAG_RE = re.compile(r"<(/?)(b|a|code)(?:\s+href=([^>]+))?>", re.IGNORECASE)

_consumed = set()
_last_now_playing = {}

_FORBIDDEN = (errors.ChatSendPhotosForbidden, errors.ChatSendMediaForbidden)


async def _lang(chat_id):
    return get_string(await get_lang(chat_id))


def _parse_inline(segment):
    parts = []
    stack = []
    pos = 0

    for m in _TAG_RE.finditer(segment):
        if m.start() > pos:
            parts.append(segment[pos : m.start()])
        pos = m.end()

        closing, tag, href = m.group(1), m.group(2).lower(), m.group(3)

        if not closing:
            stack.append((tag, href.strip("\"'") if href else None, len(parts)))
        elif stack and stack[-1][0] == tag:
            open_tag, url, start = stack.pop()
            inner = parts[start:]
            del parts[start:]
            inner = inner[0] if len(inner) == 1 else inner if inner else ""
            if open_tag == "b":
                parts.append(types.RichTextBold(text=inner))
            elif open_tag == "code":
                parts.append(types.RichTextCode(text=inner))
            else:
                parts.append(types.RichTextUrl(text=inner, url=url))

    if pos < len(segment):
        parts.append(segment[pos:])

    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else parts


def _balance_lines(caption_html):
    lines = []
    carry = False
    for line in caption_html.split("\n"):
        if not line:
            lines.append(line)
            continue
        if carry:
            line = "<b>" + line
        opened = len(re.findall(r"<b>", line, re.IGNORECASE))
        closed = len(re.findall(r"</b>", line, re.IGNORECASE))
        carry = opened > closed
        if carry:
            line += "</b>"
        lines.append(line)
    return lines


def _html_caption_to_blocks(caption_html):
    return [
        types.InputRichBlockParagraph(text=_parse_inline(line))
        for line in _balance_lines(caption_html)
    ]


def _progress_line(played, dur):
    played_sec = time_to_seconds(played)
    duration_sec = time_to_seconds(dur)
    percentage = (played_sec / duration_sec) * 100 if duration_sec else 0
    bar_length = 12
    position = min(max(math.floor(percentage / 100 * bar_length), 0), bar_length)
    bar = f"{'━' * position}●{'─' * (bar_length - position)}"
    return f"{played}  {bar}  {dur}"


def _progress_row(played, dur, style):
    return types.InputRichBlockButtons(
        buttons=[
            types.RichMessageButton(
                text=_progress_line(played, dur),
                style=style,
                callback_data="GetTimer",
            )
        ],
        align="center",
    )


def _queue_len(chat_id):
    tracks = db.get(chat_id)
    return max(len(tracks) - 1, 0) if tracks else 0


def _playback_styles():
    palette = random.sample(
        [enums.ButtonStyle.PRIMARY, enums.ButtonStyle.SUCCESS, enums.ButtonStyle.DANGER],
        3,
    )
    return [palette[0], palette[1], palette[2], palette[0], palette[0], palette[2]]


def _control_rows(_, chat_id, playing, styles, autoplay_on, end_style):
    replay_style, toggle_style, skip_style, queue_style = styles
    toggle_style = toggle_style if playing else replay_style

    def padded(text):
        return f"\u2009{small_caps(text)}\u2009"

    toggle = (
        types.RichMessageButton(
            text=padded(_["RICH_BTN_PAUSE"]),
            style=toggle_style,
            callback_data=f"ADMIN Pause|{chat_id}",
        )
        if playing
        else types.RichMessageButton(
            text=padded(_["RICH_BTN_RESUME"]),
            style=toggle_style,
            callback_data=f"ADMIN Resume|{chat_id}",
        )
    )
    return [
        types.InputRichBlockButtons(
            buttons=[
                types.RichMessageButton(
                    text=padded(_["RICH_BTN_REPLAY"]),
                    style=replay_style,
                    callback_data=f"ADMIN Replay|{chat_id}",
                ),
                toggle,
                types.RichMessageButton(
                    text=padded(_["RICH_BTN_SKIP"]),
                    style=skip_style,
                    callback_data=f"ADMIN Skip|{chat_id}",
                ),
            ],
            align="center",
        ),
        types.InputRichBlockButtons(
            buttons=[
                types.RichMessageButton(
                    text=padded(_["RICH_BTN_QUEUE"].format(_queue_len(chat_id))),
                    style=queue_style,
                    callback_data=f"nowplaying_queue {chat_id}",
                ),
                types.RichMessageButton(
                    text=padded(_["RICH_BTN_END_QUEUE"]),
                    style=end_style,
                    callback_data=f"ADMIN Stop|{chat_id}",
                ),
                types.RichMessageButton(
                    text=padded(_["RICH_BTN_AUTOPLAY_ON"] if autoplay_on else _["RICH_BTN_AUTOPLAY_OFF"]),
                    style=toggle_style if autoplay_on else queue_style,
                    callback_data=f"nowplaying_autoplay {chat_id}",
                ),
            ],
            align="center",
        ),
    ]


def _legacy_compact_blocks(_, caption_html, chat_id):
    lines = [line.strip() for line in caption_html.splitlines() if line.strip()]
    if len(lines) < 4:
        return _html_caption_to_blocks(caption_html)

    title_match = re.search(r"<a\b[^>]*>.*?</a>", lines[1], re.IGNORECASE)
    title_html = (
        title_match.group(0)
        if title_match
        else re.sub(r"</?b>", "", lines[1], flags=re.IGNORECASE).strip()
    )

    details = []
    for line in lines[2:4]:
        line = re.sub(r"</?b>", "", line, flags=re.IGNORECASE)
        line = re.sub(r"^[^\w<]+", "", line, flags=re.UNICODE).strip()
        details.append(line.split(":", 1)[-1].strip())

    current = db.get(chat_id)
    requester_id = current[0].get("user_id") if current else None
    requester = (
        types.RichTextUrl(
            text=details[1],
            url=f"tg://user?id={requester_id}",
        )
        if requester_id
        else details[1]
    )

    return [
        types.InputRichBlockSectionHeading(
            text=types.RichTextBold(text=_["RICH_NOW_PLAYING"]),
            size=1,
        ),
        types.InputRichBlockSectionHeading(
            text=_parse_inline(title_html),
            size=2,
        ),
        types.InputRichBlockParagraph(
            text=["⏱ ", details[0], "  ·  👤 ", requester]
        ),
    ]

_LAYOUT = {"card": True}
_DURATION_RE = re.compile(r"\d+(?::\d+)+")


def _pretty_duration(text):
    match = _DURATION_RE.search(text or "")
    if not match:
        return (text or "").strip()
    seconds = 0
    for part in match.group(0).split(":"):
        seconds = seconds * 60 + int(part)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def _italic(content):
    cls = getattr(types, "RichTextItalic", None)
    return cls(text=content) if cls else content


def _table_cell(text):
    return types.RichBlockTableCell(text=text, align="left", valign="middle")


def _extract_now_playing(caption_html, chat_id):
    lines = [line.strip() for line in caption_html.splitlines() if line.strip()]
    if len(lines) < 4:
        return None
    title_match = re.search(r"<a\b[^>]*>.*?</a>", lines[1], re.IGNORECASE)
    title_html = (
        title_match.group(0)
        if title_match
        else re.sub(r"</?b>", "", lines[1], flags=re.IGNORECASE).strip()
    )
    details = []
    for line in lines[2:4]:
        line = re.sub(r"</?b>", "", line, flags=re.IGNORECASE)
        line = re.sub(r"^[^\w<]+", "", line, flags=re.UNICODE).strip()
        details.append(line.split(":", 1)[-1].strip())
    current = db.get(chat_id)
    requester_id = None
    if current and current[0].get("by") != "Autoplay":
        requester_id = current[0].get("user_id")
    return title_html, details[0], details[1], requester_id


def _card_now_playing_blocks(_, caption_html, chat_id):
    parsed = _extract_now_playing(caption_html, chat_id)
    if not parsed:
        return None
    title_html, duration, requester_name, requester_id = parsed
    current = db.get(chat_id)
    if current and current[0].get("by") == "Autoplay":
        requester_name = small_caps(requester_name)
    requester = types.RichTextBold(text=requester_name)
    if requester_id:
        requester = types.RichTextUrl(text=requester, url=f"tg://user?id={requester_id}")
    table = types.InputRichBlockTable(
        cells=[
            [
                _table_cell(types.RichTextBold(text=f"⏱ {small_caps(_['RICH_NP_DURATION'])}")),
                _table_cell(types.RichTextCode(text=small_caps(_pretty_duration(duration)))),
            ],
            [
                _table_cell(types.RichTextBold(text=f"🎧 {small_caps(_['RICH_NP_PLAYED_BY'])}")),
                _table_cell(requester),
            ],
        ],
        is_bordered=True,
        is_striped=True,
    )
    return [
        types.InputRichBlockSectionHeading(
            text=types.RichTextBold(text=f"🎵 {small_caps(_['RICH_NOW_PLAYING'])}"),
            size=3,
        ),
        types.InputRichBlockPullQuotation(
            text=_italic(types.RichTextBold(text=_parse_inline(title_html)))
        ),
        table,
    ]


def _compact_now_playing_blocks(_, caption_html, chat_id):
    if _LAYOUT["card"]:
        try:
            blocks = _card_now_playing_blocks(_, caption_html, chat_id)
        except (TypeError, AttributeError, ValueError, KeyError) as exc:
            _LAYOUT["card"] = False
            LOGGER(__name__).warning("Card layout unavailable, using compact layout: %s", exc)
        else:
            if blocks:
                return blocks
    return _legacy_compact_blocks(_, caption_html, chat_id)


def _is_layout_error(exc):
    return isinstance(exc, errors.BadRequest) and not isinstance(
        exc, errors.MessageNotModified
    )


async def _with_layout_fallback(build, action):
    try:
        return await action(build())
    except _FORBIDDEN:
        raise
    except Exception as exc:
        if not _LAYOUT["card"] or not _is_layout_error(exc):
            raise
        LOGGER(__name__).warning("Card layout rejected by Telegram (%s), retrying compact", exc)
        _LAYOUT["card"] = False
        try:
            return await action(build())
        except Exception:
            _LAYOUT["card"] = True
            raise


def build_now_playing_blocks(
    _, photo, caption_html, chat_id, played=None, dur=None, playing=True, autoplay_on=False
):
    blocks = [types.InputRichBlockPhoto(photo=types.InputMediaPhoto(photo))] if photo else []
    blocks += _compact_now_playing_blocks(_, caption_html, chat_id)
    styles = _playback_styles()
    if played and dur:
        blocks.append(_progress_row(played, dur, styles[4]))
    blocks += _control_rows(_, chat_id, playing, styles[:4], autoplay_on, styles[5])
    return blocks


def _message_key(message):
    return (message.chat.id, message.id)


def _strip_photo(blocks):
    return [b for b in blocks if not isinstance(b, types.InputRichBlockPhoto)]


async def _edit_rich(message, blocks):
    try:
        return await message.edit_text(
            rich_message=types.InputRichMessage(blocks=blocks)
        )
    except _FORBIDDEN:
        plain = _strip_photo(blocks)
        if len(plain) == len(blocks):
            raise
        return await message.edit_text(
            rich_message=types.InputRichMessage(blocks=plain)
        )


async def _try_deliver(client, target_chat_id, blocks, replace):
    rich = types.InputRichMessage(blocks=blocks)
    if replace is not None:
        try:
            edited = await replace.edit_text(rich_message=rich)
        except _FORBIDDEN:
            raise
        except Exception:
            try:
                await replace.delete()
            except Exception:
                pass
        else:
            _consumed.add(_message_key(replace))
            return edited or replace
    return await client.send_rich_message(target_chat_id, rich_message=rich)


async def _deliver(client, target_chat_id, blocks, replace=None):
    try:
        return await _try_deliver(client, target_chat_id, blocks, replace)
    except _FORBIDDEN:
        plain = _strip_photo(blocks)
        if len(plain) == len(blocks):
            raise
        return await _try_deliver(client, target_chat_id, plain, replace)


def caption_blocks(caption_html):
    return _html_caption_to_blocks(caption_html)


async def edit_rich(message, blocks):
    return await _edit_rich(message, blocks)


async def deliver_rich(client, target_chat_id, blocks, replace=None):
    result = await _deliver(client, target_chat_id, blocks, replace)
    if replace is not None:
        _consumed.discard(_message_key(replace))
    return result


async def _retire_previous(target_chat_id, new_message):
    if new_message is None:
        return
    previous = _last_now_playing.get(target_chat_id)
    _last_now_playing[target_chat_id] = new_message
    if previous is None or _message_key(previous) == _message_key(new_message):
        return
    if not await is_clean_mode(target_chat_id):
        return
    try:
        await previous.delete()
    except Exception:
        pass


async def release_mystic(mystic):
    if mystic is None:
        return
    key = _message_key(mystic)
    if key in _consumed:
        _consumed.discard(key)
        return
    try:
        await mystic.delete()
    except Exception:
        pass


async def send_now_playing_rich(
    client, chat_id, target_chat_id, photo, caption_html, replace=None
):
    _ = await _lang(chat_id)
    autoplay_on = await is_autoplay(chat_id)
    if not await is_thumb_enabled(target_chat_id):
        photo = None
    msg = await _with_layout_fallback(
        lambda: build_now_playing_blocks(
            _, photo, caption_html, chat_id, autoplay_on=autoplay_on
        ),
        lambda blocks: _deliver(client, target_chat_id, blocks, replace),
    )
    await _retire_previous(target_chat_id, msg)
    if db.get(chat_id):
        db[chat_id][0]["np_photo"] = photo
        db[chat_id][0]["np_caption"] = caption_html
    return msg


def build_queue_blocks(_, caption_html, chat_id, qid):
    blocks = _html_caption_to_blocks(caption_html)
    blocks.append(
        types.InputRichBlockButtons(
            buttons=[
                types.RichMessageButton(
                    text=_["RICH_BTN_PLAYNOW"],
                    style=enums.ButtonStyle.SUCCESS,
                    callback_data=f"ADMIN PlayNow|{chat_id}_{qid}",
                ),
            ],
            align="center",
        )
    )
    blocks.append(
        types.InputRichBlockButtons(
            buttons=[
                types.RichMessageButton(
                    text=_["RICH_BTN_SKIP"],
                    style=enums.ButtonStyle.PRIMARY,
                    callback_data=f"ADMIN Skip|{chat_id}",
                ),
                types.RichMessageButton(
                    text=_["RICH_BTN_END"],
                    style=enums.ButtonStyle.DANGER,
                    callback_data=f"ADMIN Stop|{chat_id}",
                ),
            ],
            align="center",
        )
    )
    return blocks


async def send_queue_rich(
    client, chat_id, target_chat_id, caption_html, qid, replace=None
):
    _ = await _lang(chat_id)
    blocks = build_queue_blocks(_, caption_html, chat_id, qid)
    return await _deliver(client, target_chat_id, blocks, replace)


async def update_now_playing_progress(mystic, chat_id, played, dur, playing=True):
    info = db.get(chat_id)
    if not info:
        return None
    photo = info[0].get("np_photo")
    caption_html = info[0].get("np_caption")
    if not caption_html:
        return None
    _ = await _lang(chat_id)
    autoplay_on = await is_autoplay(chat_id)
    return await _with_layout_fallback(
        lambda: build_now_playing_blocks(
            _, photo, caption_html, chat_id, played, dur, playing, autoplay_on
        ),
        lambda blocks: _edit_rich(mystic, blocks),
    )


async def set_now_playing_state(chat_id, playing):
    info = db.get(chat_id)
    if not info:
        return None
    mystic = info[0].get("mystic")
    photo = info[0].get("np_photo")
    caption_html = info[0].get("np_caption")
    if not mystic or not caption_html:
        return None
    played = seconds_to_min(info[0].get("played", 0)) or None
    dur = info[0].get("dur")
    _ = await _lang(chat_id)
    autoplay_on = await is_autoplay(chat_id)
    try:
        return await _with_layout_fallback(
            lambda: build_now_playing_blocks(
                _, photo, caption_html, chat_id, played, dur, playing, autoplay_on
            ),
            lambda blocks: _edit_rich(mystic, blocks),
        )
    except Exception:
        return None


