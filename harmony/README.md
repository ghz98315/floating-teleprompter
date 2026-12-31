# 轻量提词器 · 鸿蒙版（HarmonyOS NEXT · HAP）

> 版本：v1.1.6（versionCode `1010600`） · 包名：`com.ghz98315.teleprompter` · 形态：Stage 模型 ArkTS / ArkUI 原生应用 · 许可证：MIT · 作者：ghz98315
>
> 桌面版（Windows，v0.7.0）的配套鸿蒙版本。**v1 聚焦「核心提词」**：编辑稿件 → 调排版参数 → 沉浸式全屏提词或悬浮小窗提词（系统小窗内可拖动移动、双指捏合缩放字号）+ 自动匀速滚动，其余高级能力（语音跟随、录制辅助等）规划在后续版本。

---

## 1. 功能范围（v1.1.6 已实现）

| 模块 | 能力 |
|---|---|
| 编辑页 | 深色极简界面：标题、稿件状态（`N 段 · N 字`）、多行输入框（占位提示「在此粘贴或输入逐字稿… 每个非空行算作一个自然段」）、操作行 **导入 / 清空 / 设置 / 开始提词 ▶** |
| 段落与字数口径 | 与桌面版一致：**每个非空行 = 1 个自然段**（首尾去空白、连续空行折叠）；字数 = 非空白字符数 |
| 文本导入 | 系统文件选择器（`DocumentViewPicker`，筛选 `文本文件 \| .txt`、`Markdown \| .md`），上限 **5 MB**；编码自动识别（BOM → UTF-8 → GB18030 回退）；丢弃空行；导入后提示「已导入：文件名 · N 段 · M 字」 |
| 清空 | 二次确认对话框（取消 / 清空），清空后回到 `0 段 · 0 字` |
| 提词页 | 沉浸式全屏（隐藏状态栏/导航栏、窗口透明底、保持常亮）；首段位于视口上方约 **26%**；段落列表按设置排版：字号、行距（`lineHeight = 字号 × 行距`）、段距（段末 `marginBottom = 字号 × 段距`）、字距（`letterSpacing`）、字重 Medium；顶部渐变遮罩 + **挖孔/状态栏避让**（`getWindowAvoidArea`） |
| 自动滚动 | 16 ms 步进定时器（`ListScroller.scrollBy`，位移 = `速度 × dt / 1000`，`dt` 上限 200 ms 防跳变）；速度 **1–200 vp/s**，默认 40；**1–10 步进 1，10 以上步进 5**（与桌面版一致）；手指按下列表时暂停推进；滚到底自动停止并提示「已到末尾」 |
| 提词页工具条 | 顶部固定行：`←`（返回编辑页）· `▶ / ⏸`（开始/暂停自动滚动）· `− 速度值 +` · `↻`（回到顶部）· `Aa`（设置面板）· **`⛶ / ▢`（悬浮切换，v1.1.0）**；没有文字 tap 时滚动/点击空白可隐藏或显示工具条 |
| 悬浮提词（v1.1.x，真机验收通过） | 手机端走**系统多任务小窗**（多任务界面长按/拖拽提词器卡片进小窗）；小窗内：**顶部全宽拖动条**（工具条整行及其两侧空白）拖动移动窗口、**双指捏合 = 缩放字号**（12–64，实时生效）、**单击正文 = 显示/隐藏工具条**、系统标题栏原生拖动/关闭/最大化可用；悬浮态背景按「背景不透明度」半透明，提词布局（首段 26%、尾部空白、顶部渐变、工具条位置）按窗口实际尺寸自适应。桌面/平板自由多窗设备上另有应用侧入口：`⛶` 经 `recover()` → `resize()`（钳制 22%–100% 屏宽 / 16%–100% 屏高）→ `moveWindowTo`；尺寸位置持久化（`float_w/h/x/y`）；`▢` 回全屏 |
| 设置面板（提词页内浮层） | 字号 16–48（默认 24，步进 1）· 行距 1.2–2.5（默认 1.6，步进 0.1）· 段距 0–2.0（默认 0.6，步进 0.1）· 字距 -2–10（默认 0，步进 0.5）· 滚动速度 1–200（默认 40）· 背景不透明度 20%–100%（默认 85%，**仅小窗模式生效**）· 主题 **深色**（`#1F1F1F` / `#FFFFFF`）或 **浅色**（`#F4F1EA` / `#1A1A1A`）·「完成」关闭 |
| 持久化 | `@ohos.data.preferences`（库名 `teleprompter_settings`）：草稿文本、字号、行距、段距、字距、不透明度、速度、主题；启动恢复、变更 600 ms 防抖写入、退出（`onBackPress` / `aboutToDisappear`）立即 `flush` |
| 窗口与返回键 | 返回键/手势分级处理：设置面板打开 → 关设置；提词中 → 退出提词回编辑页；编辑页 → 落盘后交给系统返回 |
| 应用图标 | `scripts/make_icons.py` 以 `assets/app_icon.png` 生成分层图标（深蓝渐变底 `#0B1437 → #12235F/#1B2E86` + 72% 居中前景），`AppScope` 与 `entry` 各一份，`startIcon.png` 复用 512px 主图标 |

