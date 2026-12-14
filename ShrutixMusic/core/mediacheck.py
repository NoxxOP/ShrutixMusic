import asyncio
import json
import os
import time

import psutil

from ..logging import LOGGER

REMOTE_PREFIXES = ("http://", "https://", "rtmp://", "rtmps://", "rtsp://")
PROBE_TIMEOUT = 25
PROBE_REAP_AGE = 8


def is_remote(source):
    return str(source).lower().startswith(REMOTE_PREFIXES)


def reap_stale_probes(max_age=PROBE_REAP_AGE):
    killed = 0
    now = time.time()
    try:
        children = psutil.Process().children(recursive=True)
    except psutil.Error:
        return 0
    for child in children:
        try:
            if child.name() != "ffprobe":
                continue
            if now - child.create_time() < max_age:
                continue
            child.kill()
            killed += 1
        except psutil.Error:
            continue
    if killed:
        LOGGER(__name__).warning("Killed %s stuck ffprobe process(es)", killed)
    return killed


async def _terminate(proc):
    try:
        proc.kill()
    except (ProcessLookupError, OSError):
        pass
    try:
        await asyncio.wait_for(proc.wait(), 3)
    except Exception:
        pass


async def _ffprobe(source, timeout):
    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(source),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except BaseException:
        await _terminate(proc)
        raise
    if proc.returncode != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


async def validate_local_media(path, timeout=PROBE_TIMEOUT):
    if not path or is_remote(path):
        return True
    path = str(path)
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return False
    try:
        info = await _ffprobe(path, timeout)
    except asyncio.TimeoutError:
        LOGGER(__name__).warning("ffprobe timed out for %s; skipping validation", path)
        return True
    except OSError:
        return True
    return bool(info and info.get("streams"))
