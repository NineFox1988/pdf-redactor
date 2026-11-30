"""视觉主题：配色、字体与全局样式表。"""

from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import dataclass

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    surface: str
    surface2: str
    surface3: str
    border: str
    border_strong: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_hover: str
    accent_soft: str
    danger: str
    warn: str
    success: str
    shadow: str


DARK = Palette(
    name="dark",
    bg="#0F1115",
    surface="#161A20",
    surface2="#1C212A",
    surface3="#242A35",
    border="#2A303B",
    border_strong="#3B4350",
    text="#E8EBEF",
    muted="#98A2B3",
    faint="#6B7686",
    accent="#3C82F6",
    accent_hover="#5590F7",
    accent_soft="#1E3358",
    danger="#F0554E",
    warn="#E3A008",
    success="#2FBF8F",
    shadow="#000000",
)

LIGHT = Palette(
    name="light",
    bg="#F2F4F7",
    surface="#FFFFFF",
    surface2="#F8F9FB",
    surface3="#EDF0F5",
    border="#DCE0E7",
    border_strong="#C3CAD4",
    text="#171A1F",
    muted="#667085",
    faint="#98A0AE",
    accent="#2563EB",
    accent_hover="#1D4FD8",
    accent_soft="#E3EDFF",
    danger="#DC2626",
    warn="#B45309",
    success="#059669",
    shadow="#9AA3B2",
)


_CHECK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
    '<path d="M3.6 8.4l3.1 3.1 5.9-6.4" fill="none" stroke="#FFFFFF" stroke-width="2.1" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
_ARROW_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10">'
    '<path d="M2 3.6L5 6.6l3-3" fill="none" stroke="{color}" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
_asset_cache: dict = {}


def asset_dir() -> str:
    path = os.path.join(tempfile.gettempdir(), "pdf_redactor_assets")
    os.makedirs(path, exist_ok=True)
    return path


def asset_url(name: str, color: str = "#98A2B3") -> str:
    """把内嵌 SVG 落到临时目录，供样式表 url() 引用（打包后依然可用）。"""
    key = (name, color)
    if key in _asset_cache:
        return _asset_cache[key]
    body = {"check": _CHECK_SVG, "arrow": _ARROW_SVG.format(color=color)}.get(name, "")
    path = os.path.join(asset_dir(), f"{name}_{color.lstrip('#')}.svg")
    try:
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(body)
    except OSError:
        return ""
    url = path.replace("\\", "/")
    _asset_cache[key] = url
    return url


def palette_for(theme: str) -> Palette:
    return LIGHT if theme == "light" else DARK


def apply_font(app: QApplication) -> None:
    font = QFont()
    families = [
        "PingFang SC",
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "Hiragino Sans GB",
        "Segoe UI",
        "Helvetica Neue",
        "DejaVu Sans",
    ]
    font.setFamilies(families)
    font.setPixelSize(13)
    font.setHintingPreference(QFont.PreferFullHinting)
    app.setFont(font)


