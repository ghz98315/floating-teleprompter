"""界面主题：深色极简风格 QSS 与调色板。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette, QTextCharFormat

from core.markdown_format import MarkdownSpan

COLORS = {
    "window": "#141414",
    "panel": "#1B1B1B",
    "panel_border": "#2A2A2A",
    "input": "#171717",
    "button": "#242424",
    "button_hover": "#2E2E2E",
    "button_pressed": "#1F1F1F",
    "border": "#343434",
    "text": "#E8E8E8",
    "text_muted": "#8E8E8E",
    "accent": "#2F9A74",
    "accent_hover": "#37AD83",
    "accent_pressed": "#27815F",
    "accent_border": "#3DB28A",
    "checked_bg": "#1F3D33",
}


def build_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(COLORS["window"]))
    pal.setColor(QPalette.WindowText, QColor(COLORS["text"]))
    pal.setColor(QPalette.Base, QColor(COLORS["input"]))
    pal.setColor(QPalette.AlternateBase, QColor(COLORS["panel"]))
    pal.setColor(QPalette.Text, QColor(COLORS["text"]))
    pal.setColor(QPalette.Button, QColor(COLORS["button"]))
    pal.setColor(QPalette.ButtonText, QColor(COLORS["text"]))
    pal.setColor(QPalette.ToolTipBase, QColor(COLORS["button"]))
    pal.setColor(QPalette.ToolTipText, QColor(COLORS["text"]))
    pal.setColor(QPalette.Highlight, QColor("#2A6A55"))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.PlaceholderText, QColor("#6B6B6B"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#5C5C5C"))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#5C5C5C"))
    return pal


def build_stylesheet() -> str:
    c = COLORS
    return f"""
* {{ outline: 0; }}

QWidget {{
    color: {c['text']};
}}
QMainWindow, QDialog, QMessageBox {{ background-color: {c['window']}; }}
QLabel {{ background: transparent; }}

#AppTitle {{ font-size: 14pt; font-weight: 700; color: #F2F2F2; }}
#AppSubtitle {{ font-size: 8.5pt; color: #7C7C7C; letter-spacing: 1.5px; }}
#PanelTitle {{ font-size: 9pt; font-weight: 700; color: #8FD6BC; letter-spacing: 2px; }}
#DialogTitle {{ font-size: 13pt; font-weight: 700; color: #F2F2F2; }}
#SectionTitle {{ font-size: 9pt; font-weight: 700; color: #8FD6BC; letter-spacing: 1px; }}
#HintLabel {{ color: #7D7D7D; font-size: 8.5pt; }}
#WarnLabel {{ color: #E2A55B; font-size: 8.5pt; }}
#DimLabel {{ color: #8E8E8E; font-size: 9pt; }}

QWidget#ControlPanel {{
    background-color: {c['panel']};
    border: 1px solid {c['panel_border']};
    border-radius: 10px;
}}
QFrame#HLine {{ background-color: #2B2B2B; border: none; max-height: 1px; min-height: 1px; }}

QPushButton {{
    background-color: {c['button']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 6px 12px;
    color: {c['text']};
}}
QPushButton:hover {{ background-color: {c['button_hover']}; border-color: #454545; }}
QPushButton:pressed {{ background-color: {c['button_pressed']}; }}
QPushButton:disabled {{ color: #555555; border-color: #292929; background-color: #1E1E1E; }}

QPushButton#PrimaryButton {{
    background-color: {c['accent']};
    border: 1px solid {c['accent_border']};
    color: #FFFFFF;
    font-weight: 600;
    padding: 7px 18px;
    border-radius: 7px;
}}
QPushButton#PrimaryButton:hover {{ background-color: {c['accent_hover']}; }}
QPushButton#PrimaryButton:pressed {{ background-color: {c['accent_pressed']}; }}

QPushButton#StepButton {{
    padding: 0px;
    min-width: 28px; max-width: 28px;
    min-height: 28px; max-height: 28px;
    font-size: 13pt; font-weight: 600;
    border-radius: 7px;
}}
QPushButton#ModeButton {{ padding: 6px 4px; border-radius: 7px; }}
QPushButton#ModeButton:checked {{
    background-color: {c['checked_bg']};
    border: 1px solid {c['accent_border']};
    color: #DFF4EB;
    font-weight: 600;
}}
QPushButton#PinButton:checked {{
    background-color: {c['checked_bg']};
    border: 1px solid {c['accent_border']};
    color: #DFF4EB;
}}
QPushButton#SwatchButton {{ border: 1px solid #555555; border-radius: 6px; min-height: 26px; padding: 4px 12px; }}
QPushButton#HotkeyButton {{ padding: 5px 8px; min-width: 118px; }}
QPushButton#HotkeyButton[capturing="true"] {{
    background-color: {c['checked_bg']};
    border: 1px solid {c['accent_border']};
    color: #FFFFFF;
}}

