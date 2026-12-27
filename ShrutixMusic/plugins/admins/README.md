# admins

Group admin playback controls, authorization, and per-chat toggle handlers.

## Files

| File | Description |
| --- | --- |
| `auth.py` | `/auth`, `/unauth`, and `/authusers` to manage authorized non-admin users. |
| `autoplay.py` | `/autoplay` command and inline toggle callback. |
| `callback.py` | Inline player button callbacks (`Pause`, `Resume`, `Stop`, `Skip`, `Replay`, `PlayNow`, `UpVote`, queue alert, autoplay toggle) and progress refresh task. |
| `chat_toggles.py` | `/thumb`, `/cleanmode`, and `/commanddelete` commands, settings callbacks, and automatic bot-command deletion handler. |
| `loop.py` | `/loop` and `/cloop` repeat controls. |
| `pause.py` | `/pause` and `/cpause` handlers. |
| `resume.py` | `/resume` and `/cresume` handlers. |
| `seek.py` | `/seek`, `/cseek`, `/seekback`, and `/cseekback` handlers. |
| `shuffle.py` | `/shuffle` and `/cshuffle` queue randomizers. |
| `skip.py` | `/skip`, `/cskip`, `/next`, and `/cnext` handlers with autoplay fallback. |
| `speed.py` | `/speed`, `/slow`, `/playback` commands and speed-selection callbacks. |
| `stop.py` | `/end`, `/stop`, `/cend`, and `/cstop` handlers. |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
