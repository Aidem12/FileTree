import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import fileops
from backend.fileops import FileError, Folders, Transfer, clean_name, create_folder, listing, rename, unique_name
from backend.places import resolve_places
from backend.trash import Trash


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.places = resolve_places(self.home)
        self.folders = Folders(self.places)
        for key in self.places:
            self.folders.root(key)
        self.downloads = self.places["downloads"]
        self.pictures = self.places["pictures"]

    def tearDown(self):
        self.tmp.cleanup()

    def code(self, call, *args):
        with self.assertRaises(FileError) as caught:
            call(*args)
        return caught.exception.code


class PlacesTests(Home):
    def test_defaults_and_user_dirs(self):
        self.assertEqual(self.places["music"], self.home / "Music")
        config = self.home / ".config"
        config.mkdir()
        (config / "user-dirs.dirs").write_text(
            '# comment\nXDG_DOWNLOAD_DIR="$HOME/Descargas"\nXDG_MUSIC_DIR="$HOME"\n'
            'XDG_PICTURES_DIR="/etc"\nXDG_DOCUMENTS_DIR="$HOME/Descargas"\n')
        places = resolve_places(self.home)
        self.assertEqual(places["downloads"], self.home / "Descargas")
        self.assertEqual(places["music"], self.home / "Music")        # the home itself: refused
        self.assertEqual(places["pictures"], self.home / "Pictures")  # outside the home: refused
        self.assertEqual(places["documents"], self.home / "Documents")  # already used: refused


class PathTests(Home):
    def test_only_names_inside_the_places(self):
        for path in (["..", "x"], ["a/b"], [".config"], [""], "Downloads", [3]):
            with self.subTest(path=path):
                self.assertEqual(self.code(self.folders.folder, "downloads", path), "not_allowed")
        self.assertEqual(self.code(self.folders.folder, "home", []), "not_allowed")
        self.assertEqual(self.code(self.folders.entry, "downloads", [], ".bashrc"), "not_allowed")

    def test_links_are_never_followed(self):
        os.symlink("/etc", self.downloads / "etc")
        self.assertEqual(self.code(self.folders.folder, "downloads", ["etc"]), "link")
        entries, _ = listing(self.downloads)
        self.assertEqual(entries[0]["kind"], "link")
        self.assertEqual(self.folders.entry("downloads", [], "etc"), self.downloads / "etc")

    def test_listing_hides_hidden_files_and_sorts_folders_first(self):
        (self.downloads / "b.txt").write_text("hi")
        (self.downloads / "A").mkdir()
        (self.downloads / ".hidden").write_text("x")
        entries, truncated = listing(self.downloads)
        self.assertEqual([(e["name"], e["kind"], e["size"]) for e in entries],
                         [("A", "folder", None), ("b.txt", "file", 2)])
        self.assertFalse(truncated)

    def test_missing_place_is_created(self):
        os.rmdir(self.places["music"])
        self.assertEqual(self.folders.folder("music", []), self.places["music"])
        self.assertTrue(self.places["music"].is_dir())


class NameTests(Home):
    def test_names(self):
        self.assertEqual(clean_name("  Fotos 2024 "), "Fotos 2024")
        for bad in ("", "  ", ".", "..", ".oculto", "a/b", "a:b", "que?", "fin.", "x" * 256, "a\nb", None):
            with self.subTest(bad=bad):
                self.assertEqual(self.code(clean_name, bad), "invalid_name")

    def test_unique_names_keep_the_extension(self):
        (self.downloads / "foto.jpg").write_text("1")
        (self.downloads / "foto (2).jpg").write_text("2")
        (self.downloads / "Carpeta.v1").mkdir()
        self.assertEqual(unique_name(self.downloads, "foto.jpg"), "foto (3).jpg")
        self.assertEqual(unique_name(self.downloads, "Carpeta.v1"), "Carpeta.v1 (2)")
        self.assertEqual(unique_name(self.downloads, "nuevo.txt"), "nuevo.txt")

    def test_create_and_rename_never_overwrite(self):
        self.assertEqual(create_folder(self.downloads, " Juegos "), "Juegos")
        self.assertEqual(self.code(create_folder, self.downloads, "Juegos"), "exists")
        (self.downloads / "a.txt").write_text("a")
        (self.downloads / "b.txt").write_text("b")
        self.assertEqual(self.code(rename, self.downloads / "a.txt", "b.txt"), "exists")
        self.assertEqual((self.downloads / "b.txt").read_text(), "b")
        self.assertEqual(rename(self.downloads / "a.txt", "c.txt"), "c.txt")
        self.assertEqual((self.downloads / "c.txt").read_text(), "a")


