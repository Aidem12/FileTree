"""Panel preferences: how each folder is shown."""
import json
import os
import tempfile
from pathlib import Path

from .places import PLACES

VIEWS = ("list", "details", "small", "medium", "large")
DEFAULT_VIEWS = {"downloads": "details", "documents": "details", "pictures": "medium", "music": "details"}


def load(path):
    views = dict(DEFAULT_VIEWS)
    try:
        data = json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {"views": views}
    stored = data.get("views") if isinstance(data, dict) else None
    if isinstance(stored, dict):
        views.update({key: value for key, value in stored.items() if key in PLACES and value in VIEWS})
    return {"views": views}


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
