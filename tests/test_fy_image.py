"""What counts as a small, plain picture."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_image
from picture_fixture import jpeg, lying_jpeg, png, webp


class Check(unittest.TestCase):
    def refused(self, data, words, **limits):
        with self.assertRaises(fy_image.ImageError) as caught:
            fy_image.check(data, **limits)
        self.assertIn(words, str(caught.exception))

    def test_png_jpeg_and_every_kind_of_webp_are_measured(self):
        self.assertEqual(fy_image.check(png(120, 90)), ("png", 120, 90))
        self.assertEqual(fy_image.check(jpeg(640, 400)), ("jpg", 640, 400))
        for kind in (b"VP8X", b"VP8L", b"VP8 "):
            with self.subTest(kind=kind):
                self.assertEqual(fy_image.check(webp(300, 200, kind)), ("webp", 300, 200))

    def test_the_content_decides_not_a_name(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'
        for data in (svg, b"<html>", b"GIF89a" + bytes(20), b"", b"\x89PNG", b"RIFF1234WEBPJUNK"):
            with self.subTest(data=data[:8]):
                self.refused(data, "PNG, JPEG or WebP")

    def test_too_many_bytes_a_side_or_points_too_many_are_refused(self):
        self.refused(png(), "smaller than 1 KB", most=50)
        self.refused(png(1025, 8), "1024 points", side=1024)
        self.refused(webp(4000, 4000), "too many points", points=4_000_000)

    def test_a_cut_off_or_empty_picture_is_refused(self):
        for data in (png()[:20], jpeg(64, 64)[:12], webp(9, 9)[:22], png(0, 5), jpeg(0, 5)):
            with self.subTest(size=len(data)):
                self.refused(data, "damaged")

    def test_a_jpeg_that_never_says_its_size_ends(self):
        self.refused(b"\xff\xd8" + b"\xff\xfe\x00\x02" * 5000, "damaged")
        self.refused(b"\xff\xd8" + b"\xff\xfe\x00\x00" * 5, "damaged")


    def test_a_jpeg_cannot_lie_about_its_size(self):
        data = lying_jpeg(6000, 6000)
        self.assertEqual(fy_image.check(data)[1:], (6000, 6000))
        self.refused(data, "1024 points", side=1024)
        self.assertEqual(fy_image.check(jpeg(70, 50, b"\xff\xff\xff")), ("jpg", 70, 50))
        for odd in (b"\xff\x01", b"\xff\xd0", b"\xff\xd8", b"\xff\xd9", b"\xff\x00\x00\x02", b"\0\0"):
            with self.subTest(odd=odd):
                self.refused(jpeg(64, 64, odd), "damaged")

    def test_a_jpeg_in_too_many_passes_is_refused(self):
        self.assertEqual(fy_image.check(jpeg(64, 64, passes=100)), ("jpg", 64, 64))
        self.refused(jpeg(64, 64, passes=101), "too many passes")


class Name(unittest.TestCase):
    def test_a_file_in_the_package_is_taken(self):
        for name in ("icon.png", "assets/My icon.WebP", "a/b/c.jpeg"):
            self.assertEqual(fy_image.icon_name({"icon": name}), name)

    def test_anything_else_a_plugin_may_have_there_is_ignored(self):
        odd = (None, "", 5, [], {}, "🔋", "battery", "icon.svg", "https://example.test/a.png")
        away = ("../a.png", "/a.png", "a/../../b.png", "a\\b.png", "a//b.png", "./a.png")
        long = ("x" * 300 + ".png", "a\n.png", ".png", "a/.hidden.png")
        for value in odd + away + long:
            with self.subTest(value=value):
                self.assertEqual(fy_image.icon_name({"icon": value}), "")
        self.assertEqual(fy_image.icon_name({}), "")
        self.assertEqual(fy_image.icon_name(None), "")


if __name__ == "__main__":
    unittest.main()
