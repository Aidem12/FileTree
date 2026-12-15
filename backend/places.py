"""The four folders FileTree works in, read from the XDG user dirs like Dolphin does."""
import os
import re
from pathlib import Path

# Key -> (XDG variable, default folder name in the home).
PLACES = {
    "downloads": ("XDG_DOWNLOAD_DIR", "Downloads"),
    "documents": ("XDG_DOCUMENTS_DIR", "Documents"),
    "pictures": ("XDG_PICTURES_DIR", "Pictures"),
    "music": ("XDG_MUSIC_DIR", "Music"),
}
LINE = re.compile(r'^\s*(XDG_[A-Z]+_DIR)\s*=\s*"(.*)"\s*$')


def user_dirs(home):
    """Folders configured in ~/.config/user-dirs.dirs (the format xdg-user-dirs writes)."""
    try:
        text = (home / ".config" / "user-dirs.dirs").read_text(encoding="utf8")
    except (OSError, UnicodeError):
        return {}
    found = {}
    for line in text.splitlines():
        match = LINE.match(line)
        if not match:
            continue
        value = match.group(2)
        if value.startswith("$HOME/"):
            found[match.group(1)] = home / value[len("$HOME/"):]
        elif value.startswith("/"):
            found[match.group(1)] = Path(value)
    return found


def resolve_places(home):
    """Return {key: absolute path}. A configured folder only counts if it is a real subfolder
    of the home that no other place uses; otherwise the default name is used."""
    home = Path(os.path.normpath(home))
    configured = user_dirs(home)
    places = {}
    for key, (variable, default) in PLACES.items():
        path = configured.get(variable)
        if path is not None:
            path = Path(os.path.normpath(path))
            if path.parent != home or path.name.startswith(".") or path in places.values():
                path = None
        places[key] = path or home / default
    return places
