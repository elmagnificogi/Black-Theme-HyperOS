from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
SOURCE_CLOCK = ROOT / "assets" / "standalone-clock" / "time3"
PREVIEW_FONT = ROOT / "assets" / "font" / "components" / "fonts.mrc"
DIST = ROOT / "build"
OUTPUT = DIST / "XM-OS4-Black-Weather-Clock-4x2-v2.mtz"
RAW_WIDGET = DIST / "XM-OS4-Black-Weather-Clock-4x2-v2.widget.zip"
MANIFEST = DIST / "XM-OS4-Black-Weather-Clock-4x2-v2.manifest.json"

WEATHER_DATA_URI = "content://weather/weatherData/4/1"
WEATHER_CITY_URI = "content://weather/realtimeLocalWeatherData/4/1"


def widget_manifest() -> bytes:
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Widget version="2" screenWidth="1080" frameRate="0"
    useVariableUpdater="DateTime.Minute,DateTime.Day" supportBackgroundBlur="false">
  <ExternalCommands>
    <Trigger action="init">
      <BinderCommand name="cityName" command="refresh" />
      <BinderCommand name="WeatherProvider" command="refresh" />
    </Trigger>
    <Trigger action="resume">
      <BinderCommand name="cityName" command="refresh" />
      <BinderCommand name="WeatherProvider" command="refresh" />
    </Trigger>
  </ExternalCommands>

  <VariableBinders>
    <ContentProviderBinder name="cityName" uri="{WEATHER_CITY_URI}"
        columns="city_name" countName="hasCityName" queryAtStart="true">
      <Variable name="weather_location" type="string" column="city_name" />
    </ContentProviderBinder>
    <ContentProviderBinder name="WeatherProvider" uri="{WEATHER_DATA_URI}"
        columns="description,temperature,weather_type,sunrise,sunset"
        countName="hasweather" queryAtStart="true">
      <Variable name="weather_description" type="string" column="description" />
      <Variable name="weather_temperature_string" type="string" column="temperature" />
      <Variable name="weather_temperature" type="int" column="temperature" />
      <Variable name="weather_id" type="int" column="weather_type" />
      <Variable name="weather_sunrise" type="int" column="sunrise" />
      <Variable name="weather_sunset" type="int" column="sunset" />
    </ContentProviderBinder>
  </VariableBinders>

  <Time x="540" y="72" align="center" space="18" src="time3/time.png" />
  <DateTime x="540" y="240" align="center" alignV="center"
      color="#ffffffff" size="40" format="MM月dd日   EEEE   NNNN" />
  <Text x="540" y="322" align="center" alignV="center"
      color="#ffffffff" size="40" visibility="#hasweather"
      format="%s   %s   %s℃"
      paras="@weather_location,@weather_description,#weather_temperature" />
  <Text x="540" y="322" align="center" alignV="center"
      color="#99ffffff" size="34" visibility="not(#hasweather)"
      text="点击获取天气数据" />

  <Button x="540" y="70" align="center" w="520" h="150">
    <Triggers>
      <Trigger action="up">
        <IntentCommand action="android.intent.action.MAIN"
            package="com.android.deskclock"
            class="com.android.deskclock.DeskClockTabActivity" />
      </Trigger>
    </Triggers>
  </Button>
  <Button x="540" y="240" align="center" alignV="center" w="620" h="65">
    <Triggers>
      <Trigger action="up">
        <IntentCommand action="android.intent.action.MAIN"
            package="com.android.calendar"
            class="com.android.calendar.homepage.AllInOneActivity" />
      </Trigger>
    </Triggers>
  </Button>
  <Button x="540" y="322" align="center" alignV="center" w="620" h="70">
    <Triggers>
      <Trigger action="up">
        <IntentCommand action="android.intent.action.MAIN"
            package="com.miui.weather2"
            class="com.miui.weather2.ActivityWeatherCycle" />
        <IntentCommand action="android.intent.action.MAIN"
            package="com.miui.weather2"
            class="com.miui.weather2.ActivityWeatherMain" />
      </Trigger>
    </Triggers>
  </Button>
</Widget>
'''
    return xml.encode("utf-8")


def description_xml() -> bytes:
    xml = '''<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<theme>
