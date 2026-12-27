# ShrutixMusic

Core Python package and entry point for the bot.

## Files

| File | Description |
| --- | --- |
| `__init__.py` | Initializes directories, git checks, DB, Heroku client, bot/userbot instances, platform APIs, and Pyrogram patches. |
| `__main__.py` | Application entry point: starts clients, loads plugins, starts PyTgCalls, and idles until shutdown. |
| `logging.py` | Configures rotating file (`log.txt`) and console logging with library log suppression. |
| `misc.py` | Holds sudo user loading, in-memory queue dict init, boot time, and Heroku app helpers. |

## Subdirectories

| Directory | Purpose |
| --- | --- |
| `assets/` | Images and fonts used by thumbnail generation and branding. |
| `core/` | Bot client, userbot assistants, PyTgCalls wrapper, MongoDB, storage, and error logging. |
| `platforms/` | Media lookup and download clients (YouTube, Spotify, Apple, Resso, SoundCloud, Telegram, Carbon). |
| `plugins/` | Command and callback handlers grouped by role. |
| `utils/` | Database helpers, decorators, inline keyboards, rich messages, formatters, and stream logic. |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
