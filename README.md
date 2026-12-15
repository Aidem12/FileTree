# FileTree

A simple file manager for the Steam Deck that works in Gaming Mode with the controller. It is a
[Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin.

FileTree only works in four folders: **Downloads**, **Documents**, **Pictures** and **Music**.
It is built to make mistakes hard: nothing is overwritten, deleted items go to the Trash, and it
never touches system files.

## Features

- Browse the four folders full screen from the Quick Access menu.
- Copy, move, rename and create folders. Select several items with the controller.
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
| A | Open a folder, or show the options of a file |
| ☰ (Options) | Options: copy, move, rename, move to Trash |
| X / Y (secondary) | Select or unselect the item |
| B | Leave FileTree |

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
