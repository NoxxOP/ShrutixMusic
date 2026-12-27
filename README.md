# ShrutixMusic

Telegram voice chat music and video bot built with Kurigram (Pyrogram) and PyTgCalls.

## Files

| File | Description |
| --- | --- |
| `config.py` | Loads environment variables and defines bot defaults, limits, and image URLs. |
| `.env` | Sample environment variable template for local or VPS runs. |
| `app.json` | Heroku deployment manifest and environment schema. |
| `Dockerfile` | Container image build definition. |
| `dockerignore` | Files excluded from Docker build context. |
| `gitignore` | Files ignored by Git. |
| `heroku.yml` | Heroku container stack configuration. |
| `Procfile` | Process command for PaaS deployments. |
| `.python-version` | Pinned Python runtime version. |
| `requirements.txt` | Python dependencies. |
| `setup` | Interactive bash installer for system packages and Python requirements. |
| `start` | Startup command that launches `python3 -m ShrutixMusic`. |
| `login_once.py` | One-time helper script to generate the bot session file (`ShrutixMusic.session`). |
| `LICENSE` | Repository license. |

## Directories

| Directory | Purpose |
| --- | --- |
| `.GitHub/` | Extended documentation and license copy. |
| `ShrutixMusic/` | Main bot package (core clients, platform resolvers, plugins, utilities, assets). |
| `strings/` | Multi-language YAML strings and help text definitions. |

## Default Thumbnail Configuration

Thumbnails in group now-playing messages are disabled by default. Group admins can toggle them per chat with `/thumb on`, `/thumb off`, or `/settings`.

To change the global default for chats that have not set a preference:

- Set `DEFAULT_THUMBNAIL=True` (or `False`) in your `.env` / environment variables, or
- Edit `DEFAULT_THUMBNAIL` in `config.py`.

## Quick Start

```bash
pip install -r requirements.txt
bash start
```

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
