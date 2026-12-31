# 更新日志（CHANGELOG）

本项目遵循语义化版本号；当前版本为 **v0.9.0**（桌面版 v0.7.0 功能不变 + 鸿蒙版 v1.1.6 悬浮提词真机验收闭环）。

## [0.9.0] - 2026-12-31

### 新增：鸿蒙版 v1.1.0（悬浮提词 · 可拖动可缩放）

- 真机实测确认应用可正常安装运行（CRS-AL00，HarmonyOS 7.0.0.130，DevEco 自动签名，华为调试 Profile 绑定 `com.ghz98315.teleprompter` 与设备 UDID）后，按用户反馈补齐悬浮能力：**提词页不再只是全屏，支持缩放**。
- 提词页工具条新增 `⛶ / ▢` 悬浮切换：
  - 进入悬浮：`window.Window.recover()` 把主窗口从全屏/最大化态切为悬浮窗态 → `resize()` 到记忆尺寸（默认屏宽 62% × 屏高 38%，钳制在 30%–92% 屏宽 / 22%–92% 屏高）→ `moveWindowTo()` 定位（默认右下角，避让挖孔）；
  - 悬浮态交互：**工具条整体拖动移动窗口**（`PanGesture` → `moveWindowTo`，钳制在屏幕范围内）、**右下角 `⤡` 手柄拖动缩放窗口**（`PanGesture` → `resize`，拖动结束读取实际 rect 持久化）；
  - 窗口尺寸与位置持久化（`preferences` 键 `float_w/h/x/y`），再次进入悬浮恢复上次形态；
  - `▢` 或退出提词时 `maximize()` 回全屏（失败兜底 `resize` 回屏幕尺寸）；
  - 悬浮态背景按「背景不透明度」半透明（沿用 `isFloating` 面积判定）；提词布局（首段 26%、尾部空白、顶部渐变高度、工具条顶距）全部改为按**窗口实际尺寸**自适应，小窗内设置面板可滚动。
- 平台约束与降级：全屏态直接 `resize` 报 `1300002`，必须先 `recover()`；模拟器不支持应用浮窗态（`recover` 无效果），应用降级为 Toast 提示且不崩溃；真机 HarmonyOS NEXT 支持自由窗口。
- 版本：`AppScope/app.json5` `versionName 1.1.0` / `versionCode 1010000`。
- 测试：模拟器回归 R1（`⛶` 按钮存在、点击按预期降级、退出提词正常、草稿持久化）；真机悬浮链路（recover/缩放/拖动/半透明）待真机连接后验收。
- 构建链路升级：真机签名 HAP 可完全命令行构建——DevEco 自动签名材料（`~/.ohos/config/default_tp_harmony_real_*.p7b` 等）生成后，hvigor 会读取工程内 `.sign/sign-config.json5`（优先于 `build-profile.json5`），在英文路径副本上 `hvigorw assembleHap` 即产出真机可装签名包（`harmony/dist/teleprompter-harmony-1.1.0-debug-device-signed.hap`，573,599 字节），无需每次打开 IDE。

### 迭代：鸿蒙版 v1.1.1 → v1.1.6（真机验收驱动的悬浮链路完善）

真机（CRS-AL00，HarmonyOS 7.0.0.130）逐轮实测后收敛出悬浮提词的最终形态：

- **v1.1.1（闪控窗通道与权限）**：实现 API 26 闪控窗（`floatView`）悬浮页 `pages/PrompterFloat.ets`；实测 `ohos.permission.FLOAT_VIEW` 属 system_basic 受限开放权限，普通调试 Profile 无 ACL 时安装被拒（`9568289`），遂移除权限声明（代码路径保留，待 AGC 申请 ACL 后启用）。
- **v1.1.2 → v1.1.3（手势与卡死修复）**：浮窗态新增全内容手势层（单指拖动移动窗口、双指捏合缩放、单击切换工具条）；真机定位「第二次操作卡死」根因为 `GestureGroup(Parallel)` 中单指 Pan 收到双指后识别器卡死（hilog `Pan not READY, ST:DETECTING`）——把 Pan 与 Pinch 拆到不同节点、`resize` 节流 100ms、浮窗判定加滞回，卡死消除。
- **v1.1.4（顺应系统托管）**：实测系统小窗内应用侧 `resize` 连续调用会被系统回弹并破坏输入路由（整窗假死），`moveWindowTo` 亦可能被忽略——小窗态应用不再碰窗口几何，**捏合改为字号级缩放**（12–64，永不卡死），`⤡` 手柄仅在应用自建浮窗（PC/2-in-1）显示。
- **v1.1.5（全宽拖动条）**：工具条按钮抽为 `@Builder`，浮窗态外包全宽拖动条——从窗口顶边到工具条底部整块区域均可拖动移动窗口（回应「整个标题栏都能拖动」）。
- **v1.1.6（设置滑块修复）**：设置面板 `SliderRow` 由 @Builder 按值传参改为 `@Component + @Prop` 自定义组件，修复拖动滑块时数值不联动；模拟器自动化回归验证字号 34→41 实时刷新。
- 终版：`versionName 1.1.6` / `versionCode 1010600`；`Index.ets` 约 1,520 行 + `PrompterFloat.ets` 约 480 行；真机验收清单见 `harmony/README.md` §5。

## [0.8.0] - 2026-12-31

### 新增：鸿蒙版（HarmonyOS NEXT 原生 HAP，v1.0.0）

- 新建 `harmony/` Stage 模型工程（ArkTS / ArkUI）：包名 `com.ghz98315.teleprompter`，`versionName 1.0.0`、`versionCode 1000000`，`compatibleSdkVersion / targetSdkVersion = 5.0.0(12)`，设备类型 phone / tablet。
- **核心提词闭环**（v1 范围，经用户确认只做核心提词）：
  - 编辑页：稿文输入/粘贴、`导入`（`DocumentViewPicker` 选 TXT/Markdown，上限 5MB，BOM→UTF-8→GB18030 回退解码，空行折叠）、`清空`（确认对话框）、`设置`、`开始提词 ▶`；状态 `N 段 · M 字`（段落 = 非空行、字数 = 非空白字符，与桌面版口径一致）。
  - 提词页：沉浸式全屏（`setWindowLayoutFullScreen` + `setWindowSystemBarEnable([])` + 透明窗口底 + `setWindowKeepScreenOn(true)`）；首段位于视口约 26%；`List` + `ListScroller` 排版字号/行距/段距/字距；顶部渐变遮罩与挖孔避让（`getWindowAvoidArea(TYPE_CUTOUT/TYPE_SYSTEM)`）；工具条 `← / ▶⏸ / − 速度 + / ↻ / Aa`。
  - 设置浮层：字号 16–48（默认 24）、行距 1.2–2.5（1.6）、段距 0–2.0（0.6）、字距 -2–10（0）、速度 1–200（40；1–10 步进 1，>10 步进 5）、背景不透明度 20%–100%（85%）、深色 `#1F1F1F/#FFFFFF` 与浅色 `#F4F1EA/#1A1A1A`。
  - 自动滚动：16ms 定时器按真实时间积分 `scrollBy(0, speed×dt/1000)`（`dt` 上限 200ms）；手指触摸时暂停推进；滚动到底自动停止并 toast「已到末尾」；`↻` 回到顶部。
  - 持久化：`@ohos.data.preferences`（`teleprompter_settings`）保存草稿与设置，600ms 防抖写入，退出（`onBackPress` / `aboutToDisappear`）立即 `flush`；重启恢复草稿与设置。
  - 返回键分级处理：设置打开 → 关设置；提词中 → 退出提词回编辑页；编辑页 → 落盘后交还系统。
