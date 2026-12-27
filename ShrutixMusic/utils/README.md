# utils

Shared helpers for database access, formatting, rich messages, thumbnails, and logging.

## Files

| File | Description |
| --- | --- |
| `__init__.py` | Re-exports commonly used utility helpers. |
| `channelplay.py` | Resolves linked channel IDs and titles for channel play mode. |
| `chatadmin.py` | Checks whether a user is a group admin with required privileges. |
| `database.py` | MongoDB collections, in-memory caches, and async getters/setters for all bot settings (including `DEFAULT_THUMBNAIL` support). |
| `exceptions.py` | Custom `AssistantErr` exception for user-facing stream errors. |
| `extraction.py` | Extracts target user objects from replies, mentions, or user IDs. |
| `formatters.py` | Time, byte size, speed, small-caps, and search text formatting helpers. |
| `inlinequery.py` | Static inline query articles for quick playback commands. |
| `logger.py` | Sends play and autoplay logs to the configured log group. |
| `pastebin.py` | Pastebin upload helper (`ShrutiBin`). |
| `rich_stream.py` | Builds, sends, edits, and retires Telegram rich now-playing and queue messages. |
| `sys.py` | Collects uptime, CPU, RAM, and disk metrics for stats output. |
| `thumbnails.py` | Fetches and trims YouTube thumbnails for now-playing cards. |

## Subdirectories

| Directory | Purpose |
| --- | --- |
| `decorators/` | Permission, language, and play-precheck decorators. |
| `inline/` | InlineKeyboardMarkup builders for menus and controls. |
| `stream/` | Queue management, autoplay, history, cleanup, and stream dispatch logic. |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
