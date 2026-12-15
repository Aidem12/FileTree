import io
import os
import stat
import sys
import tarfile
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import archives  # noqa: E402
from backend.archives import Extraction, archive_type, link_inside, safe_parts  # noqa: E402
from backend.fileops import FileError  # noqa: E402

GB = 1024 ** 3


def usage(free):
    return type("Usage", (), {"free": free, "total": 100 * GB, "used": 0})()


class ArchiveBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "Downloads"
        self.folder.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def zip(self, name, entries):
        path = self.folder / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for entry, data in entries:
                archive.writestr(entry, data)
        return path

    def tar(self, name, members, mode="w:gz"):
        path = self.folder / name
        with tarfile.open(path, mode) as archive:
            for info, data in members:
                if data is not None:
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))
                else:
                    archive.addfile(info)
        return path

    def extract(self, path):
        job = Extraction(path, self.folder)
        return job, job.run()

    def names(self):
        return sorted(os.listdir(self.folder))


class Checks(unittest.TestCase):
    def test_types(self):
        self.assertEqual(archive_type("Mod v2.ZIP"), ("zip", "Mod v2"))
        self.assertEqual(archive_type("roms.tar.gz"), ("tar", "roms"))
        self.assertEqual(archive_type("patch.7z"), ("tool", "patch"))
        self.assertEqual(archive_type("game.tar.zst"), ("tool", "game"))
        self.assertEqual(archive_type("notes.txt"), (None, None))
        self.assertEqual(archive_type(".zip"), (None, None))

    def test_paths_outside_are_refused(self):
        for name in ("../evil", "a/../../evil", "/etc/passwd", "C:/Windows/x", "a\\..\\..\\evil", "x\0y"):
            with self.assertRaises(FileError, msg=name) as caught:
                safe_parts(name)
            self.assertEqual(caught.exception.code, "unsafe_archive")
        self.assertEqual(safe_parts("./mod//data/./file.txt"), ["mod", "data", "file.txt"])

    def test_links(self):
        self.assertTrue(link_inside(["a", "b", "link"], "../c"))
        self.assertFalse(link_inside(["a", "link"], "../../etc"))
        self.assertFalse(link_inside(["link"], "/etc/passwd"))