def build_qss(p: Palette) -> str:
    check = asset_url("check")
    arrow = asset_url("arrow", p.muted)
    return f"""
* {{ outline: 0; }}
QWidget {{
    color: {p.text};
    font-family: "PingFang SC", "Microsoft YaHei UI", "Noto Sans CJK SC", "Segoe UI", "Helvetica Neue";
    font-size: 13px;
}}
QMainWindow, #Root {{ background: {p.bg}; }}

/* ---------- 卡片与下拉面板 ---------- */
#Header {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
#Panel {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 10px; }}
#PanelHead {{ background: transparent; }}
#CardTitle {{ font-size: 13px; font-weight: 600; color: {p.text};
               letter-spacing: 0.4px; background: transparent; }}
#Muted {{ color: {p.muted}; background: transparent; }}
#Faint {{ color: {p.faint}; background: transparent; }}
#H1 {{ font-size: 15px; font-weight: 600; color: {p.text}; background: transparent; }}
#Sub {{ font-size: 12px; color: {p.muted}; background: transparent; }}
#Divider {{ background: {p.border}; border: 0; }}

#Chip {{
    background: {p.surface3}; color: {p.muted};
    border-radius: 10px; padding: 1px 9px; font-size: 11px;
}}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: {p.surface2};
    color: {p.text};
    border: 1px solid {p.border};
    border-radius: 7px;
    padding: 5px 12px;
    min-height: 20px;
}}
QPushButton:hover {{ background: {p.surface3}; border-color: {p.border_strong}; }}
QPushButton:pressed {{ background: {p.border}; }}
QPushButton:disabled {{ color: {p.faint}; background: {p.surface2}; border-color: {p.border}; }}
QPushButton:checked {{ background: {p.accent_soft}; border-color: {p.accent}; color: {p.accent}; }}

QPushButton#Seg {{
    background: {p.surface2};
    border: 1px solid {p.border};
    border-radius: 7px;
    color: {p.muted};
    padding: 6px 10px;
    font-weight: 500;
}}
QPushButton#Seg:hover {{ background: {p.surface3}; color: {p.text}; }}
QPushButton#Seg:checked {{
    background: {p.accent_soft};
    border-color: {p.accent};
    color: {p.accent};
    font-weight: 600;
}}

QPushButton#Primary {{
    background: {p.accent};
    color: #FFFFFF;
    border: 1px solid {p.accent};
    font-weight: 600;
    font-size: 14px;
    padding: 8px 22px;
    border-radius: 8px;
}}
QPushButton#Primary:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton#Primary:pressed {{ background: {p.accent}; }}
QPushButton#Primary:disabled {{ background: {p.surface3}; color: {p.faint}; border-color: {p.border}; }}

QPushButton#Ghost {{
    background: transparent; border: 1px solid transparent; color: {p.muted};
    padding: 4px 8px; border-radius: 6px;
}}
QPushButton#Ghost:hover {{ background: {p.surface2}; color: {p.text}; }}
QPushButton#Ghost:checked {{ background: {p.accent_soft}; color: {p.accent}; }}

QPushButton#Icon {{
    background: transparent; border: 1px solid transparent;
    padding: 3px; border-radius: 6px; min-height: 18px;
}}
QPushButton#Icon:hover {{ background: {p.surface3}; }}
QPushButton#Icon:disabled {{ background: transparent; }}

QPushButton#Danger {{ color: {p.danger}; }}
QPushButton#Danger:hover {{ background: {p.surface3}; border-color: {p.danger}; }}

/* ---------- 输入 ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
    background: {p.surface2};
    border: 1px solid {p.border};
    border-radius: 7px;
    padding: 5px 9px;
    selection-background-color: {p.accent};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {p.accent};
}}
QLineEdit:disabled, QComboBox:disabled {{ color: {p.faint}; }}
QComboBox::drop-down {{ border: 0; width: 20px; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: 10px; height: 10px; margin-right: 7px; }}
QComboBox QAbstractItemView {{
    background: {p.surface};
    border: 1px solid {p.border_strong};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {p.accent_soft};
    selection-color: {p.text};
    outline: 0;
}}

/* ---------- 复选框 ---------- */
QCheckBox {{ spacing: 7px; color: {p.text}; background: transparent; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid {p.border_strong}; background: {p.surface2};
}}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked {{
    background: {p.accent}; border-color: {p.accent};
    image: url("{check}");
}}
QCheckBox::indicator:disabled {{ background: {p.surface3}; border-color: {p.border}; }}

/* ---------- 树 / 表 ---------- */
QTreeWidget, QTreeView, QTableWidget, QTableView, QListWidget {{
    background: {p.surface};
    border: 0;
    alternate-background-color: {p.surface2};
    selection-background-color: {p.accent_soft};
    selection-color: {p.text};
}}
QTreeWidget::item, QTableWidget::item {{ padding: 4px 2px; border: 0; }}
QTreeWidget::item:hover, QTableWidget::item:hover {{ background: {p.surface2}; }}
QTreeWidget::item:selected, QTableWidget::item:selected {{
    background: {p.accent_soft}; color: {p.text};
}}
QHeaderView::section {{
    background: {p.surface}; color: {p.faint};
    border: 0; border-bottom: 1px solid {p.border};
    padding: 4px 4px; font-size: 11px; font-weight: 500;
}}
QTableWidget {{ gridline-color: {p.border}; }}
QTreeWidget::indicator, QTableWidget::indicator {{
    width: 14px; height: 14px; border-radius: 4px;
    border: 1px solid {p.border_strong}; background: {p.surface2};
}}
QTreeWidget::indicator:checked, QTableWidget::indicator:checked {{
    background: {p.accent}; border-color: {p.accent};
    image: url("{check}");
}}

/* ---------- 滚动条 ---------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{
    background: {p.border_strong}; border-radius: 3px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{
    background: {p.border_strong}; border-radius: 3px; min-width: 30px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- 进度条 ---------- */
QProgressBar {{
    background: {p.surface3}; border: 0; border-radius: 2px;
    height: 4px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 2px; }}

/* ---------- 分割条 ---------- */
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:hover {{ background: {p.border}; }}
QSplitter::handle:horizontal {{ width: 8px; }}

/* ---------- 状态栏 ---------- */
QStatusBar {{ background: {p.surface}; border-top: 1px solid {p.border}; }}
QStatusBar::item {{ border: 0; }}
QStatusBar QLabel {{ color: {p.muted}; font-size: 12px; padding: 0 2px; }}

/* ---------- 下拉框 / 对话框 ---------- */
QDialog {{ background: {p.bg}; }}
QGroupBox {{
    border: 1px solid {p.border}; border-radius: 9px;
    margin-top: 10px; padding: 12px 12px 8px 12px;
    background: {p.surface};
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 10px; padding: 0 5px;
    color: {p.muted}; font-size: 12px;
}}
QToolTip {{
    background: {p.surface3}; color: {p.text}; border: 1px solid {p.border_strong};
    border-radius: 5px; padding: 4px 7px;
}}
#Tip {{ color: {p.muted}; font-size: 12px; background: transparent; }}
#WarnBox {{
    background: {p.surface2}; border: 1px solid {p.warn};
    border-radius: 7px; padding: 8px 10px; color: {p.text};
}}
#DropZone {{ background: {p.surface2}; border: 1px dashed {p.border_strong}; border-radius: 10px; }}
#DropZone[hot="true"] {{ border: 1px dashed {p.accent}; background: {p.accent_soft}; }}
"""


def apply_theme(app: QApplication, theme: str) -> Palette:
    palette = palette_for(theme)
    apply_font(app)
    app.setStyleSheet(build_qss(palette))
    return palette


def is_macos() -> bool:
    return sys.platform == "darwin"