- **窗口能力说明**：HarmonyOS NEXT 第三方应用无法申请全局悬浮窗权限（`SYSTEM_FLOAT_WINDOW` 属系统级），鸿蒙版采用「应用内沉浸全屏提词 + 声明 `supportWindowMode: ["fullscreen","split","floating"]` 支持系统多任务小窗」；`windowSizeChange` 判断窗口面积 < 屏幕 92% 为小窗，小窗模式提词背景按背景不透明度半透明（`#AARRGGBB` 合成），全屏固定不透明。
- **工程脚本**：
  - `harmony/scripts/build_hap.py`：命令行一键编译（`--sign` 追加本地自签、`--release`、`--build-dir`）；自动定位 DevEco Studio（`DEVECO_HOME` 或常见安装路径）；因 hvigor 要求工程路径仅含 ASCII（否则 `00306003 Invalid project path`），仓库路径含中文时自动同步到 `%TEMP%\tp_harmony_build` 构建；产物复制到 `harmony/dist/teleprompter-harmony-1.0.0-{debug|release}[-local-signed].hap`。`--sign` 用 SDK 自带 `hap-sign-tool.jar` 现场生成三级证书链（root CA → sub CA → app）与调试 profile（`developer-id` 占位 `"0"`、`bundle-name com.ghz98315.teleprompter`）并签名，**仅用于模拟器/本地测试**，证书与产物均不入库。
  - `harmony/scripts/make_icons.py`：由 `assets/app_icon.png` 生成鸿蒙分层图标（深蓝渐变底 + 72% 居中前景）与 `startIcon.png`。
  - `harmony/build.bat`：命令行直接调 hvigorw 编译未签名 HAP。
  - `harmony/README.md`：鸿蒙版功能范围、构建/自签/安装步骤、验收记录与后续路线。
- **v1 不含**：语音跟随、录制辅助（鼠标穿透/录制隐藏）、不读提示标记、Markdown 原文高亮、悬浮窗选字复制、多草稿与历史版本、最近导入文件、全局快捷键（列于 `harmony/README.md` §6 后续路线）。

### 新增：开源发布准备

- 新增 `LICENSE`：MIT License，Copyright (c) 2026 ghz98315。
- 重写 `.gitignore`：忽略 `.venv/`、`__pycache__/`、`build/`、`dist/`、`harmony/dist/`、`harmony/entry/build/`、`harmony/.hvigor/`、`harmony/.sign*/`、`harmony/node_modules|oh_modules/`、`models/*/model.bin`、`tests/.tmp/`、`*.miora`、`.workbuddy/`、`*.log` 等。
- 新增 `scripts/fetch_models.py`：用 `huggingface_hub.hf_hub_download` 从 `Systran/faster-whisper-{tiny,base,small,medium}` 下载 `config.json / model.bin / tokenizer.json / vocabulary.txt` 到 `models/<name>/`，支持 `HF_ENDPOINT` 镜像。
- 敏感信息清理：`build_hap.py` 中 profile 的 `developer-id` 改为占位 `"0"`（原为本机调试 ID）；全仓库扫描无密钥/证书/个人绝对路径入库项。
- 文档同步：`README.md` 新增 §12 鸿蒙版、§13 开源与许可，更新头部版本、§1 功能清单、§2.3 鸿蒙版、§3 目录结构、§4.3 鸿蒙验收；`harmony/README.md` 新建；`docs/使用说明.md`、`docs/功能测试报告.md`、`docs/项目交接文档.md`、本文件同步。

### 测试与验收（鸿蒙版，DevEco 模拟器）

- 环境：DevEco Studio 26.0（SDK HarmonyOS 26.0.1 / API 26）、模拟器 `Mate 90 Pro`（HarmonyOS 7.0.0(26.0.1)，1280×2832，density 3.5，`127.0.0.1:5555`）。
- 构建产物：`teleprompter-harmony-1.0.0-debug-unsigned.hap`（500,676 字节）、`teleprompter-harmony-1.0.0-debug-local-signed.hap`（536,348 字节）。
- 模拟器实测 **19 项**（截图存 `tests/artifacts/harmony/H01–H19_*.png`）：首屏渲染、文本输入、多段解析（5 段 · 248 字）、杀进程重启草稿恢复、进入提词（沉浸全屏 + 工具条 + 首段约 26% + 挖孔避让）、自动滚动（按钮 `▶→⏸`、两次采样位置上移）、工具条显隐、设置面板（字号 24 / 行距 1.6 / 段距 0.6 / 字距 0 / 速度 40 / 不透明度 85 / 深色）、调字号即时生效（24→34）、`↻` 回顶、滚动到底自动停止、`←` 返回编辑页且系统状态栏/导航栏恢复、状态栏白字深底 `#121419`、文件选择器导入 TXT（3 段 · 73 字）、浅色主题编辑页与提词页、清空确认对话框、清空后 `0 段 · 0 字`。
- 未自动化项：系统多任务小窗手势（逻辑已实现，`floating` 已声明）、真机安装（需 DevEco 自动签名）、平板/折叠屏专项。
- 桌面版回归：本轮未改动桌面端源码（仍为 v0.7.0，单元测试 192 项 OK、GUI 验收 30 项 PASS 结果沿用上轮）。

## [0.7.0] - 2026-12-31

### 新增：草稿与稿件管理（多草稿 / 历史版本 / 最近导入文件）

- **多草稿**：新增 `core/draft_store.py`（纯数据、不依赖 Qt）——`DraftStore` 管理 `%APPDATA%\FloatingTeleprompter\drafts\` 下的 `index.json`、`<id>.txt`、`<id>.marks.json` 与 `backups/<id>/<时间戳>.txt(.marks.json)`；id 白名单 `[A-Za-z0-9_-]{1,64}` 防路径穿越；原子写；索引损坏自动备份为 `index.json.corrupt-<时间戳>` 后重建。首次启动把旧版 `draft.txt`/`draft_marks.json` 自动迁移为“草稿 1”，不丢正文与不读提示标记；`draft.txt`/`draft_marks.json` 继续作为当前活动草稿的镜像同步写入（兼容旧版本与既有验收脚本）。
- **主窗口 `草稿 ▾` 菜单**（`ui/main_window.py` 顶部新增按钮，`QMenu#DraftMenu`）：当前草稿名（灰显）、**新建草稿**（当前草稿为空时复用，不堆积空草稿）、**重命名当前草稿…**（≤40 字）、**删除当前草稿…**（仅剩 1 个时禁用，删除后自动切换到最近更新的剩余草稿）、**切换草稿** 子菜单（当前草稿打勾）、**历史版本…**、**最近导入文件** 子菜单（点击重新导入）。
- **历史版本**：新增 `ui/history_dialog.py::HistoryDialog`（时间 · 字数 · 首行预览 + 正文预览 + “恢复此版本”）；自动备份策略：内容变化且距最新备份 ≥5 分钟时自动生成 1 份，**新建 / 切换 / 导入 / 清空 / 恢复前强制备份**；每个草稿最多保留 30 份，超出删除最旧；恢复前先把当前内容强制备份，可再次找回。
- **最近导入文件列表**：`Settings` 新增 `recent_files`（最多 10 条、去重置顶、`recent_file` 保持为首项镜像）与 `active_draft_id`；`push_recent_file()` 维护列表；`CONFIG_VERSION` 3→4（v3 的 `recent_file` 自动升级为单元素列表）。导入统一走 `_import_path()`（导入前自动备份当前草稿），`_import_file` 与 `import_recent_file` 共用。
- **清空文本**提示更新：清空前内容可在“草稿 ▾ → 历史版本”中找回（清空/导入前强制备份）。
- **版本**：`app/settings.py` `VERSION = "0.7.0"`，`CONFIG_VERSION = 4`。

### 测试与验收

