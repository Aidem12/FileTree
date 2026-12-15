"""AppImages: checked and made executable here, opened by Steam as a non-Steam shortcut.

Gaming Mode only shows windows of programs Steam started, so the panel asks Steam to run them.
The program runs as the user (never as root), like a double click in Desktop Mode.
"""
import hashlib
import os
import re
import shlex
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


# Steam runs this script instead of the AppImage itself: it removes what Steam's environment
# breaks in AppImages and keeps what the program printed, so the panel can show why it closed.
LAUNCHER = r"""#!/bin/sh
# Written by FileTree: opens one AppImage from Steam and keeps what it printed.
program=@PROGRAM@
folder=@FOLDER@
log=@LOG@
# Extracted copy, used when FUSE (mounting the AppImage) does not work from Steam.
copy=@COPY@
start=$(date +%s)
note() { echo "FileTree: $*" >> "$log"; }
printf '%s\n' "FileTree $(date '+%Y-%m-%d %H:%M:%S')" "$program" > "$log"
if ! cd "$folder" 2>> "$log" || [ ! -f "$program" ]; then
  note "the program is no longer in its folder"
  note "exit 1 after 0 s"
  exit 1
fi
# Steam's own runtime libraries replace the ones the AppImage brings.
unset LD_LIBRARY_PATH
# Gaming Mode shows X11 windows (Xwayland inside gamescope).
if [ -n "$DISPLAY" ]; then
  unset WAYLAND_DISPLAY
  export QT_QPA_PLATFORM=xcb GDK_BACKEND=x11
fi
stamp=$(stat -c %s-%Y "$program")
mode=mount
[ -x "$copy/$stamp/AppRun" ] && mode=copy

launch() {
  if [ "$mode" = copy ]; then
    APPIMAGE="$program" APPDIR="$copy/$stamp" ARGV0="$program" OWD="$folder" "$copy/$stamp/AppRun" "$@"
  else
    "$program" "$@"
  fi < /dev/null >> "$log" 2>&1
}

if [ "$mode" = copy ]; then
  note "running the extracted copy (FUSE did not work for this version)"
else
  launch
  code=$?
  if [ "$code" -ne 0 ] && [ $(( $(date +%s) - start )) -lt 10 ] && grep -qi fuse "$log"; then
    note "FUSE did not work ($(grep -h NoNewPrivs /proc/self/status | tr -s ' \t' ' ')), extracting a copy"
    rm -rf "$copy"
    if mkdir -p "$copy/part" && (cd "$copy/part" && LD_PRELOAD= "$program" --appimage-extract < /dev/null > /dev/null 2>> "$log") \
        && [ -x "$copy/part/squashfs-root/AppRun" ] && mv "$copy/part/squashfs-root" "$copy/$stamp"; then
      rm -rf "$copy/part"
      mode=copy
    else
      rm -rf "$copy"
      note "it could not be extracted"
    fi
  fi
fi
[ "$mode" = copy ] && { launch; code=$?; }
# Electron programs whose browser sandbox cannot start outside Desktop Mode.
if [ "$code" -ne 0 ] && grep -q "SUID sandbox helper" "$log"; then
  note "its browser sandbox cannot start here, opening it with --no-sandbox"
  launch --no-sandbox
  code=$?
fi
note "exit $code after $(( $(date +%s) - start )) s"
exit "$code"
"""
LOG_TAIL = 16 * 1024
LOG_LINES = 20
LINE_WIDTH = 200
EXIT_LINE = re.compile(r"^FileTree: exit (\d+) after (\d+) s$")
# Colours and cursor moves of terminal programs, and other control characters.
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]|[\x00-\x08\x0b-\x1f\x7f]")
ADMIN = re.compile(r"\b(sudo|pkexec|polkit|password|contraseña)\b", re.IGNORECASE)


def slug(key):
    """File name for a program's launcher and log: readable part plus a hash so names never collide."""
    readable = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:40] or "program"
    return f"{readable}-{hashlib.sha256(key.encode()).hexdigest()[:10]}"


def write_launcher(directory, program):
    """Write (or refresh) the program's launcher; returns its path for the Steam shortcut."""
    os.makedirs(directory, mode=0o700, exist_ok=True)
    base = os.path.join(directory, slug(program["key"]))
    values = {"PROGRAM": program["path"], "FOLDER": program["folder"], "LOG": base + ".log", "COPY": base + ".app"}
    # One pass, so a path that contains "@LOG@" is never replaced again.
    script = re.sub(r"@(PROGRAM|FOLDER|LOG|COPY)@", lambda match: shlex.quote(values[match[1]]), LAUNCHER)
    temporary = f"{base}.sh.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o700)
    try:
        os.write(descriptor, script.encode())
        os.fchmod(descriptor, 0o700)
    finally:
        os.close(descriptor)
    os.replace(temporary, base + ".sh")
    return base + ".sh"


def read_log(directory, key):
    """Last lines the program printed and how it ended (code None: still running or closed by Steam)."""
    path = os.path.join(directory, slug(key) + ".log")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        raise FileError("no_log") from None
    try:
        size = os.fstat(descriptor).st_size
        os.lseek(descriptor, max(0, size - LOG_TAIL), os.SEEK_SET)
        data = os.read(descriptor, LOG_TAIL)
    finally:
        os.close(descriptor)
    lines = [ESCAPES.sub("", line).rstrip()[:LINE_WIDTH] for line in data.decode("utf-8", "replace").splitlines()]
    if size > LOG_TAIL:
        lines = lines[1:]  # Probably cut in the middle.
    code = seconds = None
    if lines and (match := EXIT_LINE.match(lines[-1])):
        code, seconds = int(match[1]), int(match[2])
        lines.pop()
    # The first two lines are FileTree's own header (date and program).
    started = lines[0][len("FileTree "):] if lines and lines[0].startswith("FileTree ") and size <= LOG_TAIL else None
    output = [line for line in (lines[2:] if started else lines) if line.strip()]
    return {"code": code, "seconds": seconds, "started": started, "lines": output[-LOG_LINES:],
            "cut": len(output) > LOG_LINES or size > LOG_TAIL, "admin": any(ADMIN.search(line) for line in output)}
