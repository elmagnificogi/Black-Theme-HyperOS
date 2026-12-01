from __future__ import annotations

import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DIST = ROOT / "build"

VERSION = 12
OUTPUT_NAME = f"XM-OS4-Black-Mix-AllFixes-v{VERSION}.mtz"
TITLE = f"XM OS4 纯黑混搭修复版 v{VERSION}"
AUTHOR = "elmagnifico"

PURE_BLACK = ("纯黑", "魔鬼肌肉人")
CLOCK_STYLE = ("纯黑", "Arctic")
MINIMAL = ("至美 简约", "EVO")
STRONGEST_BLACK = ("地表最强 纯黑", "库克船长")
FONT_THEME = ("方正启体", "方正字库")

SOURCE_DIRS = {
    PURE_BLACK: "pure-black",
    CLOCK_STYLE: "arctic",
    MINIMAL: "minimal",
    STRONGEST_BLACK: "strongest-black",
    FONT_THEME: "font",
}

MODULES = [
    # 图 2 中“桌面、图标、锁屏样式：纯黑”
    # 混搭页只显示同名“纯黑”；截图中的地区/天气版时钟实际来自 Arctic 版。
    (CLOCK_STYLE, "clock_2x4", "clock_2x4"),
    (PURE_BLACK, "launcher", "com.miui.home"),
    (PURE_BLACK, "icons", "icons"),
    (STRONGEST_BLACK, "lockstyle", "lockscreen"),
    # 图 2 中“通知栏、短信、拨号与联系人：至美 简约”
    (MINIMAL, "statusbar", "com.android.systemui"),
    (MINIMAL, "miui.systemui.plugin", "miui.systemui.plugin"),
    (MINIMAL, "mms", "com.android.mms"),
    (MINIMAL, "contact", "com.android.contacts"),
    # User-owned font component; MIUI/HyperOS expects the raw sfnt payload at MTZ root.
    (FONT_THEME, "fonts", "fonts"),
]

PREVIEW_SOURCES = {
    "preview_clock_2x4_0.png": CLOCK_STYLE,
    "preview_icons_0.jpg": PURE_BLACK,
    "preview_icons_1.jpg": PURE_BLACK,
    "preview_icons_2.jpg": PURE_BLACK,
    "preview_icons_2x3_0.jpg": PURE_BLACK,
    "preview_icons_4x3_0.jpg": PURE_BLACK,
    "preview_launcher_0.jpg": PURE_BLACK,
    "preview_launcher_1.jpg": PURE_BLACK,
    "preview_lockscreen_0.jpg": PURE_BLACK,
    "preview_statusbar_0.jpg": MINIMAL,
    "preview_statusbar_1.jpg": MINIMAL,
    "preview_mms_0.jpg": MINIMAL,
    "preview_mms_1.jpg": MINIMAL,
    "preview_contact_0.jpg": MINIMAL,
}

FOLDER_FIXES = {
    "res/drawable-xxhdpi/folder_bg_grid_four_reserved.png": (198, 198),
    "res/drawable-xxhdpi/folder_bg_grid_four_light_reserved.png": (198, 198),
    "res/drawable-xxhdpi/icon_folder.png": (168, 168),
    "res/drawable-xxhdpi/icon_folder_light.png": (168, 168),
    # HyperOS 4 uses these names for the 1x1 home-screen folder preview.
    "res/drawable-xxhdpi/folder_bg_1x1.png": (168, 168),
    "res/drawable-xxhdpi/folder_bg_1x1_light.png": (168, 168),
}

# HyperOS 4 falls back to the current SystemUI radius (close to a pill) because
# the selected MIUI 12-era statusbar component does not contain a notification
# card background or radius values.  Keep the selected theme's colors/text and
# only restore the old card silhouette, with both legacy MIUI and current AOSP
# resource names covered.
NOTIFICATION_DIMENS = {
    "notification_corner_radius": "10dp",
    "notification_corner_radius_small": "4dp",
    "notification_heads_up_bg_radius": "10dp",
}

NOTIFICATION_ASSETS = (
    "res/drawable-xxhdpi/notification_item_bg.9.png",
    "res/drawable-xxhdpi/notification_heads_up_bg.9.png",
)

