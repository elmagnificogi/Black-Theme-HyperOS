from __future__ import annotations

import io
import struct
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
THEME = BUILD / "XM-OS4-Black-Mix-AllFixes-v19.mtz"
WIDGET = BUILD / "XM-OS4-Black-Weather-Clock-4x2-v2.mtz"


def png_chunk_types(payload: bytes) -> list[bytes]:
    kinds = []
    offset = 8
    while offset + 12 <= len(payload):
        length = struct.unpack_from(">I", payload, offset)[0]
        kind = payload[offset + 4 : offset + 8]
        kinds.append(kind)
        offset += length + 12
        if kind == b"IEND":
            break
    return kinds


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
                    "com.android.mms", "com.android.contacts", "fonts", "framework-res",
                },
                {
                    "description.xml", "clock_2x4", "com.miui.home", "icons",
                    "lockscreen", "com.android.systemui", "miui.systemui.plugin",
                    "com.android.mms", "com.android.contacts", "fonts", "framework-res",
                },
            )
            description = ET.fromstring(package.read("description.xml"))
            self.assertEqual(description.findtext("author"), "elmagnifico")
            self.assertEqual(description.findtext("designer"), "elmagnifico")
            self.assertEqual(description.findtext("version"), "19.0")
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
                values = ET.fromstring(systemui.read("theme_values.xml"))
                self.assertEqual(values.find("dimen[@name='notification_corner_radius']").text, "10dp")
                self.assertEqual(values.find("color[@name='notification_primary_text_color_light']").text, "#ff707070")
                self.assertEqual(values.find("color[@name='notification_secondary_text_color_light']").text, "#ff707070")
                self.assertEqual(values.find("color[@name='notification_bg_color']").text, "#fff7f7f7")
                self.assertEqual(values.find("color[@name='qs_panel_background_color']").text, "#fff7f7f7")
                self.assertEqual(values.find("dimen[@name='notification_title_text_size']").text, "16sp")
                self.assertEqual(values.find("dimen[@name='notification_text_size']").text, "12sp")
                for name in (
                    "res/drawable-xxhdpi/notification_item_bg.9.png",
                    "res/drawable-xxhdpi/notification_heads_up_bg.9.png",
                ):
                    payload = systemui.read(name)
                    self.assertEqual(png_chunk_types(payload), [b"IHDR", b"npOl", b"npTc", b"IDAT", b"IEND"])
                    with Image.open(io.BytesIO(payload)) as background:
                        self.assertEqual(background.getpixel((150, 70)), (247, 247, 247, 255))
                        self.assertEqual(background.getpixel((0, 0))[3], 0)
            with zipfile.ZipFile(io.BytesIO(package.read("framework-res"))) as framework:
                values = ET.fromstring(framework.read("theme_values.xml"))
                self.assertEqual(values.find("color[@name='notification_primary_text_color_current']").text, "#ff707070")
                self.assertEqual(values.find("color[@name='notification_secondary_text_color_current']").text, "#ff707070")
                self.assertEqual(values.find("color[@name='notification_bg_color']").text, "#fff7f7f7")
                self.assertEqual(values.find("dimen[@name='notification_title_text_size']").text, "16sp")
                self.assertEqual(values.find("dimen[@name='notification_big_title_text_size']").text, "16sp")
                self.assertEqual(values.find("dimen[@name='notification_text_size']").text, "12sp")
            with zipfile.ZipFile(io.BytesIO(package.read("miui.systemui.plugin"))) as plugin:
                values = ET.fromstring(plugin.read("theme_values.xml"))
                for name in ("qs_enabled_color", "qs_card_enabled_color", "qs_card_cellular_color"):
                    self.assertEqual(values.find(f"color[@name='{name}']").text, "#ff000000")

    def test_lockscreen_shortcuts_and_contact(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            with zipfile.ZipFile(io.BytesIO(package.read("lockscreen"))) as lockscreen:
                manifest = ET.fromstring(lockscreen.read("advance/manifest.xml"))
                config = ET.fromstring(lockscreen.read("advance/config.xml"))
                clock = manifest.find(".//DateTime[@name='lock_clock']")
                self.assertIsNotNone(clock)
                self.assertEqual(clock.get("formatExp"), "ifelse(#time_format,'HH:mm','hh:mm')")
                self.assertIsNone(clock.get("fontFamily"))
                self.assertIsNone(manifest.find(".//Time"))
                self.assertFalse(any(name.startswith("advance/time3/") for name in lockscreen.namelist()))
                notice = manifest.find("Group[@name='notice']/List[@name='notification_list']")
                self.assertIsNotNone(notice)
                card = notice.find("Item/Button/Normal/Rectangle")
                self.assertEqual(card.get("fillColor"), "#222222")
                self.assertEqual(notice.find(".//Text[@name='notification_title']").get("color"), "#ffffff")
                self.assertEqual(notice.find(".//Text[@name='notification_content']").get("color"), "#bdbdbd")
                self.assertEqual(notice.find(".//Text[@name='notification_time']").get("color"), "#ffffff")
                groups = {group.get("text"): group for group in config.findall("Group")}
                self.assertIn("锁屏左右快捷键", groups)
                shortcuts = groups["锁屏左右快捷键"]
                for side, default in (("left", "1"), ("right", "2")):
                    choice = shortcuts.find(f"NumberChoice[@id='shortcut_{side}_mode']")
                    self.assertIsNotNone(choice)
                    self.assertEqual(choice.get("default"), default)
                    self.assertEqual(
                        [(item.get("value"), item.get("text")) for item in choice.findall("Item")],
                        [("0", "关闭"), ("1", "手电筒"), ("2", "相机"), ("3", "自选应用（需解锁）")],
                    )
                    self.assertIsNotNone(shortcuts.find(f"AppPicker[@id='shortcut_{side}_app']"))
                    for kind, value in (("torch", "1"), ("camera", "2"), ("app", "3")):
                        button = manifest.find(f"Button[@name='lock_{side}_{kind}']")
                        self.assertIsNotNone(button)
                        self.assertIn(f"eq(#lock_{side}_choice,{value})", button.get("visibility"))
                        self.assertIsNotNone(button.find("Triggers/Trigger[@action='up']"))
                    app = manifest.find(f"Button[@name='lock_{side}_app']")
                    self.assertIn(f"@shortcut_{side}_app.package", app.get("visibility"))
                    self.assertIsNotNone(app.find(".//IntentCommand[@id='shortcut_" + side + "_app']"))
                    self.assertIsNotNone(app.find(".//ExternCommand[@command='unlock']"))
                self.assertIn("ifelse(isnull(#shortcut_left_mode),1,#shortcut_left_mode)",
                              lockscreen.read("advance/manifest.xml").decode("utf-8"))
                self.assertIn("ifelse(isnull(#shortcut_right_mode),2,#shortcut_right_mode)",
                              lockscreen.read("advance/manifest.xml").decode("utf-8"))
                for side in ("left", "right"):
                    torch = manifest.find(f"Button[@name='lock_{side}_torch']")
                    self.assertIsNotNone(torch.find(".//IntentCommand[@action='miui.intent.action.TOGGLE_TORCH']"))
                    camera = manifest.find(f"Button[@name='lock_{side}_camera']")
                    self.assertIsNotNone(camera.find(".//IntentCommand[@package='com.android.camera']"))
                config_text = lockscreen.read("advance/config.xml").decode("utf-8")
                self.assertIn("waiting for you", config_text)
                self.assertIn("363562671", config_text)
                self.assertNotIn("反馈QQ群", config_text)
                self.assertNotIn("app_right", config_text)
                self.assertNotIn("music_v", config_text)

    def test_music_screen_and_clock_are_mutually_exclusive(self) -> None:
        with zipfile.ZipFile(THEME) as package:
            with zipfile.ZipFile(io.BytesIO(package.read("lockscreen"))) as lockscreen:
                manifest = ET.fromstring(lockscreen.read("advance/manifest.xml"))
                config = ET.fromstring(lockscreen.read("advance/config.xml"))

        group = config.find("Group[@text='锁屏音乐']")
        mode = group.find("NumberChoice")
        labels = {item.get("value"): item.get("text") for item in mode.findall("Item")}
        self.assertEqual(labels[mode.get("default")], "仅指定应用")
        self.assertEqual(set(labels.values()), {"关闭", "仅指定应用", "排除指定应用", "全部应用"})
        pickers = {picker.get("id") for picker in group.findall("AppPicker")}
        self.assertEqual(len(pickers), 4)
        rules = " ".join(var.get("expression", "") for var in manifest.findall("Var"))
        self.assertIn("@music.package", rules)
        self.assertIn("#" + mode.get("id"), rules)
        for picker in pickers:
            self.assertIn(f"@{picker}.package", rules)

        player = manifest.find("MusicControl")
        self.assertEqual(player.get("autoShow"), "false")
        self.assertIsNone(manifest.find(".//Command[@target='music.visibility']"))
        visible = player.get("visibility")
        self.assertIsNotNone(manifest.find(f"Var[@name='{visible.removeprefix('#')}']"))
        clock = next(g for g in manifest.findall("Group") if g.find("DateTime[@name='lock_clock']") is not None)
        for element in (clock, manifest.find("Group[@name='notice']"), manifest.find("Text[@textExp='@diy_text']")):
            self.assertEqual(element.get("visibility"), f"not({visible})")

        back = manifest.find("Button[@name='music_back']")
        self.assertEqual(back.get("visibility"), visible)
        actions = list(back.find("Triggers/Trigger[@action='up']"))
        self.assertEqual([a.tag for a in actions], ["VariableCommand"])
        self.assertEqual(actions[0].get("expression"), "1")
        flag = actions[0].get("name")
        self.assertIn(f"#{flag}", rules)
        reset = manifest.find(f"ExternalCommands/Trigger[@action='resume']/VariableCommand[@name='{flag}']")
        self.assertEqual(reset.get("expression"), "0")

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
