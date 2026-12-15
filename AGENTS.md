# AGENTS.md — FileTree

Guide for agents (Claude, Codex, Copilot) working in this repository.

## Development environment

- Host: Windows (user `josev`), PowerShell. Run everything inside WSL.
- WSL: **Ubuntu 24.04** distribution, user `aidem1262`. Always use
  `wsl -d Ubuntu-24.04 -u aidem1262` (plain `wsl` may open the Docker Desktop distribution).
- Project: `/home/aidem1262/Proyectos/FileTree`
  (from Windows: `\\wsl.localhost\Ubuntu-24.04\home\aidem1262\Proyectos\FileTree`).
- Tools: Node.js 22, pnpm 9, Python 3.12, git and `gh` with GitHub credentials in WSL.
  Node.js and pnpm come from **nvm** and only load in interactive shells: run Node commands with `bash -ic`.

## Repository

- Remote: `https://github.com/Aidem12/FileTree.git` (`origin`).
- `main` is the default branch. Work happens on feature branches with pull requests to `testing`,
  then `testing` into `main`, with merge commits.
- Do not merge into `main`, publish releases or force push without authorization.
- No AI attribution: no `Co-Authored-By` trailers for agents and no "Generated with" lines in
  commits or pull requests. The owner is the only contributor.
- Write code, comments, documentation and commit messages in English.
  User-facing text goes in `src/i18n.ts` in every supported language (en, es).

## Structure

- `main.py`: Decky API. Errors are returned as `{error: code, name}`; the panel translates the code.
- `backend/places.py`: the four folders, from `~/.config/user-dirs.dirs` (only direct, distinct
  subfolders of the home) or the default English names.
- `backend/fileops.py`: path checks (`Folders`), listing, names, create, rename and `Transfer`
  (copy/move in a thread with progress and cancel).
- `backend/trash.py`: freedesktop.org Trash in `~/.local/share/Trash`, shared with Dolphin.
- `backend/textfile.py`: text as lines plus format (encoding, BOM, newline, final newline); atomic save
  with a version check (`inode:size:mtime_ns`).
- `backend/images.py`: images as data URLs (≤ 30 MB) and the thumbnail cache (JPEG drawn by the panel,
  ≤ 256 KB, at most 4000 in `DECKY_PLUGIN_RUNTIME_DIR/thumbnails`).
- `backend/settings.py`: view per place (`list`, `details`, `small`, `medium`, `large`) and the Steam
  shortcut of each AppImage program.
- `backend/archives.py`: `Extraction` (same interface as `Transfer`): checks every entry before writing,
  staging folder, free-space guard, links created last and only inside, `clean()` after bsdtar.
  ZIP/TAR by Python; 7z, RAR and TAR + zstd by `/usr/bin/bsdtar` (libarchive, part of SteamOS) with
  a clean environment (no Decky `LD_LIBRARY_PATH`).
- `backend/properties.py`: totals without following links; stops after 20 s or 1 000 000 entries.
- `backend/screenshots.py`: read-only Steam screenshots in `~/.local/share/Steam/userdata/*/760/remote`.
- `backend/programs.py`: AppImage check (name, ELF header, not a link, not on a `noexec` drive),
  owner execute bit, and the program title without version or architecture. Steam runs a per-program
  launcher (`<runtime>/programs/<slug>.sh`, paths quoted with `shlex`) that unsets `LD_LIBRARY_PATH`,
  prefers X11 in gamescope, and logs the output and exit code. When an attempt fails quickly because of
  Steam's limits (FUSE message, `Bad system call`, code 159) it tries the next way: mount/steam,
  mount/outside (`systemd-run --user --wait --pipe` with the same environment), copy/steam, copy/outside.
  The copy is extracted once (`--appimage-extract`, without `LD_PRELOAD`) to `<slug>.app/<size>-<mtime>`
  and run through its `AppRun` with `APPIMAGE`/`APPDIR`. The way that worked is kept in `<slug>.how`.
  Electron sandbox failures are retried with `--no-sandbox`. The launcher puts `/usr/local/bin:/usr/bin:/bin`
  first in `PATH`: Steam's own `PATH` on the Deck had neither `fusermount` nor `systemd-run`.
  Since the October 2026 Steam client, non-Steam Linux shortcuts on the default tool run inside a
  pressure-vessel container (no FUSE, `NoNewPrivs`, seccomp). The panel sets the shortcut's compatibility
  tool to the one named "legacy" (`GetAvailableCompatTools`) and writes the choice to `<slug>.compat`,
  shown in the log. Inside the container the launcher reaches SteamOS's `systemd-run` under `/run/host`
  through the host's `ld-linux`, and does not pass container paths (`pressure-vessel`, `/run/host`).
  Shortcuts made by Open are temporary (`settings.temporary`) and the panel removes them from Steam
  when the program closes (and leftovers when it loads); Add to Steam keeps them (`settings.shortcuts`); the panel shows that log when the program closes quickly or with an error.
