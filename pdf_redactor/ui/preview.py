"""页面预览：真实渲染当前 PDF 页，并把规则命中框实时标出来。"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence, Tuple

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from ..detect import PageScan, pick_token
from ..rules import RuleSet
from .icons import icon
from .theme import Palette
from .widgets import ElidedLabel, chip, icon_button

_MARGIN = 18
_MAX_ZOOM = 6.0
_MIN_ZOOM = 0.15


class PageCanvas(QWidget):
    """白纸 + 阴影 + 高亮框；用 PDF 点坐标乘缩放直接定位，绝不漂移。

    手动模式下载画布可以拖框（``boxSelected``）或点选文字（``pointSelected``），
    坐标一律换算回 PDF 点，保证与打码时的坐标完全一致。
    """

    boxSelected = Signal(float, float, float, float)  # PDF 坐标 x0, y0, x1, y1
    pointSelected = Signal(float, float)
    hitClicked = Signal(float, float, float, float)    # 点中智能检测框：PDF 坐标
    manualClicked = Signal(float, float)               # 点中手动画的框

    _MANUAL_FILL = QColor(245, 158, 11, 60)
    _MANUAL_BORDER = QColor(245, 158, 11, 230)

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self._pixmap: Optional[QPixmap] = None
        self._boxes: List[Tuple[QRectF, str, bool]] = []
        self._manual: List[QRectF] = []
        self._zoom = 1.0
        self._page_size = (0.0, 0.0)
        self._mode = "off"
        self._drag_origin: Optional[QPointF] = None
        self._drag_current: Optional[QPointF] = None
        self._shadow = QColor(palette.shadow)
        self._shadow.setAlpha(70 if palette.name == "light" else 160)
        self.setMouseTracking(True)

    # -- 内容 ------------------------------------------------------------ #
    def set_content(
        self,
        pixmap: QPixmap,
        rects: Sequence[Tuple[Tuple[float, float, float, float], str]],
        zoom: float,
        page_size: Tuple[float, float] = (0.0, 0.0),
    ) -> None:
        self._pixmap = pixmap
        self._zoom = zoom
        self._page_size = page_size
        dpr = pixmap.devicePixelRatio() or 1.0
        width = pixmap.width() / dpr
        height = pixmap.height() / dpr
        boxes = []
        for item in rects:
            if len(item) == 3:
                (x0, y0, x1, y1), text, dropped = item
            else:
                (x0, y0, x1, y1), text = item
                dropped = False
            boxes.append((
                QRectF(x0 * zoom, y0 * zoom,
                       max(1.5, (x1 - x0) * zoom), max(1.5, (y1 - y0) * zoom)),
                text, bool(dropped),
            ))
        self._boxes = boxes
        self.setFixedSize(QSize(int(width + _MARGIN * 2), int(height + _MARGIN * 2)))
        self.update()

    def set_manual(self, rects: Sequence[Tuple[float, float, float, float]]) -> None:
        zoom = self._zoom or 1.0
        self._manual = [
            QRectF(
                x0 * zoom,
                y0 * zoom,
                max(1.5, (x1 - x0) * zoom),
                max(1.5, (y1 - y0) * zoom),
            )
            for x0, y0, x1, y1 in rects
        ]
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode == "off":
            self._drag_origin = None
            self._drag_current = None
            self.unsetCursor()
        else:
            self.setCursor(Qt.CrossCursor)
        self.update()

    def clear_content(self) -> None:
        self._pixmap = None
        self._boxes = []
        self._manual = []
        self._drag_origin = None
        self._drag_current = None
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    # -- 坐标换算 -------------------------------------------------------- #
    def _to_page(self, point: QPointF) -> Tuple[float, float]:
        zoom = self._zoom or 1.0
        return ((point.x() - _MARGIN) / zoom, (point.y() - _MARGIN) / zoom)

    def _clamp_page(self, point: Tuple[float, float]) -> Tuple[float, float]:
        width, height = self._page_size
        x, y = point
        if width > 0:
            x = min(max(x, 0.0), width)
        if height > 0:
            y = min(max(y, 0.0), height)
        return x, y

    # -- 绘制 ------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self._pixmap is None:
            painter.end()
            return
        dpr = self._pixmap.devicePixelRatio() or 1.0
        page_rect = QRectF(
            _MARGIN, _MARGIN, self._pixmap.width() / dpr, self._pixmap.height() / dpr
        )

        # 柔和投影
        for offset, alpha in ((6, max(8, self._shadow.alpha() // 3)), (3, max(14, self._shadow.alpha() // 2))):
            shadow = QColor(self._shadow)
            shadow.setAlpha(alpha)
            painter.setPen(Qt.NoPen)
            painter.setBrush(shadow)
            painter.drawRoundedRect(page_rect.adjusted(-offset, -offset + 2, offset, offset + 2), 3, 3)

        painter.fillRect(page_rect, QColor(255, 255, 255))
        painter.drawPixmap(page_rect.topLeft(), self._pixmap)
        painter.setPen(QPen(QColor(self.palette_.border_strong), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(page_rect)

        # 规则命中（红）；被取消的用灰色虚线
        fill = QColor(230, 57, 70, 52)
        border = QColor(230, 57, 70, 200)
        off_border = QColor(148, 163, 184, 190)
        off_fill = QColor(148, 163, 184, 26)
        for box, _text, dropped in self._boxes:
            rect = box.translated(_MARGIN, _MARGIN)
            if dropped:
                pen = QPen(off_border, 1.2)
                pen.setStyle(Qt.DashLine)
                painter.setPen(pen)
                painter.setBrush(off_fill)
            else:
                painter.setPen(QPen(border, 1.2))
                painter.setBrush(fill)
            painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 1.6, 1.6)

        # 手动选区（琥珀，虚线）
        for box in self._manual:
            rect = box.translated(_MARGIN, _MARGIN)
            pen = QPen(self._MANUAL_BORDER, 1.4)
            pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(self._MANUAL_FILL)
            painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 1.6, 1.6)

        # 拖拽中的橡皮筋
        if self._drag_origin is not None and self._drag_current is not None:
            band = QRectF(self._drag_origin, self._drag_current).normalized()
            pen = QPen(self._MANUAL_BORDER, 1.4)
            pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor(245, 158, 11, 30))
            painter.drawRect(band)
        painter.end()

    # -- 鼠标 ------------------------------------------------------------ #
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._mode == "off" or self._pixmap is None or event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        self._drag_origin = event.position()
        self._drag_current = event.position()
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None:
            self._drag_current = event.position()
            self.update()
            return
        position = event.position()
        if self._mode != "off":
            self.setCursor(Qt.CrossCursor)
            tip = "拖框新增选区、单击选文字；点红色框可取消这处命中"
            if tip != self.toolTip():
                self.setToolTip(tip)
            return
        tip = ""
        for box, text, dropped in self._boxes:
            if box.translated(_MARGIN, _MARGIN).adjusted(-2, -2, 2, 2).contains(position):
                tip = f"{text}（已取消，单击恢复）" if dropped else f"{text}（单击取消这处）"
                break
        if not tip and self._mode != "off":
            for box in self._manual:
                if box.translated(_MARGIN, _MARGIN).adjusted(-2, -2, 2, 2).contains(position):
                    tip = "手动选区（单击取消）"
                    break
        self.setCursor(Qt.PointingHandCursor if tip else Qt.ArrowCursor)
        if tip != self.toolTip():
            self.setToolTip(tip)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._mode == "off" or self._drag_origin is None:
            super().mouseReleaseEvent(event)
            return
        origin = self._drag_origin
        current = event.position()
        self._drag_origin = None
        self._drag_current = None
        self.update()

        band = QRectF(origin, current).normalized()
        if band.width() >= 4 and band.height() >= 4:
            x0, y0 = self._clamp_page(self._to_page(band.topLeft()))
            x1, y1 = self._clamp_page(self._to_page(band.bottomRight()))
            if x1 - x0 >= 1 and y1 - y0 >= 1:
                self.boxSelected.emit(x0, y0, x1, y1)
                return
        x, y = self._to_page(current)
        for index, box in enumerate(self._manual):
            if box.translated(_MARGIN, _MARGIN).adjusted(-2, -2, 2, 2).contains(current):
                self.manualClicked.emit(x, y)
                return
        for box, _text, _dropped in self._boxes:
            if box.translated(_MARGIN, _MARGIN).adjusted(-2, -2, 2, 2).contains(current):
                zoom = self._zoom or 1.0
                self.hitClicked.emit(
                    box.x() / zoom, box.y() / zoom,
                    box.right() / zoom, box.bottom() / zoom,
                )
                return
        self.pointSelected.emit(x, y)


class PreviewPane(QWidget):
    """预览面板：加载文档、翻页、缩放与命中高亮。"""

    pageChanged = Signal(int)
    zoomChanged = Signal(float)
    regionSelected = Signal(list, str)   # [rect...], 文字
    manualChanged = Signal(int, int)     # 全文选区数, 当前页选区数
    excludedChanged = Signal()           # 取消/恢复智能检测命中

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self._doc: Optional[fitz.Document] = None
        self._path: Optional[str] = None
        self._page = 0
        self._zoom = 1.2
        self._fit = True
        self._scans: Dict[int, PageScan] = {}
        self._ruleset = RuleSet()
        self._manual: Dict[int, List[Tuple[Tuple[float, float, float, float], str]]] = {}
        self._manual_mode = "off"
        self._excluded: Dict[int, set] = {}   # 页号 → 被取消的命中序号

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header.setObjectName("PanelHead")
        head = QHBoxLayout(header)
        head.setContentsMargins(14, 10, 10, 10)
        head.setSpacing(8)
        self.name_label = ElidedLabel("未选择文件")
        self.name_label.setObjectName("CardTitle")
        head.addWidget(self.name_label, 1)
        self.page_chip = chip("—")
        head.addWidget(self.page_chip)

        self.zoom_out = icon_button("zoom-out", "缩小", palette, 16)
        self.zoom_in = icon_button("zoom-in", "放大", palette, 16)
        self.fit_button = icon_button("scan", "适应宽度", palette, 16)
        self.fit_button.setCheckable(True)
        self.fit_button.setChecked(True)
        head.addWidget(self.zoom_out)
        head.addWidget(self.zoom_in)
        head.addWidget(self.fit_button)
        outer.addWidget(header)

        self.area = QScrollArea()
        self.area.setWidgetResizable(False)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.area.setStyleSheet("background: transparent;")
        self.canvas = PageCanvas(palette)
        self.canvas.boxSelected.connect(self._on_box_selected)
        self.canvas.pointSelected.connect(self._on_point_selected)
        self.canvas.hitClicked.connect(self._on_hit_clicked)
        self.canvas.manualClicked.connect(self._on_manual_clicked)
        self.area.setWidget(self.canvas)
        self.area.viewport().setStyleSheet("background: transparent;")

        self.placeholder = QWidget()
        placeholder_layout = QVBoxLayout(self.placeholder)
        placeholder_layout.setAlignment(Qt.AlignCenter)
        placeholder_layout.setSpacing(8)
        empty_icon = QLabel()
        empty_icon.setAlignment(Qt.AlignCenter)
        empty_icon.setPixmap(icon("eye", palette.faint, 34, 1.4).pixmap(34, 34))
        placeholder_layout.addWidget(empty_icon, 0, Qt.AlignHCenter)
        empty_title = QLabel("选中左侧文件即可预览")
        empty_title.setObjectName("H1")
        empty_title.setAlignment(Qt.AlignCenter)
        placeholder_layout.addWidget(empty_title)
        empty_hint = QLabel("命中位置会以红框标出，肉眼核对后再打码")
        empty_hint.setObjectName("Muted")
        empty_hint.setAlignment(Qt.AlignCenter)
        placeholder_layout.addWidget(empty_hint)

        self.stack = QStackedLayout()
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(self.area)
        holder = QWidget()
        holder.setLayout(self.stack)
        outer.addWidget(holder, 1)

        footer = QWidget()
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(10, 6, 10, 8)
        foot.setSpacing(6)
        foot.addStretch(1)
        self.prev_button = icon_button("left", "上一页", palette, 16)
        self.next_button = icon_button("right", "下一页", palette, 16)
        foot.addWidget(self.prev_button)
        self.page_hint = QLabel("—")
        self.page_hint.setObjectName("Muted")
        foot.addWidget(self.page_hint)
        foot.addWidget(self.next_button)
        foot.addStretch(1)
        self.zoom_label = QLabel("")
        self.zoom_label.setObjectName("Faint")
        foot.addWidget(self.zoom_label)
        outer.addWidget(footer)

        self.zoom_in.clicked.connect(lambda: self._step_zoom(1.25))
        self.zoom_out.clicked.connect(lambda: self._step_zoom(0.8))
        self.fit_button.clicked.connect(self._toggle_fit)
        self.prev_button.clicked.connect(lambda: self.goto_page(self._page - 1))
        self.next_button.clicked.connect(lambda: self.goto_page(self._page + 1))

    # -- 文档生命周期 ---------------------------------------------------- #
    @property
    def path(self) -> Optional[str]:
        return self._path

    def close_document(self) -> None:
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:
                pass
        self._doc = None
        self._path = None
        self._scans = {}
        self._manual = {}
        self._page = 0
        self.canvas.clear_content()
        self.stack.setCurrentIndex(0)
        self.name_label.setFullText("未选择文件")
        self.page_chip.setText("—")
        self.page_hint.setText("—")
        self.zoom_label.setText("")
        self.prev_button.setEnabled(False)
        self.next_button.setEnabled(False)

    def open_document(self, path: str, ruleset: RuleSet) -> bool:
        self.close_document()
        try:
            doc = fitz.open(path)
            if doc.needs_pass:
                doc.close()
                return False
        except Exception:
            return False
        self._doc = doc
        self._path = path
        self._ruleset = ruleset.copy()
        self.name_label.setFullText(os.path.basename(path))
        self.name_label.setToolTip(path)
        self.prev_button.setEnabled(True)
        self.next_button.setEnabled(True)
        self.stack.setCurrentIndex(1)
        self._render()
        return True

    def set_rules(self, ruleset: RuleSet) -> None:
        self._ruleset = ruleset.copy()

    def set_scans(self, scans: Sequence[PageScan]) -> None:
        self._scans = {scan.page_number: scan for scan in scans}
        self._excluded = {}
        self._render()

    # -- 手动选区 -------------------------------------------------------- #
    def set_manual_mode(self, mode: str) -> None:
        """mode: "off" | "box" | "text"。两种手动模式都允许拖框或点选。"""
        self._manual_mode = mode if mode in ("off", "box", "text") else "off"
        self.canvas.set_mode(self._manual_mode)

    def manual_mode(self) -> str:
        return self._manual_mode

    def manual_map(self, with_text: bool = False) -> Dict[int, List]:
        """当前文档的手动选区：页号（0 基）→ 矩形（或 (矩形, 原文)），直接喂给打码流程。"""
        if with_text:
            return {
                page: [(rect, text) for rect, text in items]
                for page, items in self._manual.items()
                if items
            }
        return {
            page: [rect for rect, _text in items]
            for page, items in self._manual.items()
            if items
        }

    def manual_total(self) -> int:
        return sum(len(items) for items in self._manual.values())

    def page_manual_count(self, page: Optional[int] = None) -> int:
        return len(self._manual.get(self._page if page is None else page, []))

    def add_manual(self, rects: Sequence[Tuple[float, float, float, float]], text: str) -> None:
        if not rects:
            return
        self._manual.setdefault(self._page, []).extend((tuple(r), text) for r in rects)
        self.canvas.set_manual([rect for rect, _t in self._manual.get(self._page, [])])
        self.manualChanged.emit(self.manual_total(), self.page_manual_count())

    def undo_manual(self) -> None:
        items = self._manual.get(self._page) or []
        if not items:
            return
        items.pop()
        if not items:
            self._manual.pop(self._page, None)
        self.canvas.set_manual([rect for rect, _t in self._manual.get(self._page, [])])
        self.manualChanged.emit(self.manual_total(), self.page_manual_count())

    def clear_manual(self, only_page: bool = False) -> None:
        if only_page:
            self._manual.pop(self._page, None)
        else:
            self._manual = {}
        self.canvas.set_manual([rect for rect, _t in self._manual.get(self._page, [])])
        self.manualChanged.emit(self.manual_total(), self.page_manual_count())

    # -- 取消/恢复智能检测命中 -------------------------------------------- #
    def excluded_map(self) -> Dict[int, List[Tuple[float, float, float, float]]]:
        """被取消的命中矩形：页号 → 矩形列表，打码时跳过。"""
        out: Dict[int, List[Tuple[float, float, float, float]]] = {}
        for page, indices in self._excluded.items():
            scan = self._scans.get(page)
            if scan is None or not indices:
                continue
            rects: List[Tuple[float, float, float, float]] = []
            for index in sorted(indices):
                if 0 <= index < len(scan.hits):
                    rects.extend(tuple(r) for r in scan.hits[index].rects)
            if rects:
                out[page] = rects
        return out

    def excluded_count(self, page: Optional[int] = None) -> int:
        if page is None:
            return sum(len(v) for v in self._excluded.values())
        return len(self._excluded.get(page, ()))

    def rule_hit_count(self, page: Optional[int] = None) -> int:
        """本页（或全文）仍在生效的规则命中数。"""
        if page is not None:
            scan = self._scans.get(page)
            if scan is None:
                return 0
            return max(0, len(scan.hits) - len(self._excluded.get(page, ())))
        total = 0
        for number, scan in self._scans.items():
            total += max(0, len(scan.hits) - len(self._excluded.get(number, ())))
        return total

    def clear_excluded(self, only_page: bool = False) -> None:
        if only_page:
            self._excluded.pop(self._page, None)
        else:
            self._excluded = {}
        self._render()
        self.excludedChanged.emit()

    def _on_hit_clicked(self, x0: float, y0: float, x1: float, y1: float) -> None:
        scan = self._scans.get(self._page)
        if scan is None:
            return
        target = fitz.Rect(x0, y0, x1, y1)
        for index, hit in enumerate(scan.hits):
            for rect in hit.rects:
                if fitz.Rect(rect).intersects(target):
                    dropped = self._excluded.setdefault(self._page, set())
                    if index in dropped:
                        dropped.discard(index)
                    else:
                        dropped.add(index)
                    if not dropped:
                        self._excluded.pop(self._page, None)
                    self._render()
                    self.excludedChanged.emit()
                    return

    def _on_manual_clicked(self, x: float, y: float) -> None:
        items = self._manual.get(self._page) or []
        point = fitz.Point(x, y)
        for index in range(len(items) - 1, -1, -1):
            rect = fitz.Rect(items[index][0])
            if rect.contains(point):
                items.pop(index)
                if not items:
                    self._manual.pop(self._page, None)
                self.canvas.set_manual([r for r, _t in self._manual.get(self._page, [])])
                self.manualChanged.emit(self.manual_total(), self.page_manual_count())
                return

    # -- 画布回调 -------------------------------------------------------- #
    def _on_box_selected(self, x0: float, y0: float, x1: float, y1: float) -> None:
        rect = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        text = ""
        if self._doc is not None:
            try:
                text = self._doc[self._page].get_text("text", clip=fitz.Rect(rect)).strip()
            except Exception:
                text = ""
        self.add_manual([rect], text.replace("\n", " "))
        self.regionSelected.emit([rect], text)

    def _on_point_selected(self, x: float, y: float) -> None:
        if self._doc is None:
            return
        try:
            rects, text = pick_token(self._doc[self._page], (x, y))
        except Exception:
            rects, text = [], ""
        if not rects:
            return
        self.add_manual(rects, text)
        self.regionSelected.emit(list(rects), text)

    def page_count(self) -> int:
        return self._doc.page_count if self._doc is not None else 0

    def current_page(self) -> int:
        return self._page

    def goto_page(self, index: int) -> None:
        if self._doc is None:
            return
        index = max(0, min(self._doc.page_count - 1, index))
        if index == self._page and self.canvas._pixmap is not None:
            return
        self._page = index
        self._render()
        self.pageChanged.emit(index)

    # -- 缩放 ------------------------------------------------------------ #
    def _toggle_fit(self) -> None:
        self._fit = self.fit_button.isChecked()
        self._render()

    def _step_zoom(self, factor: float) -> None:
        if self._fit:
            self._fit = False
            self.fit_button.setChecked(False)
        self._zoom = max(_MIN_ZOOM, min(_MAX_ZOOM, self._zoom * factor))
        self._render()
        self.zoomChanged.emit(self._zoom)

    def _effective_zoom(self) -> float:
        if self._doc is None:
            return 1.0
        if not self._fit:
            return self._zoom
        width = self.area.viewport().width() - _MARGIN * 2 - 6
        if width <= 60:
            return self._zoom
        page_width = self._doc[self._page].rect.width or 1.0
        return max(_MIN_ZOOM, min(_MAX_ZOOM, width / page_width))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._fit and self._doc is not None:
            self._render()

    # -- 渲染 ------------------------------------------------------------ #
    def _render(self) -> None:
        if self._doc is None:
            return
        if not (0 <= self._page < self._doc.page_count):
            self._page = 0
        page = self._doc[self._page]
        zoom = self._effective_zoom()
        dpr = max(1.0, self.devicePixelRatioF())
        matrix = fitz.Matrix(zoom * dpr, zoom * dpr)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(dpr)

        scan = self._scans.get(self._page)
        dropped = self._excluded.get(self._page) or set()
        boxes: List[Tuple[Tuple[float, float, float, float], str, bool]] = []
        if scan is not None:
            for index, hit in enumerate(scan.hits):
                for rect in hit.rects:
                    boxes.append((rect, f"{hit.rule_name}：{hit.text}", index in dropped))

        manual_rects = [rect for rect, _text in self._manual.get(self._page, [])]
        self.canvas.set_content(pixmap, boxes, zoom, (page.rect.width, page.rect.height))
        self.canvas.set_manual(manual_rects)
        total = self._doc.page_count
        self.page_chip.setText(f"第 {self._page + 1} / {total} 页")
        self.page_hint.setText(f"{self._page + 1} / {total}")
        self.zoom_label.setText(f"{int(round(zoom * 100))}%")
        self.prev_button.setEnabled(self._page > 0)
        self.next_button.setEnabled(self._page < total - 1)
