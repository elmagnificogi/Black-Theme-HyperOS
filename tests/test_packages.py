from __future__ import annotations

import io
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
THEME = BUILD / "XM-OS4-Black-Mix-AllFixes-v10.mtz"
WIDGET = BUILD / "XM-OS4-Black-Weather-Clock-4x2-v2.mtz"


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not THEME.is_file() or not WIDGET.is_file():
            raise RuntimeError("先运行两个构建脚本")

    def test_theme_entries_and_author(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            self.assertIsNone(package.testzip())
            self.assertEqual(
                set(package.namelist()) & {
                    "description.xml", "clock_2x4", "com.miui.home", "icons",
                    "lockscreen", "com.android.systemui", "miui.systemui.plugin",
                    "com.android.mms", "com.android.contacts", "fonts",
                },
                {
                    "description.xml", "clock_2x4", "com.miui.home", "icons",
                    "lockscreen", "com.android.systemui", "miui.systemui.plugin",
                    "com.android.mms", "com.android.contacts", "fonts",
                },
            )
            description = ET.fromstring(package.read("description.xml"))
            self.assertEqual(description.findtext("author"), "elmagnifico")
            self.assertEqual(description.findtext("designer"), "elmagnifico")
            self.assertEqual(description.findtext("version"), "10.0")
            self.assertIn(package.read("fonts")[:4], {b"\x00\x01\x00\x00", b"OTTO", b"true"})
            self.assertNotIn("rights", " ".join(package.namelist()))

    def test_wallpapers(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            desktop = package.read("wallpaper/default_wallpaper.jpg")
            lockscreen = package.read("wallpaper/default_lock_wallpaper.jpg")
            with Image.open(io.BytesIO(desktop)) as image:
                self.assertEqual(image.size, (1080, 2340))
                self.assertEqual(image.convert("RGB").getextrema(), ((0, 0), (0, 0), (0, 0)))
            self.assertEqual(
                lockscreen,
                (ROOT / "assets/strongest-black/components/lockscreen.mrc").read_bytes(),
            )

    def test_folder_clock_and_notification_fixes(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            with zipfile.ZipFile(io.BytesIO(package.read("icons"))) as icons:
                self.assertIsNone(icons.testzip())
                self.assertIn("res/drawable-xxhdpi/folder_bg_1x1.png", icons.namelist())
            with zipfile.ZipFile(io.BytesIO(package.read("clock_2x4"))) as clock:
                manifest = clock.read("manifest.xml").decode("utf-8")
                self.assertIn("content://weather/weatherData/4/1", manifest)
                self.assertIn("content://weather/realtimeLocalWeatherData/4/1", manifest)
            with zipfile.ZipFile(io.BytesIO(package.read("com.android.systemui"))) as systemui:
                values = systemui.read("theme_values.xml").decode("utf-8")
                self.assertIn("notification_corner_radius", values)
                self.assertIn("10dp", values)
                self.assertIn("res/drawable-xxhdpi/notification_item_bg.9.png", systemui.namelist())

    def test_lockscreen_shortcuts_and_contact(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            with zipfile.ZipFile(io.BytesIO(package.read("lockscreen"))) as lockscreen:
                manifest = lockscreen.read("advance/manifest.xml").decode("utf-8")
                config = lockscreen.read("advance/config.xml").decode("utf-8")
                self.assertIn("miui.intent.action.TOGGLE_TORCH", manifest)
                self.assertIn("com.android.camera", manifest)
                self.assertIn("waiting for you", config)
                self.assertIn("363562671", config)
                self.assertNotIn("反馈QQ群", config)
                self.assertNotIn("app_right", config)

    def test_widget(self) -> None:
        with zipfile.ZipFile(WIDGET) as package:
            self.assertIsNone(package.testzip())
            description = ET.fromstring(package.read("description.xml"))
            self.assertEqual(description.findtext("author"), "elmagnifico")
            with zipfile.ZipFile(io.BytesIO(package.read("widget_4x2"))) as widget:
                self.assertIsNone(widget.testzip())
                manifest = widget.read("manifest.xml").decode("utf-8")
                self.assertIn("content://weather/weatherData/4/1", manifest)
                self.assertIn("content://weather/realtimeLocalWeatherData/4/1", manifest)


if __name__ == "__main__":
    unittest.main()
