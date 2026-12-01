# 纯黑主题 · HyperOS 4

Redmi K20 Pro 从 MIUI 12 换到澎湃 OS 4 后，原来混搭的纯黑主题有几个地方不对：桌面「系统工具」文件夹多了灰底，通知卡片变得太圆，桌面时钟只剩 `0°C`，锁屏左下角还是旧的音乐按钮。这里把当时实际使用的几个模块合成一个 MTZ，并把已经在手机上试过的修改留成脚本。

最终主题作者：elmagnifico。

## 下载和使用

到 [Releases](https://github.com/elmagnificogi/Black-Theme-HyperOS/releases) 下载 `XM-OS4-Black-Mix-AllFixes-v18.mtz`，用手机主题管理器的本地导入功能导入、应用。主题内已经包含方正启体，应用前如果有自己改过的混搭设置，先备份一下。

主包带有 `clock_2x4` 时钟组件，但重新应用主题不会把已删掉的时钟自动放回桌面。找不到时，可以另外导入 Release 里的 `XM-OS4-Black-Weather-Clock-4x2-v2.mtz`，再从小部件列表手动添加 4×2 时钟。OS 4 可能把它放在「安卓小组件」里，不一定出现在主题小部件的第一页。天气和地区要先打开系统天气 App、同意协议并给它位置权限，否则时钟没有数据可读。

v9 在 Redmi K20 Pro 的澎湃 OS 4 上对照过效果。v10 改了桌面壁纸，v11 增加锁屏左右快捷键选择，v12 开始改通知文字。v13 的卡片底色已经上机对过；v16 的下拉通知文字颜色、v17 的锁屏通知正文颜色、v18 的文字时钟还没上机。别的机型、系统版本不保证完全一样。

## 包里是什么

原来在主题管理器里选的是下面这套混搭，仓库的 `assets/` 只保留了打包需要的组件和预览图，没有把手机的整个主题缓存放进来。

- 桌面、图标：「纯黑」/ 魔鬼肌肉人；桌面壁纸按原尺寸改成 `#000000`
- 桌面时钟：「纯黑」/ Arctic
- 通知栏、短信、拨号与联系人：「至美 简约」/ EVO
- 锁屏底子：「地表最强 纯黑」/ 库克船长；数字时钟沿用「纯黑」
- 字体：方正启体

最终包的 `description.xml` 里，作者和设计师都是 `elmagnifico`。上面列的是原始素材来源，不是最终主题的作者字段。

## 改过的地方

原来的桌面壁纸并不是全黑，整张都是 `#0F0F0F`；锁屏壁纸才是 `#000000`。v10 用原桌面壁纸的 1080×2340 尺寸重新生成纯黑 JPEG，打包后再解码检查，所有像素都是 `#000000`。锁屏壁纸没有动。

文件夹的灰底通过图标模块处理：替换 `folder_bg_grid_four_reserved.png`、`icon_folder.png` 等底图，并补上 OS 4 会读取的 `folder_bg_1x1.png`。这些图的 alpha 是 1/255，看起来透明，但不是一张完全空的图。v9 整包在手机上应用后，灰底已经消失；没有逐张排查到底是哪一个文件名起了作用。

通知栏沿用「至美 简约」的内容，补了 `notification_corner_radius=10dp` 等值，还从「纯黑」取了两张通知背景 `.9.png`。手机上通知卡片的形状已经正常。

v12 先用红蓝两色测试，确认 4.0.0.16 上普通通知的主行和正文能分别取色；合并通知不一定按第一行标题、后面正文来排。再把同一条通知的标题设成 `12sp` 对照，字宽从约 143 像素缩到 115 像素，确认标题字号也能改。v13 把标题设为 `17sp`、正文设为 `12sp`。上机截图里，标题确实比正文大了，但两行都比 MIUI 12 略大，正文颜色也偏浅。v14 把标题收回 `16sp`，正文改成 `#4A4A4A`；正文仍保留 `12sp`，前面的测试没有证明 OS 4 会读取这个字号。v15 把标题也改成 `#4A4A4A`。再看上机图，「投屏」「编辑」等开关标签的字心同样接近 `#4A4A4A`，但通知文字更大、更密，看起来仍然更黑；底部「设置套餐」则约为 `#929292`。v16 取中间的 `#707070` 给通知标题和正文。字号、字体文件和字重均未改。

v12 的通知背景是白色半透明图，叠在黑色通知栏上成了 `#E8E8E8` 左右，旧版截图约是 `#F7F7F7`。v13 保留原来的圆角轮廓，把两张通知背景图的主体改为不透明的 `#F7F7F7`，相应的背景颜色资源也一并改了。通知左边的浅灰小图标是应用提供、系统绘制的通知小图标，不是桌面图标；这个包没有替换各应用的小图标。支付宝那种卡片右边的大图标还要应用自己随通知提供，不能靠主题统一补上。

查了[小米主题编辑器文档](https://zhuti.designer.xiaomi.com/docs/themePage/guide/index.html)和别人的[澎湃主题资源](https://github.com/DevInfinix/IOS-Extended)，下拉通知走 `framework-res`、`com.android.systemui` 等全局资源，锁屏自己画的通知不是同一个东西。v14 还把控制中心卡片的资源色设为 `#F7F7F7`，将原「至美 简约」插件里三个蓝色的快捷开关启用色改为黑色。能不能把右侧亮度图标、通知左侧的小图标也改得和 MIUI 12 一样，目前没有从主题资源里找到可靠入口；这两处没有乱加参数。[OS4Theme](https://github.com/AbelDuan/OS4Theme)之类的 OS 4 移植项目会直接改 SystemUI 运行时，但这里仍只改 MTZ。

桌面时钟改用 OS 4 上还能读到的天气地址：`content://weather/weatherData/4/1` 取天气和温度，`content://weather/realtimeLocalWeatherData/4/1` 取 `city_name`。没有天气数据时先隐藏这一行，不再显示假的 `0°C`。v9 的地区和温度都已在手机上验证。

锁屏换成「地表最强 纯黑」的布局，v18 把原来的图片数字时钟改成横排的文字时钟。时间和下面的日期都没有指定 `fontFamily`，让 MAML 使用默认字体；系统换字体后是否能跟着切换，要在 OS 4 手机上确认。签名默认是 `waiting for you`。手电筒先读 `torch_state`，点击时取反，再发给 SystemUI。v11 把左右按钮改为主题里的独立选项：关闭、手电筒、相机、自选应用，默认仍是左手电筒、右相机。锁屏时双击中间的时钟，进入个性化设置，在「锁屏左右快捷键」里分别选择；选「自选应用」还要在下面指定应用，启动时需要解锁。这里改的是**主题自己的设置**，不会自动读取系统锁屏里选的快捷键。v17 把锁屏通知卡片上的正文从 `#555555` 提亮到 `#BDBDBD`，深灰卡片仍是 `#222222`，标题和时间仍是白色；下拉通知不受这项修改影响。桌面分页点和底部常驻图标之间的空档也没有改动。

## 自己打包

需要 Python 3.11 或更新版本。仓库里的 `assets/` 已经按用途整理好，不需要从手机里再导出 `.mrm`、`.mrc`。

```bash
python -m pip install -r requirements.txt
python tools/build_theme.py
python tools/build_standalone_clock_widget.py
python -m unittest discover -s tests -v
```

生成文件在 `build/`。`tools/build_theme.py` 负责合并组件、改 XML、文件夹底图和桌面壁纸；`tools/build_standalone_clock_widget.py` 生成独立 4×2 时钟。两个脚本都会检查外层 MTZ 和内部组件 ZIP，测试还会检查作者、壁纸像素、天气地址、通知圆角、锁屏按钮等关键内容。

想调整样式，先从这几处找：`FOLDER_FIXES` 是文件夹底图；`NOTIFICATION_DIMENS` 是通知卡片圆角，`NOTIFICATION_CARD_RGB` 和 `NOTIFICATION_BACKGROUND_COLORS` 是卡片底色，`NOTIFICATION_TEXT_COLORS` 和 `NOTIFICATION_TEXT_SIZES` 是文字颜色、字号，`QS_PANEL_COLORS`、`QS_ACTIVE_COLORS` 是快捷开关区域；`patch_clock_manifest()` 是桌面天气；`patch_lockstyle_manifest()`、`patch_lockstyle_config()` 是锁屏。改完重新运行构建脚本，再上手机看实际效果。MAML 标签可以查[小米主题设计师文档](https://zhuti.designer.xiaomi.com/docs/grammar/index.html)，但文档里的示例不等于 OS 4 每个接口都能用。

推送到 `main` 或发 PR 时，GitHub Actions 会在 Linux 上重新打包并运行测试，产物可以从 Actions 下载；推送 `v*` 标签时，同一套构建结果会附到 Release。`build/`、旧测试包、手机主题缓存和分析日志都不提交。素材的公开再分发已经过授权；本仓库没有给上游素材另加统一许可证。
