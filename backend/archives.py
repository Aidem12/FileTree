"""Extract archives next to themselves, safely.

- Nothing is written until the whole list of entries was checked: an entry with an absolute path or
  ".." (a "zip slip" trying to write outside the folder) refuses the whole archive.
- Everything goes to a hidden staging folder first; a failure or cancel removes it completely.
- Free space is checked before (declared sizes) and while writing (archives that lie about sizes).
- Links are created last and only when they point inside the extracted folder; no file is ever
  written through a link. Devices, pipes and setuid bits are never created.
- ZIP and TAR (gz, bz2, xz) are extracted by Python; 7z, RAR and TAR + Zstandard by bsdtar (libarchive,
  part of SteamOS), followed by the same clean-up.
"""
import lzma
import os
import posixpath
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
import zipfile
import zlib
from pathlib import Path

from .fileops import CHUNK, RESERVE, Cancelled, FileError, os_error, unique_name

MAX_MEMBERS = 200_000
CHECK_EVERY = 32 * 1024 * 1024     # bytes written between free-space checks
TOOL_PATHS = ("/usr/bin/bsdtar", "/bin/bsdtar")
SUFFIXES = (
    (".tar.gz", "tar"), (".tgz", "tar"), (".tar.bz2", "tar"), (".tbz2", "tar"), (".tar.xz", "tar"),
    (".txz", "tar"), (".tar", "tar"), (".zip", "zip"), (".7z", "tool"), (".rar", "tool"),
    (".tar.zst", "tool"), (".tar.zstd", "tool"), (".tzst", "tool"),
)
ZIP_METHODS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA}
BROKEN = (zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error, lzma.LZMAError, ValueError,
          NotImplementedError, RuntimeError)


def archive_type(name):
    """("zip" | "tar" | "tool", name without the suffix) or (None, None)."""
    lower = name.lower()
    for suffix, engine in SUFFIXES:
        if lower.endswith(suffix) and len(lower) > len(suffix):
            return engine, name[:-len(suffix)]
    return None, None


def find_tool():
    for path in TOOL_PATHS:
        if os.access(path, os.X_OK):
            return path
    return shutil.which("bsdtar")


def tool_env():
    # Decky's bundled Python sets LD_LIBRARY_PATH to its own libraries; system tools need theirs.
    env = {key: value for key, value in os.environ.items() if key not in ("LD_LIBRARY_PATH", "LD_PRELOAD")}
    env["LC_ALL"] = "C.UTF-8"
    return env


def safe_parts(name):
    """Path parts of an entry, or refuse the archive if it points outside the folder."""
    name = name.replace("\\", "/")
    if "\0" in name or name.startswith("/") or (len(name) > 1 and name[1] == ":"):
        raise FileError("unsafe_archive", name)
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise FileError("unsafe_archive", name)
    for part in parts:
        if len(part.encode("utf8", "surrogateescape")) > 255:
            raise FileError("invalid_name", part)
    return parts


def link_inside(parts, target):
    """True if a link at parts pointing to target stays inside the extracted folder."""
    if not target or "\0" in target or target.startswith("/"):
        return False
    resolved = posixpath.normpath(posixpath.join(*(parts[:-1] or ["."]), target))
    return resolved != ".." and not resolved.startswith("../") and not resolved.startswith("/")


def zip_time(info):
    try:
        return time.mktime(info.date_time + (0, 0, -1))
    except (OverflowError, ValueError):
        return None


def folder_name(stem):
    for bad in '/\\:*?"<>|':
        stem = stem.replace(bad, " ")
    stem = "".join(char for char in stem if char >= " ").strip(" .")
    return stem or "Extracted"