class TransferTests(Home):
    def make_tree(self):
        album = self.downloads / "Album"
        (album / "Disco 1").mkdir(parents=True)
        (album / "Disco 1" / "01.flac").write_bytes(b"x" * 3_000_000)
        (album / "cover.jpg").write_bytes(b"jpg")
        os.symlink("/etc/passwd", album / "link")
        return album

    def test_copy_folder_keeps_links_as_links_and_duplicates_get_a_new_name(self):
        album = self.make_tree()
        job = Transfer("copy", [album], self.pictures, self.folders)
        self.assertEqual(job.run(), "done")
        copied = self.pictures / "Album"
        self.assertEqual((copied / "Disco 1" / "01.flac").stat().st_size, 3_000_000)
        self.assertTrue(os.path.islink(copied / "link"))
        self.assertEqual(job.done, job.total)
        self.assertEqual(Transfer("copy", [album], self.pictures, self.folders).run(), "done")
        self.assertTrue((self.pictures / "Album (2)" / "cover.jpg").exists())
        self.assertTrue(album.exists())
        self.assertEqual(Transfer("copy", [album], self.downloads, self.folders).run(), "done")
        self.assertTrue((self.downloads / "Album (2)").is_dir())    # duplicate in the same folder

    def test_move_and_refusals(self):
        album = self.make_tree()
        self.assertEqual(self.code(Transfer, "move", [album], self.downloads, self.folders), "same_folder")
        self.assertEqual(self.code(Transfer, "copy", [album], album / "Disco 1", self.folders), "into_itself")
        self.assertEqual(self.code(Transfer, "move", [album], album, self.folders), "into_itself")
        (self.pictures / "Album").mkdir()
        self.assertEqual(Transfer("move", [album], self.pictures, self.folders).run(), "done")
        self.assertFalse(album.exists())
        self.assertTrue((self.pictures / "Album (2)" / "Disco 1" / "01.flac").exists())
        self.assertEqual(list((self.pictures / "Album").iterdir()), [])  # untouched

    def test_cancel_leaves_nothing_half_copied(self):
        album = self.make_tree()
        job = Transfer("copy", [album], self.pictures, self.folders)
        real_copy = Transfer.copy_file

        def cancel_midway(self, source, target):
            self.cancel()
            return real_copy(self, source, target)
        with patch.object(Transfer, "copy_file", cancel_midway):
            self.assertEqual(job.run(), "cancelled")
        self.assertEqual(list(self.pictures.iterdir()), [])
        self.assertTrue((album / "Disco 1" / "01.flac").exists())

    def test_failed_move_keeps_the_source(self):
        album = self.make_tree()
        job = Transfer("move", [album], self.pictures, self.folders)
        with patch.object(Transfer, "same_drive", lambda self, item: False), \
                patch.object(Transfer, "copy_file", side_effect=OSError(28, "No space")):
            self.assertEqual(job.run(), "failed")
        self.assertEqual(job.status()["error"], "no_space")
        self.assertTrue((album / "Disco 1" / "01.flac").exists())
        self.assertEqual(list(self.pictures.iterdir()), [])

    def test_space_is_checked_before_copying(self):
        album = self.make_tree()
        usage = os.statvfs(self.pictures)
        free = usage.f_bavail * usage.f_frsize
        with patch.object(fileops, "RESERVE", free):
            self.assertEqual(self.code(Transfer, "copy", [album], self.pictures, self.folders), "no_space")
            # A move on the same drive needs no extra space.
            Transfer("move", [album], self.pictures, self.folders)


class TrashTests(Home):
    def test_trash_restore_and_delete(self):
        trash = Trash(self.home)
        folder = self.downloads / "Viejo"
        folder.mkdir()
        (folder / "nota.txt").write_text("hola")
        name = trash.put(folder / "nota.txt")
        self.assertFalse((folder / "nota.txt").exists())
        info = (self.home / ".local/share/Trash/info" / f"{name}.trashinfo").read_text()
        self.assertIn("Path=" + str(folder / "nota.txt"), info.replace("%20", " "))
        # Same name trashed twice: both kept.
        (folder / "nota.txt").write_text("otra")
        second = trash.put(folder / "nota.txt")
        self.assertNotEqual(name, second)
        self.assertEqual(len(trash.entries()), 2)
        # The folder was deleted meanwhile: restoring recreates it; the second gets a new name.
        trash.put(folder)
        place, path, final = trash.restore(name, self.folders)
        self.assertEqual((place, path, final), ("downloads", ["Viejo"], "nota.txt"))
        self.assertEqual((self.downloads / "Viejo" / "nota.txt").read_text(), "hola")
        self.assertEqual(trash.restore(second, self.folders)[2], "nota (2).txt")
        self.assertEqual(trash.empty(), 1)
        self.assertEqual(trash.entries(), [])
        self.assertEqual(self.code(trash.delete, "../x"), "not_found")

    def test_items_from_elsewhere_are_not_restored_here(self):
        trash = Trash(self.home)
        outside = self.home / "Otro"
        outside.mkdir()
        (outside / "x").write_text("x")
        name = trash.put(outside / "x")
        self.assertEqual(self.code(trash.restore, name, self.folders), "restore_elsewhere")
        self.assertTrue((self.home / ".local/share/Trash/files" / name).exists())


if __name__ == "__main__":
    unittest.main()
