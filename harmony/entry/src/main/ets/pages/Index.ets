import { abilityAccessCtrl, bundleManager, common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { fileIo, picker } from '@kit.CoreFileKit';
import { display, floatView, window } from '@kit.ArkUI';
import { BusinessError } from '@kit.BasicServicesKit';
import { hilog } from '@kit.PerformanceAnalysisKit';
import {
  clampInt,
  clampNumber,
  DARK_BG_COLOR,
  DARK_TEXT_COLOR,
  FONT_SIZE_DEFAULT,
  FONT_SIZE_MAX,
  FONT_SIZE_MIN,
  LETTER_SPACING_DEFAULT,
  LETTER_SPACING_MAX,
  LETTER_SPACING_MIN,
  LIGHT_BG_COLOR,
  LIGHT_TEXT_COLOR,
  LINE_SPACING_DEFAULT,
  LINE_SPACING_MAX,
  LINE_SPACING_MIN,
  OPACITY_DEFAULT,
  OPACITY_MAX,
  OPACITY_MIN,
  PARAGRAPH_DEFAULT,
  PARAGRAPH_MAX,
  PARAGRAPH_MIN,
  SPEED_DEFAULT,
  SPEED_MAX,
  SPEED_MIN,
  speedStepDelta,
  THEME_DARK,
  THEME_LIGHT,
  withAlpha
} from '../model/SettingsModel';
import { countChars, decodeTextBytes, parseParagraphs } from '../model/TextModel';

/** 设置面板滑块行：@Prop 随父组件状态同步，拖动时数值与滑块位置实时刷新 */
@Component
struct SliderRow {
  @Prop label: string = '';
  @Prop valueText: string = '';
  @Prop value: number = 0;
  @Prop min: number = 0;
  @Prop max: number = 0;
  @Prop step: number = 1;
  onChange: (v: number) => void = (_v: number) => {};

  build() {
    Column() {
      Row() {
        Text(this.label)
          .fontSize(14)
          .fontColor('#E8EAED')
        Blank()
        Text(this.valueText)
          .fontSize(13)
          .fontColor('#9AA0A6')
      }
      .width('100%')

      Slider({ value: this.value, min: this.min, max: this.max, step: this.step, style: SliderStyle.OutSet })
        .width('100%')
        .blockColor('#FFFFFF')
        .trackColor('#3A3F4B')
        .selectedColor(ACCENT)
        .onChange((v: number) => {
          this.onChange(v);
        })
    }
    .width('100%')
  }
}

const DOMAIN = 0x0000;
const TAG = 'Teleprompter';
const PREF_NAME = 'teleprompter_settings';

const KEY_DRAFT = 'draft';
const KEY_FONT_SIZE = 'font_size';
const KEY_LINE_SPACING = 'line_spacing';
const KEY_PARA_SPACING = 'para_spacing';
const KEY_LETTER_SPACING = 'letter_spacing';
const KEY_BG_OPACITY = 'bg_opacity';
const KEY_SPEED = 'speed';
const KEY_THEME = 'theme';
const KEY_FLOAT_W = 'float_w';
const KEY_FLOAT_H = 'float_h';
const KEY_FLOAT_X = 'float_x';
const KEY_FLOAT_Y = 'float_y';

const MAX_IMPORT_BYTES = 5 * 1024 * 1024;
const SAVE_DEBOUNCE_MS = 600;
const TOAST_MS = 1600;
const TICK_MS = 16;
const ACCENT = '#4C9C7A';
const TOP_OFFSET_RATIO = 0.26;
const BOTTOM_TAIL_RATIO = 0.6;
// 悬浮提词窗口：默认尺寸/边距/缩放范围（占屏幕比例）
const FLOAT_DEFAULT_W_RATIO = 0.62;
const FLOAT_DEFAULT_H_RATIO = 0.38;
const FLOAT_MARGIN_VP = 12;
const FLOAT_MIN_W_RATIO = 0.22;
const FLOAT_MIN_H_RATIO = 0.16;
const FLOAT_MAX_RATIO = 1.0;

@Entry
@Component
struct Index {
  // ---- 文稿 ----
  @State draft: string = '';
  @State paragraphs: string[] = [];
  // ---- 视图状态 ----
  @State inPrompter: boolean = false;
  @State playing: boolean = false;
  @State showToolbar: boolean = true;
  @State showSettings: boolean = false;
  @State toastText: string = '';
  // ---- 设置 ----
  @State fontSize: number = FONT_SIZE_DEFAULT;
  @State lineSpacing: number = LINE_SPACING_DEFAULT;
  @State paraSpacing: number = PARAGRAPH_DEFAULT;
  @State letterSpacing: number = LETTER_SPACING_DEFAULT;
  @State bgOpacity: number = OPACITY_DEFAULT;
  @State speed: number = SPEED_DEFAULT;
  @State theme: string = THEME_DARK;
  @State isFloating: boolean = false;
  @State isFloatMode: boolean = false;
  @State winWidthVp: number = 0;
  @State winHeightVp: number = 0;

  private pref: preferences.Preferences | null = null;
  private mainWin: window.Window | null = null;
  private scroller: ListScroller = new ListScroller();
  private tickTimer: number = -1;
  private lastTick: number = 0;
  private saveTimer: number = -1;
  private toastTimer: number = -1;
  private userTouching: boolean = false;
  private screenWidthPx: number = 0;
  private screenHeightPx: number = 0;
  private screenHeightVp: number = 640;
  private screenDensity: number = 3;
  private floatW: number = 0;
  private floatH: number = 0;
  private floatX: number = -1;
  private floatY: number = -1;
  private dragStartRect: window.Rect | null = null;
  private lastWinResizeMs: number = 0; // resize 节流：避免逐帧调用冲垮系统小窗会话
  private pinchStartFont: number = 16; // 捏合起始字号（内容级缩放基准）
  // 闪控窗（API 26 floatView）：真机悬浮提词的正式通道
  private floatViewCtrl: floatView.FloatViewController | null = null;
  @State floatViewActive: boolean = false;
  private floatViewStateCb: ((info: floatView.FloatViewStateChangeInfo) => void) | null = null;
  @State topInsetVp: number = 0;

  // ================= 生命周期 =================

  aboutToAppear(): void {
    this.initScreenMetrics();
    this.loadState();
    this.initWindow();
  }

  aboutToDisappear(): void {
    this.stopTick();
    if (this.saveTimer >= 0) {
      clearTimeout(this.saveTimer);
      this.saveTimer = -1;
    }
    if (this.toastTimer >= 0) {
      clearTimeout(this.toastTimer);
      this.toastTimer = -1;
    }
    this.saveNow();
    if (this.mainWin) {
      try {
        this.mainWin.off('windowSizeChange');
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'window off failed');
      }
    }
  }

  onBackPress(): boolean {
    if (this.showSettings) {
      this.showSettings = false;
      this.saveNow();
      return true;
    }
    if (this.inPrompter) {
      this.exitPrompter();
      return true;
    }
    this.saveNow();
    return false;
  }

  // ================= 初始化与持久化 =================

  private initScreenMetrics(): void {
    try {
      const d = display.getDefaultDisplaySync();
      this.screenWidthPx = d.width;
      this.screenHeightPx = d.height;
      const density = d.densityPixels > 0 ? d.densityPixels : 3;
      this.screenDensity = density;
      this.screenHeightVp = d.height / density;
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'display metrics failed');
    }
  }

  private initWindow(): void {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      window.getLastWindow(ctx).then((win: window.Window) => {
        this.mainWin = win;
        try {
          win.setWindowSystemBarProperties({
            statusBarColor: '#121419',
            navigationBarColor: '#000000',
            statusBarContentColor: '#FFFFFF',
            navigationBarContentColor: '#FFFFFF'
          }).catch((err: BusinessError) => {
            hilog.warn(DOMAIN, TAG, 'system bar style failed: %{public}s', JSON.stringify(err));
          });
        } catch (e) {
          hilog.warn(DOMAIN, TAG, 'system bar style failed');
        }
        try {
          win.on('windowSizeChange', (size: window.Size) => {
            this.updateFloating(size.width, size.height);
          });
          const props = win.getWindowProperties();
          this.updateFloating(props.windowRect.width, props.windowRect.height);
          let inset = 0;
          try {
            const cut = win.getWindowAvoidArea(window.AvoidAreaType.TYPE_CUTOUT);
            if (cut && cut.topRect.height > 0) {
              inset = cut.topRect.height;
            }
          } catch (e) {
            hilog.warn(DOMAIN, TAG, 'cutout avoid area failed');
          }
          if (inset === 0) {
            try {
              const sys = win.getWindowAvoidArea(window.AvoidAreaType.TYPE_SYSTEM);
              if (sys && sys.topRect.height > 0) {
                inset = sys.topRect.height;
              }
            } catch (e) {
              hilog.warn(DOMAIN, TAG, 'system avoid area failed');
            }
          }
          this.topInsetVp = inset / this.screenDensity;
        } catch (e) {
          hilog.warn(DOMAIN, TAG, 'window event bind failed');
        }
      }).catch((err: BusinessError) => {
        hilog.warn(DOMAIN, TAG, 'getLastWindow failed: %{public}s', JSON.stringify(err));
      });
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'initWindow failed');
    }
  }

  private updateFloating(width: number, height: number): void {
    if (this.screenWidthPx > 0 && this.screenHeightPx > 0) {
      const wRatio = width / this.screenWidthPx;
      const hRatio = height / this.screenHeightPx;
      if (this.isFloating) {
        // 已在浮窗态：仅当恢复到接近全屏才退出（滞回，避免边界抖动导致手势层闪烁）
        this.isFloating = !(wRatio >= 0.98 && hRatio >= 0.98);
      } else {
        this.isFloating = wRatio < 0.92 || hRatio < 0.92;
      }
    }
    if (this.screenDensity > 0) {
      this.winWidthVp = width / this.screenDensity;
      this.winHeightVp = height / this.screenDensity;
    }
    if (this.isFloatMode && width > 0 && height > 0) {
      this.floatW = width;
      this.floatH = height;
    }
  }

  private loadState(): void {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const p = preferences.getPreferencesSync(ctx, { name: PREF_NAME });
      this.pref = p;

      const draft = p.getSync(KEY_DRAFT, '');
      this.draft = typeof draft === 'string' ? draft : '';
      this.paragraphs = parseParagraphs(this.draft);

      const fs = p.getSync(KEY_FONT_SIZE, FONT_SIZE_DEFAULT);
      this.fontSize = clampInt(typeof fs === 'number' ? fs : FONT_SIZE_DEFAULT,
        FONT_SIZE_MIN, FONT_SIZE_MAX, FONT_SIZE_DEFAULT);
      const ls = p.getSync(KEY_LINE_SPACING, LINE_SPACING_DEFAULT);
      this.lineSpacing = clampNumber(typeof ls === 'number' ? ls : LINE_SPACING_DEFAULT,
        LINE_SPACING_MIN, LINE_SPACING_MAX, LINE_SPACING_DEFAULT);
      const ps = p.getSync(KEY_PARA_SPACING, PARAGRAPH_DEFAULT);
      this.paraSpacing = clampNumber(typeof ps === 'number' ? ps : PARAGRAPH_DEFAULT,
        PARAGRAPH_MIN, PARAGRAPH_MAX, PARAGRAPH_DEFAULT);
      const lts = p.getSync(KEY_LETTER_SPACING, LETTER_SPACING_DEFAULT);
      this.letterSpacing = clampNumber(typeof lts === 'number' ? lts : LETTER_SPACING_DEFAULT,
        LETTER_SPACING_MIN, LETTER_SPACING_MAX, LETTER_SPACING_DEFAULT);
      const op = p.getSync(KEY_BG_OPACITY, OPACITY_DEFAULT);
      this.bgOpacity = clampInt(typeof op === 'number' ? op : OPACITY_DEFAULT,
        OPACITY_MIN, OPACITY_MAX, OPACITY_DEFAULT);
      const sp = p.getSync(KEY_SPEED, SPEED_DEFAULT);
      this.speed = clampInt(typeof sp === 'number' ? sp : SPEED_DEFAULT,
        SPEED_MIN, SPEED_MAX, SPEED_DEFAULT);
      const th = p.getSync(KEY_THEME, THEME_DARK);
      this.theme = th === THEME_LIGHT ? THEME_LIGHT : THEME_DARK;

      const fw = p.getSync(KEY_FLOAT_W, 0);
      this.floatW = typeof fw === 'number' ? fw : 0;
      const fh = p.getSync(KEY_FLOAT_H, 0);
      this.floatH = typeof fh === 'number' ? fh : 0;
      const fx = p.getSync(KEY_FLOAT_X, -1);
      this.floatX = typeof fx === 'number' ? fx : -1;
      const fy = p.getSync(KEY_FLOAT_Y, -1);
      this.floatY = typeof fy === 'number' ? fy : -1;
    } catch (e) {
      hilog.error(DOMAIN, TAG, 'load state failed');
    }
  }

  private saveNow(): void {
    const p = this.pref;
    if (!p) {
      return;
    }
    try {
      p.putSync(KEY_DRAFT, this.draft);
      p.putSync(KEY_FONT_SIZE, this.fontSize);
      p.putSync(KEY_LINE_SPACING, this.lineSpacing);
      p.putSync(KEY_PARA_SPACING, this.paraSpacing);
      p.putSync(KEY_LETTER_SPACING, this.letterSpacing);
      p.putSync(KEY_BG_OPACITY, this.bgOpacity);
      p.putSync(KEY_SPEED, this.speed);
      p.putSync(KEY_THEME, this.theme);
      if (this.isFloatMode && this.floatW > 0 && this.floatH > 0) {
        p.putSync(KEY_FLOAT_W, this.floatW);
        p.putSync(KEY_FLOAT_H, this.floatH);
        p.putSync(KEY_FLOAT_X, this.floatX);
        p.putSync(KEY_FLOAT_Y, this.floatY);
      }
      p.flush().catch((err: BusinessError) => {
        hilog.warn(DOMAIN, TAG, 'flush failed: %{public}s', JSON.stringify(err));
      });
    } catch (e) {
      hilog.error(DOMAIN, TAG, 'save failed');
    }
  }

  private scheduleSave(): void {
    if (this.saveTimer >= 0) {
      clearTimeout(this.saveTimer);
    }
    this.saveTimer = setTimeout(() => {
      this.saveTimer = -1;
      this.saveNow();
    }, SAVE_DEBOUNCE_MS);
  }

  // ================= 颜色 =================

  private isLight(): boolean {
    return this.theme === THEME_LIGHT;
  }

  private pageBg(): string {
    return this.isLight() ? '#F0EDE4' : '#121419';
  }

  private cardBg(): string {
    return this.isLight() ? '#FFFFFF' : '#1C1F26';
  }

  private mainText(): string {
    return this.isLight() ? '#1A1A1A' : '#E8EAED';
  }

  private subText(): string {
    return this.isLight() ? '#5F6368' : '#9AA0A6';
  }

  private promptTextColor(): string {
    return this.isLight() ? LIGHT_TEXT_COLOR : DARK_TEXT_COLOR;
  }

  /** 提词背景：全屏固定不透明；小窗模式按“背景不透明度”半透明，透出后面的应用 */
  private prompterBg(): string {
    const base = this.isLight() ? LIGHT_BG_COLOR : DARK_BG_COLOR;
    return this.isFloating ? withAlpha(base, this.bgOpacity) : base;
  }

  // ================= 文稿操作 =================

  private statusText(): string {
    return `${this.paragraphs.length} 段 · ${countChars(this.draft)} 字`;
  }

  private onDraftChange(value: string): void {
    this.draft = value;
    this.paragraphs = parseParagraphs(value);
    this.scheduleSave();
  }

  private async importTxt(): Promise<void> {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const docPicker = new picker.DocumentViewPicker(ctx);
      const options = new picker.DocumentSelectOptions();
      options.maxSelectNumber = 1;
      options.fileSuffixFilters = ['文本文件|.txt', 'Markdown|.md'];
      const uris: string[] = await docPicker.select(options);
      if (!uris || uris.length === 0) {
        return;
      }
      const uri = uris[0];
      let file: fileIo.File | null = null;
      try {
        file = fileIo.openSync(uri, fileIo.OpenMode.READ_ONLY);
        const stat = fileIo.statSync(file.fd);
        if (stat.size <= 0) {
          this.showToast('文件内容为空');
          return;
        }
        if (stat.size > MAX_IMPORT_BYTES) {
          this.showToast('文件超过 5MB 上限');
          return;
        }
        const buffer = new ArrayBuffer(stat.size);
        const readLen = fileIo.readSync(file.fd, buffer);
        const text = decodeTextBytes(buffer.slice(0, readLen));
        if (text.trim().length === 0) {
          this.showToast('文件内容为空');
          return;
        }
        this.draft = text;
        this.paragraphs = parseParagraphs(text);
        this.saveNow();
        this.showToast(`已导入：${this.paragraphs.length} 段 · ${countChars(text)} 字`);
      } finally {
        if (file) {
          fileIo.closeSync(file);
        }
      }
    } catch (e) {
      const err = e as BusinessError;
      hilog.error(DOMAIN, TAG, 'import failed: %{public}s', JSON.stringify(err));
      this.showToast('导入失败');
    }
  }

  private confirmClear(): void {
    if (this.draft.length === 0) {
      return;
    }
    this.getUIContext().showAlertDialog({
      title: '清空文本',
      message: '确定清空当前全部文本吗？',
      autoCancel: true,
      primaryButton: {
        value: '取消',
        action: () => {
        }
      },
      secondaryButton: {
        value: '清空',
        fontColor: '#D9534F',
        action: () => {
          this.draft = '';
          this.paragraphs = [];
          this.saveNow();
        }
      }
    });
  }

  private showToast(msg: string): void {
    this.toastText = msg;
    if (this.toastTimer >= 0) {
      clearTimeout(this.toastTimer);
    }
    this.toastTimer = setTimeout(() => {
      this.toastTimer = -1;
      this.toastText = '';
    }, TOAST_MS);
  }

  // ================= 提词页与窗口 =================

  private enterPrompter(): void {
    if (this.paragraphs.length === 0) {
      this.showToast('请先输入或导入稿件');
      return;
    }
    this.saveNow();
    this.inPrompter = true;
    this.playing = false;
    this.showToolbar = true;
    this.showSettings = false;
    this.applyWindowForPrompter();
  }

  private async applyWindowForPrompter(): Promise<void> {
    const win = this.mainWin;
    if (!win) {
      return;
    }
    try {
      await win.setWindowLayoutFullScreen(true);
      await win.setWindowSystemBarEnable([]);
      await win.setWindowBackgroundColor('#00000000');
      await win.setWindowKeepScreenOn(true);
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'apply window failed');
    }
  }

  private exitPrompter(): void {
    this.stopTick();
    this.playing = false;
    this.showSettings = false;
    this.inPrompter = false;
    this.restoreWindow();
  }

  private async restoreWindow(): Promise<void> {
    const win = this.mainWin;
    if (!win) {
      return;
    }
    if (this.isFloatMode) {
      this.isFloatMode = false;
      try {
        await win.maximize();
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'restore maximize failed');
        try {
          await win.resize(this.screenWidthPx, this.screenHeightPx);
          await win.moveWindowTo(0, 0);
        } catch (e2) {
          hilog.warn(DOMAIN, TAG, 'restore float size failed');
        }
      }
    }
    try {
      await win.setWindowKeepScreenOn(false);
      await win.setWindowBackgroundColor(this.pageBg());
      await win.setWindowSystemBarEnable(['status', 'navigation']);
      await win.setWindowSystemBarProperties({
        statusBarColor: '#121419',
        navigationBarColor: '#000000',
        statusBarContentColor: '#FFFFFF',
        navigationBarContentColor: '#FFFFFF'
      });
      await win.setWindowLayoutFullScreen(false);
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'restore window failed');
    }
  }

  // ================= 悬浮提词模式 =================

  private clampFloatW(w: number): number {
    const lo = Math.max(240, Math.round(this.screenWidthPx * FLOAT_MIN_W_RATIO));
    const hi = Math.max(lo, Math.round(this.screenWidthPx * FLOAT_MAX_RATIO));
    return Math.min(Math.max(Math.round(w), lo), hi);
  }

  private clampFloatH(h: number): number {
    const lo = Math.max(200, Math.round(this.screenHeightPx * FLOAT_MIN_H_RATIO));
    const hi = Math.max(lo, Math.round(this.screenHeightPx * FLOAT_MAX_RATIO));
    return Math.min(Math.max(Math.round(h), lo), hi);
  }

  /** 申请 FLOAT_VIEW 动态权限（user_grant）：已授权直接通过，否则弹系统授权框 */
  private async requestFloatViewPermission(): Promise<boolean> {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const atManager = abilityAccessCtrl.createAtManager();
      try {
        const info = bundleManager.getBundleInfoForSelfSync(
          bundleManager.BundleFlag.GET_BUNDLE_INFO_WITH_APPLICATION);
        const status = await atManager.checkAccessToken(
          info.appInfo.accessTokenId, 'ohos.permission.FLOAT_VIEW');
        if (status === abilityAccessCtrl.GrantStatus.PERMISSION_GRANTED) {
          return true;
        }
      } catch (e) {
        // 尚未授权过，继续走弹窗申请
      }
      const result = await atManager.requestPermissionsFromUser(ctx, ['ohos.permission.FLOAT_VIEW']);
      const results = result?.authResults ?? [];
      return results.length > 0 && results.every((r: number) => r === 0);
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'request FLOAT_VIEW failed: %{public}s', JSON.stringify(e));
      return false;
    }
  }

  /** 闪控窗状态回调：STARTED 记激活；STOPPED 清理句柄 */
  private onFloatViewState(info: floatView.FloatViewStateChangeInfo): void {
    hilog.info(DOMAIN, TAG, 'floatView state: %{public}d', info.state);
    if (info.state === floatView.FloatViewState.STARTED) {
      this.floatViewActive = true;
      this.showToast('悬浮提词已开启，可回到桌面或其他应用使用');
      return;
    }
    if (info.state === floatView.FloatViewState.STOPPED) {
      this.floatViewActive = false;
      const ctrl = this.floatViewCtrl;
      const cb = this.floatViewStateCb;
      this.floatViewCtrl = null;
      this.floatViewStateCb = null;
      if (ctrl && cb) {
        try {
          ctrl.offStateChange(cb);
        } catch (e) {
          hilog.warn(DOMAIN, TAG, 'floatView offStateChange failed');
        }
      }
      this.showToast('悬浮提词已关闭');
    }
  }

  /**
   * 闪控窗路径（API 26 真机）：探测 → 授权 → create → 尺寸钳制 → 挂悬浮页 → start。
   * 设备不支持返回 false（转走主窗 recover 路径）；授权拒绝或启动失败返回 true（不再降级）。
   */
  private async enterFloatViewWindow(): Promise<boolean> {
    if (this.floatViewCtrl || this.floatViewActive) {
      this.showToast('悬浮提词已在运行');
      return true;
    }
    try {
      if (!floatView.isFloatViewEnabled()) {
        return false;
      }
    } catch (e) {
      return false;
    }
    const granted = await this.requestFloatViewPermission();
    if (!granted) {
      // 未声明 ACL 或用户拒绝：转走主窗 recover 路径（多任务手势引导）
      hilog.warn(DOMAIN, TAG, 'FLOAT_VIEW not granted, fallback');
      return false;
    }
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const config: floatView.FloatViewConfiguration = {
        context: ctx,
        templateType: floatView.FloatViewTemplateType.ROUNDED_RECTANGLE
      };
      const ctrl = await floatView.create(config);
      this.floatViewCtrl = ctrl;
      const density = this.screenDensity > 0 ? this.screenDensity : 3;
      const sw = this.screenWidthPx > 0 ? this.screenWidthPx : Math.round(360 * density);
      const sh = this.screenHeightPx > 0 ? this.screenHeightPx : Math.round(800 * density);
      let w = this.floatW > 0 ? this.floatW : Math.round(sw * FLOAT_DEFAULT_W_RATIO);
      let h = this.floatH > 0 ? this.floatH : Math.round(sh * FLOAT_DEFAULT_H_RATIO);
      try {
        const limits = floatView.getFloatViewLimits(floatView.FloatViewTemplateType.ROUNDED_RECTANGLE);
        const minW = limits.minSize.width > 0 ? limits.minSize.width : 240;
        const minH = limits.minSize.height > 0 ? limits.minSize.height : 200;
        const maxW = limits.maxSize.width > 0 ? limits.maxSize.width : sw;
        const maxH = limits.maxSize.height > 0 ? limits.maxSize.height : sh;
        w = Math.min(Math.max(w, minW), maxW);
        h = Math.min(Math.max(h, minH), maxH);
      } catch (e) {
        w = Math.max(240, Math.min(w, sw));
        h = Math.max(200, Math.min(h, sh));
      }
      const size: window.Size = { width: Math.round(w), height: Math.round(h) };
      await ctrl.setWindowSize(size);
      await ctrl.setUIContext('pages/PrompterFloat');
      const cb = (info: floatView.FloatViewStateChangeInfo): void => {
        this.onFloatViewState(info);
      };
      ctrl.onStateChange(cb);
      this.floatViewStateCb = cb;
      await ctrl.start();
      this.floatW = size.width;
      this.floatH = size.height;
      this.scheduleSave();
      return true;
    } catch (err) {
      hilog.warn(DOMAIN, TAG, 'floatView enter failed: %{public}s', JSON.stringify(err));
      this.floatViewCtrl = null;
      this.floatViewStateCb = null;
      this.floatViewActive = false;
      return false;
    }
  }

  private async enterFloatPrompter(): Promise<void> {
    // 路径 1：闪控窗（API 26 真机悬浮，系统托管拖动/缩放/关闭）
    const floatOk = await this.enterFloatViewWindow();
    if (floatOk) {
      return;
    }
    // 路径 2：主窗自由多窗 recover（平板/PC）；不支持则降级 Toast
    const win = this.mainWin;
    if (!win) {
      return;
    }
    const sw = this.screenWidthPx;
    const sh = this.screenHeightPx;
    const density = this.screenDensity;
    const w = this.clampFloatW(this.floatW > 0 ? this.floatW : sw * FLOAT_DEFAULT_W_RATIO);
    const h = this.clampFloatH(this.floatH > 0 ? this.floatH : sh * FLOAT_DEFAULT_H_RATIO);
    let x = this.floatX >= 0 ? this.floatX : Math.round(sw - w - FLOAT_MARGIN_VP * density);
    let y = this.floatY >= 0 ? this.floatY : Math.round(sh * 0.55);
    x = Math.min(Math.max(x, 0), Math.max(0, sw - w));
    y = Math.min(Math.max(y, Math.round(this.topInsetVp * density)), Math.max(0, sh - h));
    try {
      // recover()：从全屏/最大化态切到悬浮窗态（悬浮态下 resize/move 才被允许）
      try {
        await win.recover();
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'recover failed: %{public}s', JSON.stringify(e));
      }
      try {
        await win.resize(w, h);
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'float resize failed: %{public}s', JSON.stringify(e));
      }
      try {
        await win.moveWindowTo(x, y);
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'float move failed');
      }
      try {
        await win.setWindowLayoutFullScreen(false);
        await win.setWindowSystemBarEnable(['status', 'navigation']);
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'float bar restore failed');
      }
      // 以窗口实际尺寸判定是否成功进入悬浮态
      let rect: window.Rect | null = null;
      try {
        rect = win.getWindowProperties().windowRect;
      } catch (e) {
        rect = null;
      }
      const floating = !!rect && this.screenWidthPx > 0 &&
        (rect.width < this.screenWidthPx * 0.92 || rect.height < this.screenHeightPx * 0.92);
      if (!floating) {
        this.showToast('请从多任务界面长按本应用卡片，选择「悬浮窗」进入小窗提词');
        return;
      }
      this.isFloatMode = true;
      this.floatW = w;
      this.floatH = h;
      this.floatX = x;
      this.floatY = y;
      this.showToolbar = true;
      this.resetTop();
      this.scheduleSave();
      this.showToast('悬浮模式：拖工具条移动 · 右下角缩放');
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'enter float failed: %{public}s', JSON.stringify(e));
      this.showToast('进入悬浮模式失败');
    }
  }

  private async exitFloatPrompter(): Promise<void> {
    // 闪控窗运行中：关闭闪控窗，主窗保持原状（状态回调里清理句柄）
    if (this.floatViewCtrl) {
      try {
        this.floatViewCtrl.stop().catch((err: BusinessError) => {
          hilog.warn(DOMAIN, TAG, 'floatView stop failed: %{public}s', JSON.stringify(err));
        });
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'floatView stop throw');
      }
      return;
    }
    const win = this.mainWin;
    if (!win) {
      return;
    }
    this.isFloatMode = false;
    // maximize()：从悬浮态回到全屏/最大化态；失败时兜底 resize 回屏幕尺寸
    try {
      await win.maximize();
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'maximize failed');
      try {
        await win.resize(this.screenWidthPx, this.screenHeightPx);
        await win.moveWindowTo(0, 0);
      } catch (e2) {
        hilog.warn(DOMAIN, TAG, 'exit float resize failed');
      }
    }
    await this.applyWindowForPrompter();
  }

  private toggleFloatPrompter(): void {
    if (this.isFloatMode || this.floatViewActive || this.floatViewCtrl) {
      this.exitFloatPrompter();
    } else {
      this.enterFloatPrompter();
    }
  }

  private onFloatGestureStart(): void {
    const win = this.mainWin;
    if (!win || (!this.isFloatMode && !this.isFloating)) {
      return;
    }
    try {
      this.dragStartRect = win.getWindowProperties().windowRect;
    } catch (e) {
      this.dragStartRect = null;
    }
  }

  /** 工具条拖动：移动窗口位置（应用内悬浮态或系统自由窗口态均可用） */
  private onToolbarDragUpdate(event: GestureEvent): void {
    const win = this.mainWin;
    if (!win || (!this.isFloatMode && !this.isFloating) || !this.dragStartRect) {
      return;
    }
    const sw = this.screenWidthPx;
    const sh = this.screenHeightPx;
    const dx = Math.round(event.offsetX * this.screenDensity);
    const dy = Math.round(event.offsetY * this.screenDensity);
    const x = Math.min(Math.max(this.dragStartRect.left + dx, 0), Math.max(0, sw - this.dragStartRect.width));
    const y = Math.min(Math.max(this.dragStartRect.top + dy, 0), Math.max(0, sh - this.dragStartRect.height));
    try {
      win.moveWindowTo(x, y);
    } catch (e) {
      // 系统托管时忽略
    }
  }

  /** 右下角手柄拖动：缩放窗口（仅应用自建悬浮窗态；系统小窗由系统托管，禁止调 resize） */
  private onCornerResizeUpdate(event: GestureEvent): void {
    const win = this.mainWin;
    if (!win || !this.isFloatMode || !this.dragStartRect) {
      return;
    }
    if (Date.now() - this.lastWinResizeMs < 100) {
      return;
    }
    this.lastWinResizeMs = Date.now();
    const dx = Math.round(event.offsetX * this.screenDensity);
    const dy = Math.round(event.offsetY * this.screenDensity);
    const w = this.clampFloatW(this.dragStartRect.width + dx);
    const h = this.clampFloatH(this.dragStartRect.height + dy);
    try {
      win.resize(w, h);
    } catch (e) {
      // 忽略瞬时失败
    }
  }

  /** 双指捏合：内容级缩放（改字号）。系统小窗的窗口几何由系统托管，应用调 resize 会破坏输入路由导致假死，故不再缩窗口 */
  private onPinchResizeUpdate(event: GestureEvent): void {
    if (!this.isFloatMode && !this.isFloating) {
      return;
    }
    const size = Math.round(this.pinchStartFont * event.scale);
    this.fontSize = Math.min(64, Math.max(12, size));
    this.scheduleSave();
  }

  private onFloatGestureEnd(): void {
    const win = this.mainWin;
    if (win && (this.isFloatMode || this.isFloating)) {
      try {
        const r = win.getWindowProperties().windowRect;
        this.floatW = r.width;
        this.floatH = r.height;
        this.floatX = r.left;
        this.floatY = r.top;
      } catch (e) {
        hilog.warn(DOMAIN, TAG, 'read float rect failed');
      }
      this.scheduleSave();
    }
    this.dragStartRect = null;
  }

  // ================= 滚动控制 =================

  private togglePlay(): void {
    if (this.playing) {
      this.stopTick();
      this.playing = false;
      return;
    }
    this.playing = true;
    this.startTick();
  }

  private startTick(): void {
    this.stopTick();
    this.lastTick = Date.now();
    this.tickTimer = setInterval(() => {
      this.onTick();
    }, TICK_MS);
  }

  private stopTick(): void {
    if (this.tickTimer >= 0) {
      clearInterval(this.tickTimer);
      this.tickTimer = -1;
    }
  }

  private onTick(): void {
    if (!this.playing || this.userTouching || !this.inPrompter) {
      this.lastTick = Date.now();
      return;
    }
    const now = Date.now();
    let dt = now - this.lastTick;
    this.lastTick = now;
    if (dt <= 0) {
      return;
    }
    if (dt > 200) {
      dt = 200;
    }
    const dy = this.speed * dt / 1000;
    if (dy <= 0) {
      return;
    }
    try {
      this.scroller.scrollBy(0, dy);
    } catch (e) {
      // 列表尚未挂载时忽略
    }
  }

  private onReachEnd(): void {
    if (this.playing) {
      this.stopTick();
      this.playing = false;
      this.showToast('已到末尾');
    }
  }

  private onPrompterTouch(event: TouchEvent): void {
    if (event.type === TouchType.Down) {
      this.userTouching = true;
    } else if (event.type === TouchType.Up || event.type === TouchType.Cancel) {
      this.userTouching = false;
      this.lastTick = Date.now();
    }
  }

  private resetTop(): void {
    try {
      this.scroller.scrollEdge(Edge.Top);
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'scroll top failed');
    }
    this.lastTick = Date.now();
  }

  private adjustSpeed(direction: number): void {
    const delta = speedStepDelta(this.speed, direction);
    const next = clampInt(this.speed + delta, SPEED_MIN, SPEED_MAX, SPEED_DEFAULT);
    if (next !== this.speed) {
      this.speed = next;
      this.scheduleSave();
    }
  }


  /** 当前窗口高度（vp）：全屏时≈屏幕高度，悬浮时为窗口实际高度 */
  private viewHeightVp(): number {
    return this.winHeightVp > 0 ? this.winHeightVp : this.screenHeightVp;
  }

  private firstOffsetVp(): number {
    return this.viewHeightVp() * TOP_OFFSET_RATIO;
  }

  /** 工具条顶部位置：全屏避开挖孔/状态栏安全区；悬浮小窗用固定小边距 */
  private toolbarTopVp(): number {
    return this.isFloating ? 8 : this.topInsetVp + 10;
  }

  /** 背景色完全透明版本（用于顶部渐变遮罩） */
  private transparentBg(): string {
    const base = this.isLight() ? LIGHT_BG_COLOR : DARK_BG_COLOR;
    return '#00' + base.substring(1);
  }

  // ================= UI =================

  build() {
    Stack() {
      if (this.inPrompter) {
        this.PrompterView()
      } else {
        this.EditorView()
      }
      if (this.showSettings) {
        this.SettingsOverlay()
      }
      if (this.toastText.length > 0) {
        this.ToastView()
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.inPrompter ? this.prompterBg() : this.pageBg())
  }

  @Builder
  EditorView() {
    Column() {
      Row() {
        Text('轻量提词器')
          .fontSize(20)
          .fontWeight(FontWeight.Bold)
          .fontColor(this.mainText())
        Blank()
        Text(this.statusText())
          .fontSize(12)
          .fontColor(this.subText())
      }
      .width('100%')
      .padding({ left: 16, right: 16, top: 12, bottom: 8 })

      TextArea({ text: this.draft, placeholder: '在此粘贴或输入逐字稿…\n每个非空行算作一个自然段' })
        .width('100%')
        .layoutWeight(1)
        .fontSize(17)
        .fontColor(this.mainText())
        .placeholderColor(this.subText())
        .backgroundColor(this.cardBg())
        .borderRadius(12)
        .padding(14)
        .margin({ left: 12, right: 12 })
        .onChange((value: string) => {
          this.onDraftChange(value);
        })

      Row({ space: 8 }) {
        Button('导入')
          .fontSize(14)
          .height(42)
          .layoutWeight(1)
          .backgroundColor(this.cardBg())
          .fontColor(this.mainText())
          .onClick(() => {
            this.importTxt();
          })
        Button('清空')
          .fontSize(14)
          .height(42)
          .layoutWeight(1)
          .backgroundColor(this.cardBg())
          .fontColor(this.mainText())
          .onClick(() => {
            this.confirmClear();
          })
        Button('设置')
          .fontSize(14)
          .height(42)
          .layoutWeight(1)
          .backgroundColor(this.cardBg())
          .fontColor(this.mainText())
          .onClick(() => {
            this.showSettings = true;
          })
        Button('开始提词 ▶')
          .fontSize(14)
          .height(42)
          .layoutWeight(1.6)
          .backgroundColor(ACCENT)
          .fontColor('#FFFFFF')
          .onClick(() => {
            this.enterPrompter();
          })
      }
      .width('100%')
      .padding({ left: 12, right: 12, top: 10, bottom: 14 })
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.pageBg())
  }

  @Builder
  ToolbarButtons() {
    Button('←')
      .fontSize(16)
      .height(38)
      .width(44)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.exitPrompter();
      })
    Button(this.playing ? '⏸' : '▶')
      .fontSize(16)
      .height(38)
      .width(44)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.togglePlay();
      })
    Button('−')
      .fontSize(18)
      .height(38)
      .width(40)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.adjustSpeed(-1);
      })
    Text(`${this.speed}`)
      .fontSize(14)
      .fontColor('#FFFFFF')
      .width(34)
      .textAlign(TextAlign.Center)
    Button('+')
      .fontSize(18)
      .height(38)
      .width(40)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.adjustSpeed(1);
      })
    Button('↻')
      .fontSize(16)
      .height(38)
      .width(44)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.resetTop();
      })
    Button('Aa')
      .fontSize(15)
      .height(38)
      .width(46)
      .padding(0)
      .backgroundColor('#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.showSettings = true;
      })
    Button(this.isFloatMode || this.floatViewActive ? '▢' : '⛶')
      .fontSize(15)
      .height(38)
      .width(44)
      .padding(0)
      .backgroundColor(this.isFloatMode ? ACCENT : '#33000000')
      .fontColor('#FFFFFF')
      .onClick(() => {
        this.toggleFloatPrompter();
      })
  }

  @Builder
  PrompterView() {
    Stack({ alignContent: Alignment.Top }) {
      List({ scroller: this.scroller }) {
        ForEach(this.paragraphs, (para: string, index: number) => {
          ListItem() {
            Column() {
              if (index === 0) {
                Blank().height(this.firstOffsetVp())
              }
              Text(para)
                .width('100%')
                .fontSize(this.fontSize)
                .fontColor(this.promptTextColor())
                .lineHeight(this.fontSize * this.lineSpacing)
                .letterSpacing(this.letterSpacing)
                .fontWeight(FontWeight.Medium)
                .textAlign(TextAlign.Start)
                .margin({ bottom: this.paraSpacing * this.fontSize })
            }
            .width('100%')
            .padding({ left: 22, right: 22 })
          }
        }, (para: string, index: number) => {
          const first = para.length > 0 ? para.charCodeAt(0) : 0;
          const last = para.length > 0 ? para.charCodeAt(para.length - 1) : 0;
          return `${index}_${para.length}_${first}_${last}`;
        })
        ListItem() {
          Column() {
            Blank().height(this.viewHeightVp() * BOTTOM_TAIL_RATIO)
          }
          .width('100%')
        }
      }
      .width('100%')
      .height('100%')
      .scrollBar(BarState.Off)
      .edgeEffect(EdgeEffect.None)
      .onReachEnd(() => {
        this.onReachEnd();
      })
      .onTouch((event: TouchEvent) => {
        this.onPrompterTouch(event);
      })
      .onClick(() => {
        this.showToolbar = !this.showToolbar;
      })

      Column()
        .width('100%')
        .height(this.toolbarTopVp() + 80)
        .linearGradient({
          direction: GradientDirection.Bottom,
          colors: [[this.prompterBg(), 0.0], [this.prompterBg(), 0.6], [this.transparentBg(), 1.0]]
        })
        .hitTestBehavior(HitTestMode.None)

      // 浮窗态：内容手势层——单指拖动移动窗口、单击切换工具条
      // 注意：Pan 与 Pinch 必须挂在不同节点（GestureGroup 并行组会让 Pan 识别器卡死在 DETECTING）
      if (this.isFloating || this.isFloatMode) {
        Column()
          .width('100%')
          .height('100%')
          .onTouch((event: TouchEvent) => {
            this.onPrompterTouch(event);
          })
          .onClick(() => {
            this.showToolbar = !this.showToolbar;
          })
          .gesture(PanGesture({ fingers: 1, direction: PanDirection.All })
            .onActionStart(() => {
              this.onFloatGestureStart();
            })
            .onActionUpdate((event: GestureEvent) => {
              this.onToolbarDragUpdate(event);
            })
            .onActionEnd(() => {
              this.onFloatGestureEnd();
            }))
      }

      if (this.showToolbar) {
        if (this.isFloating || this.isFloatMode) {
          // 浮窗态：全宽拖动条——从窗口顶边到工具条底部整块区域都能拖动窗口
          Column() {
            Row({ space: 4 }) {
              this.ToolbarButtons()
            }
            .padding({ left: 8, right: 8, top: 6, bottom: 6 })
            .backgroundColor('#99000000')
            .borderRadius(22)
          }
          .width('100%')
          .alignItems(HorizontalAlign.Center)
          .padding({ top: this.toolbarTopVp(), bottom: 6 })
          .gesture(PanGesture({ fingers: 1, direction: PanDirection.All })
            .onActionStart(() => {
              this.onFloatGestureStart();
            })
            .onActionUpdate((event: GestureEvent) => {
              this.onToolbarDragUpdate(event);
            })
            .onActionEnd(() => {
              this.onFloatGestureEnd();
            }))
        } else {
          Row({ space: 4 }) {
            this.ToolbarButtons()
          }
          .padding({ left: 8, right: 8, top: 6, bottom: 6 })
          .backgroundColor('#99000000')
          .borderRadius(22)
          .margin({ top: this.toolbarTopVp() })
          .gesture(PanGesture({ fingers: 1, direction: PanDirection.All })
            .onActionStart(() => {
              this.onFloatGestureStart();
            })
            .onActionUpdate((event: GestureEvent) => {
              this.onToolbarDragUpdate(event);
            })
            .onActionEnd(() => {
              this.onFloatGestureEnd();
            }))
        }
      }

      // ⤡ 手柄仅在应用自建悬浮窗态显示；系统小窗的缩放由系统托管（拖窗口边角），应用不可调 resize
      if (this.isFloatMode) {
        Column() {
          Text('⤡')
            .fontSize(18)
            .fontColor('#FFFFFF')
        }
        .width(48)
        .height(48)
        .borderRadius(24)
        .backgroundColor('#66000000')
        .justifyContent(FlexAlign.Center)
        .position({ x: this.winWidthVp - 58, y: this.winHeightVp - 68 })
        .gesture(PanGesture({ fingers: 1, direction: PanDirection.All })
          .onActionStart(() => {
            this.onFloatGestureStart();
          })
          .onActionUpdate((event: GestureEvent) => {
            this.onCornerResizeUpdate(event);
          })
          .onActionEnd(() => {
            this.onFloatGestureEnd();
          }))
      }
    }
    .width('100%')
    .height('100%')
    // 双指捏合缩放字号：挂在页面根节点（与内容层 Pan 不同节点，避免识别器互相卡死）
    .gesture(PinchGesture({ fingers: 2 })
      .onActionStart(() => {
        this.pinchStartFont = this.fontSize;
      })
      .onActionUpdate((event: GestureEvent) => {
        this.onPinchResizeUpdate(event);
      }))
  }

  @Builder
  SettingsOverlay() {
    Stack() {
      Column()
        .width('100%')
        .height('100%')
        .backgroundColor('#99000000')
        .onClick(() => {
          this.showSettings = false;
          this.saveNow();
        })

      Column() {
        Row() {
          Text('提词设置')
            .fontSize(18)
            .fontWeight(FontWeight.Bold)
            .fontColor('#E8EAED')
          Blank()
          Button('完成')
            .fontSize(14)
            .height(34)
            .backgroundColor(ACCENT)
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.showSettings = false;
              this.saveNow();
            })
        }
        .width('100%')
        .margin({ bottom: 6 })

        Scroll() {
          Column({ space: 12 }) {
            SliderRow({
              label: '字号',
              valueText: `${Math.round(this.fontSize)}`,
              value: this.fontSize,
              min: FONT_SIZE_MIN,
              max: FONT_SIZE_MAX,
              step: 1,
              onChange: (v: number) => {
                this.fontSize = Math.round(v);
                this.scheduleSave();
              }
            })
            SliderRow({
              label: '行距',
              valueText: this.lineSpacing.toFixed(1),
              value: this.lineSpacing,
              min: LINE_SPACING_MIN,
              max: LINE_SPACING_MAX,
              step: 0.1,
              onChange: (v: number) => {
                this.lineSpacing = Math.round(v * 10) / 10;
                this.scheduleSave();
              }
            })
            SliderRow({
              label: '段距',
              valueText: this.paraSpacing.toFixed(1),
              value: this.paraSpacing,
              min: PARAGRAPH_MIN,
              max: PARAGRAPH_MAX,
              step: 0.1,
              onChange: (v: number) => {
                this.paraSpacing = Math.round(v * 10) / 10;
                this.scheduleSave();
              }
            })
            SliderRow({
              label: '字距',
              valueText: this.letterSpacing.toFixed(1),
              value: this.letterSpacing,
              min: LETTER_SPACING_MIN,
              max: LETTER_SPACING_MAX,
              step: 0.5,
              onChange: (v: number) => {
                this.letterSpacing = Math.round(v * 10) / 10;
                this.scheduleSave();
              }
            })
            SliderRow({
              label: '滚动速度 (vp/s)',
              valueText: `${this.speed}`,
              value: this.speed,
              min: SPEED_MIN,
              max: SPEED_MAX,
              step: 1,
              onChange: (v: number) => {
                this.speed = Math.round(v);
                this.scheduleSave();
              }
            })
            SliderRow({
              label: '背景不透明度 (%)',
              valueText: `${this.bgOpacity}`,
              value: this.bgOpacity,
              min: OPACITY_MIN,
              max: OPACITY_MAX,
              step: 5,
              onChange: (v: number) => {
                this.bgOpacity = Math.round(v);
                this.scheduleSave();
              }
            })
            Text('背景不透明度仅在小窗模式下生效（全屏提词时背景固定不透明）')
              .fontSize(12)
              .fontColor('#9AA0A6')
              .width('100%')

            Row({ space: 10 }) {
              Text('配色')
                .fontSize(14)
                .fontColor('#E8EAED')
                .layoutWeight(1)
              Button('深色')
                .fontSize(14)
                .height(36)
                .backgroundColor(this.theme === THEME_DARK ? ACCENT : '#2A2F3A')
                .fontColor('#FFFFFF')
                .onClick(() => {
                  this.theme = THEME_DARK;
                  this.scheduleSave();
                })
              Button('浅色')
                .fontSize(14)
                .height(36)
                .backgroundColor(this.theme === THEME_LIGHT ? ACCENT : '#2A2F3A')
                .fontColor('#FFFFFF')
                .onClick(() => {
                  this.theme = THEME_LIGHT;
                  this.scheduleSave();
                })
            }
            .width('100%')
          }
          .width('100%')
        }
        .width('100%')
        .layoutWeight(1)
        .scrollBar(BarState.Off)
      }
      .width('90%')
      .constraintSize({ maxHeight: '80%' })
      .padding(18)
      .backgroundColor('#1B1E26')
      .borderRadius(18)
      .onClick(() => {
        // 消费面板内点击，避免穿透到遮罩关闭
      })
    }
    .width('100%')
    .height('100%')
  }

  @Builder
  ToastView() {
    Column() {
      Text(this.toastText)
        .fontSize(14)
        .fontColor('#FFFFFF')
        .padding({ left: 16, right: 16, top: 8, bottom: 8 })
        .backgroundColor('#CC000000')
        .borderRadius(18)
    }
    .width('100%')
    .height('100%')
    .justifyContent(FlexAlign.End)
    .alignItems(HorizontalAlign.Center)
    .padding({ bottom: 70 })
    .hitTestBehavior(HitTestMode.None)
  }
}