# On the user's HyperOS 4.0.0.16 build, the primary/secondary colors map to
# ordinary notification title/body text.  Grouped notifications can use the
# primary style for several lines, so these are not per-line overrides.
NOTIFICATION_TEXT_COLORS = {
    "notification_primary_text_color_light": "#ff363636",
    "notification_primary_text_color_current": "#ff363636",
    "notification_secondary_text_color_light": "#ff555555",
    "notification_secondary_text_color_current": "#ff555555",
}

# The title size was confirmed on the same phone: 12sp reduced the same title
# from about 143 to 115 screenshot pixels.  13sp is close to the MIUI 12
# reference after scaling both screenshots to the same resolution.  The body
# size is selected from the same reference, but has not been phone-verified.
NOTIFICATION_TEXT_SIZES = {
    "notification_title_text_size": "13sp",
    "notification_big_title_text_size": "13sp",
    "notification_text_size": "13sp",
}

WEATHER_DATA_URI = "content://weather/weatherData/4/1"
WEATHER_CITY_URI = "content://weather/realtimeLocalWeatherData/4/1"


def load_theme(title: str, author: str) -> dict:
    key = (title, author)
    if key not in SOURCE_DIRS:
        raise RuntimeError(f"Unknown source theme: {title} / {author}")
    return {"localId": SOURCE_DIRS[key], "titles": {"fallback": title}}


def component_path(theme: dict, resource_code: str) -> Path:
    path = ASSETS / theme["localId"] / "components" / f"{resource_code}.mrc"
    if not path.is_file():
        raise RuntimeError(f"Missing component: {path}")
    return path


def nearly_transparent_png(size: tuple[int, int]) -> bytes:
    # OS4 appears to fall back when the replacement bitmap is entirely empty.
    # Alpha 1/255 is visually imperceptible but keeps a full, non-empty alpha box.
    image = Image.new("RGBA", size, (255, 255, 255, 1))
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def solid_black_wallpaper(source: Path) -> bytes:
    """Keep the source wallpaper dimensions, but replace every pixel with #000000."""
    with Image.open(source) as original:
        image = Image.new("RGB", original.size, (0, 0, 0))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=100, subsampling=0)
    payload = output.getvalue()
    # Verify the decoded JPEG, not just the pixels passed to the encoder.
    with Image.open(io.BytesIO(payload)) as decoded:
        if decoded.getextrema() != ((0, 0), (0, 0), (0, 0)):
            raise RuntimeError("Desktop wallpaper is not exactly black")
    return payload


def patch_icons(source: Path) -> tuple[bytes, dict]:
    replacements = {name: nearly_transparent_png(size) for name, size in FOLDER_FIXES.items()}
    output = io.BytesIO()
    seen: set[str] = set()

    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as patched:
        for entry in original.infolist():
            if entry.is_dir():
                patched.writestr(entry, b"")
                continue
            payload = replacements.get(entry.filename, original.read(entry.filename))
            patched.writestr(entry.filename, payload)
            seen.add(entry.filename)

        for name, payload in replacements.items():
            if name not in seen:
                patched.writestr(name, payload)

    report = {
        name: {
            "size": list(FOLDER_FIXES[name]),
            "alpha": 1,
            "action": "replaced" if name in seen else "added",
        }
        for name in replacements
    }
    return output.getvalue(), report


def patch_theme_values(payload: bytes) -> bytes:
    root = ET.fromstring(payload)
    existing = {
        element.get("name"): element
        for element in root.findall("dimen")
        if element.get("name")
    }
    for name, value in {**NOTIFICATION_DIMENS, **NOTIFICATION_TEXT_SIZES}.items():
        element = existing.get(name)
        if element is None:
            element = ET.SubElement(root, "dimen", {"name": name})
        element.text = value
    existing_colors = {
        element.get("name"): element
        for element in root.findall("color")
        if element.get("name")
    }
    for name, value in NOTIFICATION_TEXT_COLORS.items():
        element = existing_colors.get(name)
        if element is None:
            element = ET.SubElement(root, "color", {"name": name})
        element.text = value
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return body.replace(b"'", b'"', 2) + b"\n"