- 单元测试 **192 项 OK**（新增 25 项）：`tests/test_draft_store.py` 13 项（迁移、命名与排序、保存/标记往返、重命名、删除、自动备份跳过/间隔/强制、备份列表与标记往返、裁剪、同时间戳不覆盖、损坏索引、非法 id 拦截）；`tests/test_draft_flow.py` 6 项（应用层新建/切换/重命名/删除/最后一个草稿拒绝、标记随草稿切换、历史版本恢复且恢复前自动备份、最近导入文件与菜单结构、重启恢复活动草稿、旧版 draft.txt 迁移）；`tests/test_draft_ui.py` 3 项（`草稿 ▾` 按钮与菜单信号、历史版本对话框列表/预览/恢复/空态）；`tests/test_settings.py` 11→14 项（最近文件列表去重/上限/镜像/旧字段迁移、active_draft_id、config_version 4）。
- GUI 验收新增 **T31 草稿与稿件管理**：草稿菜单可见且含新建/重命名/删除/切换/历史版本/最近导入；新建草稿与空草稿复用；切换草稿（编辑区与落盘一致）；重命名；历史版本 4 份、对话框列表与预览选择、恢复旧版本且恢复前内容已备份；删除当前草稿自动切换、最后一个草稿拒绝删除；最近导入文件去重置顶与重导入、菜单子项；`drafts/index.json` 与 `draft.txt` 镜像落盘。截图 `T31_draft_menu.png`、`T31_history_dialog.png`。
- 全量 GUI 验收 **30 项 PASS / `fails: []`**；T14 扩至 **30 项 PASS**（新增配置版本 4、最近导入文件列表首项、草稿索引生成、活动草稿 ID 恢复且草稿可读）；T01 PASS（2.13 / 1.77 / 1.711 s）。
- 同轮实测：T16 52056 字/644 段，粘贴 88ms、重建 98ms、内存 167.9MB；T23 加载 1.40s、A/B 90.9/100.0 分→46/208；T25 95.56%→0.00%→95.54%；T26 3167/误差 0.2px/32.0%/419px/1.82s；X01 1.04%、X02 True。
- 打包：`FloatingTeleprompter.exe` 约 8.62 MB（重新打包）。

## [0.6.0] - 2026-12-27

### 新增：Markdown 原文高亮（保留语法与复制）+ 四角缩放加固

- **Markdown 原文高亮，不剥离语法字符**（经用户确认口径：「高亮原文 + 原样复制」）
  - 新增 `core/markdown_format.py`（纯数据、不依赖 Qt）：`MarkdownSpan(para, start, end, bold, italic, underline, strike, code, heading, quote, list_item, link, marker)` 与 `parse_markdown_spans(text)` / `has_markdown_formatting(text)`；与 `parse_paragraphs` 同口径（每个非空行 1 段、偏移为 strip 后段内偏移）。支持 1–6 级标题、加粗、斜体、删除线、行内代码、围栏代码块、引用、列表、链接、图片、HTML 标签与转义；`#`/`**`/反引号等语法符号标为 `marker` 用于淡化显示，嵌套 `**加粗 *斜体***` 可叠加。
  - `app/theme.py` 新增 `markdown_char_format()`：标题按级别像素字号缩放（1.35×→1.02×）并加粗配强调色、代码等宽 `Consolas`、引用/链接强调色与下划线、删除线；语法符号按背景亮度淡化（深底 45% / 浅底 55% 正文色与背景混合），深/浅配色自动适配。
  - `ui/floating_window.py`：`set_text()` 计算 `self._md_spans`，`_apply_style()` 在基础格式后先 `_apply_markdown_formats()` 再 `_apply_cue_formats()`，保证不读提示标记优先级高于 Markdown；纯文本零开销。
  - `ui/text_editor.py`：`apply_settings()` 联动 `apply_markdown_formats()`，编辑区与悬浮窗同口径预览；重置基础字符格式前先读取 `get_cue_spans()`（避免 CUE 用户属性丢失），临时关闭撤销栈避免污染 Ctrl+Z；`_write_cue_spans` 改用 `mergeCharFormat` 保留字距/字号。
  - **复制口径不变**：`Ctrl+C`、右键复制选中/本段/全文仍为纯文本（无 HTML），且内容等于拷贝进来的 Markdown 原文（含语法符号）；草稿 `draft.txt`、字数/段落统计与语音匹配口径不变。
- **四角缩放加固**（回应用户「悬浮状态时保留拖动四角调整尺寸」）
  - `_CORNER_MARGIN = 12`（四角热区 12px，四边仍为 7px）；`_edges_at()` 区分角部与边部，`_is_corner_edges()` 在 `begin_text_selection()` 与 `FloatingTextView.mouseDoubleClickEvent()` 中放行四角缩放——**即使开启 `选` 选字模式或按住 `Shift`，拖动四角仍缩放窗口**，不被选字抢占；光标仍为对角缩放箭头。
- **版本**：`app/settings.py` `VERSION = "0.6.0"`（`CONFIG_VERSION` 仍为 3，无新增配置字段）。

### 测试与验收

- 新增/扩展单元测试（合计 **167 项**）：
  - `tests/test_markdown_format.py`（5 项）：纯文本零片段、标题/加粗与 marker 区间、斜体/删除线/行内代码/链接、引用/列表/围栏代码块、嵌套样式与段落偏移。
  - `tests/test_floating_window.py` 24→28 项：Markdown 高亮与纯文本复制保留语法（无 HTML）、设置/浅色切换重算与 Cue 覆盖、Markdown 不产生 CueSpan、**四角缩放（选字模式 + Shift 下四角仍优先缩放，文本不变）**。
  - `tests/test_text_editor.py` 12→14 项：编辑区 Markdown 高亮与 CueSpan 共存、设置切换重算与自动强调色保留、无撤销步骤。
- 结果：`Ran 167 tests in 36.0s — OK`。
- GUI 验收新增 **T29 / T30**：
  - **T29 悬浮窗 Markdown 原文高亮与复制保留 Markdown**：编辑区原文保留 + 标题放大/加粗/斜体/等宽代码/链接下划线，悬浮窗同口径且标记淡化、无 CueSpan；`Ctrl+A`/`Ctrl+C` 剪贴板等于 Markdown 原文且无 HTML；右键复制本段保留 `##`、`**`；浅色切换重算；退出精简后文本不变。截图 `T29_markdown_floating.png`。
  - **T30 悬浮状态四角拖动调整窗口尺寸**：选字模式开启下，左上/右上/左下/右下四角真实 Win32 鼠标拖动均按预期改变尺寸（660×450），文本完整、角部缩放不被选字抢占、退出精简复位。截图 `T30_four_corners_floating.png`。
- 全量 GUI 验收 **29 项 PASS，`fails: []`**（前台复跑）；T28 回归 PASS；T14 26 项 PASS；X01 1.56%、X02 True。
- 同轮实测：T16 52056 字/644 段，粘贴 120ms、重建 136ms、内存 168.2MB；T23 加载 2.46s、A/B 100.0/88.9 分→46/208；T25 94.79%→0.01%→94.77%；T26 3167/误差 0.2px/32.0%/415px/1.80s；T24 exStyle 0x80028↔0x80008。
- 打包：`FloatingTeleprompter.exe` **8.62 MB**，目录 **561.8 MB / 353 文件**。
- 环境说明：验收期间系统存在外部 Codex worker Python 进程持续占用 68%–100% CPU，T01 冷启动与 T18 新 EXE 首启计时超过 3s 门槛（T18 11 项功能检查全 PASS，含 F10、EXE 内语音加载 +142MB、退出码 0/0；T01 启动/退出/落盘功能正常），属环境负载波动；详见测试报告第 8 节。

## [0.5.0] - 2026-12-26

### 新增：悬浮窗文字选择与复制（含给 AI 使用的提示词）