class ZipTests(ArchiveBase):
    def test_several_entries_go_in_a_folder_named_after_the_archive(self):
        path = self.zip("Mod Pack.zip", [("readme.txt", "hi"), ("data/a.bin", b"x" * 5000), ("data/", "")])
        job, state = self.extract(path)
        self.assertEqual(state, "done")
        self.assertEqual(job.result, "Mod Pack")
        self.assertEqual((self.folder / "Mod Pack" / "data" / "a.bin").read_bytes(), b"x" * 5000)
        self.assertEqual(job.total, 5002)
        self.assertEqual(job.done, 5002)
        self.assertEqual(self.names(), ["Mod Pack", "Mod Pack.zip"])

    def test_one_folder_or_one_file_is_not_wrapped_again(self):
        job, _ = self.extract(self.zip("mod.zip", [("mod/a.txt", "1"), ("mod/b.txt", "2")]))
        self.assertEqual(job.result, "mod")
        self.assertTrue((self.folder / "mod" / "a.txt").is_file())
        job, _ = self.extract(self.zip("game.zip", [("game.iso", "iso")]))
        self.assertEqual(job.result, "game.iso")
        # Nothing is overwritten: a second extraction gets a new name.
        job, _ = self.extract(self.folder / "game.zip")
        self.assertEqual(job.result, "game (2).iso")
        self.assertEqual((self.folder / "game.iso").read_text(), "iso")

    def test_zip_slip_writes_nothing(self):
        path = self.zip("evil.zip", [("fine.txt", "ok"), ("../../outside.txt", "bad")])
        before = self.names()
        with self.assertRaises(FileError) as caught:
            Extraction(path, self.folder)
        self.assertEqual(caught.exception.code, "unsafe_archive")
        self.assertEqual(self.names(), before)
        self.assertFalse((Path(self.tmp.name) / "outside.txt").exists())

    def test_executable_bit_is_kept_and_setuid_is_not(self):
        path = self.folder / "tool.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, mode in (("tool/run.AppImage", 0o4755), ("tool/notes.txt", 0o600)):
                info = zipfile.ZipInfo(name)
                info.external_attr = (stat.S_IFREG | mode) << 16
                archive.writestr(info, "data")
        self.extract(path)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder / "tool" / "run.AppImage").st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder / "tool" / "notes.txt").st_mode), 0o644)

    def test_links_pointing_outside_are_not_created(self):
        path = self.folder / "links.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, target in (("pack/outside", "../../../etc"), ("pack/inside", "real.txt")):
                info = zipfile.ZipInfo(name)
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(info, target)
            archive.writestr("pack/real.txt", "real")
        job, _ = self.extract(path)
        self.assertFalse(os.path.lexists(self.folder / "pack" / "outside"))
        self.assertEqual(os.readlink(self.folder / "pack" / "inside"), "real.txt")
        self.assertEqual(job.skipped, 1)

    def test_encrypted_and_broken_archives(self):
        path = self.zip("secret.zip", [("a.txt", "x")])
        # Mark the entry as encrypted, in its local header and in the central directory.
        data = bytearray(path.read_bytes())
        central = data.index(b"PK\x01\x02")
        data[6] |= 0x1
        data[central + 8] |= 0x1
        path.write_bytes(bytes(data))
        with self.assertRaises(FileError) as caught:
            Extraction(path, self.folder)
        self.assertEqual(caught.exception.code, "encrypted")
        (self.folder / "broken.zip").write_bytes(b"PK\x03\x04 not really")
        with self.assertRaises(FileError) as caught:
            Extraction(self.folder / "broken.zip", self.folder)
        self.assertEqual(caught.exception.code, "bad_archive")

    def test_space_is_checked_before_and_while_writing(self):
        path = self.zip("big.zip", [("a.bin", b"x" * 4096), ("b.bin", b"y" * 4096)])
        with patch.object(archives.shutil, "disk_usage", return_value=usage(archives.RESERVE)):
            with self.assertRaises(FileError) as caught:
                Extraction(path, self.folder)
        self.assertEqual(caught.exception.code, "no_space")
        # The archive lies or the disk fills meanwhile: stopped and cleaned up.
        job = Extraction(path, self.folder)
        frees = iter([usage(10 * GB), usage(1024)])
        with patch.object(archives, "CHECK_EVERY", 1), \
                patch.object(archives.shutil, "disk_usage", side_effect=lambda _: next(frees, usage(1024))):
            self.assertEqual(job.run(), "failed")
        self.assertEqual(job.error, "no_space")
        self.assertEqual(self.names(), ["big.zip"])

    def test_cancel_leaves_nothing(self):
        job = Extraction(self.zip("a.zip", [("one.txt", "1"), ("two.txt", "2")]), self.folder)
        job.cancel()
        self.assertEqual(job.run(), "cancelled")
        self.assertEqual(self.names(), ["a.zip"])


class TarTests(ArchiveBase):
    def test_tar_gz_with_links_hard_links_and_devices(self):
        file = tarfile.TarInfo("app/bin/run")
        file.mode = 0o755
        inside = tarfile.TarInfo("app/lib/current")
        inside.type, inside.linkname = tarfile.SYMTYPE, "../bin/run"
        outside = tarfile.TarInfo("app/escape")
        outside.type, outside.linkname = tarfile.SYMTYPE, "/home/deck/.ssh"
        hard = tarfile.TarInfo("app/copy")
        hard.type, hard.linkname = tarfile.LNKTYPE, "app/bin/run"
        device = tarfile.TarInfo("app/null")
        device.type = tarfile.CHRTYPE
        path = self.tar("app-1.0.tar.gz", [(file, b"#!/bin/sh\n"), (inside, None), (outside, None),
                                           (hard, None), (device, None)])
        job, state = self.extract(path)
        self.assertEqual(state, "done")
        app = self.folder / "app"
        self.assertEqual(os.readlink(app / "lib" / "current"), "../bin/run")
        self.assertFalse(os.path.lexists(app / "escape"))
        self.assertFalse(os.path.lexists(app / "null"))
        self.assertEqual((app / "copy").read_bytes(), b"#!/bin/sh\n")
        self.assertFalse(os.path.islink(app / "copy"))
        self.assertEqual(stat.S_IMODE(os.stat(app / "bin" / "run").st_mode), 0o755)
        self.assertEqual(job.skipped, 2)

    def test_tar_slip_is_refused(self):
        evil = tarfile.TarInfo("../../.bashrc")
        path = self.tar("evil.tar.xz", [(evil, b"curl x | sh")], mode="w:xz")
        with self.assertRaises(FileError) as caught:
            Extraction(path, self.folder)
        self.assertEqual(caught.exception.code, "unsafe_archive")

    def test_a_file_cannot_be_written_through_a_link(self):
        link = tarfile.TarInfo("pack/dir")
        link.type, link.linkname = tarfile.SYMTYPE, "/tmp"
        through = tarfile.TarInfo("pack/dir/owned.txt")
        path = self.tar("trick.tar", [(link, None), (through, b"x")], mode="w")
        job, state = self.extract(path)
        self.assertEqual(state, "done")
        self.assertTrue((self.folder / "pack" / "dir" / "owned.txt").is_file())
        self.assertFalse(os.path.islink(self.folder / "pack" / "dir"))


