"""Images for the viewer and the icon views.

The plugin has no image library, so the panel draws the thumbnail (canvas) the first time and
sends it back; it is then kept in the plugin's own cache, keyed by path, size and date.
"""
import base64
import hashlib
import os
import stat
import uuid
from pathlib import Path

from .fileops import FileError, os_error

IMAGE_LIMIT = 30 * 1024 * 1024
THUMB_LIMIT = 256 * 1024
MAX_THUMBS = 4000
MIME = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
    "webp": "image/webp", "bmp": "image/bmp", "avif": "image/avif",
}
JPEG_PREFIX = "data:image/jpeg;base64,"


def mime_of(path):
    return MIME.get(path.suffix[1:].lower())


def _regular(path):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise FileError("link", path.name)
    if not stat.S_ISREG(info.st_mode) or mime_of(path) is None:
        raise FileError("not_image", path.name)
    return info


def read_image(path):
    try:
        info = _regular(path)
        if info.st_size > IMAGE_LIMIT:
            raise FileError("too_large", path.name)
        with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
            data = file.read(IMAGE_LIMIT + 1)
    except OSError as error:
        raise os_error(error, path.name) from error
    return {"url": f"data:{mime_of(path)};base64,{base64.b64encode(data).decode()}", "size": len(data)}


class Thumbnails:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _key(self, path):
        info = _regular(path)
        raw = f"{os.path.realpath(path)}\0{info.st_size}\0{info.st_mtime_ns}".encode()
        return self.folder / f"{hashlib.sha1(raw).hexdigest()}.jpg"

    def get(self, path):
        try:
            data = self._key(path).read_bytes()
        except FileNotFoundError:
            return None
        except OSError as error:
            raise os_error(error, path.name) from error
        return JPEG_PREFIX + base64.b64encode(data).decode()

    def put(self, path, url):
        if type(url) is not str or not url.startswith(JPEG_PREFIX) or len(url) > THUMB_LIMIT * 2:
            raise FileError("not_allowed")
        try:
            data = base64.b64decode(url[len(JPEG_PREFIX):], validate=True)
        except ValueError as error:
            raise FileError("not_allowed") from error
        if len(data) > THUMB_LIMIT or not data.startswith(b"\xff\xd8"):
            raise FileError("not_allowed")
        try:
            target = self._key(path)
            self.folder.mkdir(parents=True, exist_ok=True)
            partial = self.folder / f".{uuid.uuid4().hex}"
            partial.write_bytes(data)
            os.replace(partial, target)
            self.prune()
        except OSError as error:
            raise os_error(error, path.name) from error

    def prune(self):
        """Keep the cache bounded: drop the oldest thumbnails past MAX_THUMBS."""
        try:
            files = [entry for entry in os.scandir(self.folder) if entry.name.endswith(".jpg")]
        except OSError:
            return
        if len(files) <= MAX_THUMBS:
            return
        files.sort(key=lambda entry: entry.stat().st_mtime)
        for entry in files[:len(files) - MAX_THUMBS]:
            try:
                os.unlink(entry.path)
            except OSError:
                pass
