import asyncio
import errno
import os
import shutil
import sqlite3
import time

from ..logging import LOGGER

WORK_DIRS = ("downloads", "cache", "playback")
SESSION_FILES = ("ShrutixMusic.session",)
MEGABYTE = 1024 * 1024


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


MIN_FREE_MB = _int_env("MIN_FREE_MB", 400)
MAX_CACHE_MB = _int_env("MAX_CACHE_MB", 2048)
FILE_TTL_MIN = _int_env("FILE_TTL_MIN", 120)
JANITOR_INTERVAL = _int_env("JANITOR_INTERVAL", 300)
RECENT_GUARD = 300
RECENT_GUARD_AGGRESSIVE = 60


def free_bytes(path="."):
    try:
        return shutil.disk_usage(os.path.abspath(path)).free
    except OSError:
        return None


def is_enospc(exc):
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return True
    return "disk is full" in str(exc).lower()


def _silent_remove(path):
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def _inside_work_dirs(path):
    full = os.path.abspath(str(path))
    for name in WORK_DIRS:
        if full.startswith(os.path.abspath(name) + os.sep):
            return True
    return False


def discard_file(path):
    if not path:
        return False
    if not _inside_work_dirs(path):
        return False
    removed = _silent_remove(path)
    _silent_remove(f"{path}.temp")
    return removed


def _iter_files():
    for name in WORK_DIRS:
        base = os.path.abspath(name)
        if not os.path.isdir(base):
            continue
        for root, _dirs, files in os.walk(base):
            for file in files:
                full = os.path.join(root, file)
                try:
                    stat = os.stat(full)
                except OSError:
                    continue
                yield full, stat.st_size, stat.st_mtime


def protected_paths():
    keep = set()
    try:
        from config import autoclean
        from ShrutixMusic import misc

        for entry in list(autoclean):
            keep.add(os.path.abspath(str(entry)))
        for queue in list(getattr(misc, "db", {}).values()):
            for item in list(queue or []):
                for key in ("file", "speed_path"):
                    value = item.get(key)
                    if value:
                        keep.add(os.path.abspath(str(value)))
    except Exception as exc:
        LOGGER(__name__).warning("Could not read active queues: %s", exc)
    return keep


def cleanup(startup=False, aggressive=False):
    now = time.time()
    keep = set() if startup else protected_paths()
    guard = 0 if startup else (RECENT_GUARD_AGGRESSIVE if aggressive else RECENT_GUARD)
    ttl = 0 if (startup or aggressive) else FILE_TTL_MIN * 60
    entries = sorted(_iter_files(), key=lambda entry: entry[2])
    removed = 0
    freed = 0
    candidates = []
    total = 0
    for path, size, mtime in entries:
        total += size
        if path in keep or now - mtime < guard:
            continue
        if now - mtime >= ttl:
            if _silent_remove(path):
                removed += 1
                freed += size
                total -= size
            continue
        candidates.append((path, size))
    limit = MAX_CACHE_MB * MEGABYTE
    floor = MIN_FREE_MB * MEGABYTE
    free_now = free_bytes()
    for path, size in candidates:
        over_cache = total > limit
        low_disk = free_now is not None and free_now + freed < floor
        if not over_cache and not low_disk:
            break
        if _silent_remove(path):
            removed += 1
            freed += size
            total -= size
    if removed:
        LOGGER(__name__).info(
            "Storage cleanup removed %s file(s), freed %.1f MB", removed, freed / MEGABYTE
        )
    return removed, freed


def ensure_space(required=0):
    free = free_bytes()
    if free is None:
        return True
    if free >= MIN_FREE_MB * MEGABYTE + required:
        return True
    cleanup(aggressive=True)
    free = free_bytes()
    if free is None:
        return True
    return free >= required + (MIN_FREE_MB // 4) * MEGABYTE


def reclaim():
    return cleanup(aggressive=True)


def repair_sessions():
    for base in SESSION_FILES:
        path = os.path.abspath(base)
        if not os.path.isfile(path):
            continue
        healthy = False
        try:
            conn = sqlite3.connect(path, timeout=5)
            try:
                row = conn.execute("PRAGMA integrity_check").fetchone()
                healthy = bool(row) and row[0] == "ok"
            finally:
                conn.close()
        except sqlite3.Error:
            healthy = False
        if not healthy:
            for suffix in ("", "-journal", "-wal", "-shm"):
                _silent_remove(path + suffix)
            LOGGER(__name__).warning(
                "Session database %s was corrupted and has been reset.", base
            )


async def janitor():
    loop = asyncio.get_running_loop()
    while True:
        try:
            await asyncio.sleep(JANITOR_INTERVAL)
            await loop.run_in_executor(None, cleanup)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOGGER(__name__).warning("Storage janitor pass failed: %s", exc)