### v1.0.0 不包含（相对桌面版）

语音跟随、录制辅助（鼠标穿透 / 录制隐藏 / 阅读位置优化）、不读提示标记、Markdown 原文高亮、悬浮窗内选字复制、多草稿与历史版本、最近导入文件列表、全局快捷键、跨应用悬浮窗。

---

## 2. 与桌面版的差异说明（设计约束）

1. **为什么不是“跨应用悬浮窗”**：HarmonyOS NEXT 对第三方应用不开放全局悬浮窗权限（`ohos.permission.SYSTEM_FLOAT_WINDOW` 属系统级授权，普通应用无法申请）。因此鸿蒙版把提词做成**应用内沉浸式全屏提词**，同时 `module.json5` 声明 `supportWindowMode: ["fullscreen", "split", "floating"]`，**支持系统多任务小窗**；把小窗悬浮在笔记/相机/提词以外内容之上由系统多任务承担（用户从底部上滑进入多任务后点小窗按钮）。
2. **小窗模式背景半透明**：通过 `window.on('windowSizeChange')` 比较当前窗口与屏幕尺寸，窗口面积小于屏幕 **92%** 时判定为小窗（`isFloating`）。小窗时提词背景按「背景不透明度」以 `#AARRGGBB` 合成半透明；全屏时背景固定不透明（此时滑块不参与绘制，面板内有文字说明）。文字始终不透明。
5. **悬浮窗口的平台约束（v1.1.x 真机实测结论）**：手机端第三方应用**无法程序化切换主窗窗口模式**——全屏态直接 `resize` 报 `1300002`，`recover()` 在手机上报 `801`（能力不支持，属 PC/平板自由多窗 API）；应用自建跨应用悬浮窗需 `FLOAT_VIEW` 权限（API 26 闪控窗），该权限为 system_basic 受限开放、普通调试 Profile 无 ACL 无法安装，故**未声明该权限**（闪控窗代码路径已预置于 `pages/PrompterFloat.ets`，未来拿到 ACL Profile 即可启用）。因此手机端悬浮提词的正式通道是**系统多任务小窗**：窗口几何由系统托管，应用侧只做内容自适应——小窗内 `resize` 连续调用会被系统回弹并破坏输入路由（实测整窗假死），`moveWindowTo` 可能被忽略，故 v1.1.4 起应用在小窗态不碰窗口几何（捏合改为字号级缩放，移动交由全宽拖动条与系统标题栏）；模拟器不支持自由多窗/小窗（`aa -W` 窗口参数被忽略），相关链路以真机为准。
6. **滚动单位是 vp 而非 px**：`scrollBy` 接收 vp；速度滑块数值语义与桌面版一致（1–200），在不同密度设备上视觉速度略有差异。
4. **配色与默认值完全对齐桌面版**：见上表与 `entry/src/main/ets/model/SettingsModel.ets` 的常量（`FONT_SIZE_* / LINE_SPACING_* / PARAGRAPH_* / LETTER_* / OPACITY_* / SPEED_* / THEME_* / DARK_* / LIGHT_*`）。

