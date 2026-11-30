"""内联 SVG 图标：不依赖任何图片资源文件，打包后同样可用。"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "plus": '<path d="M12 5.5v13M5.5 12h13"/>',
    "minus": '<path d="M5.5 12h13"/>',
    "folder": '<path d="M3.5 8.2A1.7 1.7 0 0 1 5.2 6.5h3.4l1.8 2.1h8.4a1.7 1.7 0 0 1 1.7 1.7v7.2a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7z"/>',
    "file": '<path d="M14 3.5H7.5a1 1 0 0 0-1 1v15a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V7z"/><path d="M14 3.5V7h3.5"/>',
    "trash": '<path d="M4.5 7h15M9.5 7V4.8h5V7M6.5 7l.9 12.2h9.2L17.5 7"/>',
    "play": '<path d="M8.5 5.6l10 6.4-10 6.4z"/>',
    "shield": '<path d="M12 3.2l7.2 3v5.9c0 4.2-2.9 7.7-7.2 9.1-4.3-1.4-7.2-4.9-7.2-9.1V6.2z"/>',
    "edit": '<path d="M4.5 19.5h4L19 9l-4-4L4.5 15.5z"/><path d="M14.5 5.5l4 4"/>',
    "copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 5.5h-9a2 2 0 0 0-2 2v9"/>',
    "up": '<path d="M12 19V5.5M6 11.5l6-6 6 6"/>',
    "down": '<path d="M12 5v13.5M6 12.5l6 6 6-6"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"/>',
    "moon": '<path d="M20.2 13.8A8.4 8.4 0 0 1 10.2 3.8 8.6 8.6 0 1 0 20.2 13.8z"/>',
    "help": '<circle cx="12" cy="12" r="8.6"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.4"/><path d="M12 17.2h.01"/>',
    "left": '<path d="M15 5l-7 7 7 7"/>',
    "right": '<path d="M9 5l7 7-7 7"/>',
    "zoom-in": '<circle cx="10.8" cy="10.8" r="6.6"/><path d="M10.8 8v5.6M8 10.8h5.6M15.6 15.6l4.4 4.4"/>',
    "zoom-out": '<circle cx="10.8" cy="10.8" r="6.6"/><path d="M8 10.8h5.6M15.6 15.6l4.4 4.4"/>',
    "refresh": '<path d="M20 11.5A8 8 0 1 0 18 17"/><path d="M20 4.5v6.6h-6.6"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 6.5"/>',
    "alert": '<path d="M12 4.2l9 15.6H3z"/><path d="M12 9.8v4.4M12 17.2h.01"/>',
    "external": '<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5L11 13"/><path d="M18 13.5v5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6h5"/>',
    "scan": '<path d="M4 8.5V5.5A1.5 1.5 0 0 1 5.5 4h3M20 8.5V5.5A1.5 1.5 0 0 0 18.5 4h-3M4 15.5v3A1.5 1.5 0 0 0 5.5 20h3M20 15.5v3a1.5 1.5 0 0 1-1.5 1.5h-3M3 12h18"/>',
    "eye": '<path d="M2.5 12S6 6.2 12 6.2 21.5 12 21.5 12 18 17.8 12 17.8 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.6"/>',
    "sliders": '<path d="M4 8h10M18 8h2M4 16h4M12 16h8"/><circle cx="16" cy="8" r="2"/><circle cx="10" cy="16" r="2"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="9.5" rx="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
    "download": '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5"/><path d="M4.5 19.5h15"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.4"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.4"/>',
}


def svg_markup(name: str, color: str, width: float = 1.7) -> str:
    body = _PATHS.get(name, _PATHS["file"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
        f'<g fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</g></svg>'
    )


def icon(name: str, color: str = "#98A2B3", size: int = 18, width: float = 1.7) -> QIcon:
    renderer = QSvgRenderer(QByteArray(svg_markup(name, color, width).encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    result = QIcon(pixmap)
    return result


def pixmap(name: str, color: str, size: int) -> QPixmap:
    return icon(name, color, size).pixmap(size, size)