QFrame#FloatControls {{
    background-color: rgba(18, 18, 18, 78%);
    border: 1px solid rgba(255, 255, 255, 22%);
    border-radius: 12px;
}}
QPushButton#FloatBarButton, QPushButton#FloatCloseButton {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
    color: #EDEDED;
    font-size: 10pt;
}}
QPushButton#FloatBarButton:hover {{ background-color: rgba(255, 255, 255, 22%); }}
QPushButton#FloatBarButton:pressed {{ background-color: rgba(255, 255, 255, 12%); }}
QPushButton#FloatCloseButton:hover {{ background-color: rgba(200, 62, 62, 92%); color: #FFFFFF; }}
QPushButton#FloatCloseButton:pressed {{ background-color: rgba(160, 48, 48, 95%); }}
QPushButton#FloatBarButton[speech="on"] {{
    color: #9FE6CB;
    background-color: rgba(47, 154, 116, 42%);
}}
QPushButton#FloatBarButton[speech="paused"], QPushButton#FloatBarButton[speech="manual"] {{
    color: #EBD29A;
    background-color: rgba(214, 168, 74, 36%);
}}
QPushButton#FloatBarButton[speech="error"] {{ color: #F0A08A; }}
QPushButton#FloatBarButton:disabled {{ color: #6E6E6E; }}
QPushButton#FloatBarButton:checked {{
    color: #9FE6CB;
    background-color: rgba(47, 154, 116, 48%);
}}
QLabel#FloatSpeedLabel {{ color: #EDEDED; font-size: 9pt; background: transparent; }}
QLabel#FloatToast {{
    color: #F0F0F0;
    background-color: rgba(22, 22, 22, 86%);
    border: 1px solid rgba(255, 255, 255, 24%);
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 8.5pt;
}}

QPushButton#PanelSmallButton {{ padding: 5px 8px; border-radius: 6px; }}
QPushButton#PanelSmallButton:disabled {{ color: #6A6A6A; }}
QPushButton#PanelIconButton {{
    padding: 0px; border-radius: 6px; font-size: 11pt; font-weight: 600;
}}
QPushButton#PanelIconButton:disabled {{ color: #555555; border-color: #292929; background-color: #1E1E1E; }}
QPushButton#AuxButton {{ padding: 5px 4px; border-radius: 6px; font-size: 9pt; }}
QPushButton#AuxButton:checked {{
    background-color: {c['checked_bg']};
    border: 1px solid {c['accent_border']};
    color: #DFF4EB;
    font-weight: 600;
}}
QLabel#SpeechStateLabel {{ color: #8E8E8E; font-size: 8.5pt; }}
QLabel#SpeechStateLabel[speechState="on"] {{ color: #8FD6BC; font-weight: 600; }}
QLabel#SpeechStateLabel[speechState="paused"], QLabel#SpeechStateLabel[speechState="manual"] {{ color: #E2C07B; }}
QLabel#SpeechStateLabel[speechState="error"] {{ color: #E2A55B; }}
QLabel#SpeechStateLabel[speechState="loading"] {{ color: #A9BED8; }}

QTextEdit#TextEditor {{
    background-color: {c['input']};
    border: 1px solid #2B2B2B;
    border-radius: 8px;
    padding: 10px 12px;
    selection-background-color: #2A6A55;
    selection-color: #FFFFFF;
}}

QWidget#CueToolbar {{
    background-color: {c['panel']};
    border: 1px solid {c['panel_border']};
    border-radius: 8px;
}}
QLabel#CueLabel {{ color: #A4A4A4; font-size: 8.5pt; padding-right: 2px; }}
QPushButton#CueButton {{
    padding: 3px 10px;
    border-radius: 6px;
    font-size: 9pt;
    min-height: 18px;
}}
QPushButton#CueButton:checked {{
    background-color: {c['checked_bg']};
    border: 1px solid {c['accent_border']};
    color: #DFF4EB;
    font-weight: 600;
}}
QPushButton#CuePresetButton {{
    background-color: #3A2E18;
    border: 1px solid #8A6A2F;
    color: #FFD08A;
    font-weight: 600;
    padding: 3px 12px;
    font-size: 9pt;
    border-radius: 6px;
}}
QPushButton#CuePresetButton:hover {{ background-color: #4A3A1E; border-color: #B0853C; }}
QPushButton#CuePresetButton:pressed {{ background-color: #2E2412; }}
QMenu#CueMenu {{
    background-color: #202020;
    border: 1px solid #383838;
    padding: 4px;
}}
QMenu#CueMenu::item {{ padding: 5px 18px 5px 10px; border-radius: 4px; }}
QMenu#CueMenu::item:selected {{ background-color: {c['checked_bg']}; color: #FFFFFF; }}
QMenu#CueMenu::separator {{ height: 1px; background: #343434; margin: 4px 6px; }}
QMenu#FloatMenu {{
    background-color: #202020;
    border: 1px solid #383838;
    padding: 4px;
}}
QMenu#FloatMenu::item {{ padding: 5px 18px 5px 10px; border-radius: 4px; }}
QMenu#FloatMenu::item:selected {{ background-color: {c['checked_bg']}; color: #FFFFFF; }}
QMenu#FloatMenu::item:disabled {{ color: #777777; }}
QMenu#FloatMenu::separator {{ height: 1px; background: #343434; margin: 4px 6px; }}