class Extraction:
    """Same interface as fileops.Transfer, so the panel shows it with the same progress bar."""
    kind = "extract"

    def __init__(self, archive, destination, tool=None):
        self.archive = Path(archive)
        self.destination = Path(destination)
        self.items = [self.archive]
        self.engine, stem = archive_type(self.archive.name)
        if not self.engine:
            raise FileError("not_archive", self.archive.name)
        info = os.lstat(self.archive)
        if not stat.S_ISREG(info.st_mode):
            raise FileError("link" if stat.S_ISLNK(info.st_mode) else "not_archive", self.archive.name)
        self.stem = folder_name(stem)
        self.tool = tool or find_tool()
        self.cancelled = threading.Event()
        self.state = "running"
        self.error = None
        self.error_name = ""
        self.total = 0
        self.done = 0
        self.finished_items = 0
        self.current = self.archive.name
        self.result = ""
        self.skipped = 0
        self.inspect()
        if shutil.disk_usage(self.destination).free - self.total < RESERVE:
            raise FileError("no_space", self.archive.name)

    # ---- checking, before anything is written ----

    def inspect(self):
        try:
            if self.engine == "zip":
                self.inspect_zip()
            if self.engine == "tar":
                self.inspect_tar()
            if self.engine == "tool":
                self.inspect_tool()
        except FileError:
            raise
        except OSError as error:
            raise os_error(error, self.archive.name) from error
        except BROKEN as error:
            raise FileError("bad_archive", self.archive.name) from error

    def count(self, members):
        if members > MAX_MEMBERS:
            raise FileError("too_many", self.archive.name)

    def inspect_zip(self):
        with zipfile.ZipFile(self.archive) as archive:
            infos = archive.infolist()
            self.count(len(infos))
            for info in infos:
                safe_parts(info.filename)
                if info.flag_bits & 0x1:
                    raise FileError("encrypted", self.archive.name)
                if info.compress_type not in ZIP_METHODS:
                    # Deflate64 and others: libarchive reads them.
                    self.engine = "tool"
                self.total += info.file_size
        if self.engine == "tool":
            self.total = 0
            self.inspect_tool()

    def inspect_tar(self):
        with tarfile.open(self.archive, "r:*") as archive:
            members = 0
            for member in archive:
                members += 1
                self.count(members)
                safe_parts(member.name)
                if member.islnk():
                    safe_parts(member.linkname)
                if member.isfile():
                    self.total += member.size

    def run_tool(self, *arguments, timeout=600):
        if not self.tool:
            raise FileError("no_tool", self.archive.name)
        try:
            result = subprocess.run([self.tool, *arguments], capture_output=True, env=tool_env(), timeout=timeout,
                                    stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as error:
            raise FileError("bad_archive", self.archive.name) from error
        if result.returncode != 0:
            raise FileError(self.tool_error(result.stderr), self.archive.name)
        return result.stdout.decode("utf8", "surrogateescape")

    @staticmethod
    def tool_error(stderr):
        text = stderr.decode("utf8", "replace").lower()
        return "encrypted" if "passphrase" in text or "encrypt" in text or "password" in text else "bad_archive"

    def inspect_tool(self):
        names = self.run_tool("-t", "-f", str(self.archive)).splitlines()
        self.count(len(names))
        for name in names:
            safe_parts(name)
        # Sizes from the long listing: mode, links, owner, group, size, month, day, time, name.
        for line in self.run_tool("-t", "-v", "-f", str(self.archive)).splitlines():
            fields = line.split(None, 8)
            if len(fields) == 9 and fields[0][:1] == "-" and fields[4].isdigit():
                self.total += int(fields[4])

    # ---- extracting ----

    def status(self):
        return {"kind": self.kind, "state": self.state, "total": self.total, "done": self.done,
                "items": 1, "finished": self.finished_items, "current": self.current,
                "error": self.error, "error_name": self.error_name, "result": self.result}

    def cancel(self):
        self.cancelled.set()

    def run(self):
        staging = self.destination / f".filetree-{uuid.uuid4().hex}"
        try:
            os.mkdir(staging, 0o755)
            self.free_at_start = shutil.disk_usage(staging).free
            self.next_check = CHECK_EVERY
            if self.engine == "zip":
                self.extract_zip(staging)
            elif self.engine == "tar":
                self.extract_tar(staging)
            else:
                self.extract_tool(staging)
            self.clean(staging)
            self.result = self.place(staging)
            self.finished_items = 1
            self.state = "done"
        except Cancelled:
            self.state = "cancelled"
        except (FileError, OSError) as error:
            failure = os_error(error, self.archive.name)
            self.state, self.error, self.error_name = "failed", failure.code, failure.name or self.archive.name
        except BROKEN:
            self.state, self.error, self.error_name = "failed", "bad_archive", self.archive.name
        finally:
            if os.path.lexists(staging):
                shutil.rmtree(staging, ignore_errors=True)
        return self.state

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled()
        if self.done >= self.next_check:
            self.next_check = self.done + CHECK_EVERY
            if shutil.disk_usage(self.destination).free < RESERVE:
                raise FileError("no_space", self.archive.name)

    def directory(self, staging, parts):
        """Create the folders of parts inside staging; never through a link."""
        current = staging
        for part in parts:
            current = current / part
            try:
                mode = os.lstat(current).st_mode
            except FileNotFoundError:
                os.mkdir(current, 0o755)
                continue
            if not stat.S_ISDIR(mode):
                raise FileError("unsafe_archive", part)
        return current

    def write(self, source, target, executable, modified=None):
        try:
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 0o755 if executable else 0o644)
        except FileExistsError:
            self.skipped += 1    # the same name twice in one archive: the first one stays
            return
        with os.fdopen(descriptor, "wb") as output:
            while True:
                self.check()
                chunk = source.read(CHUNK)
                if not chunk:
                    break
                output.write(chunk)
                self.done += len(chunk)
        if modified:
            os.utime(target, (modified, modified), follow_symlinks=False)

    def make_links(self, staging, links):
        for parts, target in links:
            if not link_inside(parts, target):
                self.skipped += 1
                continue
            try:
                parent = self.directory(staging, parts[:-1])
                os.symlink(target, parent / parts[-1])
            except (FileExistsError, FileError):
                self.skipped += 1

    def extract_zip(self, staging):
        links = []
        with zipfile.ZipFile(self.archive) as archive:
            for info in archive.infolist():
                parts = safe_parts(info.filename)
                if not parts:
                    continue
                mode = info.external_attr >> 16
                if info.is_dir():
                    self.directory(staging, parts)
                elif stat.S_ISLNK(mode):
                    with archive.open(info) as source:
                        links.append((parts, source.read(4096).decode("utf8", "replace")))
                else:
                    parent = self.directory(staging, parts[:-1])
                    with archive.open(info) as source:
                        self.write(source, parent / parts[-1], bool(mode & 0o111), zip_time(info))
        self.make_links(staging, links)

    def extract_tar(self, staging):
        links, copies = [], []
        with tarfile.open(self.archive, "r:*") as archive:
            for member in archive:
                parts = safe_parts(member.name)
                if not parts:
                    continue
                if member.isdir():
                    self.directory(staging, parts)
                elif member.isfile():
                    parent = self.directory(staging, parts[:-1])
                    with archive.extractfile(member) as source:
                        self.write(source, parent / parts[-1], bool(member.mode & 0o111), member.mtime)
                elif member.issym():
                    links.append((parts, member.linkname))
                elif member.islnk():
                    copies.append((parts, safe_parts(member.linkname)))
                else:
                    self.skipped += 1     # devices, pipes
        # Hard links become copies of a file extracted above.
        for parts, source in copies:
            original = staging.joinpath(*source)
            if not source or not os.path.isfile(original) or os.path.islink(original):
                self.skipped += 1
                continue
            parent = self.directory(staging, parts[:-1])
            with open(original, "rb") as data:
                self.write(data, parent / parts[-1], bool(os.stat(original).st_mode & 0o111))
        self.make_links(staging, links)

    def extract_tool(self, staging):
        if not self.tool:
            raise FileError("no_tool", self.archive.name)
        # bsdtar refuses absolute paths, ".." and writing through links unless -P is given (it is not).
        # Messages go to a file: a full pipe would stop bsdtar halfway.
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                [self.tool, "-x", "-f", str(self.archive), "-C", str(staging), "--no-same-owner",
                 "--no-same-permissions", "--no-acls", "--no-xattrs", "--no-fflags"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors, env=tool_env())
            try:
                while process.poll() is None:
                    time.sleep(0.25)
                    if self.cancelled.is_set():
                        raise Cancelled()
                    free = shutil.disk_usage(staging).free
                    self.done = max(self.done, min(self.total, self.free_at_start - free))
                    if free < RESERVE:
                        raise FileError("no_space", self.archive.name)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            errors.seek(0)
            stderr = errors.read(64 * 1024)
        if process.returncode != 0:
            raise FileError(self.tool_error(stderr), self.archive.name)
        self.done = self.total

    def clean(self, staging):
        """Whatever wrote the files: only folders, plain files and links that stay inside remain."""
        root = os.path.realpath(staging)
        for folder, dirs, files in os.walk(staging):
            os.chmod(folder, 0o755)
            for name in dirs + files:
                path = os.path.join(folder, name)
                info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode):
                    target = os.path.realpath(path)
                    if os.readlink(path).startswith("/") or not (target == root or target.startswith(root + os.sep)):
                        os.unlink(path)
                        self.skipped += 1
                elif stat.S_ISREG(info.st_mode):
                    os.chmod(path, 0o755 if info.st_mode & 0o111 else 0o644)
                elif not stat.S_ISDIR(info.st_mode):
                    os.unlink(path)
                    self.skipped += 1
            # os.walk does not descend into links to folders (followlinks is False).

    def place(self, staging):
        """A single file or folder goes straight to the destination; otherwise a folder named after the archive."""
        entries = os.listdir(staging)
        if len(entries) == 1 and not entries[0].startswith("."):
            only = staging / entries[0]
            if not os.path.islink(only):
                name = unique_name(self.destination, entries[0])
                os.rename(only, self.destination / name)
                return name
        name = unique_name(self.destination, self.stem)
        os.rename(staging, self.destination / name)
        return name
