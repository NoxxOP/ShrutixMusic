import os

from ..logging import LOGGER
from .storage import WORK_DIRS, cleanup, repair_sessions


def dirr():
    for file in os.listdir():
        if file.endswith(".jpg"):
            os.remove(file)
        elif file.endswith(".jpeg"):
            os.remove(file)
        elif file.endswith(".png"):
            os.remove(file)

    for name in WORK_DIRS:
        os.makedirs(name, exist_ok=True)

    repair_sessions()
    cleanup(startup=True)

    LOGGER(__name__).info("Directories Updated.")
