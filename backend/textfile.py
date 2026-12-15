"""Reading and saving plain text files without changing their format.

The file is returned as lines with its encoding, BOM, line ending and final newline, and saved
back with the same ones. Saving writes a temporary copy and replaces the file only when it is
complete, and refuses if the file changed on disk since it was opened.
"""
import codecs
import os
import stat
import uuid

from .fileops import PARTIAL, FileError, clean_name, os_error

TEXT_LIMIT = 2 * 1024 * 1024
MAX_LINES = 200_000


def version_of(info):
    """Changes when the file is replaced or rewritten (inode, size or date)."""
    return f"{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"


def _read(path):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise FileError("link", path.name)
    if not stat.S_ISREG(info.st_mode):
        raise FileError("not_text", path.name)
    if info.st_size > TEXT_LIMIT:
        raise FileError("too_large", path.name)
    with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
        return file.read(TEXT_LIMIT + 1), info


def read_text(path):
    try:
        data, info = _read(path)
    except OSError as error:
        raise os_error(error, path.name) from error
    if len(data) > TEXT_LIMIT:
        raise FileError("too_large", path.name)
    if b"\0" in data:
        raise FileError("not_text", path.name)
    bom = data.startswith(codecs.BOM_UTF8)
    try:
        text = data[3 if bom else 0:].decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        # Older Windows tools write Latin-1; every byte decodes, so nothing is lost.
        text = data.decode("latin-1")
        encoding = "latin-1"
    newline = "crlf" if text.count("\r\n") * 2 > text.count("\n") else "lf"
    text = text.replace("\r\n", "\n")
    final_newline = text.endswith("\n")
    if final_newline:
        text = text[:-1]
    lines = text.split("\n")
    if len(lines) > MAX_LINES:
        raise FileError("too_large", path.name)
    return {"lines": lines, "encoding": encoding, "bom": bom, "newline": newline,
            "final_newline": final_newline, "version": version_of(info), "size": info.st_size}


def check_format(meta):
    if not isinstance(meta, dict) or meta.get("encoding") not in ("utf-8", "latin-1") \
            or meta.get("newline") not in ("lf", "crlf") or type(meta.get("bom")) is not bool \
            or type(meta.get("final_newline")) is not bool:
        raise FileError("not_allowed")
    return meta


def encode(lines, meta):
    if not isinstance(lines, list) or len(lines) > MAX_LINES \
            or any(type(line) is not str or "\n" in line or "\r" in line or "\0" in line for line in lines):
        raise FileError("not_allowed")
    newline = "\r\n" if meta["newline"] == "crlf" else "\n"
    text = newline.join(lines) + (newline if meta["final_newline"] else "")
    try:
        data = text.encode(meta["encoding"])
    except UnicodeEncodeError as error:
        raise FileError("encoding") from error
    if meta["bom"]:
        data = codecs.BOM_UTF8 + data
    if len(data) > TEXT_LIMIT:
        raise FileError("too_large")
    return data


def write_text(path, lines, meta, version):
    """Save lines in the file's own format. `version` is what read_text returned, or None to
    overwrite whatever is on disk now."""
    data = encode(lines, check_format(meta))
    partial = path.parent / f"{PARTIAL}{uuid.uuid4().hex}"
    try:
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise FileError("not_text", path.name)
        if version is not None and version_of(info) != version:
            raise FileError("changed", path.name)
        descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IMODE(info.st_mode))
        with open(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(partial, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return {"version": version_of(os.lstat(path)), "size": len(data)}
    except OSError as error:
        raise os_error(error, path.name) from error
    finally:
        if os.path.lexists(partial):
            os.unlink(partial)


def create_text_file(folder, name):
    name = clean_name(name)
    try:
        os.close(os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
    except OSError as error:
        raise os_error(error, name) from error
    return name
