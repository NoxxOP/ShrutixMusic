import asyncio
import os
import re
from typing import Union
import yt_dlp
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message
from py_yt import VideosSearch, Playlist
import aiohttp
import time
from urllib.parse import urlencode
from uuid import uuid4

from ShrutixMusic.logging import LOGGER
from ShrutixMusic.core.storage import ensure_space, free_bytes, is_enospc, reclaim
from ShrutixMusic.core.error_logger import (
    format_report,
    key_state,
    mask,
    remember_failure,
    send_log,
)

API_URL = os.environ.get("SHRUTI_API_URL", "https://api.shrutibots.in")

API_KEY = os.environ.get("SHRUTI_API_KEY", "YOUR_API_KEY")  ## Get This API KEY FROM https://dash.shrutibots.in                                                    

DOWNLOAD_DIR = "downloads"


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _env_dir(name: str) -> str:
    value = os.environ.get(name, "").strip()
    return os.path.abspath(os.path.expanduser(value)) if value else ""


AUDIO_DOWNLOAD_PATH = _env_dir("AUDIO_DOWNLOAD_PATH")
VIDEO_DOWNLOAD_PATH = _env_dir("VIDEO_DOWNLOAD_PATH")
AUDIO_EXTENSIONS = ("webm", "m4a", "mp3", "ogg")
VIDEO_EXTENSIONS = ("mp4", "mkv", "webm")


def is_external_path(path) -> bool:
    if not path:
        return False
    full = os.path.abspath(str(path))
    for base in (AUDIO_DOWNLOAD_PATH, VIDEO_DOWNLOAD_PATH):
        if base and full.startswith(base + os.sep):
            return True
    return False


def _find_external(directory: str, video_id: str, extensions, resp=None):
    names = []
    if resp is not None:
        disposition = resp.content_disposition
        if disposition and disposition.filename:
            name = os.path.basename(disposition.filename)
            if name.startswith(video_id + "."):
                names.append(name)
    names.extend(f"{video_id}.{ext}" for ext in extensions)
    for name in names:
        path = os.path.join(directory, name)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
    return None


def time_to_seconds(time):
    stringt = str(time)
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(stringt.split(":"))))


LIVE_PROBE_TIMEOUT = int(os.environ.get("SHRUTI_LIVE_PROBE_TIMEOUT", "45"))
LIVE_TASK_TTL = 90
_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")
_live_tasks = {}


async def _live_url(video_id: str, kind: str):
    if API_KEY in ("", "YOUR_API_KEY"):
        return None
    params = {"type": kind, "api_key": API_KEY}
    url = f"{API_URL}/stream/live/{video_id}"
    started = time.monotonic()

    async def _probe():
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=None, sock_connect=10),
            ) as resp:
                if resp.status != 200:
                    body = (await resp.text(errors="replace"))[:200]
                    return f"HTTP {resp.status}: {body}"
                content_type = (resp.headers.get("Content-Type") or "").lower()
                if "json" in content_type or "text/html" in content_type:
                    return f"non-media response ({content_type})"
                first = await resp.content.readany()
                if not first:
                    return "empty stream"
                return None

    try:
        problem = await asyncio.wait_for(_probe(), LIVE_PROBE_TIMEOUT)
    except asyncio.TimeoutError:
        problem = f"no first byte within {LIVE_PROBE_TIMEOUT}s"
    except Exception as e:
        problem = f"{type(e).__name__}: {e}"

    if problem:
        LOGGER(__name__).warning(
            "Live stream unavailable for %s [%s] after %.1fs (%s), falling back to download",
            video_id,
            kind,
            time.monotonic() - started,
            problem,
        )
        return None
    LOGGER(__name__).info(
        "Live stream ready for %s [%s] in %.2fs", video_id, kind, time.monotonic() - started
    )
    return f"{url}?{urlencode(params)}"