- `src/index.tsx`: Quick Access panel, full-screen page on the `/filetree` route, menus and dialogs.
- `src/api.ts`: backend calls and types. `src/kinds.ts`: icons and image/text extensions.
- `src/views.tsx`: list, details and icon grids (rows of tiles), thumbnails made one at a time.
- `src/editor.tsx`: line editor (Enter splits, Backspace at the start joins, drafts kept in memory).
- `src/viewer.tsx`: image viewer (folders and screenshots: `load`, optional `onTrash` and `actions`).
- `src/details.tsx`: order, search filter and the Properties dialog.
- `src/shots.tsx`: Steam screenshots tab (games, grid with Steam's own thumbnails, copy to Pictures).
- `src/programs.tsx`: warning dialog and the Steam shortcut (`SteamClient.Apps.AddShortcut` / `RunGame`).
  Gaming Mode only shows programs Steam started, so the backend never runs them.
- `src/modals.tsx`: text prompt and shared styles. `src/names.ts`: name check mirrored from `clean_name`.
- `src/i18n.ts`: texts, error messages and language detection.
- `tools/package.py`: installable ZIP in `out/` (needs `dist/index.js`).
- `tests/`: Python tests on temporary folders and `tests/frontend.test.mjs` (built frontend with a simulated Decky).

## Backend API

- `get_places()`, `list_folder(place, path)`, `create_folder(place, path, name)`,
  `rename(place, path, name, new_name)`, `move_to_trash(place, path, names)`.
- `start_transfer(kind, place, path, names, to_place, to_path)`, `get_transfer()`, `cancel_transfer()`.
  One transfer at a time.
- `list_trash()`, `restore_from_trash(names)`, `delete_from_trash(names)`, `empty_trash()`.
- `get_settings()`, `set_view(place, view)`.
- `read_text(place, path, name)`, `write_text(place, path, name, lines, format, version | None)`,
  `create_text_file(place, path, name)`.
- `read_image(place, path, name)`, `get_thumbnail(...)`, `store_thumbnail(..., url)`.
- `set_sort(place, sort)`, `get_properties(place, path, names)`, `start_extract(place, path, name)`
  (uses the transfer slot; kind `extract`, status has `result`).
- `list_screenshot_games()`, `list_screenshots(app)`, `read_screenshot(app, id, thumbnail)`,
  `copy_screenshots(app, ids | None, base, game)` (screenshot id: `"<user>/<file>"`).
- `prepare_program(place, path, name)` → `{path, folder, title, key, shortcut}`,
  `remember_shortcut(key, app_id)`.
- Event: `transfer_finished(kind, state, finished, items, folder, error, error_name, single_name)`.

## Safety rules (do not weaken)

- No `root` flag. The backend refuses to work if it runs as root.
- Paths are `(place, [names])`; never accept absolute paths from the frontend.
- Never follow symbolic links; never overwrite; copies go through a hidden partial name.
- Deleting goes through the Trash; permanent deletion only inside the Trash with confirmation.
- Archives: refuse the whole archive on any unsafe entry; never write through links; clean up on failure.
- Screenshots: read only; ids are validated as digits + a plain file name; links are ignored.
- Programs: turned off (`PROGRAMS_ENABLED = False` in `main.py` and `src/programs.tsx`) at the
  owner's request after the Deck tests failed; do not turn it back on without the owner. When on:
  only AppImages, only after the warning dialog, run by Steam as the user. The backend never
  executes anything: it sets the owner's execute bit and writes the launcher that Steam runs.
- No external services, telemetry or credentials.

## Validation

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile main.py backend/*.py
pnpm exec tsc --noEmit
pnpm run build
node --test tests/frontend.test.mjs
git diff --check
```

Do not claim something was validated on a Steam Deck if it was only tested in WSL.

## Releases

- Version in `package.json`; tag `vX.Y.Z` on `main`.
- Build from `main` with `pnpm run build` and `python3 tools/package.py`, then attach
  `out/FileTree-vX.Y.Z.zip` to the GitHub release.
