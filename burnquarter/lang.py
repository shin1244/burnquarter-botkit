"""Korean or English for the kit's own messages (play.py output, errors).

BURNQUARTER_LANG=ko or en picks one (play.py --lang does the same); otherwise the
system language decides: Korean gets ko, everything else en. Server refusals (ERR)
come from the server and stay Korean; docs/en/commands.md translates them.
"""
from __future__ import annotations

import locale
import os


def _detect() -> str:
    choice = os.environ.get("BURNQUARTER_LANG", "").strip().lower()
    if choice in ("ko", "en"):
        return choice
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value and value not in ("C", "POSIX"):
            return "ko" if value.lower().startswith("ko") else "en"
    if os.name == "nt":
        try:
            import ctypes
            return "ko" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x12 else "en"
        except (AttributeError, OSError):
            pass
    try:
        name = locale.getlocale()[0] or ""
    except ValueError:
        name = ""
    return "ko" if name.lower().startswith(("ko", "korean")) else "en"


LANG = _detect()


def set_language(lang: str):
    global LANG
    if lang not in ("ko", "en"):
        raise ValueError("ko or en")
    LANG = lang


def say(ko: str, en: str) -> str:
    """The message in the kit's language."""
    return ko if LANG == "ko" else en
