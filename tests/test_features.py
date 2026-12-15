import asyncio
import os
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_plugin import PluginBase, decky  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 100


class PropertiesAndSortTests(PluginBase):
    async def test_folder_totals_without_following_links(self):
        mods = self.home / "Downloads" / "Mods"
        (mods / "a" / "b").mkdir(parents=True)
        (mods / "one.txt").write_bytes(b"1" * 100)
        (mods / "a" / "two.txt").write_bytes(b"2" * 50)
        (mods / "link").symlink_to("/usr")
        result = await self.plugin.get_properties("downloads", [], ["Mods"])
        self.assertEqual({key: result[key] for key in ("size", "files", "folders", "links", "partial", "kind")},
                         {"size": 150, "files": 2, "folders": 2, "links": 1, "partial": False, "kind": "folder"})
        both = await self.plugin.get_properties("downloads", ["Mods"], ["one.txt", "a"])
        self.assertEqual((both["size"], both["files"], both["folders"]), (150, 2, 2))
        self.assertNotIn("modified", both)
        self.assertIn("error", await self.plugin.get_properties("downloads", [], ["../.."]))

    async def test_sort_is_remembered_per_folder(self):
        self.assertEqual((await self.plugin.get_settings())["sorts"]["downloads"], "date-desc")
        settings = await self.plugin.set_sort("music", "size-desc")
        self.assertEqual(settings["sorts"]["music"], "size-desc")
        self.assertEqual((await self.plugin.set_sort("music", "random"))["error"], "not_allowed")
        self.assertEqual((await self.plugin.set_sort("../", "name"))["error"], "not_allowed")


class ExtractTests(PluginBase):
    async def test_extract_through_the_plugin(self):
        path = self.home / "Downloads" / "Patch 1.2.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("patch/readme.txt", "hi")
            archive.writestr("patch/data.bin", "x" * 10)
        status = await self.plugin.start_extract("downloads", [], "Patch 1.2.zip")
        self.assertEqual((status["kind"], status["state"]), ("extract", "running"))
        self.assertEqual((await self.plugin.start_extract("downloads", [], "Patch 1.2.zip"))["error"], "busy")
        await self.plugin.task
        self.assertTrue((self.home / "Downloads" / "patch" / "readme.txt").is_file())
        decky.emit.assert_awaited_with("transfer_finished", "extract", "done", 1, 1, "Downloads/patch", "", "",
                                       "Patch 1.2.zip")
        self.assertEqual((await self.plugin.start_extract("downloads", [], "patch"))["error"], "not_archive")


class ScreenshotTests(PluginBase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        remote = self.home / ".local/share/Steam/userdata/1234/760/remote"
        tf2 = remote / "440" / "screenshots"
        (tf2 / "thumbnails").mkdir(parents=True)
        (tf2 / "20240101_1.jpg").write_bytes(JPEG)
        (tf2 / "thumbnails" / "20240101_1.jpg").write_bytes(JPEG[:20])
        (tf2 / "20240102_1.jpg").write_bytes(JPEG + b"more")
        (tf2 / "secret.jpg").symlink_to(self.home / ".ssh_key")
        (remote / "999" / "screenshots").mkdir(parents=True)
        (self.home / "Pictures").mkdir()
        self.tf2 = tf2

    async def test_games_and_shots_are_listed(self):
        games = (await self.plugin.list_screenshot_games())["games"]
        self.assertEqual([(game["app"], game["count"]) for game in games], [("440", 2)])
        shots = (await self.plugin.list_screenshots("440"))["shots"]
        self.assertEqual({shot["id"] for shot in shots}, {"1234/20240101_1.jpg", "1234/20240102_1.jpg"})
        small = await self.plugin.read_screenshot("440", "1234/20240101_1.jpg", True)
        self.assertEqual(small["size"], 20)
        full = await self.plugin.read_screenshot("440", "1234/20240101_1.jpg", False)
        self.assertEqual(full["size"], len(JPEG))

    async def test_nothing_outside_the_screenshots_can_be_read(self):
        for app, shot in (("440", "1234/../../../../.bashrc"), ("440", "../1234/x.jpg"), ("../440", "1234/a.jpg"),
                          ("440", "1234/secret.jpg"), ("440", "1234/20240101_1.txt"), ("440", "1234")):
            result = await self.plugin.read_screenshot(app, shot, False)
            self.assertIn("error", result, (app, shot))

    async def test_copy_to_pictures_only_adds_new_ones(self):
        status = await self.plugin.copy_screenshots("440", None, "Capturas de Steam", "Team: Fortress 2?")
        self.assertEqual((status["kind"], status["items"]), ("copy", 2))
        await self.plugin.task
        target = self.home / "Pictures" / "Capturas de Steam" / "Team Fortress 2"
        self.assertEqual(sorted(os.listdir(target)), ["20240101_1.jpg", "20240102_1.jpg"])
        self.assertTrue((self.tf2 / "20240101_1.jpg").exists())    # copied, never moved
        again = await self.plugin.copy_screenshots("440", None, "Capturas de Steam", "Team: Fortress 2?")
        self.assertEqual(again["error"], "already_copied")
        (self.tf2 / "20240103_1.jpg").write_bytes(JPEG)
        one = await self.plugin.copy_screenshots("440", ["1234/20240103_1.jpg"], "Capturas de Steam", "")
        await self.plugin.task
        self.assertEqual(one["items"], 1)
        self.assertTrue((self.home / "Pictures" / "Capturas de Steam" / "440" / "20240103_1.jpg").is_file())

    async def test_no_steam_folder_means_no_games(self):
        await asyncio.to_thread(lambda: os.rename(self.home / ".local", self.home / "elsewhere"))
        self.assertEqual(await self.plugin.list_screenshot_games(), {"games": []})
