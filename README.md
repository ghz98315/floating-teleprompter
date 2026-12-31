# 轻量悬浮提词器（Floating Teleprompter）

![License](https://img.shields.io/badge/License-MIT-green) ![Release](https://img.shields.io/github/v/release/ghz98315/floating-teleprompter) ![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20HarmonyOS%20NEXT-blue) ![Language](https://img.shields.io/badge/ArkTS%20%7C%20Python-᲼-9cf)

**作者：ghz98315**（GitHub：<https://github.com/ghz98315>）· 项目由 [WorkBuddy](https://www.workbuddy.cn) 辅助开发

| 桌面版（Windows） | 鸿蒙版（HarmonyOS NEXT） |
|---|---|
| ![桌面主界面](docs/screenshots/desktop_main.png) | ![鸿蒙编辑页](docs/screenshots/harmony_editor.png) |
| ![桌面悬浮窗精简模式](docs/screenshots/desktop_floating.png) | ![鸿蒙沉浸提词页](docs/screenshots/harmony_prompter.png) |

> 版本：桌面版 v0.7.0 · **鸿蒙版 v1.1.6（HarmonyOS NEXT 原生 HAP，`harmony/`）**；桌面版覆盖第二阶段 · 本地语音跟随 + 第三阶段 · 录制辅助 + 不读提示标记 + 悬浮窗文字选择与复制 + Markdown 原文高亮与四角缩放 + 草稿与稿件管理（2026-12-31 修订） · 平台：Windows 10/11 x64 与 HarmonyOS NEXT · 技术栈：桌面 Python 3.12 + PySide6（Qt Widgets / QtMultimedia）+ QTextDocument + Faster-Whisper + RapidFuzz + 本地 JSON 配置；鸿蒙 ArkTS / ArkUI（Stage 模型） · 许可证：MIT

> 本仓库包含两个可独立使用的版本：**Windows 桌面版**（功能完整，见 §1–§11）与**鸿蒙版**（核心提词，源码在 [`harmony/`](harmony/README.md)，见 §12）。开源发布与许可信息见 §13。

一款面向口播 / 课程录制 / 直播场景的本地悬浮提词工具：左侧编辑逐字稿，右侧调节显示参数，一键进入精简模式后只保留一个可拖动、可缩放、背景半透明、始终置顶的提词悬浮窗；支持手动平滑滚动、匀速自动滚动与**语音跟随滚动**（本地离线语音识别 + 文本对齐），并提供**鼠标穿透**、**录制隐藏（OBS 抓屏排除）** 与**阅读位置优化**等录制辅助能力，悬浮窗内的文字（含给 AI 使用的提示词）可选中并以纯文本复制；粘贴/导入的 Markdown 原文在悬浮窗中高亮显示（**不剥离语法符号**，复制仍保留完整 Markdown）；悬浮状态可拖动四角调整窗口尺寸；不需要念出来的内容（如直播时间线、运营口播提示、场控备注）可用**不读提示标记**设为加粗 / 下划线 / 强调色，在编辑区与悬浮窗中突出显示但不改动文字。除首次缺失模型时可选下载外，全部本地运行。

---

## 1. 功能清单

| 模块 | 能力 |
|---|---|
| 主窗口 | 深色极简，左侧文本编辑区（实时预览右侧设置）+ 右侧 296px 控制面板 + 顶部操作栏（导入 TXT / 导入 Markdown / 清空 / 进入提词 ▶） |
| 文本导入 | TXT 自动编码（BOM → UTF-8 → GB18030 → UTF-16 → 容错替换）、Markdown 转纯文本、30MB 上限、二进制拦截 |
| **草稿与稿件管理**（v0.7.0） | 顶部 **草稿 ▾** 菜单：**新建草稿**（当前草稿为空时复用，不堆积空草稿）、**切换草稿**（子菜单勾选当前草稿）、**重命名当前草稿**（≤40 字）、**删除当前草稿**（至少保留 1 个，删除后自动切到剩余草稿）；**历史版本…** 对话框（时间/字数/首行预览 + 正文预览 + 恢复此版本；内容修改后每 5 分钟自动备份，切换/新建/导入/清空/恢复前强制备份，每草稿最多保留 30 份，恢复前自动备份当前内容）；**最近导入文件** 子菜单（最多 10 条、去重置顶、点击重新导入）。存储于 `%APPDATA%\FloatingTeleprompter\drafts\`（`index.json` + `<id>.txt` + `<id>.marks.json` + `backups/<id>/`），`draft.txt`/`draft_marks.json` 仍为当前草稿镜像（兼容旧版） |
| 段落模型 | 每个非空行 = 1 个自然段；自动换行不产生新段；连续空行规范化；状态栏“段数 · 字数” |
| 悬浮窗 | 无边框、始终置顶（可切）、拖动、**四角/四边缩放（四角热区 12px，最小 280×160；选字模式下四角仍优先缩放）**、背景不透明度 20%–100% 独立可调（文字始终不透明）、深/浅配色 |
| **Markdown 原文高亮**（v0.6.0） | 粘贴/导入或草稿中含 Markdown 时，悬浮窗与编辑区在原字符上叠加显示样式：标题按级别放大加粗并配强调色、加粗、斜体、删除线、行内代码等宽、引用/链接强调色与下划线、列表与 `#`/`**`/反引号等语法符号淡化（marker）；**不剥离原文字符**，草稿、字数、段落与语音匹配口径不变，从悬浮窗复制选中/本段/全文仍为完整 Markdown 纯文本（无 HTML）；不读提示标记优先于 Markdown 样式；深浅配色切换自动重算 |
| **悬浮窗文字选择与复制**（v0.5.0） | 悬停工具条新增 `选`（选字模式，勾选高亮）：开启后左键拖动 = 选字（不移动窗口）；任意模式 **Shift + 左键拖动/点击** 选字、**双击**选词；**Ctrl+C 复制 / Ctrl+A 全选**；**右键菜单**（`FloatMenu`）：复制选中文字（N 字）/ 复制当前段落 / 复制全文（N 字）/ 全选文字（Ctrl+A）/ 取消选择；剪贴板为**纯文本**（无 HTML）；toast 反馈；选字时暂停匀速自动滚动、保持滚动位置；隐藏悬浮窗、退出精简模式、开启鼠标穿透时自动复位 |
| 排版 | 字体族可选（默认微软雅黑）、字号 16–48px、行距 1.2–2.5、段距 0–2.0 倍逻辑行高（默认 **0.6**，步进 0.1）、字距 -2.0–10.0px（默认 0.0，步进 0.5） |
| **不读提示标记** | 编辑区上方**不读提示工具条**：选中文字或整行后点 **标记不读**（加粗 + 自动强调色 + 下划线）；**B / U** 单独切换加粗/下划线；**颜色 ▾** 提供自动强调色（随深/浅背景适配）、珊瑚红/天蓝/薄荷绿/亮紫 4 种预设、正文文字色与自定义取色；**清除标记** 还原普通文字。只改显示不改文字，编辑区与悬浮窗同步，随草稿持久化（`draft_marks.json`），标记变化可用 Ctrl+Z/Ctrl+Y 撤销/重做，切换字号/配色/主题后标记自动保留并重算自动色 |
| 滚动 | 手动（滚轮平滑、↑↓、PageUp/PageDown、Home/End）；匀速滑动 1–200 px/s（默认 40；1–10 细调步进 1，10 以上步进 5），面板“自动滚动”/“开始”/F8/空格/悬浮工具条 ▶ 均可开关；空格始终切换匀速 |
| **语音跟随** | 本地离线识别（Faster-Whisper，模型 tiny/base/small/medium 默认 base，设备 cpu/auto）+ 自适应 VAD + 文本对齐（RapidFuzz + 繁转简）+ 段落级平滑跟随；确认/防抖/回退规则；支持暂停、继续、重新同步、手动接管 |
| 全局快捷键 | F8 开始/暂停、F9 回顶、F10 显隐悬浮窗、**F7 鼠标穿透开关**、Ctrl+↑/↓ 字号；Win32 RegisterHotKey；改键、冲突提示、窗口内回退 |
| 精简模式 | 隐藏主窗与控制面板只留悬浮窗；Esc 或悬停右上角小关闭按钮 `×` 返回编辑界面；空文本拦截 |
| 悬浮工具条 | 隐藏式，鼠标移入悬浮窗显现：`▶/⏸` 匀速开关、速度 `−/＋`（1–10 步进 ±1，10 以上步进 ±5）、`语`（语音跟随开关/状态）、`↻`（重新同步）、`选`（选字模式开关，可勾选）、`×` 返回编辑界面（不退出程序） |
| **录制辅助** | **鼠标穿透**（F7，`WS_EX_TRANSPARENT` 透传点击）；**录制隐藏**（`WDA_EXCLUDEFROMCAPTURE`，OBS/截屏中排除悬浮窗，Win10 2004+）；**阅读位置优化**（当前段定位视口 32% 中部偏上，限速 2200 px/s 平滑滚动） |
| 设置 | 字体、背景/文字色（取色器 + 深浅预设）、**语音模型/设备**、6 项全局键改键、恢复默认；即时生效并联动左侧编辑区预览 |
| 配置 | `%APPDATA%\FloatingTeleprompter\settings.json`（配置）+ `draft.txt`（当前草稿纯文本镜像）+ `draft_marks.json`（当前草稿不读提示标记镜像）+ `drafts\`（多草稿索引/正文/标记/历史版本，v0.7.0）；原子写；损坏备份并恢复默认；防抖保存；config_version 4（自动兼容 v1/v2/v3） |
| 打包 | `scripts/build_exe.py` → PyInstaller onedir：`dist/FloatingTeleprompter/FloatingTeleprompter.exe`（内嵌 `assets/app_icon.ico` 图标），随包附带 `models/tiny`、`models/base` 离线可用 |
| **鸿蒙版（v1.1.6）** | `harmony/`：ArkTS/ArkUI 原生 HAP（包名 `com.ghz98315.teleprompter`），核心提词闭环——编辑/导入 TXT·Markdown（5MB、BOM→UTF-8→GB18030）/清空确认、沉浸全屏提词、字号·行距·段距·字距·速度·不透明度·深/浅主题设置、自动滚动（1–200 vp/s，1–10 步进 1 其余 5）、回到顶部、滚动到底自动停止、`preferences` 草稿与设置持久化、**系统小窗悬浮提词**（顶部全宽拖动条移动、双指捏合缩放字号、半透明背景，真机验收通过）；不含语音跟随/录制辅助/不读标记/Markdown 高亮/多草稿 |

---

## 2. 快速开始

### 2.1 直接使用（EXE）

将 `dist/FloatingTeleprompter/` 整个目录复制到非桌面位置（约 561.8 MB，含离线语音模型），双击 `FloatingTeleprompter.exe`。详细操作见 [`docs/使用说明.md`](docs/使用说明.md)。

### 2.2 源码运行

```powershell
# 1) 创建并激活虚拟环境（Python 3.12）
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2) 安装运行依赖（PySide6 + 语音跟随依赖）
pip install -r requirements.txt