---

## 3. 目录结构

```
harmony/
├─ AppScope/
│  ├─ app.json5                         应用级配置（bundleName / versionName 1.0.0 / 图标 / 名称）
│  └─ resources/base/                   应用名（轻量提词器）、分层图标、底色
├─ entry/
│  ├─ build-profile.json5               模块构建配置（stage 模型，release 关闭混淆）
│  ├─ obfuscation-rules.txt
│  ├─ oh-package.json5                  模块元信息
│  └─ src/main/
│     ├─ module.json5                   入口 Ability（supportWindowMode 含 floating）、备份扩展、无权限申请
│     ├─ ets/
│     │  ├─ entryability/EntryAbility.ets         标准 UIAbility，加载 pages/Index
│     │  ├─ entrybackupability/EntryBackupAbility.ets
│     │  ├─ model/SettingsModel.ets     参数范围/默认值、clamp、速度步进、颜色 alpha 合成（纯函数）
│     │  ├─ model/TextModel.ets         段落解析、字数统计、字节解码（BOM/UTF-8/GB18030）
│     │  ├─ pages/Index.ets             主页面：编辑视图 / 提词视图 / 悬浮交互 / 设置浮层 / Toast（约 1520 行）
│     │  └─ pages/PrompterFloat.ets     闪控窗（floatView）悬浮提词页（预置，待 FLOAT_VIEW ACL 后启用，约 480 行）
│     └─ resources/base/                字符串、颜色、media（分层图标、startIcon）、profile（页面路由、备份配置）
├─ scripts/
│  ├─ build_hap.py                      一键编译（可选本地自签）；中文路径自动切英文临时目录
│  └─ make_icons.py                     生成前景/背景分层图标与启动图标
├─ build.bat                            命令行直接调 hvigorw（仅未签名 HAP）
├─ build-profile.json5 / hvigorfile.ts / oh-package.json5 / hvigor/hvigor-config.json5
└─ dist/                                产物目录（.gitignore 已忽略）
```

---

## 4. 构建与安装

### 4.1 环境

| 项目 | 要求 / 本次验证环境 |
|---|---|
| DevEco Studio | 26.0（默认安装路径 `C:\Program Files\Huawei\DevEco Studio` 或 `D:\Program Files\Huawei\DevEco Studio`，亦可设环境变量 `DEVECO_HOME`） |
| HarmonyOS SDK | `compatibleSdkVersion / targetSdkVersion` = `5.0.0(12)`；实测编译 SDK 为 HarmonyOS 26.0.1（API 26） |
| Python | 3.10+（仅 `build_hap.py` / `make_icons.py` 脚本用；图标生成依赖 Pillow） |
| 设备 | HarmonyOS NEXT 手机/平板（真机建议 API 12+）；或 DevEco 自带模拟器 |

### 4.2 命令行构建（推荐，无需打开 IDE）

在仓库根目录执行（Windows PowerShell / CMD / Git Bash 均可）：

```powershell
# 1) 未签名 HAP（用于提交到 AppGallery Connect 或自行签名）
python harmony\scripts\build_hap.py

# 2) 编译 + 本地自签（模拟器安装调试用；证书仅本机有效，不入库）
python harmony\scripts\build_hap.py --sign

# 3) release 模式
python harmony\scripts\build_hap.py --release --sign
```

