import asyncio
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
decky = types.ModuleType("decky")
decky.logger = types.SimpleNamespace(info=lambda *a: None)
sys.modules["decky"] = decky
import main  # noqa: E402


class PluginTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        decky.DECKY_USER_HOME = str(self.home)
        decky.emit = AsyncMock()
        self.plugin = main.Plugin()
        await self.plugin._main()
        (self.home / "Downloads").mkdir()

    async def asyncTearDown(self):
        await self.plugin._unload()
        self.tmp.cleanup()

    async def test_browse_create_and_trash(self):
        places = await self.plugin.get_places()
        self.assertEqual([p["key"] for p in places["places"]], ["downloads", "documents", "pictures", "music"])
        self.assertEqual(await self.plugin.create_folder("downloads", [], "Mods"), {"name": "Mods"})
        listed = await self.plugin.list_folder("downloads", [])
        self.assertEqual([e["name"] for e in listed["entries"]], ["Mods"])
        self.assertGreater(listed["free"], 0)
        self.assertEqual(await self.plugin.list_folder("downloads", [".."]), {"error": "not_allowed", "name": ""})
        self.assertEqual((await self.plugin.create_folder("downloads", [], "a:b"))["error"], "invalid_name")
        self.assertEqual(await self.plugin.move_to_trash("downloads", [], ["Mods"]), {"count": 1})
        trash = await self.plugin.list_trash()
        self.assertTrue(trash["entries"][0]["restorable"])
        restored = await self.plugin.restore_from_trash([trash["entries"][0]["name"]])
        self.assertEqual(restored, {"count": 1, "place": "downloads", "path": []})
        self.assertEqual((await self.plugin.move_to_trash("downloads", [], ["Mods", "Mods"]))["error"], "not_allowed")

    async def test_transfer_reports_when_finished(self):
        (self.home / "Pictures").mkdir(exist_ok=True)
        (self.home / "Downloads" / "Shot.png").write_bytes(b"png")
        status = await self.plugin.start_transfer("copy", "downloads", [], ["Shot.png"], "pictures", [])
        self.assertEqual(status["state"], "running")
        await self.plugin.task
        decky.emit.assert_awaited_with("transfer_finished", "copy", "done", 1, 1, "Pictures", "", "", "Shot.png")
        self.assertEqual((await self.plugin.get_transfer())["state"], "done")
        self.assertTrue((self.home / "Pictures" / "Shot.png").exists())
        missing = await self.plugin.start_transfer("move", "downloads", [], ["nope"], "pictures", [])
        self.assertEqual(missing, {"error": "not_found", "name": "nope"})

    async def test_one_transfer_at_a_time(self):
        (self.home / "Downloads" / "a").write_bytes(b"a")
        self.plugin.transfer = types.SimpleNamespace(state="running", cancel=lambda: None)
        busy = await self.plugin.start_transfer("copy", "downloads", [], ["a"], "music", [])
        self.assertEqual(busy["error"], "busy")
        self.plugin.transfer = None

    async def test_refuses_to_work_as_root(self):
        with patch.object(main.os, "geteuid", return_value=0):
            self.assertEqual((await self.plugin.create_folder("downloads", [], "x"))["error"], "root")
        self.assertFalse((self.home / "Downloads" / "x").exists())


if __name__ == "__main__":
    unittest.main()
