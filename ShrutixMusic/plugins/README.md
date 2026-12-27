# plugins

Command and callback handlers auto-discovered and loaded at startup.

## Files

| File | Description |
| --- | --- |
| `__init__.py` | Scans subdirectories and exposes `ALL_MODULES` for dynamic loading in `__main__.py`. |

## Subdirectories

| Directory | Purpose |
| --- | --- |
| `admins/` | Playback controls, auth users, toggles, and inline player callbacks. |
| `bot/` | Start, help, settings, inline mode, and group membership logging. |
| `misc/` | Background watchers, progress ticker, auto-leave, and broadcast. |
| `play/` | Stream commands, force play, live streams, channel play, and playmode. |
| `sudo/` | Owner/sudoer administration commands (bans, logs, update, restart, maintenance). |
| `tools/` | Utility commands (active calls, eval/shell, language, ping, queue, reload, song, speedtest, stats). |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