- 产物：`harmony\dist\teleprompter-harmony-<版本>-<debug|release>-unsigned.hap` 与 `...-local-signed.hap`。
- **中文路径限制**：hvigor 对工程路径做 ASCII 校验（报错 `00306003 Invalid project path`）。仓库目录含中文时，脚本会自动把 `harmony/` 同步到纯英文临时目录（`%TEMP%\tp_harmony_build`）再构建，**仓库源码仍是唯一真相源**；也可用 `--build-dir <纯英文目录>` 指定。
- 自签流程（`build_hap.py --sign`）：用 SDK 自带 `lib\hap-sign-tool.jar` 生成 root CA → sub CA → app 证书链与 profile 签名证书，写 `profile.json`（`bundle-name = com.ghz98315.teleprompter`，`apl = normal`，`app-feature = hos_normal_app`，`developer-id = "0"` 占位，`device-ids` 空），`sign-profile` 得 `profile.p7b`，再 `sign-app -mode localSign -compatibleVersion 12 -signCode 1` 签名。**自签证书只适用于本机模拟器/调试验证**。

### 4.3 模拟器安装（自签包）

```bash
# 1) 启动模拟器（例：Mate 90 Pro 实例，设备号 127.0.0.1:5555）
#    首次运行需接受许可：Emulator.exe -license accept
# 2) 查看设备
hdc list targets
# 3) 安装并启动
hdc install harmony\dist\teleprompter-harmony-1.1.6-debug-local-signed.hap
hdc shell aa start -a EntryAbility -b com.ghz98315.teleprompter
```

### 4.4 真机安装（推荐用 DevEco 自动签名）

1. 用 DevEco Studio 打开 `harmony/` 目录；
2. 右上角 **File → Project Structure → Signing Configs**，勾选 **Automatically generate signature** 并登录华为账号（自动申请调试证书与调试 Profile，绑定当前设备）；
3. 手机开启开发者模式与 USB 调试，连接后点击 **Run** 即可安装运行；或在菜单 **Build → Build Hap(s)/APP(s)** 生成签名包后 `hdc install`。
4. 上架 AppGallery 需在 AppGallery Connect 创建应用、补充隐私说明并使用发布证书签名（本项目未上架，仅提供可构建源码）。

> 说明：仓库不包含任何签名材料（`.sign/`、`*.p12`、`*.p7b`、`*.cer` 均不入库），`AppScope/app.json5` 的 `bundleName` 为作者示例包名，正式发布请改成自己的包名。

---

## 5. 验收记录（DevEco 模拟器实测）

测试环境：DevEco Studio 26.0 自带模拟器 `Mate 90 Pro`（HarmonyOS 7.0.0(26.0.1)，1280×2832 px，density 3.5，`127.0.0.1:5555`），安装 `teleprompter-harmony-1.0.0-debug-local-signed.hap`（536,348 字节），通过 `hdc install` + `aa start` 启动，`uitest`（按键/点击/输入/拖动 + `dumpLayout` 取控件坐标）驱动，截图存 `tests/artifacts/harmony/H01–H19_*.png`。

