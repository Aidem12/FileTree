"""Panel preferences: how each folder is shown."""
import json
import os
import tempfile
from pathlib import Path

from .places import PLACES

VIEWS = ("list", "details", "small", "medium", "large")
DEFAULT_VIEWS = {"downloads": "details", "documents": "details", "pictures": "medium", "music": "details"}
MAX_SHORTCUTS = 200
SORTS = ("name", "name-desc", "date", "date-desc", "size", "size-desc")
# Downloads fills up: newest first there.
DEFAULT_SORTS = {"downloads": "date-desc", "documents": "name", "pictures": "name", "music": "name"}


def valid_shortcut(key, app_id):
    return (type(key) is str and 0 < len(key) <= 200 and type(app_id) is int and 0 < app_id < 2 ** 32)


def load(path):
    views = dict(DEFAULT_VIEWS)
    sorts = dict(DEFAULT_SORTS)
    shortcuts = {}
    temporary = {}
    result = {"views": views, "sorts": sorts, "shortcuts": shortcuts, "temporary": temporary}
    try:
        data = json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return result
    data = data if isinstance(data, dict) else {}
    stored = data.get("views")
    if isinstance(stored, dict):
        views.update({key: value for key, value in stored.items() if key in PLACES and value in VIEWS})
    stored = data.get("sorts")
    if isinstance(stored, dict):
        sorts.update({key: value for key, value in stored.items() if key in PLACES and value in SORTS})
    # Steam shortcut of each AppImage program (by name without version), so new versions reuse it:
    # "shortcuts" were added to the library on purpose, "temporary" ones only exist while the program runs.
    for name, target in (("shortcuts", shortcuts), ("temporary", temporary)):
        stored = data.get(name)
        if isinstance(stored, dict):
            target.update({key: value for key, value in list(stored.items())[:MAX_SHORTCUTS]
                           if valid_shortcut(key, value)})
    return result


def save(path, settings):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as file:
        json.dump(settings, file)
        temporary = file.name
    try:
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
