import asyncio
import contextlib
import os
import shutil

import decky

from backend.archives import Extraction
from backend.fileops import FileError, Folders, Transfer, create_folder, listing, os_error, rename
from backend import settings as prefs
from backend.images import Thumbnails, read_image
from backend.places import PLACES, resolve_places
from backend.programs import (
    is_appimage, prepare as prepare_program, program_title, read_log, write_compat, write_launcher,
)
from backend.properties import properties
from backend.screenshots import Screenshots, safe_folder_name
from backend.textfile import create_text_file, read_text, write_text
from backend.trash import Trash

MAX_SELECTION = 500
# Opening AppImages is switched off: since the October 2026 Steam client they do not start from Gaming Mode.
# The code stays; prepare_program refuses while this is False (the panel hides it too: src/programs.tsx).
PROGRAMS_ENABLED = False


def failure(error):
    error = os_error(error) if isinstance(error, OSError) else error
    return {"error": error.code, "name": error.name}


def names_of(names):
    if not isinstance(names, list) or not 0 < len(names) <= MAX_SELECTION or len(set(names)) != len(names):
        raise FileError("not_allowed")
    return names


class Plugin:
    def _setup(self, home, settings_dir, runtime_dir):
        self.home = os.path.normpath(home)
        self.folders = Folders(resolve_places(home))
        self.trash = Trash(home)
        self.thumbnails = Thumbnails(os.path.join(runtime_dir, "thumbnails"))
        self.programs = os.path.join(runtime_dir, "programs")
        self.screenshots = Screenshots(home)
        self.settings_path = os.path.join(settings_dir, "settings.json")
        self.settings = prefs.load(self.settings_path)
        self.transfer = None
        self.task = None

    def _guard(self):
        # Files written as root would no longer be editable by the user.
        if os.geteuid() == 0:
            raise FileError("root")

    async def _safely(self, work, *args):
        try:
            self._guard()
            return await asyncio.to_thread(work, *args)
        except (FileError, OSError) as error:
            return failure(error)

    async def get_places(self):
        result = []
        for key in PLACES:
            path = self.folders.places[key]
            result.append({"key": key, "folder": path.name})
        return {"places": result, "busy": self.transfer is not None and self.transfer.state == "running",
                "trash": len(await asyncio.to_thread(self.trash.entries))}

    async def get_settings(self):
        return self.settings

    async def set_view(self, place, view):
        if place not in PLACES or view not in prefs.VIEWS:
            return failure(FileError("not_allowed"))
        self.settings["views"][place] = view
        await self._safely(prefs.save, self.settings_path, self.settings)
        return self.settings

    async def set_sort(self, place, sort):
        if place not in PLACES or sort not in prefs.SORTS:
            return failure(FileError("not_allowed"))
        self.settings["sorts"][place] = sort
        await self._safely(prefs.save, self.settings_path, self.settings)
        return self.settings

    async def get_properties(self, place, path, names):
        return await self._safely(
            lambda: properties([self.folders.entry(place, path, name) for name in names_of(names)]))

    async def start_extract(self, place, path, name):
        if self.busy():
            return {"error": "busy", "name": ""}
        job = await self._safely(lambda: Extraction(self.folders.entry(place, path, name),
                                                    self.folders.folder(place, path)))
        return self._start(job, place, path)

    async def list_screenshot_games(self):
        return await self._safely(lambda: {"games": self.screenshots.games()})

    async def list_screenshots(self, app):
        return await self._safely(lambda: {"app": app, "shots": self.screenshots.shots(app)})

    async def read_screenshot(self, app, shot, thumbnail):
        if type(thumbnail) is not bool:
            return failure(FileError("not_allowed"))
        return await self._safely(lambda: read_image(self.screenshots.path(app, shot, thumbnail)))

    async def copy_screenshots(self, app, shots, base, game):
        """Copy screenshots (or all of a game with shots=None) to Pictures/<base>/<game>; never moves them."""
        if self.busy():
            return {"error": "busy", "name": ""}

        def prepare():
            ids = [shot["id"] for shot in self.screenshots.shots(app)] if shots is None else names_of(shots)
            items = [self.screenshots.path(app, shot) for shot in ids]
            folder = self.folders.folder("pictures", [])
            names = [safe_folder_name(base, "Steam Screenshots"), safe_folder_name(game, app)]
            for name in names:
                folder = folder / name
                if not os.path.lexists(folder):
                    os.mkdir(folder)
                elif os.path.islink(folder) or not os.path.isdir(folder):
                    raise FileError("exists", name)
            # Copying again only adds new screenshots.
            new = [item for item in items if not (os.path.isfile(folder / item.name)
                                                  and os.path.getsize(folder / item.name) == os.path.getsize(item))]
            if not new:
                raise FileError("already_copied", names[1])
            return Transfer("copy", new, folder, self.folders), names
        prepared = await self._safely(prepare)
        if isinstance(prepared, dict):
            return prepared
        job, names = prepared
        return self._start(job, "pictures", names)

    async def prepare_program(self, place, path, name):
        if not PROGRAMS_ENABLED:
            return failure(FileError("programs_off"))

        def work():
            program = prepare_program(self.folders.entry(place, path, name))
            kept = self.settings["shortcuts"].get(program["key"])
            program["shortcut"] = kept or self.settings["temporary"].get(program["key"])
            program["kept"] = kept is not None
            program["launcher"] = write_launcher(self.programs, program)
            return program
        return await self._safely(work)

    async def program_log(self, name):
        """What the AppImage printed the last time Steam opened it."""
        if not isinstance(name, str) or not is_appimage(name):
            return failure(FileError("not_program", name if isinstance(name, str) else ""))
        return await self._safely(read_log, self.programs, program_title(name).lower())

    def _shortcut_key(self, app_id):
        if isinstance(app_id, bool) or not isinstance(app_id, int):
            return None, False
        for temporary in (False, True):
            stored = self.settings["temporary" if temporary else "shortcuts"]
            key = next((key for key, value in stored.items() if value == app_id), None)
            if key is not None:
                return key, temporary
        return None, False

    async def finished_program(self, app_id):
        """Called when a Steam app stops: if it is one of FileTree's AppImage shortcuts, its log and
        whether the shortcut was only for this run (the panel then removes it from Steam)."""
        key, temporary = self._shortcut_key(app_id)
        if key is None:
            return {"none": True}
        log = await self._safely(read_log, self.programs, key)
        return {"key": key, "temporary": temporary, "log": None if "error" in log else log}

    async def remember_shortcut(self, key, app_id, kept=True):
        """kept: added to the library on purpose; otherwise removed when the program closes."""
        if not prefs.valid_shortcut(key, app_id) or not isinstance(kept, bool):
            return failure(FileError("not_allowed"))
        self.settings["temporary"].pop(key, None)
        self.settings["shortcuts"].pop(key, None)
        stored = self.settings["shortcuts" if kept else "temporary"]
        stored[key] = app_id
        while len(stored) > prefs.MAX_SHORTCUTS:
            stored.pop(next(iter(stored)))
        return await self._safely(lambda: (prefs.save(self.settings_path, self.settings), {"ok": True})[1])

    async def remember_compat_tool(self, key, chosen, tools):
        return await self._safely(write_compat, self.programs, key, chosen, tools)

    async def forget_shortcut(self, app_id):
        """The panel removed a temporary shortcut from Steam. Shortcuts kept on purpose stay."""
        key, temporary = self._shortcut_key(app_id)
        if key is None or not temporary:
            return {"ok": False}
        self.settings["temporary"].pop(key)
        return await self._safely(lambda: (prefs.save(self.settings_path, self.settings), {"ok": True})[1])

    async def read_text(self, place, path, name):
        return await self._safely(lambda: read_text(self.folders.entry(place, path, name)))

    async def write_text(self, place, path, name, lines, meta, version):
        if version is not None and type(version) is not str:
            return failure(FileError("not_allowed"))
        return await self._safely(lambda: write_text(self.folders.entry(place, path, name), lines, meta, version))

    async def create_text_file(self, place, path, name):
        return await self._safely(lambda: {"name": create_text_file(self.folders.folder(place, path), name)})

    async def read_image(self, place, path, name):
        return await self._safely(lambda: read_image(self.folders.entry(place, path, name)))

    async def get_thumbnail(self, place, path, name):
        return await self._safely(lambda: {"url": self.thumbnails.get(self.folders.entry(place, path, name))})

    async def store_thumbnail(self, place, path, name, url):
        def work():
            self.thumbnails.put(self.folders.entry(place, path, name), url)
            return {"ok": True}
        return await self._safely(work)

    async def list_folder(self, place, path):
        def work():
            folder = self.folders.folder(place, path)
            entries, truncated = listing(folder)
            usage = shutil.disk_usage(folder)
            return {"place": place, "path": path, "folder": self.folders.places[place].name,
                    "entries": entries, "truncated": truncated, "free": usage.free, "total": usage.total}
        return await self._safely(work)

    async def create_folder(self, place, path, name):
        return await self._safely(lambda: {"name": create_folder(self.folders.folder(place, path), name)})

    async def rename(self, place, path, name, new_name):
        return await self._safely(lambda: {"name": rename(self.folders.entry(place, path, name), new_name)})

    async def move_to_trash(self, place, path, names):
        def work():
            items = [self.folders.entry(place, path, name) for name in names_of(names)]
            moved = 0
            for item in items:
                self.trash.put(item)
                moved += 1
            return {"count": moved}
        return await self._safely(work)

    def busy(self):
        return self.transfer is not None and self.transfer.state == "running"

    def _start(self, job, to_place, to_path):
        """Run a prepared Transfer or Extraction (or return the failure that preparing it gave)."""
        if isinstance(job, dict):
            return job
        if self.busy():
            return {"error": "busy", "name": ""}
        self.transfer = job
        self.task = asyncio.create_task(self._run(job, to_place, to_path))
        return job.status()

    async def start_transfer(self, kind, place, path, names, to_place, to_path):
        if self.busy():
            return {"error": "busy", "name": ""}

        def prepare():
            items = [self.folders.entry(place, path, name) for name in names_of(names)]
            return Transfer(kind, items, self.folders.folder(to_place, to_path), self.folders)
        transfer = await self._safely(prepare)
        if isinstance(transfer, dict):
            return transfer
        self.transfer = transfer
        self.task = asyncio.create_task(self._run(transfer, to_place, to_path))
        return transfer.status()

    async def _run(self, transfer, to_place, to_path):
        state = await asyncio.to_thread(transfer.run)
        status = transfer.status()
        # An extraction ends in a new folder (or file) inside the destination.
        extra = [transfer.result] if getattr(transfer, "result", "") else []
        folder = "/".join([self.folders.places[to_place].name, *to_path, *extra])
        with contextlib.suppress(Exception):
            single = transfer.items[0].name if len(transfer.items) == 1 else ""
            await decky.emit("transfer_finished", transfer.kind, state, status["finished"],
                             status["items"], folder, status["error"] or "", status["error_name"], single)

    async def get_transfer(self):
        return self.transfer.status() if self.transfer else None

    async def cancel_transfer(self):
        if self.transfer:
            self.transfer.cancel()
        return True

    async def list_trash(self):
        def work():
            entries = self.trash.entries()
            for entry in entries:
                parent = os.path.dirname(entry["original"])
                entry["restorable"] = self.folders.owner(parent) is not None
                # Shown as "Downloads/Mods" rather than the full path.
                inside = os.path.commonpath([parent, self.home]) == self.home if parent.startswith("/") else False
                entry["from"] = os.path.relpath(parent, self.home) if inside else parent
            return {"entries": entries, "size": self.trash.size()}
        return await self._safely(work)

    async def restore_from_trash(self, names):
        def work():
            restored = [self.trash.restore(name, self.folders) for name in names_of(names)]
            place, path, _ = restored[-1]
            return {"count": len(restored), "place": place, "path": path}
        return await self._safely(work)

    async def delete_from_trash(self, names):
        def work():
            for name in names_of(names):
                self.trash.delete(name)
            return {"count": len(names)}
        return await self._safely(work)

    async def empty_trash(self):
        return await self._safely(lambda: {"count": self.trash.empty()})

    async def _main(self):
        self._setup(decky.DECKY_USER_HOME, decky.DECKY_PLUGIN_SETTINGS_DIR, decky.DECKY_PLUGIN_RUNTIME_DIR)
        decky.logger.info("FileTree ready: %s", {k: str(v) for k, v in self.folders.places.items()})

    async def _unload(self):
        if self.transfer:
            self.transfer.cancel()
        if self.task:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.task, 10)