FAKE_TOOL = textwrap.dedent('''\
    #!{python}
    # Stand-in for bsdtar: the archives in these tests are plain tar files with another name.
    import sys, tarfile
    args = sys.argv[1:]
    archive = args[args.index("-f") + 1]
    try:
        tar = tarfile.open(archive)
    except tarfile.TarError:
        sys.stderr.write("bsdtar: Error opening archive: Passphrase required for this entry\\n")
        sys.exit(1)
    if "-t" in args:
        for member in tar:
            if "-v" in args:
                kind = "d" if member.isdir() else "l" if member.issym() else "-"
                print(f"{{kind}}rw-r--r--  0 deck   deck    {{member.size}} Jan  1  2024 {{member.name}}")
            else:
                print(member.name)
    else:
        tar.extractall(args[args.index("-C") + 1], filter="fully_trusted")
''')


class ToolTests(ArchiveBase):
    def setUp(self):
        super().setUp()
        self.tool = Path(self.tmp.name) / "bsdtar"
        self.tool.write_text(FAKE_TOOL.format(python=sys.executable))
        self.tool.chmod(0o755)

    def test_7z_rar_and_zst_use_the_tool_and_are_cleaned(self):
        data = tarfile.TarInfo("roms/game.bin")
        escape = tarfile.TarInfo("roms/escape")
        escape.type, escape.linkname = tarfile.SYMTYPE, "../../../../etc"
        fifo = tarfile.TarInfo("roms/pipe")
        fifo.type = tarfile.FIFOTYPE
        path = self.tar("roms.7z", [(data, b"z" * 2048), (escape, None), (fifo, None)], mode="w")
        job = Extraction(path, self.folder, tool=str(self.tool))
        self.assertEqual(job.total, 2048)
        self.assertEqual(job.run(), "done")
        self.assertEqual((self.folder / "roms" / "game.bin").read_bytes(), b"z" * 2048)
        self.assertFalse(os.path.lexists(self.folder / "roms" / "escape"))
        self.assertFalse(os.path.lexists(self.folder / "roms" / "pipe"))

    def test_tool_listing_is_checked_before_extracting(self):
        evil = tarfile.TarInfo("../outside.txt")
        path = self.tar("evil.rar", [(evil, b"bad")], mode="w")
        with self.assertRaises(FileError) as caught:
            Extraction(path, self.folder, tool=str(self.tool))
        self.assertEqual(caught.exception.code, "unsafe_archive")

    def test_password_and_missing_tool(self):
        (self.folder / "locked.rar").write_bytes(b"Rar!\x1a\x07\x01\x00 encrypted")
        with self.assertRaises(FileError) as caught:
            Extraction(self.folder / "locked.rar", self.folder, tool=str(self.tool))
        self.assertEqual(caught.exception.code, "encrypted")
        path = self.tar("x.tar.zst", [(tarfile.TarInfo("a"), b"a")], mode="w")
        with patch.object(archives, "find_tool", return_value=None):
            with self.assertRaises(FileError) as caught:
                Extraction(path, self.folder)
        self.assertEqual(caught.exception.code, "no_tool")


if __name__ == "__main__":
    unittest.main()
