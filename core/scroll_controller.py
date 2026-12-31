"""滚动控制：手动平滑滚动（滚轮/键盘）与匀速自动滚动。

设计要点：
- 单一 60Hz 定时器驱动“自动滚动”和“手动平滑动画”，避免两个写入源互相抢占滚动条。
- 定时器仅在自动滚动运行或平滑动画进行时启动，空闲时完全停止（不占 CPU）。
- 按时间差（QElapsedTimer）积分位移，滚动速度不受定时器抖动影响。
- 手动滚动时若自动滚动正在运行，会先暂停自动滚动，避免画面跳动。
- scroll_to_block() 为第二阶段语音跟随预留的段落定位接口（按块定位、平滑滚动）。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class ScrollController(QObject):
    mode_changed = Signal(str)          # "manual" | "auto"
    running_changed = Signal(bool)      # 自动滚动是否正在运行
    manual_scrolled = Signal()          # 用户手动滚动/回顶（用于语音跟随切换到手动控制）

    def __init__(self, view, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._view = view
        self._bar = view.verticalScrollBar()
        self._mode = "manual"
        self._running = False
        self._speed = 40.0                  # 逻辑像素 / 秒
        self.line_height = 40.0             # 当前单行高度（逻辑像素），由界面在样式变化时更新
        self._pos = float(self._bar.value())
        self._target: float | None = None
        self._target_speed: float | None = None  # 目标动画最大速度（px/s）；None 为纯指数平滑
        self._setting_value = False

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._clock = QElapsedTimer()

        self._bar.valueChanged.connect(self._on_bar_value_changed)
        self._bar.rangeChanged.connect(self._on_range_changed)

    # ---------- 状态属性 ----------
    @property
    def mode(self) -> str:
        return self._mode

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_animating(self) -> bool:
        return self._target is not None

    @property
    def speed(self) -> float:
        return self._speed

    def set_speed(self, pixels_per_second: float) -> None:
        self._speed = _clamp(float(pixels_per_second), 1.0, 400.0)

    def set_line_height(self, px: float) -> None:
        self.line_height = max(8.0, float(px))

    # ---------- 模式与自动滚动 ----------
    def set_mode(self, mode: str) -> None:
        if mode not in ("manual", "auto") or mode == self._mode:
            return
        if mode == "manual":
            self.pause_auto()
        self._mode = mode
        self.mode_changed.emit(mode)

    def start_auto(self) -> None:
        if self._mode != "auto":
            self._mode = "auto"
            self.mode_changed.emit("auto")
        if self._running:
            return
        if self._bar.maximum() <= 0:
            return
        self._target = None
        self._running = True
        self.running_changed.emit(True)
        self._kick()

    def pause_auto(self) -> None:
        if not self._running:
            return
        self._running = False
        self.running_changed.emit(False)
        self._kick()

    def toggle_auto(self) -> None:
        if self._running:
            self.pause_auto()
        else:
            self.start_auto()

    def space_pressed(self) -> None:
        """空格：切换匀速滚动（手动模式下按下即切入自动并开始，自动模式下暂停/继续）。"""
        self.toggle_auto()

    # ---------- 手动滚动 ----------
    def scroll_by_pixels(self, delta_px: float) -> None:
        """正数向下、负数向上；平滑动画到目标位置。"""
        if self._running:
            self.pause_auto()
        maxv = self._bar.maximum()
        if maxv <= 0:
            return
        base = self._target if self._target is not None else self._pos
        new_target = _clamp(base + delta_px, 0.0, float(maxv))
        self._target_speed = None
        if self._target is not None and abs(new_target - self._target) < 0.01:
            return
        self._target = new_target
        self.manual_scrolled.emit()
        self._kick()

    def scroll_lines(self, lines: float) -> None:
        self.scroll_by_pixels(lines * self.line_height)

    def scroll_page(self, direction: int) -> None:
        viewport_h = self._view.viewport().height()
        page = max(self.line_height * 2.0, viewport_h - self.line_height)
        self.scroll_by_pixels(direction * page)

    def scroll_top(self) -> None:
        if self._running:
            self.pause_auto()
        self._target_speed = None
        self._target = 0.0
        self.manual_scrolled.emit()
        self._kick()

    def scroll_end(self) -> None:
        if self._running:
            self.pause_auto()
        self._target_speed = None
        self._target = float(self._bar.maximum())
        self.manual_scrolled.emit()
        self._kick()

    def scroll_to_block(self, block_number: int, ratio: float = 0.32, max_speed: float = 2200.0) -> bool:
        """平滑定位到指定段落（0 起始），使其顶部位于视口高度 ratio 处（中间偏上）。

        第二阶段语音跟随使用：距离较远时限制最大速度（默认 2200 px/s），避免画面突然跳动；
        距离目标已经很近（< 2px）时不重复滚动。不触发 manual_scrolled（非用户手动操作）。
        """
        doc = self._view.document()
        block = doc.findBlockByNumber(int(block_number))
        if not block.isValid():
            return False
        if self._running:
            self.pause_auto()
        rect = doc.documentLayout().blockBoundingRect(block)
        top = rect.top() + doc.documentMargin()
        viewport_h = self._view.viewport().height()
        desired = _clamp(top - viewport_h * ratio, 0.0, float(self._bar.maximum()))
        if abs(desired - self._pos) < 2.0 and self._target is None:
            return True
        self._target = desired
        self._target_speed = max(1.0, float(max_speed)) if max_speed else None
        self._kick()
        return True

    def shutdown(self) -> None:
        self._timer.stop()
        self._running = False
        self._target = None
        self._target_speed = None

    # ---------- 内部：滚动条同步与定时驱动 ----------
    def _apply_value(self, value: int) -> None:
        if self._bar.value() == value:
            return
        self._setting_value = True
        try:
            self._bar.setValue(value)
        finally:
            self._setting_value = False

    def _on_bar_value_changed(self, value: int) -> None:
        if self._setting_value:
            return
        self._pos = float(value)
        self._target = None
        self._target_speed = None

    def _on_range_changed(self, _minimum: int, maximum: int) -> None:
        self._pos = _clamp(self._pos, 0.0, float(maximum))
        if self._target is not None:
            self._target = _clamp(self._target, 0.0, float(maximum))
        self._apply_value(int(round(self._pos)))

    def _kick(self) -> None:
        need = self._running or self._target is not None
        if need:
            if not self._timer.isActive():
                self._clock.restart()
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def _tick(self) -> None:
        dt = self._clock.restart() / 1000.0
        dt = _clamp(dt, 0.001, 0.05)
        maxv = float(self._bar.maximum())

        if self._running:
            self._pos += self._speed * dt
            if self._pos >= maxv:
                self._pos = maxv
                self._apply_value(int(round(maxv)))
                self._running = False
                self.running_changed.emit(False)
                self._kick()
                return
            self._apply_value(int(round(self._pos)))
            return

        if self._target is not None:
            diff = self._target - self._pos
            if abs(diff) < 0.6:
                self._pos = self._target
                self._apply_value(int(round(self._pos)))
                self._target = None
                self._target_speed = None
                self._kick()
                return
            tau = 0.045
            alpha = 1.0 - math.exp(-dt / tau)
            step = diff * alpha
            if self._target_speed is not None:
                limit = self._target_speed * dt
                step = _clamp(step, -limit, limit)
            self._pos += step
            self._pos = _clamp(self._pos, 0.0, maxv)
            self._apply_value(int(round(self._pos)))
            return

        self._timer.stop()
