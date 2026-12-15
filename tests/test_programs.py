import asyncio
import os
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.fileops import FileError  # noqa: E402
from backend.programs import (  # noqa: E402
    LOG_LINES, prepare, program_title, read_log, slug, write_compat, write_launcher,
)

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

    # Stands in for systemd-run: starts the command with OUTSIDE=1, as if outside Steam's limits.
    FAKE_SYSTEMD_RUN = (
        '#!/bin/sh\n'
        'while [ $# -gt 0 ]; do\n'
        '  case "$1" in\n'
        '    -E) echo "$2" >> "$(dirname "$0")/passed-env"; export "$2"; shift 2 ;;\n'
        '    --working-directory=*) cd "${1#*=}" || exit 1; shift ;;\n'
        '    -*) shift ;;\n'
        '    *) break ;;\n'
        '  esac\n'
        'done\n'
        'OUTSIDE=1 exec "$@"\n')

    def fake_systemd_run(self):
        path = self.root / "systemd-run"
        path.write_text(self.FAKE_SYSTEMD_RUN)
        path.chmod(0o755)
        return str(path)

    def run_launcher(self, program, systemd_run="/nonexistent/systemd-run", **env):
        launcher = write_launcher(str(self.logs), program, systemd_run)
        self.assertEqual(stat.S_IMODE(os.stat(launcher).st_mode), 0o700)
        environment = {"PATH": os.environ["PATH"], "LD_LIBRARY_PATH": "/steam/runtime", **env}
        return subprocess.run([launcher], env=environment, timeout=30, stderr=subprocess.DEVNULL).returncode

    def test_keeps_the_output_and_how_it_ended(self):
        program = self.program('echo "starting in $(pwd)"\nprintf "\\033[31mred\\033[0m\\n" >&2\n'
                               'echo "ERROR: ld.so: object \'x/gameoverlayrenderer.so\' from LD_PRELOAD cannot be '
                               'preloaded (wrong ELF class: ELFCLASS32): ignored." >&2\nexit 3\n')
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

    # Stands in for an AppImage whose FUSE mount fails, like on the Deck from Gaming Mode.
    NO_FUSE = (
        'if [ "$1" = --appimage-extract ]; then\n'
        '  [ -z "$LD_PRELOAD" ] || exit 9\n'
        '  mkdir -p squashfs-root\n'
        '  printf \'#!/bin/sh\\necho "copy $APPDIR $APPIMAGE $*"\\nexit 0\\n\' > squashfs-root/AppRun\n'
        '  chmod +x squashfs-root/AppRun\n'
        '  exit 0\n'
        'fi\n'
        'echo "Cannot mount AppImage, please check your FUSE setup."\n'
        'exit 127\n')

    def test_extracts_a_copy_when_fuse_does_not_work_and_reuses_it(self):
        program = self.program(self.NO_FUSE)
        self.assertEqual(self.run_launcher(program, LD_PRELOAD="/nonexistent/overlay.so"), 0)
        copy = self.logs / (slug("tool") + ".app")
        stamp = next(copy.iterdir()).name
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 0)
        self.assertEqual(log["lines"][-1], f"copy {copy / stamp} {program['path']}")
        self.assertTrue(any(line.startswith("FileTree: Steam limits this program") for line in log["lines"]))
        self.assertIn("FileTree: opening it: copy steam", log["lines"])
        # The next time it goes straight to the copy.
        self.assertEqual(self.run_launcher(program), 0)
        lines = read_log(str(self.logs), "tool")["lines"]
        self.assertEqual(lines[0], "FileTree: opening it: copy steam")
        self.assertFalse(any("Cannot mount" in line for line in lines))
        # A new version (other size) tries FUSE again and replaces the old copy.
        Path(program["path"]).write_text("#!/bin/sh\n" + self.NO_FUSE + "\n")
        self.assertEqual(self.run_launcher(program), 0)
        self.assertEqual(len(list(copy.iterdir())), 1)
        self.assertNotEqual(next(copy.iterdir()).name, stamp)

    def test_reports_when_it_cannot_be_extracted(self):
        program = self.program('echo "Cannot mount AppImage, please check your FUSE setup."\nexit 127\n')
        self.assertEqual(self.run_launcher(program), 127)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["lines"][-1], "FileTree: it could not be extracted")
        self.assertFalse((self.logs / (slug("tool") + ".app")).exists())

    def test_opens_it_outside_steams_limits_when_fuse_fails_there(self):
        program = self.program('[ -n "$OUTSIDE" ] || { echo "Cannot mount AppImage, please check your FUSE setup."; exit 127; }\n'
                               'echo "outside in $(pwd) game $SteamGameId"\n')
        systemd_run = self.fake_systemd_run()
        self.assertEqual(self.run_launcher(program, systemd_run, SteamGameId="123"), 0)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 0)
        self.assertEqual(log["lines"][-1], f"outside in {self.folder} game 123")
        self.assertIn("FileTree: opening it: mount outside", log["lines"])
        self.assertFalse((self.logs / (slug("tool") + ".app")).exists())
        # Remembered for this version.
        self.assertEqual(self.run_launcher(program, systemd_run), 0)
        self.assertEqual(read_log(str(self.logs), "tool")["lines"][0], "FileTree: opening it: mount outside")

    def test_finds_system_programs_when_steams_path_misses_them(self):
        # Steam's PATH on the Deck had neither fusermount nor systemd-run.
        tools = self.root / "bin"
        tools.mkdir()
        (tools / "systemd-run").write_text(self.FAKE_SYSTEMD_RUN)
        (tools / "systemd-run").chmod(0o755)
        program = self.program('[ -n "$OUTSIDE" ] || { echo "Cannot mount AppImage, please check your FUSE setup."; exit 127; }\n'
                               'echo "path starts ${PATH%%:*}"\n')
        launcher = write_launcher(str(self.logs), program, str(tools / "systemd-run"))
        subprocess.run([launcher], env={"PATH": "/nonexistent"}, timeout=30, stderr=subprocess.DEVNULL)
        log = read_log(str(self.logs), "tool")
        self.assertEqual((log["code"], log["lines"][-1]), (0, "path starts /usr/local/bin"))

    def test_container_paths_are_not_passed_outside(self):
        program = self.program('[ -n "$OUTSIDE" ] || kill -SYS $$\necho fine\n')
        self.assertEqual(self.run_launcher(program, self.fake_systemd_run(), SteamGameId="7",
                                           VK_ICD_FILENAMES="/usr/lib/pressure-vessel/overrides/x.json",
                                           PRESSURE_VESSEL_RUNTIME="sniper", HOST_LIB="/run/host/usr/lib"), 0)
        passed = (self.root / "passed-env").read_text().splitlines()
        self.assertIn("SteamGameId=7", passed)
        self.assertFalse([line for line in passed if line.startswith(("VK_ICD", "PRESSURE_VESSEL", "HOST_LIB"))])

    def test_the_chosen_compatibility_tool_is_in_the_log(self):
        write_compat(str(self.logs), "tool", "legacy_runtime", ["proton_10", "legacy_runtime", "bad;$(x)"])
        self.run_launcher(self.program("exit 0\n"))
        self.assertEqual(read_log(str(self.logs), "tool")["lines"][0],
                         "FileTree: Steam compatibility tool: legacy_runtime (available: proton_10, legacy_runtime, bad(x))")
        for bad in (("", "x", []), ("tool", 5, []), ("tool", "x", "y"), ("tool", "x", [1]), ("tool", "x", ["a"] * 51)):
            with self.assertRaises(FileError):
                write_compat(str(self.logs), *bad)

    def test_bad_system_call_moves_on_to_the_next_way(self):
        program = self.program('[ -n "$OUTSIDE" ] || kill -SYS $$\necho fine\n')
        self.assertEqual(self.run_launcher(program, self.fake_systemd_run()), 0)
        log = read_log(str(self.logs), "tool")
        self.assertEqual((log["code"], log["lines"][-1]), (0, "fine"))

    def test_a_program_that_fails_by_itself_is_not_retried(self):
        program = self.program('echo "real error"\nexit 2\n')
        self.assertEqual(self.run_launcher(program, self.fake_systemd_run()), 2)
        self.assertEqual(read_log(str(self.logs), "tool")["lines"], ["real error"])
        self.assertFalse((self.logs / (slug("tool") + ".how")).exists())

    def test_electron_sandbox_is_retried_without_it(self):
        program = self.program('case "$*" in *--no-sandbox*) echo opened; exit 0;; esac\n'
                               'echo "The SUID sandbox helper binary was found, but is not configured correctly."\n'
                               'exit 133\n')
        self.assertEqual(self.run_launcher(program), 0)
        self.assertEqual(read_log(str(self.logs), "tool")["lines"][-1], "opened")

    def test_long_output_and_password_prompts(self):
        program = self.program('i=0\nwhile [ $i -lt 3000 ]; do echo "line $i"; i=$((i+1)); done\n'
                               'echo "[sudo] password for deck:"\nexit 1\n')
        self.run_launcher(program)
        log = read_log(str(self.logs), "tool")
        self.assertEqual(log["code"], 1)
        self.assertTrue(log["cut"])
        self.assertTrue(log["admin"])
        self.assertEqual(len(log["lines"]), LOG_LINES)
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
        # The feature is switched off in releases; these tests check the code behind the switch.
        switch = mock.patch.object(main, "PROGRAMS_ENABLED", True)
        switch.start()
        self.addCleanup(switch.stop)

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_switched_off_nothing_is_prepared(self):
        with mock.patch.object(main, "PROGRAMS_ENABLED", False):
            result = await self.plugin.prepare_program("downloads", [], "Tool-1.0.AppImage")
        self.assertEqual(result["error"], "programs_off")
        path = self.home / "Downloads" / "Tool-1.0.AppImage"
        self.assertFalse(path.stat().st_mode & stat.S_IXUSR)
        self.assertFalse((self.home / "data" / "programs").exists())

    def test_the_release_ships_with_it_switched_off(self):
        source = (Path(__file__).resolve().parents[1] / "main.py").read_text()
        self.assertIn("\nPROGRAMS_ENABLED = False\n", source)
        panel = (Path(__file__).resolve().parents[1] / "src" / "programs.tsx").read_text()
        self.assertIn("export const PROGRAMS_ENABLED = false;", panel)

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
        self.assertEqual(await self.plugin.finished_program(3000000002),
                         {"key": "tool", "temporary": False, "log": None})
        Path(program["launcher"][:-3] + ".log").write_text("FileTree 2026-12-15 10:00:00\nx\nhello\nFileTree: exit 2 after 1 s\n")
        finished = await self.plugin.finished_program(3000000002)
        self.assertEqual((finished["log"]["code"], finished["log"]["lines"]), (2, ["hello"]))
        self.assertEqual((await self.plugin.program_log("Tool-1.0.AppImage"))["code"], 2)
        self.assertEqual(await self.plugin.finished_program(440), {"none": True})

    async def test_opened_programs_get_a_temporary_shortcut(self):
        self.assertEqual(await self.plugin.remember_shortcut("tool", 3000000003, False), {"ok": True})
        program = await self.plugin.prepare_program("downloads", [], "Tool-1.1.AppImage")
        self.assertEqual((program["shortcut"], program["kept"]), (3000000003, False))
        self.assertTrue((await self.plugin.finished_program(3000000003))["temporary"])
        # Only temporary shortcuts are forgotten, and they are remembered across restarts until then.
        again = main.Plugin()
        again._setup(str(self.home), str(self.home / "settings"), str(self.home / "data"))
        self.assertEqual(again.settings["temporary"], {"tool": 3000000003})
        self.assertEqual(await self.plugin.forget_shortcut(3000000003), {"ok": True})
        self.assertEqual(await self.plugin.finished_program(3000000003), {"none": True})
        # "Add to Steam" turns a temporary shortcut into a kept one, which is never forgotten.
        await self.plugin.remember_shortcut("tool", 3000000004, False)
        await self.plugin.remember_shortcut("tool", 3000000004, True)
        self.assertEqual((self.plugin.settings["shortcuts"], self.plugin.settings["temporary"]),
                         ({"tool": 3000000004}, {}))
        self.assertEqual(await self.plugin.forget_shortcut(3000000004), {"ok": False})
        self.assertTrue((await self.plugin.prepare_program("downloads", [], "Tool-1.0.AppImage"))["kept"])
        self.assertEqual((await self.plugin.remember_shortcut("tool", 5, "yes"))["error"], "not_allowed")


if __name__ == "__main__":
    unittest.main()