- **悬停工具条新增 `选` 按钮**（`ui/floating_window.py`，`FloatBarButton`，可勾选）：点击切换 `select_mode`；开启后左键拖动 = 选字、**不移动窗口**；关闭后左键拖动恢复拖动窗口。QSS 新增 `QPushButton#FloatBarButton:checked`（绿底 `rgba(47,154,116,48%)`、色 `#9FE6CB`）。
- **Shift 临时选字**：任意模式下按住 `Shift` 左键拖动/点击即选字（光标变为工字光标 `IBeamCursor`），松开 `Shift` 恢复拖动；`_update_cursor` 在选字模式或按住 `Shift` 时使用工字光标，边缘仍为缩放光标。
- **双击选词**：`mouseDoubleClickEvent` 通过 `cursorForPosition(pos).select(QTextCursor.WordUnderCursor)` 选中整词。
- **键盘复制/全选**：`handle_key_event` 在 Esc 分支后、热键逻辑前处理 `Ctrl+C` → `copy_selection()`、`Ctrl+A` → `select_all_text()`。
- **右键菜单** `build_text_context_menu(pos)` → `QMenu`（objectName `FloatMenu`），动作依次：`复制选中文字（N 字）`（无选区禁用）、`复制当前段落`、`复制全文（N 字）`、分隔线、`全选文字（Ctrl+A）`、`取消选择`（无选区禁用）；`contextMenuEvent` → `show_text_context_menu(global_pos)`。无选区右键/复制不覆盖剪贴板并 toast 提示。
- **纯文本剪贴板**：`selection_text()` 取 `QTextCursor.selectedText()` 并将 `\u2029/\u2028` 还原为 `\n`，`QGuiApplication.clipboard().setText()` 写入，不含 HTML/格式；toast 反馈“已复制 N 字”“已复制本段（N 字）”“已复制全文（N 字）”“已选中 N 字”。
- **滚动与窗口保护**：新增 `_set_text_cursor_keep_scroll(cursor)`（记录 `scroll.bar.value()` → `setTextCursor` → 若滚动条变化则写回），修复只读 `QTextEdit` 调 `setTextCursor` 触发 `ensureCursorVisible` 导致滚动条跳动（实测 150→132、Ctrl+A 150→10359）；选字开始时 `_pause_auto_for_selection()` 若匀速滚动运行中则 `pause_auto()`，不触发 `manual_scrolled`；选字过程不调用窗口移动逻辑，窗口矩形保持不变。
- **光标与高亮**：`FloatingTextView.__init__` 设 `setCursorWidth(0)` 隐藏闪烁插入光标（仅保留选区高亮）；palette 新增 `Highlight=#2A6A55`、`HighlightedText=#FFFFFF`。
- **复位边界**：`set_click_through(True)`、`hideEvent`、`_rebuild_document()` 均清 `_sel_dragging/_sel_anchor/选区` 并关闭选字模式（`announce=False` 不弹 toast）；选字模式不持久化，重新进入精简模式需重新点 `选`。
- **样式**：`app/theme.py` 新增 `QMenu#FloatMenu`（背景 `#202020`、边框 `#383838`、item 选中/禁用/分隔线样式）。
- **版本**：`app/settings.py` `VERSION = "0.5.0"`（`CONFIG_VERSION` 仍为 3，无新增配置字段）。

### 测试与验收

- 新增单元测试（`tests/test_floating_window.py` 19→24 项，合计 **156 项**）：
  - `test_select_mode_drag_copy_plain_text_and_toggle`：选字模式开关、拖选后 `Ctrl+C` 剪贴板为纯文本且无 HTML、重复点选、隐藏复位。
  - `test_shift_drag_and_double_click_selection`：模式关闭时 `Shift`+拖动选字、双击选词。
  - `test_context_menu_copy_paragraph_all_and_selection`：右键菜单动作文本/禁用态/触发（复制选中/本段/全文/全选/取消选择）与直接 API、无选区不覆盖剪贴板。
  - `test_ctrl_a_and_ctrl_c_keyboard_and_selection_keeps_scroll`：`Ctrl+A`/`Ctrl+C` 与 80 段长文选字后滚动位置保持。
  - `test_click_through_resets_select_mode`：开启穿透时选字模式关闭（mock `win_set_click_through`）。
- 结果：`Ran 156 tests in 32.6s — OK`。
- GUI 验收 `tests/acceptance_gui.py` 新增 **T28 悬浮窗文字选择与复制**：进入精简 → 面板/悬停工具条 → 点 `选`（toast“选字模式：开”、按钮勾选）→ 真实鼠标拖动选中“请把下面三点整理成朋友圈文案…”且窗口矩形不变 → `Ctrl+C` 剪贴板为纯文本无 HTML → 右键 `QContextMenuEvent` 弹出 `FloatMenu` 并分别触发本段/全文/全选/复制选中/取消选择 → 再点 `选` 关闭模式 → `Shift`+拖动选字并 `Ctrl+C` → `QTest.mouseDClick` 双击选词 → 退出精简后选字模式关闭、无选区、文本与不读标记未变；截图 `T28_copy_floating.png`、`T28_copy_shift_floating.png`。全量 GUI 验收 **27 项 PASS，`fails: []`**。
- 同轮关键实测：T01 `[1.368, 1.629, 1.477] s`（复跑）；T07 默认段距 0.6；T16 52056 字/644 段，粘贴 66ms、重建 73ms、max 150606px、内存 162.6MB；T17 五组合重叠 0；T23 加载 1.87s、A/B 均 100 分→46/208、状态 `['loading','on','manual','on','paused','on','off']`；T25 95.76%→0.00%→95.73%、affinity `0x0→0x11→0x0`；T26 3161/误差 0.2px/31.9%/415px/1.80s；X01 1.56%；X02 True。
- 复跑验收：T14 26 项 PASS；T18（新 EXE）PASS——首次 `1.364s`、二次 `1.402s`，EXE 开启语音工作集 161→309MB（+249MB，1.3s），退出码 0/0；注：新建 EXE 后首轮独立运行因冷缓存首次启动 4.529s 超过 3s 门槛，预热后复跑通过。
- 打包：`FloatingTeleprompter.exe` **8.61 MB**，目录 **561.8 MB / 353 文件**。

## [0.4.0] - 2026-12-15

### 新增：不读提示标记（直播时间线 / 口播提示区分）

- **编辑区上方新增“不读提示”工具条** `ui/cue_toolbar.py`
  - `标记不读`：对选中文字（无选区时为光标所在整行）叠加预设样式 **加粗 + 自动强调色 + 下划线**。
  - `B` / `U`：独立切换加粗 / 下划线（可只加粗或只加下划线，颜色沿用正文色），按钮可勾选并与光标处状态同步。
  - `颜色 ▾` 菜单：自动强调色（随深/浅背景适配）、珊瑚红 `#FF6B6B`、天蓝 `#5CC8FF`、薄荷绿 `#5EE0A0`、亮紫 `#C792EA`、正文文字色（清除强调色）、自定义取色（`QColorDialog`）。
  - `清除标记`：恢复为普通文字样式。
  - 全部按钮 `NoFocus`（不抢编辑区焦点），点击后恢复原选区便于连续调整；`set_state()` 由光标/选区变化驱动勾选与 tooltip。
- **核心数据模型** `core/cue_marks.py`（纯数据，不依赖 Qt）
  - `CueSpan(para, start, end, bold, underline, color)`：`para` 为非空段落序号（与 `parse_paragraphs` 口径一致，0 起），`start/end` 为段内字符偏移；`color` 为 `None`（正文色）/ `"auto"`（自动强调色）/ `"#RRGGBB"`。
  - 自动强调色：背景亮度（`0.299R + 0.587G + 0.114B`）> 150 用浅底深琥珀 `#B45309`，否则用深底暖琥珀 `#FFC66D`（`resolve_cue_color`）。
  - `merge_cue_spans` 排序并合并同段相邻同一样式片段、丢弃无样式片段；`normalize_cue_spans` 按段落长度裁剪越界偏移；`dump_cue_spans` / `parse_cue_spans` 提供带版本 JSON 序列化与坏数据（坏 JSON、非字典列表、坏条目、裸列表）容错。