def _live_task(video_id: str, kind: str):
    now = time.monotonic()
    for key in [
        key
        for key, (created, task) in _live_tasks.items()
        if task.done() and now - created > LIVE_TASK_TTL
    ]:
        _live_tasks.pop(key, None)
    entry = _live_tasks.get((video_id, kind))
    if entry:
        return entry[1]
    task = asyncio.ensure_future(_live_url(video_id, kind))
    _live_tasks[(video_id, kind)] = (now, task)
    return task


def _extract_id(source):
    text = str(source or "").strip()
    match = _ID_RE.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        return text
    return None


def _cached_path(video_id: str, kind: str):
    is_audio = kind == "audio"
    external = AUDIO_DOWNLOAD_PATH if is_audio else VIDEO_DOWNLOAD_PATH
    extensions = AUDIO_EXTENSIONS if is_audio else VIDEO_EXTENSIONS
    if external:
        found = _find_external(external, video_id, extensions)
        if found:
            return found
    path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{'mp3' if is_audio else 'mp4'}")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    return None


def prefetch_live(source, video=False):
    video_id = _extract_id(source)
    if not video_id or API_KEY in ("", "YOUR_API_KEY"):
        return
    kind = "video" if video else "audio"
    if _cached_path(video_id, kind):
        return
    try:
        _live_task(video_id, kind)
    except RuntimeError:
        return


async def _download_media(link: str, kind: str, timeout: int, allow_live: bool = False) -> str:
    video_id = link.split("v=")[-1].split("&")[0] if "v=" in link else link
    if not video_id or len(video_id) < 3:
        remember_failure(
            str(video_id),
            {"stage": "validate", "reason": f"Invalid video id from link: {link!r}"},
        )
        return None

    is_audio = kind == "audio"
    external = AUDIO_DOWNLOAD_PATH if is_audio else VIDEO_DOWNLOAD_PATH
    extensions = AUDIO_EXTENSIONS if is_audio else VIDEO_EXTENSIONS

    if external:
        found = _find_external(external, video_id, extensions)
        if found:
            return found

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{'mp3' if is_audio else 'mp4'}")
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return file_path

    if allow_live:
        live = await asyncio.shield(_live_task(video_id, kind))
        if live:
            return live

    temp_path = f"{file_path}.{uuid4().hex[:8]}.part"
    expected = 0
    request_url = f"{API_URL}/download"
    params = {"url": video_id, "type": kind, "api_key": API_KEY}
    report = {
        "stage": "download",
        "video_id": video_id,
        "type": kind,
        "request": f"GET {request_url}?url={video_id}&type={kind}&api_key=***",
        "api_key": key_state(API_KEY),
        "timeout": f"{timeout}s",
        "save_path": os.path.abspath(file_path),
    }
    started = time.monotonic()
    if API_KEY in ("", "YOUR_API_KEY"):
        report["reason"] = "SHRUTI_API_KEY is not configured"
        remember_failure(video_id, report)
        return None

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                request_url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                report["http_status"] = resp.status
                report["content_type"] = resp.headers.get("Content-Type")
                report["content_length"] = resp.headers.get("Content-Length")
                if resp.status != 200:
                    body = await resp.text(errors="replace")
                    report["reason"] = "API returned a non-200 response"
                    report["response_body"] = body[:500]
                    report["elapsed"] = f"{time.monotonic() - started:.2f}s"
                    remember_failure(video_id, report)
                    return None
                if external:
                    found = _find_external(external, video_id, extensions, resp)
                    if found:
                        return found
                content_type = (resp.headers.get("Content-Type") or "").lower()
                if "json" in content_type or "text/html" in content_type:
                    report["reason"] = "API returned a non-media response"
                    report["response_body"] = (await resp.text(errors="replace"))[:500]
                    report["elapsed"] = f"{time.monotonic() - started:.2f}s"
                    remember_failure(video_id, report)
                    return None
                if not resp.headers.get("Content-Encoding"):
                    expected = resp.content_length or 0
                loop = asyncio.get_running_loop()
                if not await loop.run_in_executor(None, ensure_space, expected):
                    report["reason"] = "Not enough free disk space for the download"
                    report["free_bytes"] = free_bytes()
                    report["elapsed"] = f"{time.monotonic() - started:.2f}s"
                    remember_failure(video_id, report)
                    return None
                try:
                    with open(temp_path, "wb") as f:
                        async for chunk in resp.content.iter_chunked(131072):
                            f.write(chunk)
                except BaseException:
                    _remove_quietly(temp_path)
                    raise
        size = os.path.getsize(temp_path) if os.path.exists(temp_path) else 0
        if size > 0 and (not expected or size == expected):
            os.replace(temp_path, file_path)
            return file_path
        _remove_quietly(temp_path)
        report["reason"] = "API replied 200 but the downloaded file is empty, incomplete or missing"
        report["expected_size"] = expected
        report["file_size"] = size
        report["elapsed"] = f"{time.monotonic() - started:.2f}s"
        remember_failure(video_id, report)
        return None
    except asyncio.TimeoutError as e:
        report["reason"] = f"Request timed out after {timeout}s"
        report["exception"] = f"{type(e).__name__}: {e}"
    except aiohttp.ClientError as e:
        report["reason"] = "Network/connection error while calling the API"
        report["exception"] = f"{type(e).__name__}: {e}"
    except OSError as e:
        report["reason"] = "Filesystem error while saving the download"
        report["exception"] = f"{type(e).__name__}: {e}"
        if is_enospc(e):
            await asyncio.get_running_loop().run_in_executor(None, reclaim)
    except Exception as e:
        report["reason"] = "Unexpected error during download"
        report["exception"] = f"{type(e).__name__}: {e}"
    report["elapsed"] = f"{time.monotonic() - started:.2f}s"
    remember_failure(video_id, report)
    _remove_quietly(temp_path)
    return None


