import codecs
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import textfile
from backend.fileops import FileError
from backend.textfile import create_text_file, read_text, write_text


def fmt(opened):
    return {k: opened[k] for k in ("encoding", "bom", "newline", "final_newline")}


class TextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def code(self, call, *args):
        with self.assertRaises(FileError) as caught:
            call(*args)
        return caught.exception.code

    def test_keeps_windows_line_endings_bom_and_final_newline(self):
        path = self.folder / "game.ini"
        path.write_bytes(codecs.BOM_UTF8 + "[Video]\r\nFPS=30\r\nNombre=Niño\r\n".encode())
        opened = read_text(path)
        self.assertEqual(opened["lines"], ["[Video]", "FPS=30", "Nombre=Niño"])
        self.assertEqual(fmt(opened), {"encoding": "utf-8", "bom": True, "newline": "crlf", "final_newline": True})
        lines = opened["lines"]
        lines[1] = "FPS=60"
        write_text(path, lines, fmt(opened), opened["version"])
        self.assertEqual(path.read_bytes(), codecs.BOM_UTF8 + "[Video]\r\nFPS=60\r\nNombre=Niño\r\n".encode())

    def test_latin1_files_stay_latin1(self):
        path = self.folder / "old.cfg"
        path.write_bytes("año=1\n".encode("latin-1"))
        opened = read_text(path)
        self.assertEqual((opened["lines"], opened["encoding"]), (["año=1", ""][:1], "latin-1"))
        write_text(path, ["año=2"], fmt(opened), opened["version"])
        self.assertEqual(path.read_bytes(), "año=2\n".encode("latin-1"))
        self.assertEqual(self.code(write_text, path, ["emoji 🎮"], fmt(opened), None), "encoding")

    def test_refuses_binary_large_and_links(self):
        (self.folder / "x.bin").write_bytes(b"\x00\x01")
        self.assertEqual(self.code(read_text, self.folder / "x.bin"), "not_text")
        big = self.folder / "big.log"
        big.write_bytes(b"a" * (textfile.TEXT_LIMIT + 1))
        self.assertEqual(self.code(read_text, big), "too_large")
        os.symlink("/etc/hostname", self.folder / "link.txt")
        self.assertEqual(self.code(read_text, self.folder / "link.txt"), "link")

    def test_changed_on_disk_is_not_overwritten(self):
        path = self.folder / "a.txt"
        path.write_text("uno\n")
        opened = read_text(path)
        path.write_text("cambiado por el juego\n")
        os.utime(path, ns=(1, 1))
        self.assertEqual(self.code(write_text, path, ["dos"], fmt(opened), opened["version"]), "changed")
        self.assertEqual(path.read_text(), "cambiado por el juego\n")
        write_text(path, ["dos"], fmt(opened), None)   # explicit overwrite
        self.assertEqual(path.read_text(), "dos\n")

    def test_failed_save_keeps_the_original_and_no_partial(self):
        path = self.folder / "a.txt"
        path.write_text("original\n")
        opened = read_text(path)
        with patch.object(textfile.os, "replace", side_effect=OSError(28, "No space")):
            self.assertEqual(self.code(write_text, path, ["nuevo"], fmt(opened), opened["version"]), "no_space")
        self.assertEqual(path.read_text(), "original\n")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["a.txt"])

    def test_lines_cannot_smuggle_newlines_and_mode_is_kept(self):
        path = self.folder / "run.sh"
        path.write_text("echo hi\n")
        os.chmod(path, 0o755)
        opened = read_text(path)
        self.assertEqual(self.code(write_text, path, ["a\nb"], fmt(opened), opened["version"]), "not_allowed")
        write_text(path, ["echo bye"], fmt(opened), opened["version"])
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o755)

    def test_create_text_file(self):
        self.assertEqual(create_text_file(self.folder, " notas.txt "), "notas.txt")
        self.assertEqual(self.code(create_text_file, self.folder, "notas.txt"), "exists")
        self.assertEqual(read_text(self.folder / "notas.txt")["lines"], [""])


if __name__ == "__main__":
    unittest.main()