- **编辑区** `ui/text_editor.py`
  - 标记以 `QTextCharFormat` 用户属性存储（`CUE_PROPERTY_ID = UserProperty + 1` 表示属于不读提示、`CUE_COLOR_PROPERTY_ID = UserProperty + 2` 存颜色模式），配合 `setFontWeight / setFontUnderline / setForeground`；只改样式不改文字。
  - `mark_cue_selection / toggle_cue_bold / toggle_cue_underline / set_cue_color / clear_cue_selection / current_cue_state / get_cue_spans / set_plain_text(text, cue_spans)`。
  - 背景色变化时仅重算 `color == "auto"` 的片段，自定义颜色保持不变；字号/字体/字距/块格式调整不影响标记。
  - `_history_key` 纳入 `get_cue_spans()`：标记变化视为可撤销步骤，`Ctrl+Z / Ctrl+Y` 可撤销/重做标记修改；`set_plain_text` 恢复草稿标记时不产生撤销步骤。
- **悬浮窗** `ui/floating_window.py`
  - `set_text(text, cue_spans=None)`：以 `(text, tuple(normalized_spans))` 作为内容键；仅标记变化（文本未变）时重建文档后恢复原滚动位置。
  - `_apply_style()` 末尾以 `mergeCharFormat` 叠加标记格式，`_apply_cue_formats()` 逐段按偏移写入加粗/下划线/前景色；因此字号、字体、字距、配色、深浅主题切换后标记自动保留，`"auto"` 颜色按当前背景重算。
- **持久化** `core/config_manager.py`
  - 草稿纯文本仍存 `%APPDATA%\FloatingTeleprompter\draft.txt`；标记另存 `draft_marks.json`（`{"version":1,"spans":[...]}`），`load_draft_marks()` / `save_draft_marks()` 原子写、失败返回 False、损坏时回退空列表。
  - 启动恢复草稿时同时恢复标记；退出保存草稿时同步保存标记；导入文件与清空文本时保存空标记并清除编辑器标记。
- **应用接线** `app/application.py`：工具条 5 个信号 → 对应操作与状态栏提示；`cursorPositionChanged / selectionChanged / textChanged` 同步工具条状态；`_sync_document` 把 `editor.get_cue_spans()` 传给悬浮窗。
- **其余**：`app/theme.py` 新增 `CueToolbar / CueButton / CuePresetButton / CueMenu` 样式；`app/settings.py` 版本号 `VERSION = "0.4.0"`（`CONFIG_VERSION` 仍为 3，无配置字段变化）。

### 测试与验收

- 新增单元测试：
  - `tests/test_cue_marks.py`（5 项）：自动色随背景亮度、序列化往返与相邻合并、损坏/非法条目容错、裸列表解析（重叠不同样式保留）、归一化裁剪与合并。
  - `tests/test_cue_toolbar.py`（3 项）：按钮发信号与 `NoFocus`、颜色菜单各动作（`"auto"` / `"#FF6B6B"` / `None` 与标签）、`set_state` 同步不触发信号。
- 扩展：`test_text_editor.py`（5→12 项：预设标记选区/整行、自动色跟随背景且保留自定义色、B/U 切换与清除、标记撤销重做、恢复草稿标记不产生撤销步骤、跨段选区不含换行）、`test_floating_window.py`（16→19 项：标记渲染、设置与浅色切换后标记保留/自动色重算、仅标记变化保持滚动位置）、`test_config_manager.py`（8→9 项：`draft_marks.json` 往返与容错、保存失败路径）。
- 单元测试合计 **151 项**：`Ran 151 tests in 24.6s — OK`。
- GUI 验收 `tests/acceptance_gui.py` 新增 **T27 不读提示标记**：整行预设 → 局部 `20:00` 改珊瑚红 → 取消前缀加粗 → 切浅色背景自动色 `#FFC66D`→`#B45309`（自定义色保留）→ 保存草稿并核对 `draft_marks.json` → 清除标记；悬浮窗同步与文本未变均通过。全量 GUI 验收 **26 项 PASS，`fails: []`**（T23 加载 1.82s、A/B 均 100 分定位第 3/5 段；T25 抓屏差异 93.88%→0.04%→93.85%；T26 第 15 段误差 0.2px、200ms 426px、1.80s；T16 粘贴 65ms/重建 67ms/内存 162.3MB；X01 1.56%）。
- 复跑验收：T01 3 次 `[2.396, 2.075, 1.965] s` PASS；T14 26 项 PASS；T18（新 EXE）PASS（首次 2.051s、二次 2.128s，EXE 内开启语音工作集 161→305MB / +143MB / 1.3s）。
- 打包：`FloatingTeleprompter.exe` **8.60 MB**，目录 **561.8 MB / 353 文件**（含随包 `models/tiny`、`models/base` 与图标资源）。
- 说明：验收中真实桌面合成输入偶发（T08 拖动、T23 语音 B 识别窗口残留上一句、T01/T18 新建产物首次冷启动受磁盘缓存/杀软扫描影响）分别在前台复跑或预热后通过，不属于功能缺陷；三次运行的实测记录见测试报告。

## [0.3.0] - 2026-12-15

### 修订（2026-12-15 晚）：EXE 图标 + OBS Studio 33.0.3 实机调试

- **更换 EXE 封装图标与运行时窗口图标**
  - 新增 `assets/`：`app_icon_src.png`（源图 1254×1254 RGBA）、`app_icon.png`（512px 运行时图标）、`app_icon.ico`（16/24/32/48/64/128/256 共 7 个 PNG 压缩尺寸，92,295 字节）。
  - 新增 `scripts/make_icon.py`：纯 PySide6 图像 API 生成多尺寸 ICO 与 512px PNG，更换源图后可重新生成。
  - `scripts/build_exe.py`：`--icon assets/app_icon.ico` + `--add-data "assets/app_icon.png;assets"`。
  - `main.py`：新增 `_icon_path()`（`sys._MEIPASS/assets` → 源码 `assets` → EXE 旁 `assets`），`app.setWindowIcon(QIcon(...))`（保留 AppUserModelID）；`PrivateExtractIconsW` 验证 EXE 内嵌 256px 图标为源图。
- **修复：悬浮窗隐藏期间关闭“录制隐藏”后重新显示仍被捕获排除**
  - 现象：开启录制隐藏 → 隐藏悬浮窗 → 点击“关闭录制隐藏”保存 → 重新显示后 `GetWindowDisplayAffinity` 仍为 `0x11`，OBS 依旧看不到提词窗。
  - 根因：`FloatingWindow._reapply_native_flags()` 仅在开启时调用 `win_set_exclude_from_capture(True)`，关闭时没有写回 `WDA_NONE`。
  - 修复：每次显示/重建后始终调用 `win_set_exclude_from_capture(hwnd, self._exclude_capture)`（开→`0x11`，关→`0x0`）。
  - 回归：`tests/test_floating_window.py` 新增 `test_exclude_from_capture_hidden_toggle_clears_native_affinity`；`tests/acceptance_gui.py` T25 增加隐藏期间切换断言（隐藏时关闭→显示后 `0x0`；隐藏时开启→显示后 `0x11`）。
