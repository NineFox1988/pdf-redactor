"""通用小组件：品牌标识、标签、拖放区、图标按钮。"""

from __future__ import annotations

import os
from typing import Iterable, List

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .theme import Palette, palette_for


def chip(text: str, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setObjectName("Chip")
    label.setAlignment(Qt.AlignCenter)
    return label


def divider(parent: QWidget | None = None) -> QFrame:
    line = QFrame(parent)
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return line


def icon_role_color(palette: Palette, role: str) -> str:
    return {
        "muted": palette.muted,
        "text": palette.text,
        "accent": palette.accent,
        "danger": palette.danger,
        "white": "#FFFFFF",
    }.get(role, palette.muted)


def icon_button(
    name: str,
    tooltip: str,
    palette: Palette,
    size: int = 18,
    object_name: str = "Icon",
    role: str = "muted",
) -> QPushButton:
    button = QPushButton()
    button.setObjectName(object_name)
    button.setProperty("iconName", name)
    button.setProperty("iconRole", role)
    button.setProperty("iconPx", size)
    button.setIcon(icon(name, icon_role_color(palette, role), size))
    button.setIconSize(QSize(size, size))
    button.setToolTip(tooltip)
    button.setCursor(Qt.PointingHandCursor)
    button.setFixedSize(QSize(size + 14, size + 12))
    return button


class ElidedLabel(QLabel):
    """按控件宽度省略中间的文件名，悬停显示全路径。"""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setFullText(text)

    def setFullText(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._relayout()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        metrics = QFontMetrics(self.font())
        narrowed = metrics.elidedText(self._full, Qt.ElideMiddle, max(40, self.width()))
        super().setText(narrowed)


class BrandMark(QWidget):
    """手绘徽标：圆角底色 + 两条打码黑条，寓意"遮住敏感信息"。"""

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self.setFixedSize(QSize(34, 34))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, 9, 9)
        gradient = QLinearGradient(QPointF(0, 0), QPointF(self.width(), self.height()))
        gradient.setColorAt(0.0, QColor("#4C8DFF"))
        gradient.setColorAt(1.0, QColor("#2C5FE0"))
        painter.fillPath(path, gradient)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 235))
        bar = QRectF(8, 10.5, 18, 4.2)
        painter.drawRoundedRect(bar, 2.1, 2.1)
        painter.setBrush(QColor(255, 255, 255, 150))
        painter.drawRoundedRect(QRectF(8, 18, 12, 4.2), 2.1, 2.1)
        painter.end()


class DropZone(QFrame):
    """虚线拖放区：支持拖入文件与文件夹，点击后由外部打开文件选择框。"""

    pathsDropped = Signal(list)
    clicked = Signal()

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(150)
        self.setProperty("hot", False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 18, 16, 18)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignCenter)

        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setPixmap(icon("file", palette.accent, 30, 1.5).pixmap(30, 30))
        layout.addWidget(self.icon_label, 0, Qt.AlignHCenter)

        title = QLabel("拖入 PDF 文件或文件夹")
        title.setObjectName("H1")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        hint = QLabel("也可以点击这里选择文件 · 支持一次拖入多个")
        hint.setObjectName("Muted")
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)

    def set_text(self, title: str, hint: str, icon_name: str = "file") -> None:
        items = self.findChildren(QLabel)
        if len(items) >= 3:
            items[1].setText(title)
            items[2].setText(hint)
        self.icon_label.setPixmap(icon(icon_name, self.palette_.accent, 30, 1.5).pixmap(30, 30))

    def _set_hot(self, hot: bool) -> None:
        if self.property("hot") != hot:
            self.setProperty("hot", hot)
            self.style().unpolish(self)
            self.style().polish(self)

    # -- 事件 ------------------------------------------------------------ #
    @staticmethod
    def _urls_to_paths(event) -> List[str]:
        paths: List[str] = []
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                local = url.toLocalFile()
                if local:
                    paths.append(local)
        return paths

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        paths = self._urls_to_paths(event)
        if paths:
            self._set_hot(True)
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if self._urls_to_paths(event):
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._set_hot(False)

    def dropEvent(self, event) -> None:  # noqa: N802
        self._set_hot(False)
        paths = self._urls_to_paths(event)
        if paths:
            self.pathsDropped.emit(paths)
            event.acceptProposedAction()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class LogoTitle(QWidget):
    """徽标 + 应用名，用于顶栏。"""

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.mark = BrandMark(palette)
        layout.addWidget(self.mark)
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(1)
        title = QLabel("职称评审 PDF 打码工具")
        title.setObjectName("H1")
        subtitle = QLabel("整块遮盖 + 真删除文本层 · 本地处理，文件不出本机")
        subtitle.setObjectName("Sub")
        text_box.addWidget(title)
        text_box.addWidget(subtitle)
        layout.addLayout(text_box)


def hline_color(palette: Palette) -> QColor:
    return QColor(palette.border)


def apply_family(widget: QWidget, size: int, bold: bool = False, color: str | None = None) -> None:
    font = QFont(widget.font())
    font.setPixelSize(size)
    font.setBold(bold)
    widget.setFont(font)
    if color:
        widget.setStyleSheet(f"color: {color};")


def pdf_label(path: str, max_len: int = 60) -> str:
    name = os.path.basename(path)
    return name if len(name) <= max_len else name[: max_len - 1] + "…"


def palette_of(widget: QWidget) -> Palette:
    return getattr(widget, "_palette", None) or palette_for("dark")