QMenu#DraftMenu {{
    background-color: #202020;
    border: 1px solid #383838;
    padding: 4px;
}}
QMenu#DraftMenu::item {{ padding: 5px 18px 5px 10px; border-radius: 4px; }}
QMenu#DraftMenu::item:selected {{ background-color: {c['checked_bg']}; color: #FFFFFF; }}
QMenu#DraftMenu::item:disabled {{ color: #777777; }}
QMenu#DraftMenu::separator {{ height: 1px; background: #343434; margin: 4px 6px; }}

QListWidget#HistoryList {{
    background-color: {c['input']};
    border: 1px solid #2B2B2B;
    border-radius: 8px;
    padding: 4px;
}}
QListWidget#HistoryList::item {{ padding: 5px 8px; border-radius: 4px; }}
QListWidget#HistoryList::item:selected {{ background-color: {c['checked_bg']}; color: #FFFFFF; }}
QPlainTextEdit#HistoryPreview {{
    background-color: {c['input']};
    border: 1px solid #2B2B2B;
    border-radius: 8px;
    padding: 8px;
}}

QSlider#OpacitySlider {{ background: transparent; min-height: 20px; }}
QSlider#OpacitySlider::groove:horizontal {{ height: 4px; background: #343434; border-radius: 2px; }}
QSlider#OpacitySlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider#OpacitySlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -6px 0;
    border-radius: 7px; background: #EDEDED; border: 1px solid #0E0E0E;
}}
QSlider#OpacitySlider::handle:horizontal:hover {{ background: #FFFFFF; }}

QFontComboBox, QComboBox {{
    background-color: {c['button']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 22px;
    color: {c['text']};
}}
QFontComboBox:hover, QComboBox:hover {{ border-color: #4A4A4A; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: #202020;
    border: 1px solid #383838;
    selection-background-color: {c['checked_bg']};
    selection-color: #FFFFFF;
    outline: 0;
}}

QStatusBar {{ background-color: #101010; color: #8A8A8A; border-top: 1px solid #242424; font-size: 9pt; }}
QStatusBar::item {{ border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3A3A3A; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #4D4D4D; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; background: none; border: none; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: #3A3A3A; border-radius: 4px; min-width: 28px; }}

QToolTip {{ background-color: {c['button']}; color: {c['text']}; border: 1px solid #3A3A3A; padding: 4px 6px; }}
QMessageBox QLabel {{ color: {c['text']}; }}
"""


def app_font() -> QFont:
    font = QFont("Microsoft YaHei UI")
    font.setPointSizeF(10.0)
    return font


def markdown_char_format(span: MarkdownSpan, font_size: int, text_color: str, bg_color: str) -> QTextCharFormat:
    """把 MarkdownSpan 转成可 mergeCharFormat 叠加的字符格式（保留原文，仅高亮）。"""
    fmt = QTextCharFormat()
    bg = QColor(bg_color)
    lum = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
    dark = lum <= 150
    heading_color = "#8FD6BC" if dark else "#166E4F"
    quote_color = "#A8C7D8" if dark else "#4A6B7C"
    code_color = "#FFC66D" if dark else "#B45309"
    link_color = "#5CC8FF" if dark else "#0969DA"
    fg = QColor(text_color)
    marker_alpha = 0.45 if dark else 0.55
    marker_color = QColor(
        round(fg.red() * marker_alpha + bg.red() * (1 - marker_alpha)),
        round(fg.green() * marker_alpha + bg.green() * (1 - marker_alpha)),
        round(fg.blue() * marker_alpha + bg.blue() * (1 - marker_alpha)),
    )

    if span.heading:
        scale = {1: 1.35, 2: 1.22, 3: 1.14, 4: 1.08, 5: 1.04, 6: 1.02}.get(span.heading, 1.0)
        heading_font = QFont()
        heading_font.setPixelSize(max(8, round(int(font_size) * scale)))
        fmt.setFont(heading_font)
        fmt.setFontWeight(QFont.Bold)
        fmt.setForeground(QColor(heading_color))
    if span.bold:
        fmt.setFontWeight(QFont.Bold)
    if span.italic:
        fmt.setFontItalic(True)
    if span.underline:
        fmt.setFontUnderline(True)
    if span.strike:
        fmt.setFontStrikeOut(True)
    if span.code:
        fmt.setFontFamilies(["Consolas"])
        fmt.setForeground(QColor(code_color))
    if span.quote:
        fmt.setForeground(QColor(quote_color))
    if span.link:
        fmt.setForeground(QColor(link_color))
    if span.marker:
        fmt.setForeground(marker_color)
    return fmt