- **OBS Studio 33.0.3 实机采集对照**（隔离实例 `--multi --profile TPDebug --collection TPDebug` + 自写零依赖 WebSocket 5.x 客户端；测试后已还原用户 OBS 配置）
  - 采集源类型：显示器采集为 `monitor_capture`（默认 `monitor_id=DUMMY` 会黑屏，必须选实际显示器）；窗口采集为 `window_capture`。
  - 窗口采集抓半透明悬浮窗：方式 2（WGC）正常；方式 0（自动）/1（BitBlt）黑屏（不透明主窗口均正常）。
  - 录制隐藏矩阵（纯色背景差分）：关闭时显示器采集差异 97.69%、窗口采集（WGC）正常；开启后显示器采集 **0.00%**、窗口采集 **全黑**（非黑像素 0、均值亮度 0）；关闭后恢复 97.69%/正常；亲和性 `0x0→0x11→0x0`。
  - 未完成项：隔离实例 `StartRecord/StopRecord` 因 ffmpeg mux 进程失败（`os_process_pipe_write for info structure failed`）未产出 MP4 成片，记入测试报告第 7.5 / 9 节，建议用户个人 OBS 实例录 10 秒最终确认。
- **测试与产物（修订后重跑）**
  - 单元测试 **132 项 OK**（`Ran 132 tests in 21.8s`）。
  - 全量 GUI 验收 `fails: []`：T23 冷缓存加载 7.07s、A/B 匹配 90.9/100.0 → bar 46/208；T25 抓屏差异 93.82%→0.00%→93.79% + 隐藏切换清除/重应用；T26 200ms 424px、1.81s；T16 粘贴 70ms/重建 81ms/内存 162.6MB；X01 3.12%。
  - T18（新 EXE 带图标）：首次 1.854s、二次 1.525s；EXE 内开启语音工作集 160→258MB（+99MB，4.5s）；11 项检查全通过；退出码 0/0。
  - 重新打包：`FloatingTeleprompter.exe` **8.58 MB**，目录 **561.7 MB / 353 文件**（`_internal/assets/app_icon.png` 已随包）。
  - `tests/artifacts/acceptance/OBS33_compat.json` + 6 张 `OBS33_*.png` 归档。

### 新增 · 第二阶段：语音跟随

- **本地语音识别链路（离线可用）**
  - 新增 `speech/` 实现：`AudioCapture`（PySide6 `QAudioSource` 采集，优先请求 16kHz/单声道/Int16，设备不支持时按首选格式回退并混音+线性重采样至 16kHz）→ 自适应能量 VAD（底噪基线 0.0035、静音触发 0.40s 且需有声 ≥0.25s、连续说话 0.80s 提前触发、最短间隔 0.90s、识别窗口 5s）→ `SpeechEngine`（faster-whisper 1.2.1 / CTranslate2，懒加载；`cpu` 默认 int8 4 线程，`auto` 有 CUDA 时用 GPU）→ `TextMatcher`（RapidFuzz 局部对齐 + zhconv 繁转简；尾部长短查询变体、锚点邻域搜索半径 40 段、全局回跳需领先 4 分且 ≥86 分、ASCII 词边界截断惩罚）→ `ScrollController.scroll_to_block(block, ratio=0.32)` 平滑定位。
  - 确认/防抖：单次 ≥62 分进入候选，累计 2 次确认；≥88 分立即提交；回退需单次 ≥84 或连续 3 次 ≥70；候选段 ±1 归并；同段只更新锚点不重复滚动；直接跳转（`scroll_by_pixels` 等手动操作）会切到 `manual` 状态并停止采集。
  - 模型管理：按 `FLOATING_PROMPTER_MODELS_DIR` → 构造参数 → EXE/源码旁 `models/` → `%APPDATA%\FloatingTeleprompter\models` 查找；缺失时通过 `faster_whisper.utils.download_model` 自动下载（可用模型：tiny/base/small/medium，默认 base）；停止语音跟随或退出时卸载模型释放内存。
- **语音跟随交互**
  - 控制面板新增“开启语音”按钮、跟随状态标签与“重新同步”按钮；悬浮工具条新增 `语`（开启/暂停/继续/重新同步/重试，随状态切换）与 `↻`（按当前视口顶部段落重新对齐，跟随激活时可用）。
  - 语音跟随状态机 `off / loading / on / paused / manual / error`：正常暂停保留模型仅停采集；手动滚动接管为 `manual`；退出精简模式或隐藏悬浮窗自动暂停/停止；任何阶段错误都只更新状态与提示，不影响提词与滚动主流程。
  - 设置对话框新增“语音跟随”分区：识别模型（tiny/base/small/medium）与推理设备（cpu/auto），即时生效并持久化。
  - 悬浮窗新增轻量 toast 提示（穿透开关等操作反馈），鼠标穿透开关热键 `F7` 写入默认热键并可在设置中改键（共 6 项全局热键）。
- **配置升级（config_version 3）**
  - `Settings` 新增 `speech_model`（默认 `base`）、`speech_device`（默认 `cpu`）、`exclude_from_capture`（默认 `false`），`normalized()` 对枚举与布尔值做容错；v2 配置自动兼容升级，`hotkeys` 缺省 `toggle_click_through` 时补 `F7`。

### 新增 · 第三阶段：录制辅助

- **鼠标穿透（F7 全局开关）**
  - `core/window_affinity.py` 基于 Win32 `GetWindowLongPtr/SetWindowLongPtr` 为悬浮窗添加 `WS_EX_TRANSPARENT | WS_EX_LAYERED`，开启后鼠标事件透传到下方窗口（便于在提词窗区域点击课件/OBS 等），悬浮窗显示/隐藏或退出精简模式时自动清理；仅当悬浮窗可见时允许开启，否则忽略并状态栏提示。
  - 悬浮窗工具条在穿透期间隐藏，按 `F7` 解除后恢复；状态通过面板按钮（“鼠标穿透 F7”）、toast 与状态栏同步。
- **录制隐藏（OBS 等屏幕/窗口捕获排除）**
  - 使用 `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE=0x11)`，开启后悬浮窗在截屏与录屏捕获画面中不可见，本机人眼观看不受影响；启动时检测系统支持（要求 Win10 2004 / build 19041+），不支持时禁用开关并给出原因提示。
  - 控制面板新增“录制隐藏”开关，偏好写入 `exclude_from_capture`，重启后自动恢复（悬浮窗尚未创建时先记录，显示时再应用）。
- **阅读位置优化**
  - 语音定位统一将当前段落在视口中的位置放在约 32% 处（中部偏上），保证下方有足够预告文本；`ScrollController.scroll_to_block()` 采用限速平滑滚动（默认上限 2200 px/s，指数/线性收敛至物理时间积分，每帧按速度上限钳制位移），远距离跳转不瞬移、不闪跳；已就位（位移 <2px）时不重滚动。
  - 手动滚动接管语义扩展：`manual_scrolled` 信号用于通知语音控制器进入 `manual` 状态。

### 测试与验收

- 新增单元测试：
  - `tests/test_text_matcher.py`（12 项）：归一化、段落定位、局部/全局搜索、锚点尾查询、全局回跳门槛与禁用、数字边界防误跳、短句/空串/噪声、标点繁简、禁用全局回跳。
  - `tests/test_speech_engine.py`（12 项）：默认值/非法值、模型查找顺序、设备解析（cpu/auto）、未加载转写报错、下载失败包装、假模型加载/转写/卸载参数校验、WAV 解码与重采样、缓存目录。
  - `tests/test_speech_controller.py`（23 项）：状态机全流程、开始/暂停/继续/停止、加载失败错误与重试、采集失败与运行中错误、手动接管与重新同步锚点、段落更新、静音/短语音不触发、连续语音分块触发、最短间隔限频、确认/防抖与同段去重、原地微调 ±1 归并、高分立即提交、回退规则、无效结果忽略、环形缓冲 ≤12s、关闭清理。
  - `tests/test_audio_capture.py`（8 项）：错误枚举判定、Int16 缩放、立体声/44.1k 混音重采样、Float/Int32/UInt8 转换、奇数样本裁剪、空数据、无格式回退。
  - 补充 `test_settings.py`（语音字段/穿透热键/配置版本 3）、`test_scroll_controller.py`（`scroll_to_block` 定位与 2200 px/s 限速）、`test_control_panel.py`（语音/穿透/录制隐藏控件与信号）、`test_floating_window.py`（语音状态按钮/toast/录制隐藏偏好记录）；`tests/test_floating_window.py` 构造时同步初始化语音按钮状态。
  - 单元测试总数 **131 项**（`Ran 131 tests in 21.2s — OK`）。
