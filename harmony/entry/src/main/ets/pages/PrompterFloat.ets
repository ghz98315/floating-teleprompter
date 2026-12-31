/**
 * 闪控窗悬浮提词页（API 26 floatView）。
 * 挂载在系统闪控窗内显示：窗口拖动、缩放、关闭均由系统标题栏托管，
 * 本页只保留提词最小操作集：播放/暂停、速度加减、回顶、字号加减。
 * 文稿与设置读取主应用同一份 preferences，改动实时落盘。
 */
import { common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { window } from '@kit.ArkUI';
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
  LIGHT_BG_COLOR,
  LIGHT_TEXT_COLOR,
  LINE_SPACING_DEFAULT,
  OPACITY_DEFAULT,
  OPACITY_MIN,
  OPACITY_MAX,
  PARAGRAPH_DEFAULT,
  PARAGRAPH_MIN,
  PARAGRAPH_MAX,
  LINE_SPACING_MIN,
  LINE_SPACING_MAX,
  LETTER_SPACING_MIN,
  LETTER_SPACING_MAX,
  SPEED_DEFAULT,
  SPEED_MAX,
  SPEED_MIN,
  THEME_DARK,
  THEME_LIGHT,
  withAlpha,
  speedStepDelta
} from '../model/SettingsModel';
import { parseParagraphs } from '../model/TextModel';

const DOMAIN = 0x0000;
const TAG = 'TeleprompterFloat';
const PREF_NAME = 'teleprompter_settings';
const KEY_DRAFT = 'draft';
const KEY_FONT_SIZE = 'font_size';
const KEY_LINE_SPACING = 'line_spacing';
const KEY_PARA_SPACING = 'para_spacing';
const KEY_LETTER_SPACING = 'letter_spacing';
const KEY_BG_OPACITY = 'bg_opacity';
const KEY_SPEED = 'speed';
const KEY_THEME = 'theme';

const TOAST_MS = 1600;
const TICK_MS = 16;
const ACCENT = '#4C9C7A';
const TOP_OFFSET_RATIO = 0.26;
const BOTTOM_TAIL_RATIO = 0.6;
const FONT_STEP = 2;

@Entry
@Component
struct PrompterFloat {
  // ---- 内容 ----
  @State paragraphs: string[] = [];
  // ---- 视图状态 ----
  @State playing: boolean = false;
  @State showToolbar: boolean = true;
  @State toastText: string = '';
  // ---- 设置 ----
  @State fontSize: number = FONT_SIZE_DEFAULT;
  @State lineSpacing: number = LINE_SPACING_DEFAULT;
  @State paraSpacing: number = PARAGRAPH_DEFAULT;
  @State letterSpacing: number = LETTER_SPACING_DEFAULT;
  @State bgOpacity: number = OPACITY_DEFAULT;
  @State speed: number = SPEED_DEFAULT;
  @State theme: string = THEME_DARK;
  // ---- 窗口实际尺寸（vp，由 onAreaChange 回填） ----
  @State viewW: number = 300;
  @State viewH: number = 400;

  private pref: preferences.Preferences | null = null;
  private scroller: ListScroller = new ListScroller();
  private tickTimer: number = -1;
  private lastTick: number = 0;
  private saveTimer: number = -1;
  private toastTimer: number = -1;
  private userTouching: boolean = false;

  // ================= 生命周期 =================

  aboutToAppear(): void {
    this.loadState();
    this.keepScreenOnForFloatWindow();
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
  }