<osVersion>4</osVersion>
<version><![CDATA[40131]]></version>
<uiVersion>12</uiVersion>
<author><![CDATA[elmagnifico]]></author>
<designer><![CDATA[elmagnifico]]></designer>
<title><![CDATA[纯黑天气时钟 OS4]]></title>
<description><![CDATA[独立4×2桌面小部件，显示时间、日期、农历、地区、天气和温度。]]></description>
<appName/>
<typeTag>theme_bind:com.android.deskclock</typeTag>
<frame>0</frame>
<editable>false</editable>
<resourceType>widgets</resourceType>
<authors>
  <author locale="zh_CN"><![CDATA[elmagnifico]]></author>
  <author locale="en_US"><![CDATA[elmagnifico]]></author>
</authors>
<designers>
  <designer locale="zh_CN"><![CDATA[elmagnifico]]></designer>
  <designer locale="en_US"><![CDATA[elmagnifico]]></designer>
</designers>
<titles>
  <title locale="zh_CN"><![CDATA[纯黑天气时钟 OS4]]></title>
  <title locale="en_US"><![CDATA[Black Weather Clock OS4]]></title>
</titles>
<descriptions>
  <description locale="zh_CN"><![CDATA[独立4×2桌面小部件，显示时间、日期、农历、地区、天气和温度。]]></description>
  <description locale="en_US"><![CDATA[Standalone 4×2 clock and weather widget for HyperOS 4.]]></description>
</descriptions>
</theme>
'''
    return xml.encode("utf-8")


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.truetype(str(PREVIEW_FONT), size=size)


def make_preview(digit_payloads: dict[str, bytes]) -> bytes:
    canvas = Image.new("RGB", (948, 440), "black")
    digits = []
    for char in "14:45":
        suffix = "dot" if char == ":" else char
        image = Image.open(io.BytesIO(digit_payloads[f"time3/time_{suffix}.png"])).convert("RGBA")
        digits.append(image)
    spacing = 16
    total_width = sum(image.width for image in digits) + spacing * (len(digits) - 1)
    x = (canvas.width - total_width) // 2
    for image in digits:
        canvas.paste(image, (x, 55), image)
        x += image.width + spacing

    draw = ImageDraw.Draw(canvas)
    date_font = load_font(34)
    weather_font = load_font(32)
    draw.text(
        (canvas.width // 2, 235),
        "11月30日   星期一   十月廿二",
        fill="white",
        font=date_font,
        anchor="mm",
    )
    draw.text(
        (canvas.width // 2, 315),
        "宝安区   多云   26℃",
        fill="white",
        font=weather_font,
        anchor="mm",
    )
    output = io.BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    return output.getvalue()


def build() -> tuple[Path, Path, Path]:
    DIST.mkdir(parents=True, exist_ok=True)
    digit_payloads = {
        f"time3/{path.name}": path.read_bytes()
        for path in SOURCE_CLOCK.glob("time_*.png")
    }
    if len(digit_payloads) != 11:
        raise RuntimeError("Missing clock digit sprite")

    widget_buffer = io.BytesIO()
    with zipfile.ZipFile(
        widget_buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as widget:
        widget.writestr("manifest.xml", widget_manifest())
        for name, payload in sorted(digit_payloads.items()):
            widget.writestr(name, payload)
    widget_payload = widget_buffer.getvalue()
    RAW_WIDGET.write_bytes(widget_payload)

    preview = make_preview(digit_payloads)
    with zipfile.ZipFile(
        OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as package:
        package.writestr("description.xml", description_xml())
        package.writestr("preview/widget_4x2.png", preview)
        package.writestr("preview/widget_4x2_dark.png", preview)
        package.writestr("widget_4x2", widget_payload)

    with zipfile.ZipFile(OUTPUT, "r") as package:
        if package.testzip():
            raise RuntimeError("Corrupt widget MTZ")
        with zipfile.ZipFile(io.BytesIO(package.read("widget_4x2")), "r") as widget:
            if widget.testzip():
                raise RuntimeError("Corrupt inner widget")
            __import__("xml.etree.ElementTree").etree.ElementTree.fromstring(
                widget.read("manifest.xml")
            )

    report = {
        "output": OUTPUT.name,
        "rawWidget": RAW_WIDGET.name,
        "title": "纯黑天气时钟 OS4",
        "author": "elmagnifico",
        "designer": "elmagnifico",
        "resourceType": "widgets",
        "osVersion": 4,
        "size": "4x2",
        "weatherProvider": WEATHER_DATA_URI,
        "cityProvider": WEATHER_CITY_URI,
        "sha256": hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
        "bytes": OUTPUT.stat().st_size,
    }
    MANIFEST.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return OUTPUT, RAW_WIDGET, MANIFEST


if __name__ == "__main__":
    for result in build():
        print(result)
