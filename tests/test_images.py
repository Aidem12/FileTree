import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import images
from backend.fileops import FileError
from backend.images import Thumbnails, read_image

JPEG = "data:image/jpeg;base64,/9j/AAAA"


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.thumbs = Thumbnails(self.folder / "cache")

    def tearDown(self):
        self.tmp.cleanup()

    def code(self, call, *args):
        with self.assertRaises(FileError) as caught:
            call(*args)
        return caught.exception.code

    def test_only_real_images_within_the_limit(self):
        (self.folder / "a.txt").write_text("x")
        self.assertEqual(self.code(read_image, self.folder / "a.txt"), "not_image")
        os.symlink("/etc/passwd", self.folder / "b.png")
        self.assertEqual(self.code(read_image, self.folder / "b.png"), "link")
        big = self.folder / "c.jpg"
        big.write_bytes(b"x" * 10)
        with patch.object(images, "IMAGE_LIMIT", 5):
            self.assertEqual(self.code(read_image, big), "too_large")
        self.assertTrue(read_image(big)["url"].startswith("data:image/jpeg;base64,"))

    def test_thumbnails_follow_the_file_and_reject_anything_but_small_jpeg(self):
        photo = self.folder / "p.png"
        photo.write_bytes(b"one")
        self.thumbs.put(photo, JPEG)
        self.assertEqual(self.thumbs.get(photo), JPEG)
        photo.write_bytes(b"changed")   # new size: the old thumbnail no longer applies
        self.assertIsNone(self.thumbs.get(photo))
        for bad in ("data:image/png;base64,iVBO", "data:image/jpeg;base64,AAAA", "data:image/jpeg;base64,!!",
                    JPEG + "A" * (images.THUMB_LIMIT * 2)):
            with self.subTest(bad=bad[:30]):
                self.assertEqual(self.code(self.thumbs.put, photo, bad), "not_allowed")

    def test_cache_is_bounded(self):
        with patch.object(images, "MAX_THUMBS", 3):
            for number in range(5):
                photo = self.folder / f"{number}.png"
                photo.write_bytes(bytes([number]))
                self.thumbs.put(photo, JPEG)
        self.assertEqual(len(list((self.folder / "cache").glob("*.jpg"))), 3)


if __name__ == "__main__":
    unittest.main()
