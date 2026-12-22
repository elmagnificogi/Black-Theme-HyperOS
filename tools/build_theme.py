from __future__ import annotations

import hashlib
import io
import json
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DIST = ROOT / "build"

VERSION = 19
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

# The v12 backgrounds were white at 229/242 alpha.  Against the black shade,
# the ordinary card became #e8e8e8; the MIUI 12 reference is about #f7f7f7.
# Make the card fill opaque so the shade/wallpaper no longer changes its color.
NOTIFICATION_CARD_RGB = (247, 247, 247)
NOTIFICATION_BACKGROUND_COLORS = {
    "notification_bg_color": "#fff7f7f7",
    "notification_material_background_color": "#fff7f7f7",
    "notification_material_background_dimmed_color": "#fff7f7f7",
}
QS_PANEL_COLORS = {"qs_panel_background_color": "#fff7f7f7"}

# On the user's HyperOS 4.0.0.16 build, the primary/secondary colors map to
# ordinary notification title/body text.  Grouped notifications can use the
# primary style for several lines, so these are not per-line overrides.  The
# screenshot's quick-settings labels and v15 notification text both have a
# dark-pixel core near #4a4a4a, but the larger/heavier notification glyphs look
# darker.  The "set plan" footer is near #929292.  Use an intermediate gray to
# bring their perceived darkness closer while keeping small text readable.
# This only changes color, not the actual font weight.
NOTIFICATION_TEXT_COLORS = {
    "notification_primary_text_color_light": "#ff707070",
    "notification_primary_text_color_current": "#ff707070",
    "notification_secondary_text_color_light": "#ff707070",
    "notification_secondary_text_color_current": "#ff707070",
}

# The lockstyle draws its own notification card (#222222).  Its inherited
# content color (#555555) is too dark on that card; shade text uses a separate
# SystemUI/framework path and should not be changed here.
LOCKSCREEN_NOTIFICATION_BODY_COLOR = "#bdbdbd"

# A single list is shared by the include and exclude modes. Zero also covers
# first use on devices that haven't written the lockscreen settings yet.
MUSIC_MODES = ("仅指定应用", "全部应用", "排除指定应用", "关闭")
MUSIC_APP_IDS = tuple(f"music_app_{i}" for i in range(1, 5))

# The v12 13sp title measured only ~30 screenshot pixels, whereas the MIUI 12
# reference title is ~40.  The body was ~39 versus ~35 in the old screenshot.
# Title sizing is phone-confirmed; body sizing is not (the QQ body appeared
# unchanged across earlier size probes), so the latter is only a best effort.
NOTIFICATION_TEXT_SIZES = {
    "notification_title_text_size": "16sp",
    "notification_big_title_text_size": "16sp",
    "notification_text_size": "12sp",
}

# The selected statusbar plugin supplies the blue active QS circles.  These
# three resource names already exist in its theme_values.xml and can be
# changed without replacing the plugin layout or icon assets.
QS_ACTIVE_COLORS = {
    "qs_enabled_color": "#ff000000",
    "qs_card_enabled_color": "#ff000000",
    "qs_card_cellular_color": "#ff000000",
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


def notification_card_png(payload: bytes) -> bytes:
    """Recolor a nine-patch card without losing its anti-aliased silhouette."""
    with Image.open(io.BytesIO(payload)) as source:
        image = source.convert("RGBA")
    alpha = image.getchannel("A")
    maximum = alpha.getextrema()[1]
    if maximum == 0:
        raise RuntimeError("Empty notification card background")
    scaled_alpha = alpha.point(lambda value: min(255, round(value * 255 / maximum)))
    recolored = Image.new("RGBA", image.size, (*NOTIFICATION_CARD_RGB, 0))
    recolored.putalpha(scaled_alpha)
    output = io.BytesIO()
    recolored.save(output, format="PNG", optimize=True)
    encoded = output.getvalue()

    # These source .9.png files are compiled Android nine-patches.  Pillow
    # discards the npOl/npTc chunks when saving, which would break stretching.
    def chunks(png: bytes) -> list[tuple[bytes, bytes, int]]:
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("Invalid PNG signature")
        result = []
        offset = 8
        while offset + 12 <= len(png):
            length = struct.unpack_from(">I", png, offset)[0]
            end = offset + 12 + length
            if end > len(png):
                raise RuntimeError("Truncated PNG chunk")
            kind = png[offset + 4 : offset + 8]
            result.append((kind, png[offset:end], end))
            offset = end
            if kind == b"IEND":
                break
        return result

    original_chunks = chunks(payload)
    nine_patch_chunks = [raw for kind, raw, _ in original_chunks if kind in {b"npOl", b"npTc"}]
    if not {b"npOl", b"npTc"}.issubset({kind for kind, _, _ in original_chunks}):
        raise RuntimeError("Missing compiled nine-patch metadata")
    ihdr_end = chunks(encoded)[0][2]
    return encoded[:ihdr_end] + b"".join(nine_patch_chunks) + encoded[ihdr_end:]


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
    for name, value in {**NOTIFICATION_BACKGROUND_COLORS, **NOTIFICATION_TEXT_COLORS, **QS_PANEL_COLORS}.items():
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
        asset_payloads = {
            name: notification_card_png(shapes.read(name)) for name in NOTIFICATION_ASSETS
        }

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
        "cardColor": "#f7f7f7",
        "backgroundColors": NOTIFICATION_BACKGROUND_COLORS,
        "quickSettingsPanelColors": QS_PANEL_COLORS,
        "textSizes": NOTIFICATION_TEXT_SIZES,
        "textColors": NOTIFICATION_TEXT_COLORS,
        "patchedXml": patched_xml,
        "assets": copied_assets,
        "shapeSource": "纯黑 / 魔鬼肌肉人（仅复用通知卡片轮廓）",
    }