# 3) 启动
.\.venv\Scripts\python.exe main.py
```

运行依赖：`PySide6`、`numpy`、`rapidfuzz`、`zhconv`、`faster-whisper`（自动安装 `ctranslate2` / `tokenizers` / `av` / `huggingface-hub` 等）；`requirements-dev.txt` 仅增加 `pyinstaller` 用于打包。语音模型默认在 `models/base`（源码目录）或 EXE 同级的 `models/` 查找，也可用环境变量 `FLOATING_PROMPTER_MODELS_DIR` 指定。

> 从 GitHub 克隆仓库时，`models/*/model.bin`（约 216 MB）因体积原因不入库，按以下命令下载（可设 `HF_ENDPOINT=https://hf-mirror.com` 使用镜像）：
>
> ```powershell
> pip install huggingface_hub
> python scripts\fetch_models.py            # 默认下载 tiny 与 base；可加 --models tiny base small medium
> ```

### 2.3 鸿蒙版（HAP）

- 源码在 [`harmony/`](harmony/README.md)（ArkTS/ArkUI Stage 模型）。构建需要 **DevEco Studio 26.0**（含 HarmonyOS SDK），详见 [`harmony/README.md`](harmony/README.md)。
- 一条命令编译：`python harmony\scripts\build_hap.py --sign` → 产物 `harmony\dist\teleprompter-harmony-1.0.0-debug-local-signed.hap`（本地自签，仅用于模拟器调试）。
- 真机安装：用 DevEco Studio 打开 `harmony/`，开启 **自动签名**（登录华为账号）后直接 Run。

---

## 3. 目录结构

```
D:\github\悬浮提示词工具开发
├─ main.py                     入口：QApplication、Fusion 风格、主题、装配控制器
├─ app\
│  ├─ application.py           应用控制器：信号装配、模式切换、动作分发、语音/录制辅助协调、退出落盘
│  ├─ settings.py              Settings 数据类、默认值/范围、钳制、迁移与序列化（不依赖 Qt）
│  └─ theme.py                 调色板、QSS 样式表、应用字体
├─ core\
│  ├─ config_manager.py        配置/草稿/草稿标记（draft_marks.json）读写、原子写、损坏备份
│  ├─ cue_marks.py             不读提示标记数据模型：CueSpan、自动强调色解析、归一化/合并、JSON 容错解析（不依赖 Qt）
│  ├─ document_manager.py      编码探测、Markdown→纯文本、段落解析、字数统计
│  ├─ draft_store.py           多草稿与历史版本存储：索引/正文/标记/备份、迁移、自动备份与裁剪（纯数据，v0.7.0）
│  ├─ markdown_format.py       Markdown 原文高亮样式解析（不剥离语法，纯数据，v0.6.0）
│  ├─ scroll_controller.py     手动/自动滚动控制器 + 按段限速平滑定位（scroll_to_block）
│  ├─ shortcut_manager.py      Win32 RegisterHotKey 封装、键位解析/规范化/校验、WM_HOTKEY 去重
│  └─ window_affinity.py       Win32 鼠标穿透 / 录制隐藏（SetWindowDisplayAffinity）
├─ speech\
│  ├─ audio_capture.py         QtMultimedia 麦克风采集、格式回退、混音与重采样至 16kHz
│  ├─ speech_engine.py         Faster-Whisper 懒加载封装、模型查找/下载、WAV 解码
│  ├─ text_matcher.py          RapidFuzz 文本对齐（局部/锚点/全局回跳、繁转简）
│  └─ speech_controller.py     语音跟随状态机、环形缓冲、自适应 VAD、确认/防抖、调度
├─ ui\
│  ├─ main_window.py           主窗口（标题栏、操作栏、编辑区 + 控制面板、状态栏）
│  ├─ control_panel.py         右侧控制面板与 StepperRow 步进控件（含语音/穿透/录制隐藏控件）
│  ├─ cue_toolbar.py           编辑区上方“不读提示”工具条（标记不读 / B / U / 颜色菜单 / 清除标记）
│  ├─ text_editor.py           编辑区 QTextEdit 封装 + 右侧设置实时预览 + 不读标记读写/切换/清除
│  ├─ floating_window.py       悬浮提词窗：透明背景、段落排版、Markdown 与不读标记叠加渲染、拖动/四角缩放、选字复制、悬停工具条、toast
│  ├─ history_dialog.py        草稿历史版本对话框（备份列表 + 预览 + 恢复此版本，v0.7.0）
│  └─ settings_dialog.py       设置对话框（字体/配色/语音/快捷键录制）
├─ models\                     开发/打包用本地模型：tiny、base（model.bin + config.json 等）
├─ assets\                     应用图标：app_icon_src.png（源图）、app_icon.png（512px 运行时图标）、app_icon.ico（7 尺寸封装图标）
├─ config\settings.json        默认配置样例（运行时不读取此文件）
├─ scripts\build_exe.py        PyInstaller onedir 打包脚本（收集语音依赖、--icon、复制模型）
├─ scripts\make_icon.py        由源 PNG 生成 assets/app_icon.png（512px）与 assets/app_icon.ico（16–256px 7 尺寸）
├─ scripts\fetch_models.py     从 HuggingFace 下载 faster-whisper 模型权重到 models/<name>/（克隆后按需执行）
├─ harmony\                    鸿蒙版工程（ArkTS/ArkUI，DevEco Studio 26 打开；详见 harmony/README.md）
│  ├─ AppScope\                应用级配置：bundleName com.ghz98315.teleprompter、versionName 1.1.6、分层图标
│  ├─ entry\src\main\ets\      entryability / entrybackupability / model（SettingsModel、TextModel）/ pages/Index.ets
│  ├─ entry\src\main\module.json5   入口 Ability（支持 fullscreen/split/floating 窗口模式；无权限申请）
│  ├─ scripts\build_hap.py     一键编译 + 可选本地自签（中文路径自动切英文临时目录构建）
│  ├─ scripts\make_icons.py    生成鸿蒙分层图标（前景/背景）与启动图标
│  └─ build.bat                命令行直接调 hvigorw 编译未签名 HAP
├─ tests\                      单元测试、桌面验收脚本与 artifacts\harmony\（鸿蒙模拟器验收截图 H01–H19）
├─ tests\artifacts\harmony\    鸿蒙版模拟器验收截图（20 张，对应验收项 H01–H19）
├─ docs\使用说明.md            最终用户使用手册
├─ docs\功能测试报告.md        T01–T31、稳定性测试与鸿蒙版 H01–H19 实测记录
├─ docs\项目交接文档.md        项目进度、架构、测试与遗留事项的迁移交接说明（2026-12-31）
├─ LICENSE                     MIT 许可证（Copyright (c) 2026 ghz98315）
├─ requirements.txt / requirements-dev.txt
├─ CHANGELOG.md
└─ dist\FloatingTeleprompter\  打包产物（EXE 目录版，含 models/tiny、models/base）
```

### 关键实现说明

- **背景透明与文字分离**：悬浮窗启用 `WA_TranslucentBackground`，在 `paintEvent` 中按 `bg_opacity` 自绘背景 alpha；`FloatingTextView` 视口背景全透明，文字以不透明像素绘制。
- **排版**：每个自然段对应一个 `QTextBlock`；段内行距用 `QTextBlockFormat.setLineHeight(line_spacing*100, ProportionalHeight)`；段距用 `setBottomMargin(paragraph_spacing × QFontMetricsF(font).height() × line_spacing)`；字距通过 `QTextCharFormat.setFontLetterSpacing`（`AbsoluteSpacing` 像素）。
- **悬浮工具条**：`QFrame` 子控件固定于右上角（顶部布局上边距 36px 预留），默认隐藏；鼠标移入显示、移出 180ms 后按窗口外框判定隐藏；按钮不抢焦点，点击不触发拖动。
- **编辑区联动预览**：`QTextEdit`（`setAcceptRichText(False)`）；控件字体承载字体族/字号/字距，控件级样式表承载文字色与合成背景色，块格式按设置写入 `lineHeight/bottomMargin`；只在块格式不一致时改写并合并单条撤销步骤，`Ctrl+Z/Ctrl+Y` 自动跳过纯格式步骤（**但标记变化视为有效撤销步骤**，一次标注/切换可单步撤销）。
- **不读提示标记**：数据模型在 `core/cue_marks.py`（`CueSpan(para, start, end, bold, underline, color)`，`para` 为非空段落序号、`start/end` 为段内字符偏移；`color` 为 `None` 正文色 / `"auto"` 自动强调色 / `"#RRGGBB"`）。编辑区与悬浮窗均以 `QTextCharFormat` 用户属性存标记：`CUE_PROPERTY_ID = UserProperty + 1`（是否属于不读提示）、`CUE_COLOR_PROPERTY_ID = UserProperty + 2`（颜色模式），配合 `setFontWeight` / `setFontUnderline` / `setForeground`；标记只改样式不改文字。`"auto"` 按背景亮度（`0.299R+0.587G+0.114B`，阈值 150）解析为浅底 `#B45309`、深底 `#FFC66D`，背景色变化时只重算 `"auto"` 片段、自定义色保留。悬浮窗 `set_text(text, cue_spans)` 以 `(text, tuple(spans))` 作为内容键，仅标记变化时重建文档后恢复原滚动位置，并在 `_apply_style()` 末尾以 `mergeCharFormat` 叠加标记（字号/字体/配色/字距修改后标记不丢失）。草稿标记独立存于 `%APPDATA%\FloatingTeleprompter\draft_marks.json`，`draft.txt` 保持纯文本；导入文件/清空文本/恢复草稿均同步保存或清除标记。
- **拖动/缩放**：在 Qt 事件层实现（`QTextEdit` 子类重写鼠标事件，坐标取 `QCursor.pos()`），四边 7px / **四角 12px** 判定缩放并按最小尺寸钳制；`_is_corner_edges` 使四角缩放优先于 `选` 选字模式与 `Shift` 临时选字（光标仍为对角缩放箭头），双击选词也避开角部。
- **Markdown 原文高亮**：`core/markdown_format.py::parse_markdown_spans(text)` 按 `parse_paragraphs` 的段落与段内偏移口径输出 `MarkdownSpan`（标题级别、加粗、斜体、下划线、删除线、代码、引用、列表、链接、marker），仅标记语法字符而不改动原文；`app/theme.py::markdown_char_format()` 统一构造 `QTextCharFormat`（标题像素字号缩放、代码 `Consolas` 等宽、语法符号按背景亮度淡化至 45%/55% 混合色）；悬浮窗 `_apply_style()` 与编辑区 `apply_settings()` 均在基础格式后先叠加 Markdown、再叠加不读提示标记（Cue 优先）；`editor.apply_markdown_formats()` 在重置基础字符格式前先读取 `get_cue_spans()`，并用 `setUndoRedoEnabled(False)` 避免高亮污染撤销栈；`_write_cue_spans` 改用 `mergeCharFormat` 保留字距/字号。
- **悬浮窗选字与复制**：`FloatingWindow` 维护 `_select_mode`（工具条 `选` 切换，不持久化）与 `_sel_dragging/_sel_anchor`；`FloatingTextView.mousePressEvent` 左键先尝试 `begin_text_selection(pos, via_shift)`（选字模式或按住 `Shift`），返回 False 才回落 `begin_pointer_action()` 拖动窗口；`mouseMoveEvent` 选字中更新选区否则走指针移动；`mouseReleaseEvent` 选字中 `end_text_selection()`，否则 `end_pointer_action()`；`mouseDoubleClickEvent` 用 `cursorForPosition(pos).select(QTextCursor.WordUnderCursor)` 选词；右键 `accept()` 并由 `contextMenuEvent` → `build_text_context_menu(pos)` 弹出 `QMenu#FloatMenu`。按键 `Ctrl+C/Ctrl+A` 在 `handle_key_event` 中位于热键分发之前，分别调用 `copy_selection()/select_all_text()`；复制取 `QTextCursor.selectedText()` 并把 `\u2029/\u2028` 还原为 `\n`，以 `clipboard().setText()` 写入纯文本。`_set_text_cursor_keep_scroll(cursor)` 记录滚动条值→`setTextCursor`→若变化则写回，规避只读视图自动 `ensureCursorVisible` 造成的滚动跳动；选字开始时 `_pause_auto_for_selection()` 暂停匀速滚动；`setCursorWidth(0)` 隐藏闪烁插入光标；`set_click_through(True)`、`hideEvent`、`_rebuild_document` 均复位选字状态与选区。
- **全局热键**：`ctypes` 调用 `RegisterHotKey` + `QAbstractNativeEventFilter` 捕获 `WM_HOTKEY`；按 `(wParam, time, lParam)` 在 200ms 窗口内去重；设置对话框录制新键时临时 `suspend()` 全部注册。
- **滚动与定位**：`ScrollController` 单个 `PreciseTimer`（16ms）按真实时间积分；`scroll_to_block(block, ratio=0.32, max_speed=2200)` 先计算目标位置，再以限速平滑滚动并指数收敛，每帧位移按 `max_speed × dt` 钳制，位移 <2px 时不重滚动；无任务时定时器停止。
- **语音跟随流水线**：`AudioCapture`（请求 16kHz/mono/Int16，否则按首选格式采集后混音并线性重采样）→ 30ms 轮询入环形缓冲（≤12s）→ 自适应能量 VAD（底噪 0.0035、静音 0.40s 且有声 ≥0.25s、连续语音 0.80s、最小间隔 0.90s、识别窗口 5s）→ 串行识别线程调用 `SpeechEngine.transcribe`（`faster-whisper`，cpu int8 / auto CUDA，`vad_filter=False`）→ `TextMatcher`（zhconv 繁转简、RapidFuzz 局部对齐；尾查询 18/10/6 字变体；锚点邻域 `[anchor-2, anchor+radius+1)` 半径 40；全局回跳要求领先局部分 ≥4 且 ≥86；ASCII 词边界截断罚分）→ 确认/防抖（≥62 入候选、2 次确认；≥88 立即提交；回退需单次 ≥84 或 3 次 ≥70；±1 段归并；同段仅更新锚点）→ `scroll_to_block(block, 0.32)`。
- **语音引擎**：延迟导入/加载，`device=cpu, compute_type=int8, cpu_threads=min(4,cpu_count)`；`device="auto"` 在 `ctranslate2.get_cuda_device_count()>0` 时用 CUDA float16；停止跟随/退出时 `unload()` 并 `gc.collect()` 释放内存。
- **鼠标穿透**：`SetWindowLongPtr(GWL_EXSTYLE)` 添加 `WS_EX_TRANSPARENT | WS_EX_LAYERED`（实测 exStyle 0x80028）；仅悬浮窗可见且 `F7` 动作有效时允许，显示/隐藏与退出精简模式时重新校验原生标志。
- **录制隐藏**：`SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE=0x11)`，启动时通过 `GetWindowDisplayAffinity`/系统版本判断是否支持；偏好持久化并在**每次显示时始终写回当前偏好**（开→`0x11`，关→`WDA_NONE` `0x0`，避免悬浮窗隐藏期间关闭后句柄残留 `0x11`）。
- **草稿与稿件管理（v0.7.0）**：`core/draft_store.py::DraftStore`（纯数据）管理 `drafts/index.json`（`{"version":1,"drafts":[{id,name,created_at,updated_at}]}`，按 `updated_at` 倒序）、`drafts/<id>.txt`、`drafts/<id>.marks.json` 与 `drafts/backups/<id>/<YYYYmmdd-HHMMSS-mmm>.txt(.marks.json)`；id 白名单 `[A-Za-z0-9_-]{1,64}` 防止路径穿越；启动时 `migrate(active_draft_id, draft.txt, draft_marks.json)` 把旧版单草稿迁移为“草稿 1”，活动草稿正文以 `drafts/<id>.txt` 为准，`draft.txt`/`draft_marks.json` 在每次 `_save_draft_now()` 时同步镜像。自动备份规则：内容与最新备份相同或距最新备份不足 300s 时跳过，`force=True`（新建/切换/导入/清空/恢复前）必定生成；每草稿最多 30 份，超出删除最旧；备份时间戳取自文件名，便于测试注入时钟。`app/application.py` 的 `new_draft / switch_draft / rename_draft / delete_current_draft / restore_backup / import_recent_file / _rebuild_draft_menu` 负责编排；`ui/main_window.py` 顶部新增 `草稿 ▾` 按钮（`draft_menu_requested` 信号 → 控制器重建 `QMenu#DraftMenu`）；`ui/history_dialog.py::HistoryDialog` 列表 + 预览 + 恢复。`Settings` 新增 `recent_files`（≤10，去重置顶，`recent_file` 镜像首项）与 `active_draft_id`，`push_recent_file()` 维护列表，`CONFIG_VERSION = 4`（v3 的 `recent_file` 自动升级为单元素列表）。
- **应用图标**：`scripts/make_icon.py` 用 Qt 图像 API 读取源 PNG，生成 512px 透明 PNG 与手写 ICO 容器（ICONDIR + 7 个 PNG 压缩条目：16/24/32/48/64/128/256）；打包时 `--icon assets/app_icon.ico` 写入 EXE 资源、`--add-data app_icon.png;assets` 随包分发；`main.py` 的 `_icon_path()` 按 `sys._MEIPASS/assets` → 源码 `assets` → EXE 旁 `assets` 查找并 `app.setWindowIcon(QIcon(...))`（保留 AppUserModelID 设置），任务栏/Alt+Tab 与 EXE 文件图标一致。

---

## 4. 测试

### 4.1 单元测试（192 项）

```powershell
$env:QT_QPA_PLATFORM='offscreen'   # 无显示器/CI 环境；桌面环境可省略
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

| 文件 | 项数 | 覆盖 |
|---|---|---|
| `test_settings.py` | 14 | 默认值、范围钳制、容错序列化、v1→v2 迁移、语音模型/设备/录制隐藏字段、穿透热键、**最近导入文件列表（去重/上限/镜像/旧字段迁移）与 active_draft_id、config_version 4** |
| `test_config_manager.py` | 9 | 原子写、损坏备份恢复、草稿读写与路径覆盖、**草稿标记 `draft_marks.json` 往返与损坏容错** |
| `test_draft_store.py` | 13 | **多草稿存储：旧版 draft.txt 迁移、活动草稿回退、默认命名与排序、保存/标记往返与容错、重命名校验与截断、删除连带清理、自动备份跳过/间隔/强制、备份列表信息与标记往返、备份裁剪、同时间戳不覆盖、损坏索引恢复、非法 id 与索引条目拦截** |
| `test_draft_flow.py` | 6 | **应用层草稿流程：新建/空草稿复用/切换/重命名/删除与最后一个草稿拒绝、不读标记随草稿切换、历史版本恢复且恢复前自动备份、最近导入文件去重置顶与菜单结构、重启恢复活动草稿、旧版 draft.txt 迁移** |
| `test_draft_ui.py` | 3 | **主窗口 `草稿 ▾` 按钮与菜单信号、历史版本对话框列表/预览/恢复选择/空态禁用** |
| `test_document_manager.py` | 13 | 段落规则、编码探测、二进制/超大文件拦截、Markdown 转纯文本、加载记录 |
| `test_markdown_format.py` | 5 | **Markdown 原文高亮解析：纯文本零片段、标题/加粗与 marker 区间、斜体/删除线/行内代码/链接、引用/列表/代码块、嵌套样式与段落偏移** |
| `test_shortcut_parsing.py` | 4 | 键位解析、规范化、校验规则 |
| `test_floating_window.py` | 28 | 段落结构、块格式、字距、悬停工具条、背景 alpha、置顶、语音状态按钮与 toast、录制隐藏偏好、隐藏期间切换录制隐藏后重新显示的原生标志重应用/清除、标记加粗/下划线/自动色渲染、修改字号与切换浅色后标记保留且自动色重算、仅标记变化保持滚动位置、**选字模式拖选后 Ctrl+C 纯文本（无 HTML）与重复点选、隐藏复位、Shift+拖动与双击选词、右键菜单动作文本/禁用态/触发与 API、Ctrl+A/C 及长文滚动位置保持、占用/穿透开启时重置选字模式** |
| `test_scroll_controller.py` | 12 | 位移积分、匀速与调速、速度下限 1、暂停恢复、空格切换、手动平滑、按段定位与 2200px/s 限速 |
| `test_text_editor.py` | 14 | 编辑区联动预览、块格式继承、Ctrl+Z 跳过纯格式步骤、**不读标记：选区/整行预设标记并返回 spans、自动色随背景切换且保留自定义色、B/U 切换与清除、标记修改可撤销重做、`set_plain_text` 恢复标记不产生撤销步骤、跨段选区不含换行符** |
| `test_cue_marks.py` | 5 | **自动强调色随背景亮度解析、spans 序列化往返与相邻合并、损坏/非法条目容错、裸列表解析（重叠不同样式保留）、`normalize_cue_spans` 越界裁剪与合并** |
| `test_cue_toolbar.py` | 3 | **工具条按钮发信号与 NoFocus、颜色菜单各预设/正文色/自定义动作、`set_state` 同步按钮不触发信号与 tooltip** |
| `test_control_panel.py` | 8 | 速度步进与下限、语音状态文案/按钮、穿透与录制隐藏开关、录制隐藏不支持提示 |
| `test_text_matcher.py` | 12 | 归一化、段落定位、局部/锚点/全局搜索、数字边界、短句/噪声、繁简标点 |
| `test_speech_engine.py` | 12 | 默认/非法值、模型查找顺序、设备解析、错误包装、假模型加载/转写/卸载、WAV 解码重采样 |
| `test_speech_controller.py` | 23 | 状态机、加载/采集错误、手动接管与重新同步、VAD、分块触发、限频、确认/防抖/回退、环形缓冲、清理 |
| `test_audio_capture.py` | 8 | 错误枚举、Int16 缩放、混音重采样、Float/Int32/UInt8 转换、奇数样本、空数据、无格式回退 |

最近一次结果：`Ran 192 tests in 33.6s — OK`。

### 4.2 验收脚本（按 T 编号）

| 脚本 | 覆盖项 | 说明 |
|---|---|---|
| `tests/acceptance_gui.py` | T02–T13、T15–T17、T19–T31、X01、X02 | 真实桌面 GUI，Win32 键鼠注入、悬停工具条/× 返回编辑、字距/段距、编辑区联动预览（T21）、速度下限（T22）、**语音跟随全链路（T23，含 SAPI 合成语音注入）**、**鼠标穿透（T24）**、**录制隐藏抓屏对比与隐藏切换回归（T25）**、**阅读位置优化（T26）**、不读提示标记（T27：整行预设、局部自定义色、取消加粗、浅/深背景自动色、草稿标记持久化、清除标记与悬浮窗同步）、**悬浮窗文字选择与复制（T28：选字模式开关与提示、真实拖动选中含 AI 提示词的段落且不移动窗口、Ctrl+C 纯文本无 HTML、右键 FloatMenu 弹出与本段/全文/全选/取消选择、Shift+拖动选字、双击选词、退出与隐藏复位）、**Markdown 原文高亮与复制保留语法（T29：编辑区与悬浮窗高亮、Ctrl+A/C 剪贴板等于 Markdown 原文且无 HTML、右键复制本段保留语法、浅色切换重算）**、**悬浮状态四角拖动缩放（T30：选字模式下左上/右上/左下/右下四角真实拖动均生效、文本完整）**、**草稿与稿件管理（T31：草稿菜单、新建/空草稿复用、切换、重命名、历史版本对话框与恢复、删除自动切换、最近导入文件去重置顶、索引与镜像落盘）**、截图（`tests/artifacts/acceptance/*.png`）、5.2 万字长稿 |
| `tests/acceptance_startup.py` | T01 | 独立进程冷启动计时 3 次、`WM_CLOSE` 正常退出、配置落盘 |
| `tests/acceptance_persist.py` | T14 | 两个独立进程：先改配置（含语音模型 tiny、设备 auto、录制隐藏 true）并退出，再重启逐项核对（**30 项检查**，含配置版本 4、最近导入文件列表、活动草稿 ID 与草稿可读、drafts 索引生成） |
| `tests/acceptance_exe.py` | T18 | 打包后的 EXE 独立启动、全局热键、**EXE 内语音模型加载与麦克风启动**、退出码、隔离 APPDATA 落盘 |
| `tests/stability_run.py` | 稳定性 | 10 分钟：空闲 3 分钟 + 连续自动滚动 7 分钟，采样内存/句柄/GDI/USER/CPU |

结果 JSON 均在 `tests/artifacts/acceptance/`，汇总解读见 [`docs/功能测试报告.md`](docs/功能测试报告.md)。

### 4.3 鸿蒙版验收（H01–H19）

DevEco Studio 26.0 自带模拟器 `Mate 90 Pro`（HarmonyOS 7.0.0(26.0.1)，1280×2832）安装自签 HAP，`hdc` + `uitest` 驱动，20 张截图（19 个验收项，其中 H06 含 t1/t2 两张）存于 `tests/artifacts/harmony/`：首屏渲染、输入、多段解析（5 段 · 248 字）、重启草稿恢复、进入提词（沉浸全屏 + 工具条 + 首段 26% 位置 + 挖孔避让）、自动滚动、工具条显隐、设置面板、字号即时生效、回到顶部、返回编辑页与系统栏恢复、状态栏白字、文件选择器导入 TXT（3 段 · 73 字）、浅色主题编辑/提词、清空确认与清空结果。逐项说明见 [`harmony/README.md`](harmony/README.md) §5 与 [`docs/功能测试报告.md`](docs/功能测试报告.md) 第 9 节。

---

## 5. 打包 EXE

```powershell
.\.venv\Scripts\python.exe scripts\build_exe.py
```

- 方式：PyInstaller `--onedir --windowed --noconfirm --clean`；显式排除未使用的 Qt 模块（WebEngine/Qml/Quick/MultimediaWidgets/Sql/Svg/Charts 等）与 `onnxruntime`。
- 图标：`--icon assets/app_icon.ico`（EXE/资源管理器/快捷方式图标）+ `--add-data "assets/app_icon.png;assets"`（运行时 `QApplication.setWindowIcon`）；图标由 `scripts/make_icon.py` 从 `assets/app_icon_src.png` 生成（7 个尺寸；更换源图后重跑该脚本再打包即可）。
- 语音依赖收集：`--collect-binaries ctranslate2`、`--collect-data faster_whisper/zhconv/huggingface_hub`、隐藏导入 `faster_whisper`、`ctranslate2`、`tokenizers`、`av`、`zhconv`、`PySide6.QtNetwork`（QtMultimedia 运行时必需）、`rapidfuzz.fuzz/process`。
- 产物：`dist\FloatingTeleprompter\FloatingTeleprompter.exe`（约 8.62MB）+ `_internal\`（含 `assets/app_icon.png`）+ `models\tiny`（75MB）/ `models\base`（142MB），目录合计约 **561.8MB**（353 个文件）。
- 分发：复制整个 `dist\FloatingTeleprompter\` 目录（不可只复制 exe）。
- 踩坑记录：`PySide6.QtNetwork` 不能排除（否则 EXE 启动语音时报 `libshiboken: could not import module 'PySide6.QtNetwork'`）；`distutils` 不能列入排除（PyInstaller hook 冲突）；`av` 19.x 下用 `av` 解码 WAV 不可靠，改用标准库 `wave` 解码。

---

## 6. 配置项一览

`%APPDATA%\FloatingTeleprompter\settings.json`（全部字段经 `Settings.normalized()` 钳制，非法值回退默认）：

| 字段 | 含义 | 默认 / 范围 |
|---|---|---|
| `font_family` | 阅读字体族 | `Microsoft YaHei` |
| `font_size` | 字号（px） | `24` / 16–48 |
| `line_spacing` | 行距倍数 | `1.6` / 1.2–2.5 |
| `paragraph_spacing` | 段距（倍逻辑行高） | `0.6` / 0.0–2.0（步进 0.1；v1 整数档 ×0.6 迁移） |
| `letter_spacing` | 字间距（px） | `0.0` / -2.0–10.0（步进 0.5） |
| `bg_opacity` | 背景不透明度 | `0.85` / 0.20–1.00 |
| `bg_color` / `text_color` | 背景色 / 文字色 | `#1F1F1F` / `#FFFFFF` |
| `float_x, float_y` | 悬浮窗位置 | `null`（首次右上角默认） |
| `float_width, float_height` | 悬浮窗尺寸 | `640×440` / 最小 280×160，最大 6000×4000 |
| `always_on_top` | 始终置顶 | `true` |
| `recent_file` | 最近导入文件（兼容字段，等于 `recent_files[0]`） | `""` |
| `recent_files` | 最近导入文件列表（最新在前，去重，最多 10 条；v3 的 `recent_file` 自动迁移） | `[]` |
| `active_draft_id` | 当前活动草稿 id（对应 `drafts/index.json`） | `""` |
| `scroll_mode` | `manual` / `auto` | `manual` |
| `auto_scroll_speed` | 自动滚动速度（px/s） | `40` / 1–200（1–10 步进 1，10 以上步进 5） |
| `speech_model` | 语音识别模型 | `base` / tiny、base、small、medium |
| `speech_device` | 语音推理设备 | `cpu` / cpu、auto（有 CUDA 用 GPU） |
| `exclude_from_capture` | 录制隐藏偏好 | `false` |
| `hotkeys` | 6 个动作键位 | F8 / F9 / F10 / F7 / Ctrl+Up / Ctrl+Down |
| `config_version` | 配置版本 | `4`（自动兼容 v1/v2/v3） |

---

## 7. 语音跟随与录制辅助说明

- **语音跟随默认关闭**：不开启时不会导入/加载任何模型、不会打开麦克风，空闲 CPU 与内存保持与前一阶段一致；开启后先显示“加载中…”，模型加载完成才开始采集与识别。
- **离线模型**：EXE 随包附带 `tiny` 与 `base`；选择 `small` / `medium` 且本地不存在时会在开启语音时尝试下载到 `%APPDATA%\FloatingTeleprompter\models`（需网络）。
- **准确率预期**：语音识别用于“定位段落”而非逐字准确；文本对齐支持同音错字、口语增删、数字/英文混读（如 Codex、独立验收被识别为近似音仍可匹配到正确段落），确认/防抖规则会过滤单次偶发误识别。
- **鼠标穿透**：仅对悬浮窗生效，按 `F7` 开启后鼠标点击会落到下方窗口（例如浏览器/PPT），再次按 `F7`（全局热键）解除；开启期间悬浮工具条隐藏。
- **录制隐藏**：需要 Windows 10 2004（build 19041）及以上；开启后悬浮窗在 OBS“显示器捕获/窗口捕获”与普通截图中被排除，不影响本机显示。T25 抓屏差异 95.76% → 0.00% → 95.73%；**OBS Studio 33.0.3 实机对照**（隔离实例 + WebSocket 5.7.6，详见 `tests/artifacts/acceptance/OBS33_compat.json` 与测试报告第 7 节）：开启后显示器采集差异 97.69%→0.00%、窗口采集（WGC）由正常变为全黑，关闭后恢复。
- **OBS 33 实测坑点**：①“窗口采集”抓半透明悬浮窗必须用 **WGC（新版捕获）**，自动/BitBlt 会黑屏；②“显示器采集”必须选**实际显示器**（新建默认 `DUMMY` 全黑）；③“录制隐藏”对显示器采集与窗口采集（WGC）两条路径都生效；④在悬浮窗隐藏期间切换“录制隐藏”后重新显示会按最新偏好写回亲和性（本轮已修复隐藏时关闭不生效的缺陷）。
- **已知边界**：OBS 33 隔离实例中 `StartRecord` 因 ffmpeg mux 环境问题未能产出 MP4 成片，采集画面级排除已实测，建议在个人 OBS 实例录 10 秒最终确认；其他 OBS 版本/捕获方式可能不同；多显示器异构 DPI 未专门适配。

---

## 8. 不读提示标记说明（v0.4.0）

- **用途**：直播时间线、运营口播提示、场控备注等“看得见但不需要念”的文字，可在编辑区选中后设为不读提示样式；文字内容不变，语音跟随时仍作为普通稿件文本参与匹配。
- **操作**：编辑区上方“不读提示”工具条——
  - **标记不读**：给选中文字（无选区时为光标所在整行）叠加“加粗 + 自动强调色 + 下划线”预设；
  - **B / U**：分别切换选区加粗、下划线（可只加粗或只加下划线，颜色沿用正文色）；
  - **颜色 ▾**：自动强调色（随背景适配）、珊瑚红 `#FF6B6B`、天蓝 `#5CC8FF`、薄荷绿 `#5EE0A0`、亮紫 `#C792EA`、正文文字色、自定义取色；
  - **清除标记**：移除选中文字的全部不读样式。
- **自动强调色**：深色背景（默认 `#1F1F1F`）用暖琥珀 `#FFC66D`，浅色背景（如 `#F4F1EA`）用深琥珀 `#B45309`；切换主题/背景后自动重算，自定义颜色保持不变。
- **撤销与持久化**：标记修改、切换、清除都算一次可撤销步骤（Ctrl+Z / Ctrl+Y）；草稿标记保存在 `%APPDATA%\FloatingTeleprompter\draft_marks.json`，重启恢复；`draft.txt` 仍为纯文本。导入新文件或清空文本时清除标记。
- **边界**：标记是字符级样式，段落结构、字数统计、语音匹配与搜索不受影响；标记以段内字符偏移存储，歌词式的跨段选区按段裁剪、不包含换行符；在已标记文字中继续输入或删除会导致标记按 Qt 字符格式继承/收缩，属于编辑器常规行为。

---

## 9. 悬浮窗文字选择与复制（v0.5.0，含给 AI 使用的提示词）

- **用途**：进入提词（精简模式）后，悬浮窗里常夹带“给 AI 使用的提示词”“发给助手的指令”等文字；v0.5.0 起可直接在悬浮窗内选中并复制，无需返回编辑区。
- **三种选字方式**：
  1. **选字模式**：鼠标移入悬浮窗，点右上角悬停工具条 **`选`**（勾选后高亮）；此时在文字上按住左键拖动即选字，**不会移动窗口**；再点一次 `选` 恢复左键拖动窗口（光标形状随模式/按住 Shift 变为工字光标）。
  2. **Shift 临时选字**：任何模式下按住 `Shift` 再用左键拖动或点击均可选字（光标变为工字光标），松开 `Shift` 即恢复拖动。
  3. **双击选词**：任意模式下双击文字选中该位置的词。
- **复制与全选**：`Ctrl+C` 复制选区（剪贴板为纯文本，不含 HTML/样式）；`Ctrl+A` 全选全文。
- **右键菜单**（`FloatMenu`）：`复制选中文字（N 字）`（无选区禁用）、`复制当前段落`、`复制全文（N 字）`、`全选文字（Ctrl+A）`、`取消选择`（无选区禁用）；无选区时右键不会覆盖剪贴板。
- **反馈与保护**：复制成功 toast 显示“已复制 N 字（本段/全文）”；选字开始时自动暂停匀速滚动，选区变化不移动窗口、不改变滚动位置（`_set_text_cursor_keep_scroll` 记录并恢复滚动条值）；隐藏悬浮窗（F10）、退出精简模式（Esc/×）、开启鼠标穿透（F7）时自动关闭选字模式并清空选区；选字模式不持久化，重新进入提词需重新点 `选`；隐藏闪烁插入光标（`setCursorWidth(0)`），仅显示选区高亮（深底 `#2A6A55` / 浅底由 palette 适配，文字 `#FFFFFF`）。
- **不复用 `QTextInteractionFlags` 的原因**：只读 `QTextEdit` 在 `NoTextInteraction` 下鼠标选字/双击/Ctrl+C/Ctrl+A 全部无效；切到 `TextSelectableByMouse` 后鼠标有效但 Ctrl+C/A 仍被自定义 `keyPressEvent` 吞掉，且会与左键拖动窗口冲突。因此采用自管状态机：`select_mode` + `_sel_dragging/_sel_anchor`，鼠标事件优先判选字、键盘 `Ctrl+C/A` 在 `handle_key_event` 中先于热键分发；`QTextCursor.selectedText()` 的 `\u2029/\u2028` 还原为 `\n` 后写入剪贴板。

---

## 10. Markdown 原文高亮与四角缩放（v0.6.0）

- **Markdown 原文高亮（保留语法、复制不丢格式）**：粘贴或导入含 Markdown 的文本时，不剥离 `#`、`**`、反引号等符号，而是在原字符上叠加显示样式——标题按 1–6 级放大加粗并配强调色、加粗、斜体、删除线、行内代码等宽 `Consolas`、引用/链接强调色、语法符号淡化；编辑区与悬浮窗同口径显示，浅/深配色切换自动重算强调色与符号淡化色。
- **复制口径**：`Ctrl+A` / `Ctrl+C`、右键复制选中/本段/全文，剪贴板均为**纯文本（无 HTML）**，且内容与拷贝进来的 Markdown 原文完全一致（含语法符号），可直接粘贴回 AI 对话框；草稿 `draft.txt`、字数/段落统计与语音匹配口径不变；不读提示标记优先级高于 Markdown 样式。
- **四角缩放**：悬浮状态可拖动**四个角**（12px 热区）或四条边（7px 热区）调整尺寸，最小 280×160；**即使开启 `选` 选字模式或按住 `Shift`，四角拖动仍优先缩放窗口**，光标显示对角缩放箭头，双击选词也避开角部；仅正文区域的左键拖动用于选字/移动窗口。
- **实现要点**：`core/markdown_format.py` 输出 `MarkdownSpan`（纯数据），`app/theme.py::markdown_char_format` 统一构造字符格式；悬浮窗 `_apply_style()` 与编辑区 `apply_settings()` 先重置基础格式 → 叠加 Markdown → 叠加不读提示标记；`FloatingWindow._edges_at` 区分四角 12px 与四边 7px，`_is_corner_edges` 在 `begin_text_selection` 与 `mouseDoubleClickEvent` 中放行角部缩放。

---

## 11. 草稿与稿件管理（v0.7.0）

- **入口**：主窗口顶部操作栏新增 **`草稿 ▾`** 按钮（位于“导入 TXT”左侧），点击弹出草稿菜单：
  - 顶部灰显“当前草稿：名称”；
  - **新建草稿**：保存并备份当前草稿后新建空白草稿（默认命名“草稿 N”，取最小空缺编号）；当前草稿为空时直接提示复用，不堆积空草稿；
  - **重命名当前草稿…**：输入新名称（≤40 字，空白名拒绝）；
  - **删除当前草稿…**：确认后删除正文、标记与全部历史版本，自动切换到最近更新的剩余草稿；仅剩 1 个草稿时菜单项禁用并提示“至少保留一个草稿”；
  - **切换草稿** 子菜单：列出全部草稿（当前草稿打勾），点击切换；切换前自动备份并保存当前草稿，编辑区/悬浮窗/草稿镜像同步替换，滚动回到顶部；
  - **历史版本…**：打开历史版本对话框（时间 · 字数 · 首行预览；选中即显示正文预览；点“恢复此版本”确认后替换当前草稿，恢复前当前内容自动备份，可再次从历史版本找回）；
  - **最近导入文件** 子菜单：最近 10 个导入过的 TXT/Markdown 文件（去重置顶），点击直接重新导入（导入前同样自动备份当前草稿）。
- **自动备份策略**：内容修改后每 **5 分钟**最多自动备份 1 份（内容未变化不备份）；**新建 / 切换 / 导入 / 清空 / 恢复**前强制备份 1 份；每个草稿最多保留 **30 份**，超出后自动删除最旧的。
- **存储位置**：`%APPDATA%\FloatingTeleprompter\drafts\`——`index.json`（索引：id / 名称 / 创建时间 / 更新时间）、`<id>.txt`（正文）、`<id>.marks.json`（不读提示标记）、`backups/<id>/<时间戳>.txt(.marks.json)`（历史版本）。`draft.txt` 与 `draft_marks.json` 继续保留，作为当前活动草稿的镜像（兼容旧版本与既有文档/测试）。
- **从 v0.6.0 升级**：首次启动自动把原有 `draft.txt` / `draft_marks.json` 迁移为“草稿 1”，不丢草稿与标记；配置 `config_version` 自动升为 4，`recent_file` 自动升级为 `recent_files` 列表。
- **边界**：草稿切换/删除仅在主窗口菜单操作（进入提词后主窗口隐藏，不受影响）；不读提示标记随草稿各自保存；最近导入文件只记录路径，原文件被移动/删除时重新导入会提示失败且不改动当前文本；历史版本为整篇快照，不做逐行差异对比。

---

## 12. 鸿蒙版（HarmonyOS NEXT，v1.1.6）

鸿蒙版是桌面版的配套原生应用，源码位于 [`harmony/`](harmony/README.md)，包名 `com.ghz98315.teleprompter`，版本 `1.1.6`（versionCode `1010600`），`compatibleSdkVersion / targetSdkVersion = 5.0.0(12)`。

- **v1 范围（核心提词闭环）**：
  - 编辑页：粘贴/输入逐字稿、`导入`（`DocumentViewPicker`，TXT/MD，上限 5MB，BOM→UTF-8→GB18030 自动解码）、`清空`（确认框）、`设置`、`开始提词 ▶`；状态行 `N 段 · M 字`（段落 = 非空行，字数 = 非空白字符，与桌面版同口径）。
  - 提词页：沉浸式全屏（隐藏系统栏、透明窗口底、常亮）；首段起始于视口约 26%；`List` 排版 `fontSize / lineHeight=字号×行距 / letterSpacing / marginBottom=字号×段距`；顶部渐变遮罩 + 挖孔/系统栏避让（`getWindowAvoidArea`）。
  - 工具条：`←` 返回编辑 · `▶/⏸` 自动滚动 · `− 速度 +` · `↻` 回顶 · `Aa` 设置浮层 · `⛶/▢` 悬浮切换。
  - **悬浮提词（v1.1.x，真机验收通过）**：手机端走**系统多任务小窗**（多任务界面把提词器卡片拖入小窗）；小窗内**顶部全宽拖动条**移动窗口、**双指捏合缩放字号**（12–64）、**单击正文切换工具条**、系统标题栏原生拖动/关闭；悬浮态背景半透明、布局按窗口尺寸自适应。桌面/平板自由多窗设备另有应用侧 `⛶` 入口（`recover→resize→moveWindowTo`，尺寸位置持久化，`▢` 回全屏）；不支持场景按设计 Toast 降级。平台约束与真机实测结论详见 [`harmony/README.md`](harmony/README.md) §2。
  - 设置浮层：字号 16–48（默认 24）、行距 1.2–2.5（1.6）、段距 0–2.0（0.6）、字距 -2–10（0）、速度 1–200（40，1–10 步进 1，>10 步进 5）、背景不透明度 20%–100%（85%）、深色 `#1F1F1F/#FFFFFF` 与浅色 `#F4F1EA/#1A1A1A`。
  - 自动滚动：16ms 定时器 `scrollBy(0, speed×dt/1000)`，`dt` 上限 200ms；手指触摸时暂停推进；滚动到底自动停止并提示「已到末尾」。
  - 持久化：`@ohos.data.preferences`（`teleprompter_settings`）保存草稿与 7 项设置，600ms 防抖 + 退出立即 `flush`；重启恢复。
- **与桌面版的关键差异**：HarmonyOS NEXT 第三方应用**无法申请全局悬浮窗权限**（`SYSTEM_FLOAT_WINDOW` 为系统级），因此鸿蒙版是**应用内沉浸式提词**，并声明 `supportWindowMode: ["fullscreen","split","floating"]` 以支持**系统多任务小窗**；当窗口面积小于屏幕 92%（`windowSizeChange` 判定）时提词背景按背景不透明度半透明，全屏时不透明。
- **构建与安装**：`python harmony\scripts\build_hap.py --sign` 一键生成自签 HAP（hvigor 要求工程路径为 ASCII，脚本自动同步到 `%TEMP%\tp_harmony_build` 构建）；模拟器 `hdc install` + `aa start -a EntryAbility -b com.ghz98315.teleprompter`；真机用 DevEco Studio 自动签名后 Run。详见 [`harmony/README.md`](harmony/README.md)。
- **v1 不含**：语音跟随、录制辅助、不读提示标记、Markdown 高亮、选字复制、多草稿/历史版本、最近导入文件；后续路线见 `harmony/README.md` §6。

---

## 13. 开源与许可

- **许可证**：MIT License（见 [`LICENSE`](LICENSE)），Copyright (c) 2026 ghz98315。可自由使用、修改、分发与商用，请保留版权与许可声明。
- **作者**：ghz98315（GitHub：<https://github.com/ghz98315>）。本项目由 WorkBuddy 辅助开发。
- **仓库**：<https://github.com/ghz98315/floating-teleprompter>（公开仓库，`main` 分支）。
- **发布页**：<https://github.com/ghz98315/floating-teleprompter/releases/tag/v0.9.0>（附件：鸿蒙版未签名 HAP；标签源码包已独立验证 192 项单测 OK 且可编译出同尺寸 HAP）。
- **未入库内容**（见 `.gitignore`）：
  - 模型权重 `models/*/model.bin`（约 216MB）——用 `python scripts\fetch_models.py` 下载，或运行 `dist/FloatingTeleprompter` 自带模型；
  - 构建产物 `dist/`、`build/`、`harmony/dist/`、`harmony/entry/build/`、`harmony/.hvigor/`；
  - 签名材料 `harmony/.sign*/`（密钥、证书、profile 均不入库）；
  - Python 虚拟环境 `.venv/`、测试临时目录 `tests/.tmp/`、工作笔记 `.workbuddy/` 与 `*.miora`。
- **首次克隆后的最短路径**：
  ```powershell
  git clone https://github.com/ghz98315/floating-teleprompter.git
  cd floating-teleprompter
  py -3.12 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt -r requirements-dev.txt
  python scripts\fetch_models.py        # 或只跑基础提词功能，不下载模型
  .\.venv\Scripts\python.exe main.py
  ```
- **隐私**：桌面版与鸿蒙版均不收集、不上传任何稿件或使用数据；桌面版语音跟随全部本地离线运行，鸿蒙版无任何网络权限申请（未申请 `ohos.permission.INTERNET`）。
