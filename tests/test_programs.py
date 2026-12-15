import asyncio
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.fileops import FileError  # noqa: E402
from backend.programs import prepare, program_title  # noqa: E402

ELF = b"\x7fELF" + b"\0" * 60


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name, data=ELF, mode=0o644):
        path = self.folder / name
        path.write_bytes(data)
        path.chmod(mode)
        return path

    def test_titles_drop_versions_and_architecture(self):
        self.assertEqual(program_title("ProtonUp-Qt-2.9.1-x86_64.AppImage"), "ProtonUp-Qt")
        self.assertEqual(program_title("EmuDeck-2.2.3.AppImage"), "EmuDeck")
        self.assertEqual(program_title("Cemu-x86_64.AppImage"), "Cemu")
        self.assertEqual(program_title("Ryujinx_v1.1.1403.appimage"), "Ryujinx")
        self.assertEqual(program_title("2048.AppImage"), "2048")

    def test_makes_only_the_owner_able_to_execute(self):
        path = self.make("Tool-1.0.AppImage")
        result = prepare(path)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o744)
        self.assertEqual(result, {"path": str(path), "folder": str(self.folder), "title": "Tool", "key": "tool"})

    def test_refuses_what_is_not_an_appimage(self):
        for name, data in (("notes.txt", ELF), ("fake.AppImage", b"#!/bin/sh\nrm -rf ~\n")):
            path = self.make(name, data)
            with self.assertRaises(FileError) as caught:
                prepare(path)
            self.assertEqual(caught.exception.code, "not_program")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)

    def test_refuses_links_and_folders(self):
        target = self.make("Real.AppImage")
        (self.folder / "Link.AppImage").symlink_to(target)
        with self.assertRaises(FileError) as caught:
            prepare(self.folder / "Link.AppImage")
        self.assertEqual(caught.exception.code, "link")
        (self.folder / "Dir.AppImage").mkdir()
        with self.assertRaises(FileError):
            prepare(self.folder / "Dir.AppImage")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)


decky = sys.modules.get("decky") or types.ModuleType("decky")
decky.logger = types.SimpleNamespace(info=lambda *a: None)
sys.modules["decky"] = decky
import main  # noqa: E402


class ShortcutTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / "Downloads").mkdir()
        (self.home / "Downloads" / "Tool-1.0.AppImage").write_bytes(ELF)
        (self.home / "Downloads" / "Tool-1.1.AppImage").write_bytes(ELF)
        self.plugin = main.Plugin()
        self.plugin._setup(str(self.home), str(self.home / "settings"), str(self.home / "data"))

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_new_versions_reuse_the_shortcut_and_it_is_remembered(self):
        first = await self.plugin.prepare_program("downloads", [], "Tool-1.0.AppImage")
        self.assertIsNone(first["shortcut"])
        self.assertEqual(await self.plugin.remember_shortcut(first["key"], 3000000001), {"ok": True})
        newer = await self.plugin.prepare_program("downloads", [], "Tool-1.1.AppImage")
        self.assertEqual(newer["shortcut"], 3000000001)
        again = main.Plugin()
        again._setup(str(self.home), str(self.home / "settings"), str(self.home / "data"))
        self.assertEqual(again.settings["shortcuts"], {"tool": 3000000001})

    async def test_bad_values_are_refused(self):
        for key, app_id in (("", 1), ("tool", 0), ("tool", "1"), (None, 5), ("tool", 2 ** 32), ("tool", True)):
            self.assertEqual((await self.plugin.remember_shortcut(key, app_id))["error"], "not_allowed")
        outside = await self.plugin.prepare_program("downloads", ["..", "etc"], "passwd")
        self.assertIn("error", outside)


if __name__ == "__main__":
    unittest.main()
