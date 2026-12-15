"""Steam screenshots, read only: ~/.local/share/Steam/userdata/<user>/760/remote/<app>/screenshots.

Nothing here is ever changed; screenshots are only listed, shown and copied to Pictures.
"""
import os
import stat
from pathlib import Path

from .fileops import FileError, clean_name
from .images import MIME

FOLDER_CHARACTERS = '/\\:*?"<>|'


def digits(value):
    return type(value) is str and 0 < len(value) <= 20 and value.isdigit()


def is_folder(path):
    """A real folder (never a link)."""
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def is_shot(entry):
    if entry.name.startswith(".") or "." not in entry.name:
        return False
    if entry.name.rsplit(".", 1)[1].lower() not in MIME:
        return False
    return entry.is_file(follow_symlinks=False)


def safe_folder_name(name, fallback):
    """A game name as a folder name: 'Halo: MCC' -> 'Halo MCC'."""
    if type(name) is not str:
        name = ""
    for bad in FOLDER_CHARACTERS:
        name = name.replace(bad, " ")
    name = " ".join("".join(char for char in name if char >= " ").split()).strip(" .")[:120].strip(" .")
    return name or fallback


class Screenshots:
    def __init__(self, home):
        self.base = Path(home) / ".local" / "share" / "Steam" / "userdata"

    def folders(self, app=None):
        """(user, screenshots folder) for every Steam user, optionally for one game."""
        steam = self.base.parent
        if not (is_folder(steam.parent) and is_folder(steam) and is_folder(self.base)):
            return
        with os.scandir(self.base) as users:
            for user in users:
                if not digits(user.name) or not user.is_dir(follow_symlinks=False):
                    continue
                remote = Path(user.path) / "760" / "remote"
                if not (is_folder(remote.parent) and is_folder(remote)):
                    continue
                if app is not None:
                    apps = [app]
                else:
                    with os.scandir(remote) as items:
                        apps = [item.name for item in items]
                for name in apps:
                    folder = remote / name / "screenshots"
                    if digits(name) and is_folder(remote / name) and is_folder(folder):
                        yield user.name, name, folder

    def games(self):
        found = {}
        for _, app, folder in self.folders():
            game = found.setdefault(app, {"app": app, "count": 0, "size": 0, "latest": 0})
            with os.scandir(folder) as items:
                for item in items:
                    if is_shot(item):
                        info = item.stat(follow_symlinks=False)
                        game["count"] += 1
                        game["size"] += info.st_size
                        game["latest"] = max(game["latest"], int(info.st_mtime))
        games = [game for game in found.values() if game["count"]]
        games.sort(key=lambda game: -game["latest"])
        return games

    def shots(self, app):
        if not digits(app):
            raise FileError("not_allowed")
        shots = []
        for user, _, folder in self.folders(app):
            with os.scandir(folder) as items:
                for item in items:
                    if is_shot(item):
                        info = item.stat(follow_symlinks=False)
                        shots.append({"id": f"{user}/{item.name}", "name": item.name, "size": info.st_size,
                                      "modified": int(info.st_mtime)})
        shots.sort(key=lambda shot: (-shot["modified"], shot["id"]))
        return shots

    def path(self, app, shot, thumbnail=False):
        """The file of one screenshot ("<user>/<name>"), or its small copy made by Steam."""
        if not digits(app) or type(shot) is not str or shot.count("/") != 1:
            raise FileError("not_allowed")
        user, name = shot.split("/")
        if not digits(user) or clean_name(name) != name or name.rsplit(".", 1)[-1].lower() not in MIME:
            raise FileError("not_allowed")
        for owner, _, folder in self.folders(app):
            if owner != user:
                continue
            if thumbnail and is_folder(folder / "thumbnails"):
                small = folder / "thumbnails" / name
                if os.path.lexists(small) and stat.S_ISREG(os.lstat(small).st_mode):
                    return small
            full = folder / name
            if os.path.lexists(full) and stat.S_ISREG(os.lstat(full).st_mode):
                return full
        raise FileError("not_found", name)
