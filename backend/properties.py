"""Size and contents of files and folders, without following links."""
import os
import stat
import time

LIMIT_SECONDS = 20
LIMIT_ENTRIES = 1_000_000


def properties(items):
    """Totals for the selected items. A very large folder gives a partial count (partial: True)."""
    result = {"size": 0, "files": 0, "folders": 0, "links": 0, "partial": False}
    deadline = time.monotonic() + LIMIT_SECONDS
    seen = 0
    single = len(items) == 1

    def add(mode, size):
        if stat.S_ISLNK(mode):
            result["links"] += 1
        elif stat.S_ISDIR(mode):
            result["folders"] += 1
        else:
            result["files"] += 1
            result["size"] += size if stat.S_ISREG(mode) else 0

    for item in items:
        info = os.lstat(item)
        if single:
            result["modified"] = int(info.st_mtime)
            result["kind"] = "link" if stat.S_ISLNK(info.st_mode) else "folder" if stat.S_ISDIR(info.st_mode) else "file"
        if not stat.S_ISDIR(info.st_mode):
            add(info.st_mode, info.st_size)
            continue
        if not single:
            result["folders"] += 1      # the selected folder itself; with one item only its contents count
        pending = [item]
        while pending and not result["partial"]:
            folder = pending.pop()
            try:
                entries = os.scandir(folder)
            except OSError:
                continue
            with entries:
                for entry in entries:
                    seen += 1
                    if seen % 1000 == 0 and (time.monotonic() > deadline or seen > LIMIT_ENTRIES):
                        result["partial"] = True
                        break
                    try:
                        entry_info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    add(entry_info.st_mode, entry_info.st_size)
                    if stat.S_ISDIR(entry_info.st_mode):
                        pending.append(entry.path)
    return result
