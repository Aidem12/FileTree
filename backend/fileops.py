"""File operations limited to the user's four folders.

Safety rules, so a mistake on the controller cannot cause damage:
- Paths come as (place, [names]); a name can never be empty, ".", "..", hidden or contain "/".
- Symbolic links are never followed: they are listed, renamed, copied and trashed as links.
- Nothing is overwritten: a name already in use gets " (2)", " (3)"…
- Copies are written under a hidden temporary name and renamed when complete, so a failed or
  cancelled copy leaves nothing half-written behind.
- Space is checked before copying, keeping a reserve free.
- Deleting always goes through the trash (see trash.py).
"""
import errno
import os
import shutil
import stat
import threading
import uuid
from pathlib import Path

CHUNK = 1024 * 1024
RESERVE = 512 * 1024 * 1024   # bytes kept free on the destination after a copy
MAX_ENTRIES = 3000            # entries returned for one folder
PARTIAL = ".filetree-"        # prefix of copies in progress
FORBIDDEN = set('/\\:*?"<>|')  # also invalid on SD cards (exFAT) and Windows


class FileError(Exception):
    """An error the panel shows in the user's language, identified by `code`."""
    def __init__(self, code, name=""):
        super().__init__(code)
        self.code = code
        self.name = name


class Cancelled(Exception):
    pass


def os_error(error, name=""):
    if isinstance(error, FileError):
        return error
    code = {errno.ENOSPC: "no_space", errno.EDQUOT: "no_space", errno.EACCES: "denied",
            errno.EPERM: "denied", errno.EROFS: "read_only", errno.ENOENT: "not_found",
            errno.EEXIST: "exists", errno.ENAMETOOLONG: "invalid_name"}.get(error.errno, "io")
    return FileError(code, name)


def clean_name(name):
    """Return the name without surrounding spaces, or raise invalid_name."""
    if type(name) is not str:
        raise FileError("invalid_name")
    name = name.strip()
    if (not name or name in (".", "..") or name.startswith(".") or name.endswith(".")
            or any(c in FORBIDDEN or ord(c) < 32 for c in name) or len(name.encode()) > 255):
        raise FileError("invalid_name", name)
    return name


def parts_of(path):
    if not isinstance(path, (list, tuple)) or len(path) > 64:
        raise FileError("not_allowed")
    for part in path:
        if type(part) is not str or not part or part in (".", "..") or part.startswith(".") \
                or "/" in part or "\0" in part:
            raise FileError("not_allowed")
    return list(path)


def is_link(path):
    return stat.S_ISLNK(os.lstat(path).st_mode)


class Folders:
    """Resolves (place, path) pairs inside the allowed folders."""
    def __init__(self, places):
        self.places = {key: Path(value) for key, value in places.items()}

    def root(self, place):
        if place not in self.places:
            raise FileError("not_allowed")
        root = self.places[place]
        try:
            root.mkdir(exist_ok=True)   # a fresh SteamOS may not have Music yet
        except OSError as error:
            raise os_error(error) from error
        if not root.is_dir():
            raise FileError("not_found")
        return root

    def folder(self, place, path):
        """A real folder (never through a link)."""
        current = self.root(place)
        for part in parts_of(path):
            current = current / part
            try:
                mode = os.lstat(current).st_mode
            except OSError as error:
                raise os_error(error, part) from error
            if stat.S_ISLNK(mode):
                raise FileError("link", part)
            if not stat.S_ISDIR(mode):
                raise FileError("not_found", part)
        return current

    def entry(self, place, path, name):
        """An item inside a folder; it may be a link (the link itself is used)."""
        folder = self.folder(place, path)
        parts_of([name])
        item = folder / name
        if not os.path.lexists(item):
            raise FileError("not_found", name)
        return item

    def owner(self, path):
        """The place that contains a path (resolved), or None."""
        path = Path(os.path.realpath(path))
        for key, root in self.places.items():
            real = Path(os.path.realpath(root))
            if path == real or real in path.parents:
                return key
        return None


def kind_of(mode):
    if stat.S_ISLNK(mode):
        return "link"
    if stat.S_ISDIR(mode):
        return "folder"
    if stat.S_ISREG(mode):
        return "file"
    return "other"


def listing(folder):
    entries = []
    with os.scandir(folder) as items:
        for item in items:
            if item.name.startswith("."):
                continue
            try:
                info = item.stat(follow_symlinks=False)
            except OSError:
                continue
            kind = kind_of(info.st_mode)
            entries.append({"name": item.name, "kind": kind,
                            "size": info.st_size if kind == "file" else None,
                            "modified": int(info.st_mtime)})
    entries.sort(key=lambda e: (e["kind"] != "folder", e["name"].casefold()))
    return entries[:MAX_ENTRIES], len(entries) > MAX_ENTRIES