  /** 闪控窗常亮：尝试对本窗（getLastWindow 命中闪控窗）开启屏幕常亮，失败不影响运行 */
  private keepScreenOnForFloatWindow(): void {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      window.getLastWindow(ctx).then((win: window.Window) => {
        win.setWindowKeepScreenOn(true).catch((err: BusinessError) => {
          hilog.warn(DOMAIN, TAG, 'float keepScreenOn failed: %{public}s', JSON.stringify(err));
        });
      }).catch((err: BusinessError) => {
        hilog.warn(DOMAIN, TAG, 'float getLastWindow failed: %{public}s', JSON.stringify(err));
      });
    } catch (e) {
      hilog.warn(DOMAIN, TAG, 'float keepScreenOn init failed');
    }
  }

  // ================= 状态读写 =================

  private loadState(): void {
    try {
      const ctx = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const p = preferences.getPreferencesSync(ctx, { name: PREF_NAME });
      this.pref = p;

      const draft = p.getSync(KEY_DRAFT, '');
      this.paragraphs = parseParagraphs(typeof draft === 'string' ? draft : '');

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
      p.putSync(KEY_FONT_SIZE, this.fontSize);
      p.putSync(KEY_SPEED, this.speed);
      p.flush().catch((err: BusinessError) => {
        hilog.warn(DOMAIN, TAG, 'flush failed: %{public}s', JSON.stringify(err));
      });
    } catch (e) {
      hilog.error(DOMAIN, TAG, 'save failed');
    }
  }

  // ================= 颜色 =================

  private isLight(): boolean {
    return this.theme === THEME_LIGHT;
  }

  private promptTextColor(): string {
    return this.isLight() ? LIGHT_TEXT_COLOR : DARK_TEXT_COLOR;
  }

  /** 闪控窗背景：始终按“背景不透明度”半透明，透出后面的应用 */
  private prompterBg(): string {
    const base = this.isLight() ? LIGHT_BG_COLOR : DARK_BG_COLOR;
    return withAlpha(base, this.bgOpacity);
  }

  private transparentBg(): string {
    const base = this.isLight() ? LIGHT_BG_COLOR : DARK_BG_COLOR;
    return '#00' + base.substring(1);
  }

  private emptyHintColor(): string {
    return this.isLight() ? '#8A8A8A' : '#6E737B';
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
    if (!this.playing || this.userTouching) {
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
      this.saveNow();
    }
  }

  private adjustFont(direction: number): void {
    const next = clampInt(this.fontSize + direction * FONT_STEP,
      FONT_SIZE_MIN, FONT_SIZE_MAX, FONT_SIZE_DEFAULT);
    if (next !== this.fontSize) {
      this.fontSize = next;
      this.saveNow();
    }
  }

  // ================= 布局辅助 =================

  private firstOffsetVp(): number {
    return this.viewH * TOP_OFFSET_RATIO;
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

  // ================= UI =================

  build() {
    Stack({ alignContent: Alignment.Top }) {
      if (this.paragraphs.length === 0) {
        Column() {
          Text('暂无稿件')
            .fontSize(16)
            .fontColor(this.emptyHintColor())
          Text('请回到主应用输入或导入稿件')
            .fontSize(12)
            .fontColor(this.emptyHintColor())
            .margin({ top: 6 })
        }
        .width('100%')
        .justifyContent(FlexAlign.Center)
        .height('100%')
      } else {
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
              .padding({ left: 16, right: 16 })
            }
          }, (para: string, index: number) => {
            const first = para.length > 0 ? para.charCodeAt(0) : 0;
            const last = para.length > 0 ? para.charCodeAt(para.length - 1) : 0;
            return `${index}_${para.length}_${first}_${last}`;
          })
          ListItem() {
            Column() {
              Blank().height(this.viewH * BOTTOM_TAIL_RATIO)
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
      }

      if (this.paragraphs.length > 0 && this.showToolbar) {
        Row({ space: 3 }) {
          Button(this.playing ? '⏸' : '▶')
            .fontSize(15)
            .height(34)
            .width(38)
            .padding(0)
            .backgroundColor(this.playing ? ACCENT : '#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.togglePlay();
            })
          Button('−')
            .fontSize(17)
            .height(34)
            .width(32)
            .padding(0)
            .backgroundColor('#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.adjustSpeed(-1);
            })
          Text(`${this.speed}`)
            .fontSize(13)
            .fontColor('#FFFFFF')
            .width(28)
            .textAlign(TextAlign.Center)
          Button('+')
            .fontSize(17)
            .height(34)
            .width(32)
            .padding(0)
            .backgroundColor('#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.adjustSpeed(1);
            })
          Button('↻')
            .fontSize(15)
            .height(34)
            .width(34)
            .padding(0)
            .backgroundColor('#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.resetTop();
            })
          Button('A−')
            .fontSize(13)
            .height(34)
            .width(34)
            .padding(0)
            .backgroundColor('#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.adjustFont(-1);
            })
          Button('A+')
            .fontSize(13)
            .height(34)
            .width(34)
            .padding(0)
            .backgroundColor('#33000000')
            .fontColor('#FFFFFF')
            .onClick(() => {
              this.adjustFont(1);
            })
        }
        .padding({ left: 6, right: 6, top: 4, bottom: 4 })
        .backgroundColor('#99000000')
        .borderRadius(20)
        .margin({ top: 6, left: 6 })
      }

      if (this.toastText.length > 0) {
        Column() {
          Text(this.toastText)
            .fontSize(13)
            .fontColor('#FFFFFF')
            .padding({ left: 14, right: 14, top: 8, bottom: 8 })
        }
        .backgroundColor('#CC000000')
        .borderRadius(18)
        .justifyContent(FlexAlign.Center)
        .margin({ bottom: 40 })
      }
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.prompterBg())
    .onAreaChange((oldArea: Area, newArea: Area) => {
      const w = newArea.width as number;
      const h = newArea.height as number;
      if (Number.isFinite(w) && w > 0) {
        this.viewW = w;
      }
      if (Number.isFinite(h) && h > 0) {
        this.viewH = h;
      }
    })
  }
}
