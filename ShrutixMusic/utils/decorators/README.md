# decorators

Handler decorators for admin checks, language injection, and play validation.

## Files

| File | Description |
| --- | --- |
| `__init__.py` | Exports decorators from submodules. |
| `admins.py` | `AdminRightsCheck`, `AdminRightsCheckAnyTime`, `AdminActual`, and `ActualAdminCB` permission guards. |
| `language.py` | `language`, `languageCB`, and `LanguageStart` decorators injecting chat translation dicts. |
| `play.py` | `PlayWrapper` handling maintenance, bans, channel mode, assistant join checks, and media extraction before `/play`. |

## Credits

Developed by [NoxxOP](https://github.com/NoxxOP) (Nand Yaduwanshi)
Powered by [@ShrutiBots](https://t.me/ShrutiBots)