def unique_name(folder, name):
    """name, then "name (2)", "name (3)"… keeping the extension of files."""
    if not os.path.lexists(folder / name):
        return name
    stem, dot, ext = name.rpartition(".")
    if not stem or (folder / name).is_dir():
        stem, dot, ext = name, "", ""
    for number in range(2, 10000):
        candidate = f"{stem} ({number}){dot}{ext}"
        if not os.path.lexists(folder / candidate):
            return candidate
    raise FileError("exists", name)


def tree_size(path):
    """Bytes and item count, without following links."""
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        return (info.st_size if stat.S_ISREG(info.st_mode) else 0), 1
    size, count = 0, 1
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            try:
                item = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            count += 1
            if stat.S_ISREG(item.st_mode):
                size += item.st_size
    return size, count


def remove_tree(path):
    """Delete a file, link or folder; links are removed, never followed."""
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def create_folder(folder, name):
    name = clean_name(name)
    try:
        os.mkdir(folder / name)
    except OSError as error:
        raise os_error(error, name) from error
    return name


def rename(item, new_name):
    new_name = clean_name(new_name)
    if new_name == item.name:
        return new_name
    target = item.parent / new_name
    # Only a change of letter case may point at the same item.
    if os.path.lexists(target) and not os.path.samefile(item, target):
        raise FileError("exists", new_name)
    try:
        os.rename(item, target)
    except OSError as error:
        raise os_error(error, new_name) from error
    return new_name


class Transfer:
    """Copy or move items into a folder, in a worker thread, with progress and cancel."""
    def __init__(self, kind, items, destination, folders):
        if kind not in ("copy", "move"):
            raise FileError("not_allowed")
        if not items:
            raise FileError("not_found")
        self.kind = kind
        self.items = items
        self.destination = destination
        self.folders = folders
        self.cancelled = threading.Event()
        self.state = "running"
        self.error = None
        self.error_name = ""
        self.total = 0
        self.done = 0
        self.finished_items = 0
        self.current = ""
        self.check()

    def check(self):
        destination = os.path.realpath(self.destination)
        for item in self.items:
            if self.kind == "move" and item.parent == self.destination:
                raise FileError("same_folder", item.name)
            if not is_link(item) and item.is_dir():
                real = os.path.realpath(item)
                if destination == real or destination.startswith(real + os.sep):
                    raise FileError("into_itself", item.name)
        sizes = [tree_size(item) for item in self.items]
        self.total = sum(size for size, _ in sizes)
        needs_space = any(not self.same_drive(item) for item in self.items) or self.kind == "copy"
        if needs_space and shutil.disk_usage(self.destination).free - self.total < RESERVE:
            raise FileError("no_space")

    def same_drive(self, item):
        return os.lstat(item).st_dev == os.stat(self.destination).st_dev

    def status(self):
        return {"kind": self.kind, "state": self.state, "total": self.total, "done": self.done,
                "items": len(self.items), "finished": self.finished_items, "current": self.current,
                "error": self.error, "error_name": self.error_name}

    def cancel(self):
        self.cancelled.set()

    def run(self):
        try:
            for item in self.items:
                if self.cancelled.is_set():
                    raise Cancelled()
                self.current = item.name
                if self.kind == "move" and self.same_drive(item):
                    size, _ = tree_size(item)
                    os.rename(item, self.destination / unique_name(self.destination, item.name))
                    self.done += size
                else:
                    self.copy_item(item)
                    if self.kind == "move":
                        remove_tree(item)
                self.finished_items += 1
            self.state = "done"
        except Cancelled:
            self.state = "cancelled"
        except (OSError, FileError) as error:
            failure = os_error(error, self.current)
            self.state, self.error, self.error_name = "failed", failure.code, failure.name or self.current
        self.current = ""
        return self.state

    def copy_item(self, item):
        partial = self.destination / f"{PARTIAL}{uuid.uuid4().hex}"
        try:
            self.copy_any(item, partial)
            os.rename(partial, self.destination / unique_name(self.destination, item.name))
        except BaseException:
            if os.path.lexists(partial):
                remove_tree(partial)
            raise

    def copy_any(self, source, target):
        mode = os.lstat(source).st_mode
        if stat.S_ISLNK(mode):
            os.symlink(os.readlink(source), target)
        elif stat.S_ISDIR(mode):
            os.mkdir(target)
            with os.scandir(source) as items:
                for item in items:
                    self.copy_any(Path(item.path), target / item.name)
            shutil.copystat(source, target, follow_symlinks=False)
        elif stat.S_ISREG(mode):
            self.copy_file(source, target)
        # Sockets, pipes and devices are skipped: they are not documents.

    def copy_file(self, source, target):
        with open(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as reader, \
                open(target, "xb") as writer:
            while True:
                if self.cancelled.is_set():
                    raise Cancelled()
                chunk = reader.read(CHUNK)
                if not chunk:
                    break
                writer.write(chunk)
                self.done += len(chunk)
        shutil.copystat(source, target, follow_symlinks=False)