- GUI 验收（`tests/acceptance_gui.py`）新增：
  - **T23 语音跟随全链路**：开启语音即时“加载中…”→加载 1.72s 到 `on`；注入 SAPI 合成语音 A（“今天我们主要讲三个内容”）→ 识别“今天我们主要讲三颗内容。”→ 定位第 3 段（分数 100）滚动条 46；语音 B（“第二个内容是如何配合 Codex 完成代码审查与独立验收”）→ 识别“为容是如何配合Codex完成代码审查与独立厌收。”→ 定位第 5 段（分数 100）滚动条 208；手动滚动切 `manual`；点 `↻` 以视口当前段 1 重新同步恢复 `on`；悬浮条暂停/继续；退出精简模式 `off` 并卸载模型。事件序列 `['loading','on','manual','on','paused','on','off']`。
  - **T24 鼠标穿透**：F7 开启后 `exStyle=0x80028`（含 `WS_EX_TRANSPARENT+LAYERED`）、面板同步、toast“鼠标穿透：开”、工具条隐藏；再按 F7 解除 `0x80008`；悬浮窗隐藏时开启被保护拦截。
  - **T25 录制隐藏**：开启前后抓屏与隐藏基线差异比例 95.31% → 0.00% → 95.28%，`GetWindowDisplayAffinity` 0x0 → 0x11 → 0x0，设置/面板同步。
  - **T26 阅读位置优化**：定位第 15 段滚动条 3167（误差 0.2px）、段顶位于视口 32.0%、200ms 位移 428px（限速内未瞬跳）、总耗时 1.80s、重复定位不重滚、无效段返回 False。
  - 适配：T13 原占用 F7 改为 F6（F7 已是穿透默认热键）；X01 采样前增加 GC 稳定等待（0.52%）。
  - 全量 GUI 验收 **`fails: []`**。
- 持久化验收（T14）：新增语音模型 `tiny`/设备 `auto`/录制隐藏 `true` 与配置版本 3 的保存与重启恢复，共 **26 项检查全部通过**。
- 启动验收（T01）：3 次启动 `[2.409, 1.972, 1.911] s` 通过。
- 打包验收（T18）：新 EXE 首次 2.018s、二次 1.915s；F10 显隐/置顶正常；EXE 内点击“开启语音”工作集 159→308MB（+210MB，含 base 模型加载与麦克风采集启动，1.5s）；退出码 0/0。
- **打包调整**
  - `scripts/build_exe.py`：不再排除 `PySide6.QtMultimedia`、`PySide6.QtNetwork`；新增 `COLLECT_ARGS` 收集 `ctranslate2` 二进制、`faster_whisper`/`zhconv`/`huggingface_hub` 数据、隐藏导入 `PySide6.QtNetwork`（修复 EXE 中 `libshiboken: could not import module 'PySide6.QtNetwork'`）、`rapidfuzz.fuzz`/`process`；显式排除 `onnxruntime`（仅 `vad_filter=True` 需要）；`distutils` 不可排除（与 PyInstaller hook 冲突）。
  - 打包后自动将 `models/tiny`（75MB）与 `models/base`（142MB）复制到 `dist/FloatingTeleprompter/models/`，EXE 离线可用；产物目录合计 **561.5 MB**（352 个文件，主程序 8.55MB）。
- `requirements.txt`：补充 `numpy`、`rapidfuzz`、`zhconv`、`faster-whisper`（并注明其自动安装的传递依赖）；`config/settings.json` 样例同步为 config_version 3。

---

## [0.2.2] - 2026-12-15

### 改进
- **自动滚动速度下限从 10 降到 1 px/s**（`SPEED_MIN = 1`）；`ScrollController.set_speed()` 的最小限制同步从 5.0 降到 1.0，低速设置真实生效。
- **低速细调步进**：1–10 每次 ±1，10 以上保持 ±5；主面板“速度”与悬浮窗悬停工具条共享同一档位规则（`clamp_speed()` / `speed_step_delta()`，`StepperRow` 支持细调区）。
- 默认值 40、高速 ±5 操作手感与已有配置完全兼容；速度范围提示文案更新为“1–200 像素/秒，1–10 细调步进 1，10 以上步进 5”；到达下限 1 时面板减号按钮禁用。

### 测试与验收
- 新增 `tests/test_control_panel.py`（4 项，速度步进/下限/边界吸附），补充 `test_settings.py` 与 `test_scroll_controller.py` 速度下限断言；单元测试总数 **68 项**（`Ran 68 tests ... OK`）。
- `tests/acceptance_gui.py` 新增 **T22**：面板 10→1、下限按钮禁用、悬浮工具条 1→2 低速细调、10→15 高速步进、恢复 40；全量 GUI 验收 `fails: []`。
- 重新打包 `dist/FloatingTeleprompter/` 并复跑 T14 / T18 通过。

---

## [0.2.1] - 2026-12-15

### 新增
- **右侧设置与左侧编辑区实时联动预览**
  - 右侧面板的字号、行距、段距、字距、字体族、文字色、背景色、不透明度即时同步到左侧文本编辑区；进入提词前就能看到与悬浮窗一致的排版效果。
  - 背景色按“不透明度 × 主窗口底色 `#141414`”合成显示（浅色预设下编辑区呈浅底深字），文字色直接同步；选区、占位符颜色随底色明暗自适应。
  - 面板标题栏新增 `↔ 左侧实时预览` 提示；编辑区占位提示同步说明联动能力。
- **编辑区升级为 `QTextEdit`（保持纯文本语义）**
  - `QPlainTextEdit` 的简化布局不识别行距/段距，无法做真实预览；改为 `QTextEdit`（`setAcceptRichText(False)`，粘贴仍只接收纯文本），使用与悬浮窗一致的 `QTextDocument` 排版口径（`ProportionalHeight` 行距 + `bottomMargin` 段距）。
  - 字体族 / 字号 / 字距通过控件字体与文档默认字体应用；配色由控件级样式表应用并保留边框、圆角、内边距。
- **撤销体验保护**
  - 块格式只在段落与目标设置不一致时才改写，且一次 `beginEditBlock` 合并为单条撤销步骤；新建段落/粘贴多行文本继承当前块格式，不再反复产生格式撤销记录。
  - 编辑区 `Ctrl+Z` / `Ctrl+Y` 会跳过“纯格式”撤销步骤，直接撤销/重做文本修改；撤销到底只剩格式步骤时重新应用当前预览排版。
- **样式修正**
  - 移除全局 `QWidget` 规则里冗余的 `font-family` / `font-size`（与 `QApplication` 默认字体重复）并改写编辑器规则，避免全局样式表覆盖编辑区按设置动态应用的字体族/字号/字距。

### 测试与验收
- 新增 `tests/test_text_editor.py`（5 项）：块格式/字体/字距同步、配色与透明度合成、输入继承块格式、Ctrl+Z 跳过纯格式撤销、无差异时不改写文档；单元测试总数 **62 项**（`Ran 62 tests ... OK`）。
- `tests/acceptance_gui.py` 新增 **T21**：字号/行距/段距/字距/浅深配色与编辑区实时联动实测；全部 GUI 验收 `fails: []`。
- 重新打包 `dist/FloatingTeleprompter/` 并复跑 T01 / T14 / T18 通过。

---

## [0.2.0] - 2026-12-15

针对第一阶段人工试用反馈的三项细节修改（建立于 v0.1.0 之上）。

### 新增与改进

