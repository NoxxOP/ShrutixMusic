from config import autoclean
from ShrutixMusic.core.storage import discard_file
from ShrutixMusic.platforms.Youtube import is_external_path


async def auto_clean(popped):
    try:
        rem = popped["file"]
        autoclean.remove(rem)
        if is_external_path(rem):
            return
        count = autoclean.count(rem)
        if count == 0:
            if "vid_" not in rem and "live_" not in rem and "index_" not in rem:
                discard_file(rem)
            discard_file(popped.get("speed_path"))
    except:
        pass
