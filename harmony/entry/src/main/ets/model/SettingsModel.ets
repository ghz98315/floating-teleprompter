/**
 * 提词设置：默认值、范围钳制与颜色辅助。
 * 口径与桌面版 app/settings.py 保持一致（字号 16–48、行距 1.2–2.5、段距 0–2.0、
 * 字距 -2–10、背景不透明度 20–100%、速度 1–200 vp/s、深/浅两套配色）。
 */

export const FONT_SIZE_MIN = 16;
export const FONT_SIZE_MAX = 48;
export const FONT_SIZE_DEFAULT = 24;

export const LINE_SPACING_MIN = 1.2;
export const LINE_SPACING_MAX = 2.5;
export const LINE_SPACING_DEFAULT = 1.6;

export const PARAGRAPH_MIN = 0.0;
export const PARAGRAPH_MAX = 2.0;
export const PARAGRAPH_DEFAULT = 0.6;

export const LETTER_SPACING_MIN = -2.0;
export const LETTER_SPACING_MAX = 10.0;
export const LETTER_SPACING_DEFAULT = 0.0;

export const OPACITY_MIN = 20;
export const OPACITY_MAX = 100;
export const OPACITY_DEFAULT = 85;

export const SPEED_MIN = 1;
export const SPEED_MAX = 200;
export const SPEED_DEFAULT = 40;
export const SPEED_STEP = 5;
export const SPEED_FINE_MAX = 10;
export const SPEED_FINE_STEP = 1;

export const THEME_DARK = 'dark';
export const THEME_LIGHT = 'light';

export const DARK_BG_COLOR = '#1F1F1F';
export const DARK_TEXT_COLOR = '#FFFFFF';
export const LIGHT_BG_COLOR = '#F4F1EA';
export const LIGHT_TEXT_COLOR = '#1A1A1A';

export function clampNumber(value: number, min: number, max: number, fallback: number): number {
  if (!Number.isFinite(value)) {
    return fallback;
  }
  if (value < min) {
    return min;
  }
  if (value > max) {
    return max;
  }
  return value;
}

export function clampInt(value: number, min: number, max: number, fallback: number): number {
  return Math.round(clampNumber(value, min, max, fallback));
}

/**
 * 速度加减档位：≤10 时细调 1，>10 时步进 5（与桌面版 speed_step_delta 一致）。
 * direction: +1 加速，-1 减速。
 */
export function speedStepDelta(speed: number, direction: number): number {
  const fine = direction > 0 ? speed < SPEED_FINE_MAX : speed <= SPEED_FINE_MAX;
  const step = fine ? SPEED_FINE_STEP : SPEED_STEP;
  return direction * step;
}

/** 把 '#RRGGBB' 与不透明度百分比（20–100）合成为 '#AARRGGBB' */
export function withAlpha(hexColor: string, opacityPercent: number): string {
  const pct = clampNumber(opacityPercent, OPACITY_MIN, OPACITY_MAX, OPACITY_DEFAULT);
  const alpha = Math.round(pct / 100 * 255);
  let hex = hexColor;
  if (hex.startsWith('#')) {
    hex = hex.substring(1);
  }
  if (hex.length !== 6) {
    hex = '1F1F1F';
  }
  let a = alpha.toString(16).toUpperCase();
  if (a.length < 2) {
    a = '0' + a;
  }
  return '#' + a + hex.toUpperCase();
}