def notification_framework_module() -> bytes:
    """Place Android-owned notification text colors and sizes in framework-res."""
    root = ET.Element("MIUI_Theme_Values", {"template": "LightTemplate"})
    for name, value in {**NOTIFICATION_BACKGROUND_COLORS, **NOTIFICATION_TEXT_COLORS}.items():
        ET.SubElement(root, "color", {"name": name}).text = value
    for name, value in NOTIFICATION_TEXT_SIZES.items():
        ET.SubElement(root, "dimen", {"name": name}).text = value
    ET.indent(root, space="  ")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("theme_values.xml", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    return output.getvalue()


def patch_quick_settings(source: Path) -> tuple[bytes, dict]:
    """Retint the selected statusbar plugin's active circles to MIUI 12 black."""
    output = io.BytesIO()
    patched_xml: list[str] = []
    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as patched:
        for entry in original.infolist():
            if entry.is_dir():
                patched.writestr(entry, b"")
                continue
            payload = original.read(entry.filename)
            if entry.filename in {"theme_values.xml", "nightmode/theme_values.xml"}:
                root = ET.fromstring(payload)
                colors = {node.get("name"): node for node in root.findall("color")}
                for name, value in QS_ACTIVE_COLORS.items():
                    if name not in colors:
                        raise RuntimeError(f"Selected QS plugin lacks {name}")
                    colors[name].text = value
                ET.indent(root, space="  ")
                payload = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
                patched_xml.append(entry.filename)
            patched.writestr(entry.filename, payload)
    if "theme_values.xml" not in patched_xml:
        raise RuntimeError("Selected QS plugin has no theme_values.xml")
    return output.getvalue(), {"activeColors": QS_ACTIVE_COLORS, "patchedXml": patched_xml}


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


def patch_music_screen(root: ET.Element) -> None:
    """Use one live display rule, including when the active player changes."""
    music = root.find("MusicControl[@name='music']")
    commands = root.find("ExternalCommands")
    if music is None or commands is None:
        raise RuntimeError("Missing lockscreen music control or lifecycle commands")
    legacy = commands.find("Trigger[@action='resume,pause']")
    if legacy is None:
        raise RuntimeError("Missing legacy music visibility trigger")
    commands.remove(legacy)
    resume = ET.SubElement(commands, "Trigger", action="resume")
    ET.SubElement(resume, "VariableCommand", name="music_dismissed", expression="0")

    # MusicControl receives playback state even when autoShow is disabled.
    # Never match two empty packages while the system is switching players.
    matches = "||".join(f"eqs(@music.package,@{app}.package)" for app in MUSIC_APP_IDS)
    rules = [
        ("music_selected", matches),
        ("music_allowed", "ifelse(eq(#music_mode,1),1,strIsEmpty(@music.package),0,"
                          "eq(#music_mode,0),#music_selected,eq(#music_mode,2),not(#music_selected),0)"),
        ("music_show", "eq(#music.music_state,1)*#music_allowed*not(#music_dismissed)"),
    ]
    start = list(root).index(commands)
    for offset, (name, expression) in enumerate(rules):
        root.insert(start + offset, ET.Element("Var", name=name, expression=expression))

    music.set("autoShow", "false")
    music.set("visibility", "#music_show")
    for node in root:
        if node.get("visibility") == "not(#music.visibility)":
            node.set("visibility", "not(#music_show)")
        if node.tag == "Button" and node.find("Triggers/Trigger[@action='double']") is not None:
            node.set("visibility", "not(#music_show)")

    # The old keep-awake timer has no corresponding setting in this lockstyle.
    for timer in root.findall("Var"):
        if timer.find("Trigger/ExternCommand[@command='pokewakelock']") is not None:
            root.remove(timer)

    # Place the control beside the record, below Next and above the time bar.
    back = ET.fromstring('''<Button name="music_back" x="#sw - 254" y="#sh - 480"
            w="240" h="132" alignChildren="true" visibility="#music_show">
        <Normal>
            <Rectangle x="12" y="20" w="216" h="92" cornerRadius="46" fillColor="#222222" />
        </Normal>
        <Pressed>
            <Rectangle x="12" y="20" w="216" h="92" cornerRadius="46" fillColor="#444444" />
        </Pressed>
        <Text x="120" y="66" align="center" alignV="center" size="36" color="#ffffff" text="返回时钟" />
        <Triggers>
            <Trigger action="up">
                <VariableCommand name="music_dismissed" expression="1" />
            </Trigger>
        </Triggers>
    </Button>''')
    root.insert(list(root).index(music) + 1, back)


def patch_lockstyle_manifest(payload: bytes) -> bytes:
    """Use the default text face for the lock clock and keep the mixed layout."""
    text = payload.decode("utf-8")
    clock_block = '''<!-- 时钟：文字显示，不指定 fontFamily，和日期共用默认字体 -->
	<Group visibility="not(#music.visibility)" >
		<DateTime name="lock_clock" x="#sw/2" y="355" align="center" alignV="center" size="150" color="#ffffff" formatExp="ifelse(#time_format,'HH:mm','hh:mm')" />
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

    patched, count = re.subn(
        r'(<Text\b(?=[^>]*\bname="notification_content")[^>]*\bcolor=")#555555(")',
        rf'\g<1>{LOCKSCREEN_NOTIFICATION_BODY_COLOR}\g<2>',
        patched,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Dark lockscreen notification content color not found")

    patched = re.sub(r"\s*<!--\s*联系邮箱：.*?-->\s*", "\n", patched, count=1)
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(patched, parser=parser)
    patch_music_screen(root)
    ET.indent(root, space="\t")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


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
    music = ET.Element("Group", text="锁屏音乐")
    mode = ET.SubElement(
        music, "NumberChoice", id="music_mode", text="显示音乐界面", default="0",
        summary="默认只显示下方选中的应用。未选应用时显示时钟。",
    )
    for value, label in enumerate(MUSIC_MODES):
        ET.SubElement(mode, "Item", value=str(value), text=label)
    for index, app in enumerate(MUSIC_APP_IDS, 1):
        ET.SubElement(
            music, "AppPicker", id=app, text=f"应用 {index}",
            summary="供「仅指定应用」和「排除指定应用」共用",
        )
    root.insert(2, music)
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
    source: Path, shortcut_asset_source: Path
) -> tuple[bytes, dict]:
    """Keep the strongest-black layout with a system-face text clock."""
    output = io.BytesIO()
    assets = {"advance/lock/ic_flashlight.png": flashlight_icon_payload(shortcut_asset_source)}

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
        "clockSource": "MAML DateTime using the default system typeface",
        "shortcutAssetSource": "纯黑 / Arctic",
        "clock": "horizontal text, centered at y=355, 150px, system 12/24-hour format",
        "date": "M月d日  EEEE, centered at y=520",
        "preserved": ["signature", "notification layout and behavior", "swipe unlock"],
        "notificationBodyColor": LOCKSCREEN_NOTIFICATION_BODY_COLOR,
        "music": {"modes": MUSIC_MODES, "default": MUSIC_MODES[0], "appSlots": len(MUSIC_APP_IDS)},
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
    base_theme: dict, shortcut_asset_source: Path
) -> bytes:
    """Render a static preview with the bundled font; the phone draws live text."""
    base_path = ASSETS / base_theme["localId"] / "preview" / "preview_lockscreen_0.jpg"
    with Image.open(base_path) as source:
        preview = source.convert("RGB")

    # Remove the source theme's stacked clock/date and old default signature.
    draw = ImageDraw.Draw(preview)
    draw.rectangle((180, 110, 900, 715), fill=(0, 0, 0))

    font_path = component_path(load_theme(*FONT_THEME), "fonts")
    clock_font = ImageFont.truetype(str(font_path), 150)
    draw.text((preview.width / 2, 355), "02:36", font=clock_font,
              anchor="mm", fill=(255, 255, 255))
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
        "按当前混搭组合制作：桌面、图标来自纯黑；锁屏布局来自地表最强 纯黑，时钟改用文字；"
        "通知栏、短信、拨号联系人来自至美 简约。"
        "内置方正启体字体。"
        "修复澎湃OS4桌面文件夹灰色背景、通知卡片圆角和桌面时钟天气读取。"
        "桌面壁纸改为纯黑。"
        "锁屏左右快捷键可在主题个性化设置里分别选择关闭、手电筒、相机或应用。"
        "锁屏音乐默认仅显示指定应用，双击时钟可选择播放器。点「返回时钟」可收起音乐界面。"
        "通知卡片近白色底、文字层次和快捷开关颜色参考MIUI12调整。"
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
    quick_settings_report: dict = {}
    clock_report: dict = {}
    lockstyle_report: dict = {}
    lock_preview = render_lock_preview(
        strongest,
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
            elif resource_code == "miui.systemui.plugin":
                payload, quick_settings_report = patch_quick_settings(source)
            elif resource_code == "lockstyle":
                payload, lockstyle_report = patch_lockstyle(
                    source,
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
        "quickSettingsStyle": quick_settings_report,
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
