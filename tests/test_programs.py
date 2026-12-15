import asyncio
import os
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.fileops import FileError  # noqa: E402
from backend.programs import prepare, program_title, read_log, slug, write_launcher  # noqa: E402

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


class LauncherTests(unittest.TestCase):
    """The launcher Steam runs: a shell script stands in for the AppImage."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / "My $HOME 'apps'"
        self.folder.mkdir()
        self.logs = self.root / "programs"

    def tearDown(self):
        self.tmp.cleanup()

    def program(self, body, name="Tool `x` 1.0.AppImage"):
        path = self.folder / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
        return {"path": str(path), "folder": str(self.folder), "title": "Tool", "key": "tool"}

    def run_launcher(self, program, **env):
        launcher = write_launcher(str(self.logs), program)
        self.assertEqual(stat.S_IMODE(os.stat(launcher).st_mode), 0o700)
        environment = {"PATH": os.environ["PATH"], "LD_LIBRARY_PATH": "/steam/runtime", **env}
        return subprocess.run([launcher], env=environment, timeout=30).returncode

    def test_keeps_the_output_and_how_it_ended(self):
        program = self.program('echo "starting in $(pwd)"\nprintf "\\033[31mred\\033[0m\\n" >&2\nexit 3\n')
        self.assertEqual(self.run_launcher(program), 3)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 3)
        self.assertIsInstance(log["seconds"], int)
        self.assertTrue(log["started"])
        self.assertEqual(log["lines"], [f"starting in {self.folder}", "red"])
        self.assertFalse(log["cut"])
        self.assertFalse(log["admin"])

    def test_clears_what_steam_sets_for_its_own_libraries(self):
        program = self.program('echo "lib=$LD_LIBRARY_PATH wl=$WAYLAND_DISPLAY qt=$QT_QPA_PLATFORM"\n')
        self.assertEqual(self.run_launcher(program, DISPLAY=":0", WAYLAND_DISPLAY="gamescope-0"), 0)
        self.assertEqual(read_log(str(self.logs), "tool")["lines"], ["lib= wl= qt=xcb"])

    def test_runs_it_extracted_when_fuse_is_missing(self):
        program = self.program('if [ -z "$APPIMAGE_EXTRACT_AND_RUN" ]; then echo "fuse: device not found"; exit 127; fi\n'
                               'echo extracted\n')
        self.assertEqual(self.run_launcher(program), 0)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 0)
        self.assertEqual(log["lines"][-1], "extracted")

    def test_long_output_and_password_prompts(self):
        program = self.program('i=0\nwhile [ $i -lt 3000 ]; do echo "line $i"; i=$((i+1)); done\n'
                               'echo "[sudo] password for deck:"\nexit 1\n')
        self.run_launcher(program)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 1)
        self.assertTrue(log["cut"])
        self.assertTrue(log["admin"])
        self.assertEqual(len(log["lines"]), 20)
        self.assertEqual(log["lines"][-1], "[sudo] password for deck:")

    def test_no_log_before_the_first_run(self):
        with self.assertRaises(FileError) as caught:
            read_log(str(self.logs), "tool")
        self.assertEqual(caught.exception.code, "no_log")

    def test_names_are_safe_and_distinct(self):
        self.assertNotEqual(slug("a b"), slug("a-b"))
        self.assertRegex(slug("../../étrange"), r"^[a-z0-9-]+$")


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
        self.assertEqual((await self.plugin.program_log("notes.txt"))["error"], "not_program")
        for app_id in (True, "1", None):
            self.assertEqual(await self.plugin.finished_program(app_id), {"none": True})

    async def test_steam_runs_the_launcher_and_the_log_is_found(self):
        program = await self.plugin.prepare_program("downloads", [], "Tool-1.1.AppImage")
        self.assertTrue(program["launcher"].startswith(str(self.home / "data" / "programs")))
        self.assertIn(program["path"], Path(program["launcher"]).read_text())
        self.assertEqual((await self.plugin.program_log("Tool-1.0.AppImage"))["error"], "no_log")
        await self.plugin.remember_shortcut("tool", 3000000002)
        self.assertEqual(await self.plugin.finished_program(3000000002), {"none": True})
        Path(program["launcher"][:-3] + ".log").write_text("FileTree 2026-12-15 10:00:00\nx\nhello\nFileTree: exit 2 after 1 s\n")
        finished = await self.plugin.finished_program(3000000002)
        self.assertEqual((finished["code"], finished["lines"], finished["title"]), (2, ["hello"], "tool"))
        self.assertEqual((await self.plugin.program_log("Tool-1.0.AppImage"))["code"], 2)
        self.assertEqual(await self.plugin.finished_program(440), {"none": True})


if __name__ == "__main__":
    unittest.main()
