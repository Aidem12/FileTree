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
# Programs Steam starts can be limited (no FUSE mount, some system calls refused: "Bad system call").
# When a way of opening fails for one of those reasons the next one is tried, and the one that worked
# is remembered for that version:
#   mount  / steam:   the AppImage itself, as Steam started it;
#   mount  / outside: started by the user's own service manager (systemd-run --user), like Desktop Mode;
#   copy   / ...:     an extracted copy of the AppImage (no FUSE needed), in both places.
LAUNCHER = r"""#!/bin/sh
# Written by FileTree: opens one AppImage from Steam and keeps what it printed.
program=@PROGRAM@
folder=@FOLDER@
log=@LOG@
copy=@COPY@
how=@HOW@
compat=@COMPAT@
systemd_run=@SYSTEMD_RUN@
# Steam's PATH can miss the system folders (fusermount, systemd-run): SteamOS's own programs first.
PATH="/usr/local/bin:/usr/bin:/bin${PATH:+:$PATH}"
export PATH
start=$(date +%s)
note() { echo "FileTree: $*" >> "$log"; }
printf '%s\n' "FileTree $(date '+%Y-%m-%d %H:%M:%S')" "$program" > "$log"
[ -f "$compat" ] && note "$(head -c 600 "$compat")"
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

extracted=
extract() {
  [ -x "$copy/$stamp/AppRun" ] && return 0
  [ -z "$extracted" ] || return 1
  extracted=failed
  note "extracting a copy of the AppImage"
  rm -rf "$copy"
  if mkdir -p "$copy/part" && (cd "$copy/part" && LD_PRELOAD= "$program" --appimage-extract < /dev/null > /dev/null 2>> "$log") \
      && [ -x "$copy/part/squashfs-root/AppRun" ] && mv "$copy/part/squashfs-root" "$copy/$stamp"; then
    rm -rf "$copy/part"
    return 0
  fi
  rm -rf "$copy"
  note "it could not be extracted"
  return 1
}

# run mount|copy steam|outside [arguments]: sets code.
run() {
  kind=$1
  place=$2
  shift 2
  if [ "$kind" = copy ]; then
    export APPIMAGE="$program" APPDIR="$copy/$stamp" ARGV0="$program" OWD="$folder"
    set -- "$copy/$stamp/AppRun" "$@"
  else
    unset APPIMAGE APPDIR ARGV0 OWD
    set -- "$program" "$@"
  fi
  if [ "$place" = steam ]; then
    "$@" < /dev/null >> "$log" 2>&1
    code=$?
    return
  fi
  # The same environment (display, Steam's game id for gamescope), without the limits of Steam's processes.
  for name in $(env | sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p'); do
    case "$name" in _|PWD|OLDPWD|SHLVL|INVOCATION_ID|JOURNAL_STREAM|NOTIFY_SOCKET|PRESSURE_VESSEL_*|container) continue ;; esac
    value=$(printenv "$name") || continue
    # Paths that only exist inside Steam's container (its graphics drivers, its runtime).
    case "$value" in *pressure-vessel*|*/run/host*) continue ;; esac
    # systemd refuses values with a line break.
    case "$value" in *"
"*) continue ;; esac
    set -- -E "$name=$value" "$@"
  done
  unit="filetree-$$-$(date +%s)"
  $runner --user --quiet --collect --wait --pipe --unit="$unit" --working-directory="$folder" \
    "$@" < /dev/null >> "$log" 2>&1 &
  child=$!
  # "Exit game" in Steam stops the launcher: stop the program too.
  trap '$stopper --user stop "$unit" 2> /dev/null; exit 143' TERM INT HUP
  wait "$child"
  code=$?
  trap - TERM INT HUP
}

# host program [arguments]: SteamOS's own program, from inside Steam's container (pressure-vessel),
# where SteamOS is under /run/host and its programs need SteamOS's own libraries.
host() {
  bin=/run/host/usr/bin/$1
  shift
  for loader in /run/host/usr/lib/ld-linux-x86-64.so.2 /run/host/usr/lib64/ld-linux-x86-64.so.2 /run/host/lib64/ld-linux-x86-64.so.2; do
    if [ -e "$loader" ]; then
      "$loader" --library-path /run/host/usr/lib:/run/host/usr/lib/systemd "$bin" "$@"
      return
    fi
  done
  return 127
}
if command -v "$systemd_run" > /dev/null; then
  runner=$systemd_run
  stopper=systemctl
elif [ -e /run/host/usr/bin/systemd-run ] && host systemd-run --version > /dev/null 2>&1; then
  runner="host systemd-run"
  stopper="host systemctl"
else
  runner=
fi

# Failed quickly because of how Steam starts programs, not because of the program itself.
blocked() {
  [ "$code" -ne 0 ] && [ $(( $(date +%s) - began )) -lt 15 ] || return 1
  [ "$code" -eq 159 ] || tail -n 40 "$log" | grep -qi -e "fuse" -e "Bad system call"
}

remembered=$(cat "$how" 2> /dev/null)
case "$remembered" in
  "$stamp "*) first=${remembered#* } ;;
  *) first= ;;
esac
tried=
way=
reported=
for next in "$first" "mount steam" "mount outside" "copy steam" "copy outside"; do
  [ -n "$next" ] || continue
  case "$tried" in *"[$next]"*) continue ;; esac
  tried="$tried[$next]"
  set -- $next
  if [ "$2" = outside ] && [ -z "$runner" ]; then
    [ -n "$missing" ] || note "systemd-run was not found: it cannot be opened outside Steam's limits"
    missing=1
    continue
  fi
  if [ "$1" = copy ] && ! extract; then continue; fi
  [ -z "$way" ] && [ "$next" = "mount steam" ] || note "opening it: $next"
  way=$next
  began=$(date +%s)
  run "$1" "$2"
  # Electron programs whose browser sandbox cannot start here.
  if [ "$code" -ne 0 ] && [ $(( $(date +%s) - began )) -lt 15 ] && tail -n 40 "$log" | grep -q "SUID sandbox helper"; then
    note "its browser sandbox cannot start here, opening it with --no-sandbox"
    run "$1" "$2" --no-sandbox
  fi
  blocked || break
  if [ -z "$reported" ]; then
    reported=1
    inside=
    [ -d /run/host ] && inside=", inside its container"
    note "Steam limits this program ($(grep -h -e '^NoNewPrivs' -e '^Seccomp:' /proc/self/status | tr -s ' \t\n' ' ')$inside)"
  fi
done
if [ -n "$way" ] && [ "$way" != "mount steam" ] && ! blocked; then
  [ "$way" = "$first" ] || echo "$stamp $way" > "$how"
else
  rm -f "$how"
fi
note "exit $code after $(( $(date +%s) - start )) s"
exit "$code"
"""
LOG_TAIL = 16 * 1024
LOG_LINES = 30
LINE_WIDTH = 200
EXIT_LINE = re.compile(r"^FileTree: exit (\d+) after (\d+) s$")
# Colours and cursor moves of terminal programs, and other control characters.
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]|[\x00-\x08\x0b-\x1f\x7f]")
# Steam preloads its overlay for 32 and 64-bit programs: the loader complains about the other one.
NOISE = re.compile(r"cannot be preloaded \(wrong ELF class")
ADMIN = re.compile(r"\b(sudo|pkexec|polkit|password|contraseña)\b", re.IGNORECASE)


