# FileTree

A simple file manager for the Steam Deck that works in Gaming Mode with the controller. It is a
[Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin.

FileTree only works in four folders: **Downloads**, **Documents**, **Pictures** and **Music**.
It is built to make mistakes hard: nothing is overwritten, deleted items go to the Trash, and it
never touches system files.

## Features

- Browse the four folders full screen from the Quick Access menu.
- **Views**: list, details, and small, medium or large icons (with thumbnails for pictures).
  Each folder remembers its view.
- Copy, move, rename and create folders. Select several items with the controller.
- **Order and search**: by name, date or size (Downloads starts with the newest), and a search that
  filters the current folder.
- **Extract** ZIP, RAR, 7z and TAR (gzip, bzip2, xz, Zstandard) archives next to themselves.
- **Properties**: total size and number of files and folders, also for several items.
- **Steam screenshots** tab, read only: screenshots by game, full-screen viewer, and **Copy to
  Pictures** (one, a selection or all of a game) into `Pictures/Steam Screenshots/<game>`.
- **Text editor** for `txt`, `ini`, `cfg`, `json`, `log`, `md` and similar files: edit line by line
  with the on-screen keyboard, keep writing with Enter, insert, duplicate or delete lines, find,
  undo, and create new text files.
- **Image viewer**: full screen, L1 / R1 for the previous / next picture.
- **AppImage programs**: **turned off for now.** Since the October 2026 Steam client, AppImages
  added as non-Steam games do not start from Gaming Mode, so FileTree lists them but does not open
  them. The code stays (`PROGRAMS_ENABLED` in `main.py` and `src/programs.tsx`). When it was on:
  A opened them through Steam after a warning about what they can and cannot do. The Steam entry used to open it is removed when it
  closes; **Add to Steam** keeps one in your library, reused by its new versions. Programs started by
  Steam have some limits (no FUSE mount, some system calls refused); when an AppImage fails because of
  them, FileTree tries it through your own session (`systemd-run --user`, like Desktop Mode) and from an
  extracted copy, and remembers what worked for that version. If a program closes by itself, FileTree
  shows what it printed (also in its menu: **What it showed**).
- **Trash**: deleted items can be restored. It is the same Trash as Dolphin's in Desktop Mode.
- Progress bar for copies and moves, with cancel, and a notification when they finish.
- English and Spanish, following the Steam language.

## Install

1. Install [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader).
2. Download `FileTree-vX.Y.Z.zip` from the [releases](https://github.com/Aidem12/FileTree/releases).
3. In Decky: **Settings → Developer → Install Plugin from ZIP**.

No Desktop Mode or terminal needed.

## Controls

| Button | Action |
| --- | --- |
| A | Open a folder, an image (viewer) or a text file (editor) |
| Y or ☰ | Options: copy, move, rename, move to Trash; in the editor, line options |
| X | Select or unselect the item |
| B | Up one folder, or close the editor / viewer; at the top it asks before leaving FileTree |
| L1 / R1 | Switch between Downloads, Documents, Pictures, Music, Screenshots and Trash; in the viewer, previous / next picture |

To copy or move, pick **Copy** or **Move**, open the destination folder and press **Paste here**.

## Safety

- The plugin runs **without administrator rights** (no `root` flag), so every file it creates
  belongs to you. It refuses to work if it were ever started as root.
- Only the four folders are reachable. Hidden files and folders are not shown.
- **Links are never followed**: a link is shown, renamed, copied and trashed as a link.
- **Nothing is overwritten**: an existing name gets ` (2)`, ` (3)`…
- Copies are written under a hidden temporary name and only renamed when complete. A cancelled or
  failed copy leaves nothing half-written; a move only removes the original after the copy is complete.
- Free space is checked before copying, keeping 512 MB free.
- Names with `/ \ : * ? " < > |`, or starting or ending with a dot, are refused (they break on SD
  cards and Windows).
- Deleting goes through the Trash. Deleting forever is only possible from the Trash, with confirmation.
- The editor keeps the file's encoding (UTF-8 or Latin-1), BOM, line endings (including Windows CRLF)
  and permissions. It saves to a temporary copy and replaces the file only when complete, refuses to
  overwrite a file another program changed meanwhile, keeps unsaved changes if you leave, and does not
  open binary files or files over 2 MB.
- Thumbnails are kept in the plugin's own data folder, never next to your pictures.
- Extracting checks every entry first: an archive with an entry that tries to write outside the folder
  (absolute paths or `..`, the "zip slip" trick) is refused and nothing is written. Free space is
  checked before and while extracting. Everything goes to a hidden temporary folder that is removed
  if anything fails or you cancel. Links are only created if they point inside the extracted folder,
  never followed while writing; devices, pipes and setuid bits are never created. Password-protected
  archives are not opened. A single file or folder is placed directly; otherwise a folder named after
  the archive is created. Nothing is overwritten.
- Steam screenshots are never changed or deleted: only copied. Copying again only adds new ones.
- AppImages cannot be opened while the feature is turned off. When on, they only run after you
  confirm a warning, every time. FileTree checks that the file really is
  a Linux program, gives only its owner the execute permission, and Steam runs it as you, never as
  administrator: it can change files in your home folder, but not SteamOS. Programs that ask for a
  password do not work in Gaming Mode.

## Development

Requirements: Node.js 22, pnpm 9, Python 3.12.

```bash
pnpm install
python3 -m unittest discover -s tests -v
pnpm exec tsc --noEmit
pnpm run build
node --test tests/frontend.test.mjs
python3 tools/package.py   # out/FileTree-vX.Y.Z.zip
```

## License

BSD 3-Clause. See [LICENSE](LICENSE).