| 截图 | 验证项 | 结果 |
|---|---|---|
| H01_editor_empty | 首屏渲染：标题、状态 `0 段 · 0 字`、占位提示、导入/清空/设置/开始提词 | PASS |
| H02_editor_input | 编辑区输入文本、状态实时更新 | PASS |
| H03_editor_multi_para | 多段输入：5 段 · 248 字（空行规则与桌面版一致） | PASS |
| H04_editor_restored | 杀进程重启后草稿与状态自动恢复（5 段 · 248 字） | PASS |
| H05_prompter_initial | 进入提词：沉浸全屏、系统栏隐藏、工具条可见、首段位于视口约 26%、顶部渐变遮罩与挖孔避让 | PASS |
| H06_scroll_t1 / t2 | 点 `▶` 自动滚动：按钮变 `⏸`、文字持续上移（两次采样位置递增） | PASS |
| H07 / H08 | 滚动中点击正文可切换工具条显隐；遮罩区不遮挡阅读 | PASS |
| H09_settings | 设置面板打开：字号 24 / 行距 1.6 / 段距 0.6 / 字距 0 / 速度 40 / 不透明度 85 / 深色·浅色 | PASS |
| H10_font_changed | 调字号（24→34）即时生效于提词页 | PASS |
| H11_scroll_top | `↻` 回到顶部（List 滚到 Edge.Top） | PASS |
| H12_back_to_editor | `←` 返回编辑页：系统状态栏/导航栏恢复、白字深底可读 | PASS |
| H13_statusbar_white | 编辑页状态栏内容色 `#FFFFFF`、底色 `#121419` | PASS |
| H14_import_picker | `导入` → 系统文件选择器可选 txt/md | PASS |
| H15_import_done | 导入示例 TXT：`3 段 · 73 字`（空行折叠、状态提示 Toast） | PASS |
| H16_light_editor | 浅色主题编辑页（米色底） | PASS |
| H17_light_prompter | 浅色主题提词页：`#F4F1EA` 底 / `#1A1A1A` 字 | PASS |
| H18_clear_dialog | 清空二次确认对话框（取消 / 清空） | PASS |
| H19_cleared | 确认清空后回到 `0 段 · 0 字` | PASS |

补充实测：滚动到末尾自动停止并提示；返回键在提词页退出提词、在设置面板先关设置；不透明度滑块仅在小窗模式改变背景透明度（全屏不透明）；小窗切换由系统多任务触发（自动化手势未稳定复现，逻辑已由 `windowSizeChange` 与面积比判断实现）。

**已知边界**：模拟器截图经 `Emulator.exe -instance "Mate 90 Pro" -screenshot` 获取；模拟器不支持应用浮窗态（`recover/resize` 返回 `1300002`，悬浮链路以真机为准）；未做平板/折叠屏分栏专项适配（`deviceTypes` 已含 tablet，仅按全屏逻辑运行）。

**v1.1.x 悬浮链路（真机验收，CRS-AL00，HarmonyOS 7.0.0.130）**：华为签名 HAP（DevEco 自动签名材料 + hvigor 命令行产出）真机安装运行正常。真机验收结论：

| 验证项 | 结果 |
|---|---|
| 全屏态 `⛶`（`recover()` 入口）在手机上报 `801`，按设计 Toast 降级引导多任务手势 | PASS（预期降级） |
| 系统多任务小窗进入提词，`windowSizeChange` 判定浮窗态、布局自适应、背景半透明 | PASS（真机） |
| 顶部全宽拖动条拖动移动窗口 | PASS（真机） |
| 双指捏合缩放字号（连续多次不卡死） | PASS（真机，v1.1.3 修手势拆节点后） |
| 单击正文切换工具条 | PASS（真机） |
| 设置面板滑块拖动数值实时联动 | PASS（模拟器自动化回归：字号 34→41 实时刷新；v1.1.6 修 @Builder→@Component） |
| 进程存活、无 JSCRASH（卡死根因 `Pan not READY, ST:DETECTING` 已修） | PASS（hilog 复核） |

---

## 6. 后续路线（建议）

1. 闪控窗（floatView，API 26）：在 AppGallery Connect 申请 `FLOAT_VIEW` ACL 调试/发布 Profile 后启用 `pages/PrompterFloat.ets`，实现应用自建、可自由拖拽缩放的跨应用悬浮窗；
2. 语音跟随（接入 `@ohos.speechRecognizer` / 本地音频采集，需权限与用户授权说明）；
3. 不读提示标记、Markdown 原文高亮（移植桌面版 `cue_marks` / `markdown_format` 纯逻辑到 ArkTS）；
4. 多草稿与历史版本（`preferences` → 文件目录 `filesDir/drafts`）；
5. 与桌面版共享草稿：通过「分享 / 打开方式」或纯文本剪贴板互通。

---

## 7. 许可证

MIT License，见仓库根目录 [`LICENSE`](../LICENSE)。Copyright (c) 2026 ghz98315（作者主页：<https://github.com/ghz98315>）。