def slug(key):
    """File name for a program's launcher and log: readable part plus a hash so names never collide."""
    readable = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:40] or "program"
    return f"{readable}-{hashlib.sha256(key.encode()).hexdigest()[:10]}"


def write_launcher(directory, program, systemd_run="systemd-run"):
    """Write (or refresh) the program's launcher; returns its path for the Steam shortcut."""
    os.makedirs(directory, mode=0o700, exist_ok=True)
    base = os.path.join(directory, slug(program["key"]))
    values = {"PROGRAM": program["path"], "FOLDER": program["folder"], "LOG": base + ".log",
              "COPY": base + ".app", "HOW": base + ".how", "COMPAT": base + ".compat", "SYSTEMD_RUN": systemd_run}
    # One pass, so a path that contains "@LOG@" is never replaced again.
    script = re.sub(r"@(PROGRAM|FOLDER|LOG|COPY|HOW|COMPAT|SYSTEMD_RUN)@", lambda match: shlex.quote(values[match[1]]),
                    LAUNCHER)
    temporary = f"{base}.sh.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o700)
    try:
        os.write(descriptor, script.encode())
        os.fchmod(descriptor, 0o700)
    finally:
        os.close(descriptor)
    os.replace(temporary, base + ".sh")
    return base + ".sh"


def write_compat(directory, key, chosen, tools):
    """Which Steam compatibility tool the panel chose for the program, for its log."""
    if (type(key) is not str or not 0 < len(key) <= 200 or type(chosen) is not str or len(chosen) > 100
            or type(tools) is not list or len(tools) > 50
            or any(type(tool) is not str or len(tool) > 100 for tool in tools)):
        raise FileError("not_allowed")
    clean = lambda text: re.sub(r"[^A-Za-z0-9 _.()-]", "", text)  # noqa: E731
    line = f"Steam compatibility tool: {clean(chosen) or 'default'} (available: {', '.join(map(clean, tools)) or 'none'})"
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, slug(key) + ".compat")
    temporary = f"{path}.{os.getpid()}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        os.write(descriptor, (line + "\n").encode())
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    return {"ok": True}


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
    output = [line for line in (lines[2:] if started else lines) if line.strip() and not NOISE.search(line)]
    return {"code": code, "seconds": seconds, "started": started, "lines": output[-LOG_LINES:],
            "cut": len(output) > LOG_LINES or size > LOG_TAIL, "admin": any(ADMIN.search(line) for line in output)}
