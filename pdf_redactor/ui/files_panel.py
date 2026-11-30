"""左侧文件列表：拖放、批量添加、命中数与状态。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedLayout,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..jobs import ScanSummary, expand_inputs
from ..redact import FileResult
from .icons import icon
from .theme import Palette
from .widgets import DropZone, chip, icon_button


@dataclass
class FileEntry:
    path: str
    pages: int = 0
    hits: int = 0
    scanned: bool = False
    status: str = "待处理"
    output: str = ""
    error: str = ""
    done: bool = False


class FileTable(QTableWidget):
    filesDropped = Signal(list)

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(0, 4, parent)
        self.palette_ = palette
        self.setAcceptDrops(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setFrameShape(QTableWidget.NoFrame)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(34)
        self.setIconSize(QSize(14, 14))
        self.setHorizontalHeaderLabels(["文件", "页", "命中", "状态"])
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        self.setColumnWidth(1, 38)
        self.setColumnWidth(2, 44)
        self.setColumnWidth(3, 76)
        self.setStyleSheet(
            f"QTableWidget {{ border: 0; background: transparent; }}"
            f"QTableWidget::item {{ border-bottom: 1px solid {palette.border}; }}"
        )

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()


class FilesPanel(QWidget):
    selectionChanged = Signal(str)
    filesChanged = Signal()
    add_filesRequested = Signal()
    addFolderRequested = Signal()

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self._entries: List[FileEntry] = []
        self._suppress = False

        panel = QWidget(self)
        panel.setObjectName("Panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("文件")
        title.setObjectName("CardTitle")
        head.addWidget(title)
        self.count_chip = chip("0 个")
        head.addWidget(self.count_chip)
        head.addStretch(1)
        self.clear_button = icon_button("trash", "清空列表", palette, 16)
        head.addWidget(self.clear_button)
        layout.addLayout(head)

        self.drop_zone = DropZone(palette)
        self.table = FileTable(palette)
        self.stack = QStackedLayout()
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.drop_zone)
        self.stack.addWidget(self.table)
        holder = QWidget()
        holder.setLayout(self.stack)
        layout.addWidget(holder, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.add_files_button = QPushButton(" 添加文件")
        self.add_files_button.setIcon(icon("file", palette.muted, 15))
        self.add_files_button.setIconSize(QSize(15, 15))
        self.add_folder_button = QPushButton(" 文件夹")
        self.add_folder_button.setIcon(icon("folder", palette.muted, 15))
        self.add_folder_button.setIconSize(QSize(15, 15))
        self.remove_button = icon_button("x", "移除选中", palette, 16)
        helper = QLabel("可拖入多个文件或整个文件夹")
        helper.setObjectName("Faint")
        helper.setWordWrap(True)
        buttons.addWidget(self.add_files_button)
        buttons.addWidget(self.add_folder_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addWidget(helper)

        self.drop_zone.pathsDropped.connect(self.add_paths)
        self.drop_zone.clicked.connect(lambda: self.add_filesRequested.emit())
        self.table.filesDropped.connect(self.add_paths)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button.clicked.connect(self.clear)

    # -- 数据 ------------------------------------------------------------ #
    @property
    def entries(self) -> List[FileEntry]:
        return self._entries

    def paths(self) -> List[str]:
        return [e.path for e in self._entries]

    def add_paths(self, paths: List[str]) -> int:
        found = expand_inputs(paths)
        known = {os.path.abspath(e.path) for e in self._entries}
        added = 0
        for path in found:
            if path in known:
                continue
            known.add(path)
            self._entries.append(FileEntry(path=path))
            added += 1
        if added:
            self._rebuild()
            self.filesChanged.emit()
            if len(self._entries) == added:
                self.table.selectRow(0)
        return added

    def clear(self) -> None:
        if not self._entries:
            return
        self._entries = []
        self._rebuild()
        self.filesChanged.emit()
        self.selectionChanged.emit("")

    def remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        for row in rows:
            if 0 <= row < len(self._entries):
                self._entries.pop(row)
        self._rebuild()
        self.filesChanged.emit()
        if self._entries:
            self.table.selectRow(min(rows[-1], len(self._entries) - 1))
        else:
            self.selectionChanged.emit("")

    def current_path(self) -> str:
        row = self.table.currentRow()
        if 0 <= row < len(self._entries):
            return self._entries[row].path
        return ""

    def restore(self, entries: List[FileEntry], selected: str = "") -> None:
        """主题切换后重建面板时，把原有条目原样放回来。"""
        self._entries = list(entries)
        self._rebuild()
        if selected:
            self.select_path(selected)

    def select_path(self, path: str) -> None:
        for row, entry in enumerate(self._entries):
            if entry.path == path:
                self.table.selectRow(row)
                return

    def summary(self) -> tuple[int, int, int]:
        total = len(self._entries)
        hits = sum(e.hits for e in self._entries)
        done = sum(1 for e in self._entries if e.done)
        return total, hits, done

    # -- 更新 ------------------------------------------------------------ #
    def apply_scan(self, summary: ScanSummary) -> None:
        for row, entry in enumerate(self._entries):
            if entry.path != summary.path:
                continue
            entry.pages = summary.pages
            entry.hits = summary.hits
            entry.scanned = True
            if not entry.done:
                entry.status = "待处理" if not summary.error else "无法读取"
                entry.error = summary.error
            self._paint_row(row)
            break

    def set_hits(self, path: str, hits: int) -> None:
        """取消/恢复命中后刷新命中列。"""
        for row, entry in enumerate(self._entries):
            if entry.path == path and not entry.done:
                entry.hits = hits
                self._paint_row(row)
                break

    def apply_result(self, index: int, result: FileResult) -> None:
        if not (0 <= index < len(self._entries)):
            return
        entry = self._entries[index]
        entry.done = True
        entry.pages = result.pages or entry.pages
        entry.hits = result.hits
        entry.output = result.dst
        entry.error = result.error
        if not result.ok:
            entry.status = "失败"
        elif result.leaks:
            entry.status = "自检异常"
        elif result.image_only:
            entry.status = "扫描件"
        else:
            entry.status = "已完成"
        notes = [w for w in result.warnings if w]
        entry.error = result.error or "\n".join(notes[:3])
        self._paint_row(index)

    def mark_busy(self, index: int) -> None:
        if 0 <= index < len(self._entries):
            self._entries[index].status = "处理中…"
            self._entries[index].done = False
            self._paint_row(index)

    def reset_status(self) -> None:
        for entry in self._entries:
            entry.done = False
            entry.error = ""
            entry.status = "待处理"
        self._rebuild()

    def set_enabled(self, enabled: bool) -> None:
        for widget in (self.add_files_button, self.add_folder_button, self.remove_button,
                       self.clear_button, self.table, self.drop_zone):
            widget.setEnabled(enabled)

    # -- 内部 ------------------------------------------------------------ #
    def _rebuild(self) -> None:
        self._suppress = True
        self.table.setRowCount(len(self._entries))
        for row, entry in enumerate(self._entries):
            self._paint_row(row)
        self._suppress = False
        has_files = bool(self._entries)
        self.stack.setCurrentIndex(1 if has_files else 0)
        self.count_chip.setText(f"{len(self._entries)} 个")

    def _paint_row(self, row: int) -> None:
        if not (0 <= row < len(self._entries)):
            return
        entry = self._entries[row]
        name = QTableWidgetItem(os.path.basename(entry.path))
        name.setIcon(icon("file", self.palette_.accent if not entry.done else self.palette_.muted, 14, 1.5))
        name.setToolTip(entry.path)
        name.setData(Qt.UserRole, entry.path)
        font = name.font()
        font.setPixelSize(12)
        name.setFont(font)

        pages = QTableWidgetItem(str(entry.pages) if entry.pages else "—")
        pages.setTextAlignment(Qt.AlignCenter)
        hits = QTableWidgetItem(str(entry.hits) if entry.scanned else "—")
        hits.setTextAlignment(Qt.AlignCenter)
        hits.setForeground(QBrush(QColor(self.palette_.text if entry.hits else self.palette_.faint)))

        status = QTableWidgetItem(entry.status)
        status.setTextAlignment(Qt.AlignCenter)
        color = self.palette_.muted
        if entry.status == "已完成":
            color = self.palette_.success
        elif entry.status in ("失败", "无法读取", "自检异常"):
            color = self.palette_.danger
        elif entry.status in ("扫描件", "疑似扫描件", "无敏感信息"):
            color = self.palette_.warn
        elif entry.status == "处理中…":
            color = self.palette_.accent
        status.setForeground(QBrush(QColor(color)))
        if entry.error or entry.output:
            status.setToolTip(entry.error or entry.output)

        self.table.setItem(row, 0, name)
        self.table.setItem(row, 1, pages)
        self.table.setItem(row, 2, hits)
        self.table.setItem(row, 3, status)

    def _on_selection(self) -> None:
        if self._suppress:
            return
        self.selectionChanged.emit(self.current_path())
