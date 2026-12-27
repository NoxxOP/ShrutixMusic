# core

Low-level runtime components for Telegram clients, voice calls, storage, and diagnostics.

## Files

| File | Description |
| --- | --- |
| `bot.py` | Main Kurigram `Client` subclass (`Shruti`) handling startup, log group check, and safe message sending. |
| `call.py` | PyTgCalls wrapper (`Call`) managing voice chat join, skip, seek, speed, pause, resume, stop, and stream end events. |
| `dir.py` | Ensures required working directories (`downloads`, `cache`) exist and clears stale temp images. |
| `error_logger.py` | Formats and sends masked playback/API error reports to the configured log chat. |
| `git.py` | Git repository initialization, upstream fetch/update helpers, and requirement installer. |
| `mediacheck.py` | Runs bounded `ffprobe` validation on local media files and cleans up stale probe processes. |
| `mongo.py` | Async Motor MongoDB client initialization. |
| `storage.py` | Disk space monitoring, ENOSPC handling, and cleanup for downloaded media files. |
| `userbot.py` | Manages up to five assistant string-session clients (`Userbot`). |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
