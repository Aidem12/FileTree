"""The desktop trash (freedesktop.org Trash spec), shared with Dolphin in Desktop Mode."""
import os
import time
from pathlib import Path
from urllib.parse import quote, unquote

from .fileops import FileError, kind_of, os_error, remove_tree, tree_size, unique_name

INFO = ".trashinfo"


def check_trash_name(name):
    if type(name) is not str or not name or name in (".", "..") or "/" in name or "\0" in name:
        raise FileError("not_found")
    return name


class Trash:
    def __init__(self, home):
        self.root = Path(home) / ".local" / "share" / "Trash"
        self.files = self.root / "files"
        self.info = self.root / "info"

    def _prepare(self):
        for folder in (self.root, self.files, self.info):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)

    def put(self, item):
        """Move an item into the trash and return its name there."""
        try:
            self._prepare()
            if os.lstat(item).st_dev != os.stat(self.files).st_dev:
                # Another drive would need a copy: refuse instead of deleting for good.
                raise FileError("other_drive", item.name)
            name = item.name
            number = 1
            while True:
                try:
                    descriptor = os.open(self.info / f"{name}{INFO}",
                                         os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    number += 1
                    name = f"{item.name}.{number}"
                    continue
                if os.path.lexists(self.files / name):
                    os.close(descriptor)
                    os.unlink(self.info / f"{name}{INFO}")
                    number += 1
                    name = f"{item.name}.{number}"
                    continue
                break
            with os.fdopen(descriptor, "w", encoding="utf8") as file:
                file.write("[Trash Info]\n"
                           f"Path={quote(str(item.absolute()))}\n"
                           f"DeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
            try:
                os.rename(item, self.files / name)
            except OSError:
                os.unlink(self.info / f"{name}{INFO}")
                raise
            return name
        except OSError as error:
            raise os_error(error, item.name) from error

    def _read(self, name):
        values = {}
        try:
            text = (self.info / f"{name}{INFO}").read_text(encoding="utf8")
        except (OSError, UnicodeError):
            return values
        for line in text.splitlines():
            key, sep, value = line.partition("=")
            if sep:
                values[key.strip()] = value.strip()
        return values

    def entries(self):
        result = []
        try:
            names = os.listdir(self.info)
        except OSError:
            return result
        for info_name in names:
            if not info_name.endswith(INFO):
                continue
            name = info_name[:-len(INFO)]
            item = self.files / name
            try:
                mode = os.lstat(item).st_mode
            except OSError:
                continue
            values = self._read(name)
            original = unquote(values.get("Path", ""))
            result.append({"name": name, "kind": kind_of(mode),
                           "original": original, "deleted": values.get("DeletionDate", "")})
        result.sort(key=lambda entry: entry["deleted"], reverse=True)
        return result

    def size(self):
        total = 0
        for entry in self.entries():
            try:
                total += tree_size(self.files / entry["name"])[0]
            except OSError:
                continue
        return total

    def restore(self, name, folders):
        """Put an item back where it was, if that is inside the allowed folders."""
        check_trash_name(name)
        item = self.files / name
        if not os.path.lexists(item):
            raise FileError("not_found", name)
        original = Path(unquote(self._read(name).get("Path", "")))
        place = folders.owner(original.parent) if original.is_absolute() else None
        if place is None:
            raise FileError("restore_elsewhere", original.name or name)
        root = Path(os.path.realpath(folders.root(place)))
        parent = Path(os.path.realpath(original.parent))
        try:
            relative = parent.relative_to(root).parts
            folder = folders.root(place)
            for part in relative:   # recreate folders that were deleted meanwhile
                folder = folder / part
                if not os.path.lexists(folder):
                    os.mkdir(folder)
            folder = folders.folder(place, list(relative))
            final = unique_name(folder, original.name)
            os.rename(item, folder / final)
            (self.info / f"{name}{INFO}").unlink(missing_ok=True)
        except OSError as error:
            raise os_error(error, original.name) from error
        return place, list(relative), final

    def delete(self, name):
        check_trash_name(name)
        item = self.files / name
        try:
            if os.path.lexists(item):
                remove_tree(item)
            (self.info / f"{name}{INFO}").unlink(missing_ok=True)
        except OSError as error:
            raise os_error(error, name) from error

    def empty(self):
        count = 0
        for entry in self.entries():
            self.delete(entry["name"])
            count += 1
        return count