async def download_song(link: str, allow_live: bool = False) -> str:
    return await _download_media(link, "audio", 300, allow_live)


async def download_video(link: str, allow_live: bool = False) -> str:
    return await _download_media(link, "video", 600, allow_live)


AUTOPLAY_REQUEST_TIMEOUT = 20
AUTOPLAY_MAX_RETRIES = 3
AUTOPLAY_RETRY_DELAY = 1
AUTOPLAY_RETRYABLE_STATUS = (408, 425, 429, 500, 502, 503, 504)


async def get_autoplay(
    video_id: str,
    timeout: int = AUTOPLAY_REQUEST_TIMEOUT,
    retries: int = AUTOPLAY_MAX_RETRIES,
    seed_id: str = None,
) -> list:
    video_id = video_id.split("v=")[-1].split("&")[0] if "v=" in video_id else video_id
    if not video_id or len(video_id) < 3:
        return []

    params = {"video_id": video_id, "api_key": API_KEY}
    if seed_id and seed_id != video_id:
        params["seed_id"] = seed_id

    report = {
        "stage": "autoplay",
        "video_id": video_id,
        "request": mask(f"GET {API_URL}/autoplay?video_id={video_id}&api_key=***"),
        "api_key": key_state(API_KEY),
        "timeout": f"{timeout}s",
    }
    if API_KEY in ("", "YOUR_API_KEY"):
        report["reason"] = "SHRUTI_API_KEY is not configured"
        await send_log(format_report("Autoplay API request failed", report))
        return []

    attempt = 0
    while attempt < retries:
        attempt += 1
        report["attempts"] = f"{attempt}/{retries}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{API_URL}/autoplay",
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as resp:
                    report["http_status"] = resp.status
                    if resp.status == 200:
                        data = await resp.json()
                        return data.get("tracks", [])
                    report["reason"] = "API returned a non-200 response"
                    report["response_body"] = (await resp.text(errors="replace"))[:500]
                    if resp.status in AUTOPLAY_RETRYABLE_STATUS and attempt < retries:
                        await asyncio.sleep(AUTOPLAY_RETRY_DELAY)
                        continue
                    break
        except (asyncio.TimeoutError, aiohttp.ClientError) as e:
            report["reason"] = "Timeout or network error while calling the API"
            report["exception"] = f"{type(e).__name__}: {e}"
            if attempt < retries:
                await asyncio.sleep(AUTOPLAY_RETRY_DELAY)
                continue
            break
        except Exception as e:
            report["reason"] = "Unexpected error (bad JSON or similar)"
            report["exception"] = f"{type(e).__name__}: {e}"
            break

    await send_log(format_report("Autoplay API request failed", report))
    return []


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        return bool(re.search(self.regex, link))

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            if message.entities:
                for entity in message.entities:
                    if entity.type == MessageEntityType.URL:
                        text = message.text or message.caption
                        return text[entity.offset: entity.offset + entity.length]
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == MessageEntityType.TEXT_LINK:
                        return entity.url
        return None

    async def details(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
            duration_min = result["duration"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
            vidid = result["id"]
            duration_sec = int(time_to_seconds(duration_min)) if duration_min else 0
        return title, duration_min, duration_sec, thumbnail, vidid

    async def title(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["title"]

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["duration"]

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            return result["thumbnails"][0]["url"].split("?")[0]

    async def video(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            downloaded_file = await download_video(link, allow_live=True)
            if downloaded_file:
                return 1, downloaded_file
            return 0, "Video download failed"
        except Exception as e:
            return 0, f"Video download error: {e}"

    def prefetch(self, source, video=False):
        prefetch_live(source, video)

    async def local(self, vidid: str, video: bool = False):
        link = self.base + vidid
        try:
            if video:
                return await download_video(link, allow_live=False)
            return await download_song(link, allow_live=False)
        except Exception:
            return None

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            plist = await Playlist.get(link)
        except Exception:
            return []
        videos = plist.get("videos") or []
        ids = []
        for data in videos[:limit]:
            if not data:
                continue
            vid = data.get("id")
            if not vid:
                continue
            ids.append(vid)
        return ids

    async def track(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        results = VideosSearch(link, limit=1)
        for result in (await results.next())["result"]:
            title = result["title"]
            duration_min = result["duration"]
            vidid = result["id"]
            yturl = result["link"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
        track_details = {
            "title": title,
            "link": yturl,
            "vidid": vidid,
            "duration_min": duration_min,
            "thumb": thumbnail,
        }
        return track_details, vidid

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {"quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        with ydl:
            formats_available = []
            r = ydl.extract_info(link, download=False)
            for format in r["formats"]:
                try:
                    if "dash" not in str(format["format"]).lower():
                        formats_available.append(
                            {
                                "format": format["format"],
                                "filesize": format.get("filesize"),
                                "format_id": format["format_id"],
                                "ext": format["ext"],
                                "format_note": format["format_note"],
                                "yturl": link,
                            }
                        )
                except Exception:
                    continue
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        a = VideosSearch(link, limit=10)
        result = (await a.next()).get("result")
        title = result[query_type]["title"]
        duration_min = result[query_type]["duration"]
        vidid = result[query_type]["id"]
        thumbnail = result[query_type]["thumbnails"][0]["url"].split("?")[0]
        return title, duration_min, thumbnail, vidid

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
        live: Union[bool, None] = None,
    ) -> str:
        if videoid:
            link = self.base + link
        if live is None:
            allow_live = mystic is not None and not songaudio and not songvideo
        else:
            allow_live = bool(live)
        try:
            if video:
                downloaded_file = await download_video(link, allow_live)
            else:
                downloaded_file = await download_song(link, allow_live)
            if downloaded_file:
                return downloaded_file, True
            return None, False
        except Exception:
            return None, False


YouTube = YouTubeAPI()