def patch_statusbar(source: Path, shape_source: Path) -> tuple[bytes, dict]:
    output = io.BytesIO()
    patched_xml: list[str] = []
    copied_assets: list[dict] = []

    with zipfile.ZipFile(shape_source, "r") as shapes:
        asset_payloads = {name: shapes.read(name) for name in NOTIFICATION_ASSETS}

    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as patched:
        seen: set[str] = set()
        for entry in original.infolist():
            if entry.is_dir():
                patched.writestr(entry, b"")
                continue
            payload = original.read(entry.filename)
            if entry.filename in {"theme_values.xml", "nightmode/theme_values.xml"}:
                payload = patch_theme_values(payload)
                patched_xml.append(entry.filename)
            if entry.filename in asset_payloads:
                payload = asset_payloads[entry.filename]
            patched.writestr(entry.filename, payload)
            seen.add(entry.filename)

        for name, payload in asset_payloads.items():
            if name not in seen:
                patched.writestr(name, payload)
            copied_assets.append(
                {
                    "name": name,
                    "action": "replaced" if name in seen else "added",
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            )

    return output.getvalue(), {
        "dimensions": NOTIFICATION_DIMENS,
        "textSizes": NOTIFICATION_TEXT_SIZES,
        "textColors": NOTIFICATION_TEXT_COLORS,
        "patchedXml": patched_xml,
        "assets": copied_assets,
        "shapeSource": "纯黑 / 魔鬼肌肉人（仅复用通知卡片轮廓）",
    }


def notification_framework_module() -> bytes:
    """Place Android-owned notification text colors and sizes in framework-res."""
    root = ET.Element("MIUI_Theme_Values", {"template": "LightTemplate"})
    for name, value in NOTIFICATION_TEXT_COLORS.items():
        ET.SubElement(root, "color", {"name": name}).text = value
    for name, value in NOTIFICATION_TEXT_SIZES.items():
        ET.SubElement(root, "dimen", {"name": name}).text = value
    ET.indent(root, space="  ")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("theme_values.xml", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    return output.getvalue()


def patch_clock_manifest(payload: bytes) -> bytes:
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(payload, parser=parser)
    binders = root.find("VariableBinders")
    if binders is None:
        binders = ET.Element("VariableBinders")
        root.insert(0, binders)
    else:
        binders.clear()

    city_provider = ET.SubElement(
        binders,
        "ContentProviderBinder",
        {
            "columns": "city_name",
            "countName": "hasCityName",
            "name": "cityName",
            "uri": WEATHER_CITY_URI,
        },
    )
    ET.SubElement(
        city_provider,
        "Variable",
        {"column": "city_name", "name": "weather_location", "type": "string"},
    )

    weather_provider = ET.SubElement(
        binders,
        "ContentProviderBinder",
        {
            "columns": "description,temperature,weather_type,sunrise,sunset",
            "countName": "hasweather",
            "name": "WeatherProvider",
            "queryAtStart": "true",
            "uri": WEATHER_DATA_URI,
        },
    )
    variables = (
        ("weather_description", "description", "string"),
        ("weather_temperature_string", "temperature", "string"),
        ("weather_temperature", "temperature", "int"),
        ("weather_id", "weather_type", "int"),
        ("weather_sunrise", "sunrise", "int"),
        ("weather_sunset", "sunset", "int"),
    )
    for name, column, value_type in variables:
        attributes = {"column": column, "name": name, "type": value_type}
        ET.SubElement(weather_provider, "Variable", attributes)

    # Never show the misleading numeric default when the provider has no row.
    for text in root.iter("Text"):
        if "@weather_location" in text.get("paras", ""):
            text.set("visibility", "#hasweather")

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def patch_clock(source: Path) -> tuple[bytes, dict]:
    output = io.BytesIO()
    patched_manifest = False
    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as patched:
        for entry in original.infolist():
            if entry.is_dir():
                patched.writestr(entry, b"")
                continue
            payload = original.read(entry.filename)
            if entry.filename == "manifest.xml":
                payload = patch_clock_manifest(payload)
                patched_manifest = True
            patched.writestr(entry.filename, payload)
    if not patched_manifest:
        raise RuntimeError(f"Clock manifest.xml not found in {source}")
    return output.getvalue(), {
        "source": "纯黑 / Arctic",
        "weatherProvider": WEATHER_DATA_URI,
        "cityProvider": WEATHER_CITY_URI,
        "weatherColumns": ["description", "temperature", "weather_type", "sunrise", "sunset"],
        "cityColumns": ["city_name"],
        "emptyDataBehavior": "hide weather row instead of showing 0°C",
    }


def lock_shortcut_button(side: str, kind: str) -> str:
    """Build one lockscreen button; mode 0 deliberately has no button."""
    if side not in {"left", "right"} or kind not in {"torch", "camera", "app"}:
        raise ValueError(f"Unsupported shortcut: {side}/{kind}")
    mode = {"torch": 1, "camera": 2, "app": 3}[kind]
    position = 'x="0"' if side == "left" else 'x="#sw" align="right"'
    visibility = f"eq(#lock_{side}_choice,{mode})"
    if kind == "app":
        visibility += f"*not(eqs(@shortcut_{side}_app.package,''))"
        image = (
            f'<Image x="93" y="75" w="80" h="80" srcType="ApplicationIcon" '
            f'srcExp="@shortcut_{side}_app.package+\',\'+@shortcut_{side}_app.class" '
            'align="center" alignV="center" alpha="255*0.5" />'
        )
        command = (
            '<ExternCommand command="unlock" />\n'
            f'\t\t\t\t<IntentCommand id="shortcut_{side}_app" '
            'action="android.intent.action.MAIN" package="com.android.settings" '
            'class="com.android.settings.MainSettings" />'
        )
    elif kind == "torch":
        image = (
            '<Image x="93" y="75" w="80" h="80" src="lock/ic_flashlight.png" '
            'alpha="120+135*#lightSwitch" align="center" alignV="center" />'
        )
        command = '''<VariableCommand name="lightSwitch" expression="!(#lightSwitch)" />
                <IntentCommand action="miui.intent.action.TOGGLE_TORCH" package="com.android.systemui" broadcast="true">
                    <Extra name="miui.intent.extra.IS_ENABLE" type="boolean" expression="#lightSwitch" />
                </IntentCommand>'''
    else:
        image = '<Image x="93" y="75" src="lock/ic_camera.png" align="center" alignV="center" />'
        command = '''<IntentCommand action="android.intent.action.MAIN" package="com.android.camera" class="com.android.camera.Camera">
                    <Extra name="ShowCameraWhenLocked" type="boolean" expression="1" />
                    <Extra name="StartActivityWhenLocked" type="boolean" expression="1" />
                </IntentCommand>'''
    return f'''<Button name="lock_{side}_{kind}" {position} y="#sh" w="186" h="150" alignV="bottom" alignChildren="true" visibility="{visibility}">
        <Pressed>
            <Rectangle x="0" y="0" w="186" h="150" fillColor="#ffffff" alpha="255*0.1" />
        </Pressed>
        {image}
        <Triggers>
            <Trigger action="up">
                {command}
            </Trigger>
        </Triggers>
    </Button>'''


def patch_lockstyle_manifest(payload: bytes) -> bytes:
    """Replace only the strongest-black clock block with the current image clock."""
    text = payload.decode("utf-8")
    clock_block = '''<!-- 时钟：沿用当前纯黑主题的图片数字 -->
	<Group visibility="not(#music.visibility)" >
		<Time x="#sw/2" y="310" align="center" space="18" src="time3/time.png" />
		<DateTime x="#sw/2" y="520" align="center" alignV="center" size="42" color="#ffffff" format="M月d日  EEEE" />
	</Group>
	'''
    pattern = r"<!-- 时钟 -->.*?(?=<!-- 个性化主题设置入口)"
    patched, count = re.subn(pattern, clock_block, text, count=1, flags=re.DOTALL)
    if count != 1:
        raise RuntimeError("Clock block not found in strongest-black lockstyle")

    torch_binder = '''
		<ContentProviderBinder name="globalProvider_torch" uri="content://settings/global" where="name='torch_state'" countName="hasGlobal_torch">
			<Variable name="lightSwitch" type="int" column="value" row="0" />
		</ContentProviderBinder>
	'''
    patched, count = re.subn(
        r"(</ContentProviderBinder>\s*)(</VariableBinders>)",
        r"\1" + torch_binder + r"\2",
        patched,
        count=1,
    )
    if count != 1:
        raise RuntimeError("VariableBinders block not found in strongest-black lockstyle")

    choices = '''<Var name="lock_left_choice" expression="ifelse(isnull(#shortcut_left_mode),1,#shortcut_left_mode)" />
    <Var name="lock_right_choice" expression="ifelse(isnull(#shortcut_right_mode),2,#shortcut_right_mode)" />
    '''
    patched, count = re.subn(r'(<Var name="sh"[^>]+/>\s*)', r'\1' + choices, patched, count=1)
    if count != 1:
        raise RuntimeError("Screen height variable not found in strongest-black lockstyle")

    shortcut_block = '<!-- 锁屏快捷入口：由锁屏个性化设置分别选择左右动作 -->\n\t'
    shortcut_block += '\n\t'.join(
        lock_shortcut_button(side, kind)
        for side in ("left", "right")
        for kind in ("torch", "camera", "app")
    ) + '\n\n\t'
    patched, count = re.subn(
        r"<!-- 音乐开关 -->.*?(?=<!-- 通知 -->)",
        shortcut_block,
        patched,
        count=1,
        flags=re.DOTALL,
    )
    if count != 1:
        raise RuntimeError("Legacy music/camera shortcut block not found")

    patched = re.sub(r"\s*<!--\s*联系邮箱：.*?-->\s*", "\n", patched, count=1)
    return patched.encode("utf-8")


def patch_lockstyle_config(payload: bytes) -> bytes:
    """Expose per-side shortcut choices and retain only the requested contact."""
    root = ET.fromstring(payload)
    about = next((group for group in root.findall("Group") if group.get("text") == "关于我们"), None)
    if about is None:
        about = ET.Element("Group", {"text": "关于我们"})
        root.insert(0, about)
    else:
        about.clear()
        about.set("text", "关于我们")
    ET.SubElement(about, "StringInput", {"text": "设计师QQ", "default": "363562671"})
    normal = next((group for group in root.findall("Group") if group.get("text") == "常规设置"), None)
    if normal is not None:
        for child in list(normal):
            if child.tag == "AppPicker" and child.get("id") == "app_right":
                normal.remove(child)
            elif child.tag == "CheckBox" and child.get("id") == "music_v":
                normal.remove(child)
            elif child.tag == "StringInput" and child.get("id") == "diy_text":
                child.set("text", "锁屏签名")
                child.set("default", "waiting for you")
    shortcuts = ET.Element("Group", {"text": "锁屏左右快捷键"})
    for side, label, default in (("left", "左侧", "1"), ("right", "右侧", "2")):
        choice = ET.SubElement(
            shortcuts,
            "NumberChoice",
            {
                "text": f"{label}快捷键",
                "summary": "在本主题内选择，不跟随系统锁屏设置",
                "id": f"shortcut_{side}_mode",
                "default": default,
            },
        )
        for value, title in (("0", "关闭"), ("1", "手电筒"), ("2", "相机"), ("3", "自选应用（需解锁）")):
            ET.SubElement(choice, "Item", {"value": value, "text": title})
        ET.SubElement(
            shortcuts,
            "AppPicker",
            {
                "text": f"{label}自选应用",
                "summary": "仅在上面选“自选应用”时使用；启动前需解锁",
                "id": f"shortcut_{side}_app",
            },
        )
    root.insert(1, shortcuts)
    ET.indent(root, space="\t")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def flashlight_icon_payload(source: Path) -> bytes:
    """Crop and normalize the transparent white flashlight glyph for the black UI."""
    with zipfile.ZipFile(source, "r") as archive:
        raw = archive.read("advance/left_screen/flash.png")
    with Image.open(io.BytesIO(raw)) as image_source:
        image = image_source.convert("RGBA")
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise RuntimeError(f"Empty flashlight glyph in {source}")
    glyph = image.crop(bbox)
    glyph.thumbnail((52, 72), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    canvas.paste(glyph, ((80 - glyph.width) // 2, (80 - glyph.height) // 2), glyph)
    output = io.BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    return output.getvalue()


def patch_lockstyle(
    source: Path, clock_asset_source: Path, shortcut_asset_source: Path
) -> tuple[bytes, dict]:
    """Keep the strongest-black layout and transplant the current clock sprites."""
    output = io.BytesIO()
    with zipfile.ZipFile(clock_asset_source, "r") as clock_zip:
        assets = {
            entry.filename: clock_zip.read(entry.filename)
            for entry in clock_zip.infolist()
            if not entry.is_dir()
            and entry.filename.startswith("advance/time3/")
        }
    assets["advance/lock/ic_flashlight.png"] = flashlight_icon_payload(shortcut_asset_source)
    if not any(name.startswith("advance/time3/") for name in assets):
        raise RuntimeError(f"No advance/time3 assets in {clock_asset_source}")

    manifest_patched = False
    config_patched = False
    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as patched:
        existing: set[str] = set()
        for entry in original.infolist():
            if entry.is_dir():
                patched.writestr(entry, b"")
                continue
            payload = original.read(entry.filename)
            if entry.filename == "advance/manifest.xml":
                payload = patch_lockstyle_manifest(payload)
                manifest_patched = True
            elif entry.filename == "advance/config.xml":
                payload = patch_lockstyle_config(payload)
                config_patched = True
            if entry.filename in assets:
                payload = assets[entry.filename]
            patched.writestr(entry.filename, payload)
            existing.add(entry.filename)

        for name, payload in assets.items():
            if name not in existing:
                patched.writestr(name, payload)

    if not manifest_patched:
        raise RuntimeError(f"advance/manifest.xml not found in {source}")
    if not config_patched:
        raise RuntimeError(f"advance/config.xml not found in {source}")
    return output.getvalue(), {
        "layoutSource": "地表最强 纯黑 / 库克船长",
        "clockAssetSource": "纯黑 / 魔鬼肌肉人",
        "shortcutAssetSource": "纯黑 / Arctic",
        "clock": "horizontal image digits (time3), centered at y=310",
        "date": "M月d日  EEEE, centered at y=520",
        "preserved": ["signature", "notifications", "swipe unlock"],
        "designerContact": {"type": "QQ", "value": "363562671"},
        "shortcuts": {
            "left": "configurable: off / torch (default) / camera / selected app",
            "right": "configurable: off / torch / camera (default) / selected app",
            "followsSystemSettings": False,
        },
        "signatureDefault": "waiting for you",
        "assetFiles": sorted(assets),
    }


def render_lock_preview(
    base_theme: dict, clock_asset_source: Path, shortcut_asset_source: Path
) -> bytes:
    """Render the confirmed lock-screen composition using the real clock sprites."""
    base_path = ASSETS / base_theme["localId"] / "preview" / "preview_lockscreen_0.jpg"
    with Image.open(base_path) as source:
        preview = source.convert("RGB")

    # Remove the source theme's stacked clock/date and old default signature.
    draw = ImageDraw.Draw(preview)
    draw.rectangle((180, 110, 900, 715), fill=(0, 0, 0))

    digit_names = ["time_0.png", "time_2.png", "time_dot.png", "time_3.png", "time_6.png"]
    digits: list[Image.Image] = []
    with zipfile.ZipFile(clock_asset_source, "r") as clock_zip:
        for name in digit_names:
            payload = clock_zip.read(f"advance/time3/{name}")
            with Image.open(io.BytesIO(payload)) as digit:
                digits.append(digit.convert("RGBA"))

    spacing = 18
    clock_width = sum(digit.width for digit in digits) + spacing * (len(digits) - 1)
    x = (preview.width - clock_width) // 2
    y = 310
    for digit in digits:
        preview.paste(digit, (x, y), digit)
        x += digit.width + spacing

    font_path = component_path(load_theme(*FONT_THEME), "fonts")
    font = ImageFont.truetype(str(font_path), 42)
    date_text = "2月24日  星期日"
    box = draw.textbbox((0, 0), date_text, font=font)
    date_width = box[2] - box[0]
    draw.text(((preview.width - date_width) // 2, 499), date_text, font=font, fill=(255, 255, 255))

    signature_font = ImageFont.truetype(str(font_path), 38)
    signature = "waiting for you"
    signature_box = draw.textbbox((0, 0), signature, font=signature_font)
    signature_width = signature_box[2] - signature_box[0]
    draw.text(
        ((preview.width - signature_width) // 2, 638),
        signature,
        font=signature_font,
        fill=(255, 255, 255),
    )

    # Replace the old bottom-left music glyph with the flashlight off-state glyph.
    draw.rectangle((20, 2115, 170, 2275), fill=(0, 0, 0))
    flash_payload = flashlight_icon_payload(shortcut_asset_source)
    with Image.open(io.BytesIO(flash_payload)) as flash_source:
        flash = flash_source.convert("RGBA").resize((80, 80), Image.Resampling.LANCZOS)
    preview.paste(flash, (53, 2165), flash)

    output = io.BytesIO()
    preview.save(output, format="JPEG", quality=95, optimize=True)
    return output.getvalue()


def description_xml() -> bytes:
    description = (
        "按当前混搭组合制作：桌面、图标来自纯黑；锁屏布局来自地表最强 纯黑，时钟沿用当前纯黑；"
        "通知栏、短信、拨号联系人来自至美 简约。"
        "内置方正启体字体。"
        "修复澎湃OS4桌面文件夹灰色背景、通知卡片圆角和桌面时钟天气读取。"
        "桌面壁纸改为纯黑。"
        "锁屏左右快捷键可在主题个性化设置里分别选择关闭、手电筒、相机或应用。"
        "通知标题和正文的颜色、字号参考MIUI12调整。"
    )
    xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<theme>
<version><![CDATA[{VERSION}.0]]></version>
<uiVersion>17</uiVersion>
<author><![CDATA[{AUTHOR}]]></author>
<designer><![CDATA[{AUTHOR}]]></designer>
<title><![CDATA[{TITLE}]]></title>
<description><![CDATA[{description}]]></description>
<authors><author locale="zh_CN"><![CDATA[{AUTHOR}]]></author></authors>
<designers><designer locale="zh_CN"><![CDATA[{AUTHOR}]]></designer></designers>
<titles><title locale="zh_CN"><![CDATA[{TITLE}]]></title></titles>
<descriptions><description locale="zh_CN"><![CDATA[{description}]]></description></descriptions>
<miuiAdapterVersion>3.3</miuiAdapterVersion>
</theme>
'''
    return xml.encode("utf-8")


def add_bytes(archive: zipfile.ZipFile, name: str, payload: bytes) -> None:
    archive.writestr(name, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build() -> tuple[Path, Path]:
    pure = load_theme(*PURE_BLACK)
    clock_style = load_theme(*CLOCK_STYLE)
    minimal = load_theme(*MINIMAL)
    strongest = load_theme(*STRONGEST_BLACK)
    font_theme = load_theme(*FONT_THEME)
    themes = {
        PURE_BLACK: pure,
        CLOCK_STYLE: clock_style,
        MINIMAL: minimal,
        STRONGEST_BLACK: strongest,
        FONT_THEME: font_theme,
    }
    DIST.mkdir(parents=True, exist_ok=True)
    output_path = DIST / OUTPUT_NAME
    manifest_path = DIST / f"{Path(OUTPUT_NAME).stem}.manifest.json"

    components: list[dict] = []
    icon_report: dict = {}
    notification_report: dict = {}
    clock_report: dict = {}
    lockstyle_report: dict = {}
    lock_preview = render_lock_preview(
        strongest,
        component_path(pure, "lockstyle"),
        component_path(clock_style, "lockstyle"),
    )
    lock_preview_path = DIST / f"{Path(OUTPUT_NAME).stem}.lockscreen-preview.jpg"
    lock_preview_path.write_bytes(lock_preview)

    with zipfile.ZipFile(
        output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as mtz:
        add_bytes(mtz, "description.xml", description_xml())

        for theme_key, resource_code, package_name in MODULES:
            source = component_path(themes[theme_key], resource_code)
            if resource_code == "icons":
                payload, icon_report = patch_icons(source)
            elif resource_code == "clock_2x4":
                payload, clock_report = patch_clock(source)
            elif resource_code == "statusbar":
                payload, notification_report = patch_statusbar(
                    source, component_path(pure, "statusbar")
                )
            elif resource_code == "lockstyle":
                payload, lockstyle_report = patch_lockstyle(
                    source,
                    component_path(pure, "lockstyle"),
                    component_path(clock_style, "lockstyle"),
                )
            else:
                payload = source.read_bytes()
            add_bytes(mtz, package_name, payload)
            components.append(
                {
                    "packageName": package_name,
                    "resourceCode": resource_code,
                    "sourceTheme": f"{theme_key[0]} / {theme_key[1]}",
                    "sourceFile": str(source.relative_to(ROOT)),
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            )

        framework_payload = notification_framework_module()
        add_bytes(mtz, "framework-res", framework_payload)
        components.append(
            {
                "packageName": "framework-res",
                "resourceCode": "notification_text_style",
                "sourceTheme": "本主题的通知文字样式调整",
                "sourceFile": "tools/build_theme.py",
                "bytes": len(framework_payload),
                "sha256": hashlib.sha256(framework_payload).hexdigest(),
            }
        )

        # The source desktop wallpaper is #0f0f0f; keep the v10 true-black fix.
        desktop_wallpaper = solid_black_wallpaper(component_path(pure, "wallpaper"))
        lock_wallpaper = component_path(strongest, "lockscreen").read_bytes()
        add_bytes(mtz, "wallpaper/default_wallpaper.jpg", desktop_wallpaper)
        add_bytes(mtz, "wallpaper/default_lock_wallpaper.jpg", lock_wallpaper)

        for filename, theme_key in PREVIEW_SOURCES.items():
            if filename == "preview_lockscreen_0.jpg":
                add_bytes(mtz, f"preview/{filename}", lock_preview)
                continue
            preview = ASSETS / themes[theme_key]["localId"] / "preview" / filename
            if preview.is_file():
                add_bytes(mtz, f"preview/{filename}", preview.read_bytes())

    with zipfile.ZipFile(output_path, "r") as check:
        bad_outer = check.testzip()
        if bad_outer:
            raise RuntimeError(f"Corrupt outer MTZ member: {bad_outer}")
        for component in components:
            payload = check.read(component["packageName"])
            if component["resourceCode"] == "fonts":
                # TrueType/OpenType sfnt headers: 0x00010000, OTTO or true.
                if payload[:4] not in {b"\x00\x01\x00\x00", b"OTTO", b"true"}:
                    raise RuntimeError("Invalid raw fonts component header")
                continue
            with zipfile.ZipFile(io.BytesIO(payload), "r") as inner:
                bad_inner = inner.testzip()
                if bad_inner:
                    raise RuntimeError(
                        f"Corrupt inner component {component['packageName']}: {bad_inner}"
                    )

    manifest = {
        "output": output_path.name,
        "title": TITLE,
        "uiVersion": 17,
        "miuiAdapterVersion": "3.3",
        "sourceThemes": {
            "pureBlack": {"title": PURE_BLACK[0], "author": PURE_BLACK[1], "assetDir": pure["localId"]},
            "clockStyle": {"title": CLOCK_STYLE[0], "author": CLOCK_STYLE[1], "assetDir": clock_style["localId"]},
            "minimal": {"title": MINIMAL[0], "author": MINIMAL[1], "assetDir": minimal["localId"]},
            "strongestBlack": {
                "title": STRONGEST_BLACK[0],
                "author": STRONGEST_BLACK[1],
                "assetDir": strongest["localId"],
            },
            "font": {
                "title": FONT_THEME[0],
                "author": FONT_THEME[1],
                "assetDir": font_theme["localId"],
            },
        },
        "components": components,
        "folderFix": icon_report,
        "notificationRadiusFix": notification_report,
        "clockWeatherFix": clock_report,
        "lockstyleMix": lockstyle_report,
        "lockscreenPreview": lock_preview_path.name,
        "wallpapers": {
            "desktop": "#000000 (same size as 纯黑 / 魔鬼肌肉人)",
            "lockscreen": "地表最强 纯黑 / 库克船长",
        },
        "sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
        "bytes": output_path.stat().st_size,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return output_path, manifest_path


if __name__ == "__main__":
    package, manifest = build()
    print(package)
    print(manifest)