- **匀速滑动更直接、速度随处可调**
  - 主面板点击“自动滚动”且悬浮窗正在显示时立即开始匀速滚动；“手动滚动”立即暂停。
  - 主面板“开始”：未进入精简模式时先进入提词再开始匀速滚动；“暂停”随时停住。
  - 悬浮窗内按 `空格` 始终切换匀速滚动（手动模式下按下即切入自动并开始），`F8` 全局开关不变。
  - 悬浮窗右上角新增**隐藏式悬停工具条**：鼠标移入悬浮窗时显现、移出自动隐藏；含 `▶/⏸` 匀速开关、速度 `− / +`（步进 5 px/s，范围 10–200，默认 40）与当前速度显示；主面板“速度”步进与悬浮工具条实时双向同步并持久化。
- **悬浮窗小关闭按钮（返回编辑界面）**
  - 悬停工具条最右侧 `×`（红色悬停高亮）点击后：暂停匀速滚动、隐藏悬浮窗、显示主窗口回到导入/编辑设置界面；**不退出程序**，不丢文本与草稿。`Esc` 返回逻辑保持不变。
  - 工具条位于顶部预留区（布局上边距 36px），不遮挡正文、不占边框拖动/缩放判定区。
- **排版细化：段距默认 0.6 倍行距 + 新增字间距**
  - 段距改为浮点“倍逻辑行高”：默认 **0.6**，范围 0–2.0，步进 0.1（`bottomMargin = 0.6 × 行高`）；解决 v0.1.0 默认 1 倍行高导致段落间距偏大的问题。
  - 新增**字距**：字符间距（像素），默认 0.0，范围 -2.0–10.0，步进 0.5，正负均可（`QTextCharFormat.setFontLetterSpacing`，绝对像素模式）；实时作用于悬浮窗全文。
  - 控制面板新增“字距”行并将“段距”改为 0.1 步进；面板间距收紧，主窗口最小高度调至 540px，有快捷键冲突提示时自动隐藏底部提示行避免拥挤。
- **配置迁移（config_version 2）**
  - v1 配置中的整数段距 1/2/3 自动按 ×0.6 折算为 0.6/1.2/1.8 倍行高，其余字段保持不变；新增 `letter_spacing` 字段（缺省 0.0）。
  - `Settings.normalized()` 对段距/字距做 1 位小数取整与范围钳制。
- **测试与验收**
  - 单元测试扩展到 **57 项**（新增 v1→v2 迁移、字距钳制、字距排版生效、匀速速率与调速、悬浮工具条显隐/信号、空格切换语义）。
  - `tests/acceptance_gui.py` 更新 T07/T12/T13，并新增 **T19**（悬停工具条：显隐、速度 −/＋、▶/⏸ 匀速、× 返回编辑）与 **T20**（字距可调）；`tests/acceptance_persist.py` 改验段距 0.8 与字距 1.0（共 20 项检查）。
  - `tests/acceptance_exe.py` 增加异常路径清理，避免失败时残留 EXE 进程占用全局热键。

### 兼容性说明

- 配置文件路径、草稿路径与快捷键默认值不变；v1 配置可直接升级读取。
- `docs/使用说明.md`、`README.md`、`docs/功能测试报告.md` 已同步至 v0.2.0。

## [0.1.0] - 2026-12-15

第一阶段（桌面端手动/自动匀速提词闭环）首次交付。

### 新增

- **主窗口**：深色极简界面，左侧文本编辑区（`QPlainTextEdit`，支持粘贴、撤销/重做、按窗口宽度自动换行）+ 右侧 296px 固定宽控制面板；顶部操作栏提供导入 TXT、导入 Markdown、清空、进入提词。
- **文本导入**：TXT 编码自动探测（BOM → UTF-8 → GB18030 → UTF-16 → 替换解码）；Markdown 转纯文本（去 front-matter / 代码围栏 / 标题 / 引用 / 列表 / 表格 / 链接 / 图片 / 行内格式与常见 HTML 标签，保留正文与有序列表序号）；30MB 文件上限与二进制文件检测；失败时弹窗说明原因。
- **段落模型**：每个非空行即一个自然段；自动换行不产生新段；连续空行被规范化；状态栏实时显示“段数 · 字数”（字符数为非空白字符数）。
- **悬浮提词窗**：无边框、始终置顶（可切换）、可拖动、可四向缩放（最小 280×160）、背景不透明度独立可调（20%–100%，仅影响背景，文字始终不透明）、深/浅背景色与字体色、鼠标悬停时边缘显示缩放光标。
- **排版渲染**：每个段落一个 `QTextBlock`；行距 1.2–2.5 倍（比例行高）；段距 1–3 个逻辑行高（`bottomMargin = N × 行高`，与窗口宽度无关）；字号 16–48px；默认微软雅黑 24px / 行距 1.6 / 段距 1；默认背景 `#1F1F1F`、文字 `#FFFFFF`、背景不透明度 0.85。
- **滚动控制**：单一 60Hz 定时器驱动物理时间积分；滚轮（像素级平滑）、`↑ ↓`、`PageUp PageDown`、`Home End`、空格（自动模式暂停/继续）；自动匀速滚动 10–200 px/s（默认 40，步进 5）；手动滚动会暂停自动滚动并做指数平滑；自动滚动到文本末尾即停。
- **全局快捷键**：`F8` 开始/暂停自动滚动、`F9` 回到顶部、`F10` 显示/隐藏提词窗口、`Ctrl+↑` 字体放大、`Ctrl+↓` 字体缩小；Win32 `RegisterHotKey` 注册，支持设置界面改键（F1–F24 直接可用，其他需搭配 Ctrl/Alt）、冲突检测（错误码 1409）与面板警告；全局注册失败时悬浮窗聚焦状态下按键仍可在窗口内生效；当主窗隐藏且“显示/隐藏提词窗口”全局键不可用时，隐藏悬浮窗会自动回到主窗口，避免无窗口可见。
- **精简模式**：主窗“进入提词”后隐藏主窗口与控制面板，仅保留悬浮窗；`Esc` 返回主窗；空文本时拦截并提示。
- **设置对话框**：阅读字体（系统字体下拉）、背景色/文字色（取色器 + 深色/浅色预设）、全局快捷键录制（Esc 取消、Backspace/Delete 清空为“窗口内生效”）、恢复默认；修改立即生效。
- **配置持久化**：`%APPDATA%\FloatingTeleprompter\settings.json` 与 `draft.txt`；原子写入（临时文件 + `fsync` + `os.replace`）；JSON 损坏时备份为 `settings.json.corrupt-<时间戳>` 并回退默认配置；防抖保存（设置 400ms / 草稿 800ms），退出时强制落盘。
- **打包与脚本**：`scripts/build_exe.py` 生成 PyInstaller onedir 产物 `dist/FloatingTeleprompter/FloatingTeleprompter.exe`。

### 测试与文档

- 单元测试 52 项（配置结构、配置持久化、文档解析、快捷键解析、悬浮窗排版、滚动控制器）。
- 独立验收脚本：`tests/acceptance_gui.py`（T02–T13、T15–T17、X01、X02）、`tests/acceptance_startup.py`（T01）、`tests/acceptance_persist.py`（T14）、`tests/acceptance_exe.py`（T18）、`tests/stability_run.py`（长时间运行稳定性）。
- 文档：`README.md`、`docs/使用说明.md`、`docs/功能测试报告.md`。

### 已知限制（第一阶段范围）

- 不包含语音跟随（`speech/` 目录仅为第二阶段预留占位，无任何实现与依赖）。
- 自动滚动为简单匀速，不含变速/惯性/按停顿自适应。
- 未处理录屏软件（OBS 等）“窗口捕获/显示器捕获”对置顶透明窗口的显示优先级问题，详见测试报告“OBS 兼容性说明”。
- 仅支持单显示器的窗口位置越界拉回，不含多显示器 DPI 精细适配。
