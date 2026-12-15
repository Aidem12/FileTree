"""AppImages: checked and made executable here, opened by Steam as a non-Steam shortcut.

Gaming Mode only shows windows of programs Steam started, so the panel asks Steam to run them.
The program runs as the user (never as root), like a double click in Desktop Mode.
"""
import os
import re
import stat

from .fileops import FileError

EXTENSION = ".appimage"
ELF = b"\x7fELF"
# Architecture tags and versions are not part of the program's name.
ARCH = re.compile(r"[-_ .](x86[-_]64|amd64|aarch64|arm64|x64|linux)(?=$|[-_ .])", re.IGNORECASE)
VERSION = re.compile(r"[-_ .]+v?\d")


def is_appimage(name):
    return name.lower().endswith(EXTENSION) and len(name) > len(EXTENSION)


def program_title(name):
    """'ProtonUp-Qt-2.9.1-x86_64.AppImage' -> 'ProtonUp-Qt'. Versions share one Steam shortcut."""
    stem = name[:-len(EXTENSION)] if is_appimage(name) else name
    stem = ARCH.sub("", stem)
    match = VERSION.search(stem)
    title = stem[:match.start()] if match and match.start() > 0 else stem
    return title.strip(" -_.") or stem


def prepare(path):
    """Check that the item is an AppImage the user can run and give it the execute permission."""
    name = path.name
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise FileError("link", name)
    if not stat.S_ISREG(info.st_mode) or not is_appimage(name):
        raise FileError("not_program", name)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if os.read(descriptor, 4) != ELF:
            raise FileError("not_program", name)
        if os.fstatvfs(descriptor).f_flag & os.ST_NOEXEC:
            raise FileError("noexec", name)
        # Only the owner's execute bit, the same as "Is executable" in Dolphin for your own file.
        if not info.st_mode & stat.S_IXUSR:
            os.fchmod(descriptor, stat.S_IMODE(info.st_mode) | stat.S_IXUSR)
    finally:
        os.close(descriptor)
    title = program_title(name)
    return {"path": str(path), "folder": str(path.parent), "title": title, "key": title.lower()}
