"""批量完成后的结果汇总对话框。"""

from __future__ import annotations

import os
from typing import List

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..redact import FileResult
from .theme import Palette


class ResultsDialog(QDialog):
    def __init__(self, palette: Palette, results: List[FileResult], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self.results = results
        ok_count = sum(1 for r in results if r.ok and not r.leaks)
        failed = [r for r in results if not r.ok]
        leaky = [r for r in results if r.ok and r.leaks]
        hits = sum(r.hits for r in results)
        elapsed = sum(r.elapsed for r in results)

        self.setWindowTitle("打码结果")
        self.resize(720, 420)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(10)

        title = QLabel(f"完成 {ok_count} / {len(results)} 个文件")
        title.setObjectName("H1")
        root.addWidget(title)

        subtitle = QLabel(f"共打码 {hits} 处 · 累计耗时 {elapsed:.2f} 秒 · 文件均在本机处理")
        subtitle.setObjectName("Muted")
        root.addWidget(subtitle)

        if failed or leaky:
            messages = []
            if failed:
                messages.append(f"{len(failed)} 个文件处理失败，见下方状态列。")
            if leaky:
                messages.append(f"{len(leaky)} 个文件自检发现残留，建议换更严格的规则重做。")
            banner = QLabel("\n".join(messages))
            banner.setObjectName("WarnBox")
            banner.setWordWrap(True)
            root.addWidget(banner)

        table = QTableWidget(len(results), 5)
        table.setHorizontalHeaderLabels(["文件", "页", "命中", "状态", "输出"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setShowGrid(False)
        table.setAlternatingRowColors(False)
        table.setWordWrap(False)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        table.setColumnWidth(1, 46)
        table.setColumnWidth(2, 50)
        table.setColumnWidth(3, 152)

        for row, result in enumerate(results):
            name = QTableWidgetItem(os.path.basename(result.src))
            name.setToolTip(result.src)
            pages = QTableWidgetItem(str(result.pages) if result.pages else "—")
            pages.setTextAlignment(Qt.AlignCenter)
            hits = QTableWidgetItem(str(result.hits) if result.ok else "—")
            hits.setTextAlignment(Qt.AlignCenter)
            warnings = [w for w in result.warnings if w]
            if not result.ok:
                status_text, status_color = "失败", self.palette_.danger
            elif result.leaks:
                status_text, status_color = "自检异常", self.palette_.danger
            elif result.image_only:
                status_text, status_color = "已完成 · 扫描件", self.palette_.warn
            else:
                status_text, status_color = "已完成", self.palette_.success
            status = QTableWidgetItem(status_text)
            status.setTextAlignment(Qt.AlignCenter)
            status.setForeground(QBrush(QColor(status_color)))
            if warnings:
                status.setToolTip("\n".join(warnings[:4]))
            output = QTableWidgetItem(os.path.basename(result.dst) if result.dst else result.error)
            output.setToolTip(result.dst or result.error)
            table.setItem(row, 0, name)
            table.setItem(row, 1, pages)
            table.setItem(row, 2, hits)
            table.setItem(row, 3, status)
            table.setItem(row, 4, output)
        root.addWidget(table, 1)

        buttons = QHBoxLayout()
        self.open_dir_button = QPushButton("打开输出目录")
        self.open_dir_button.setIconSize(self.open_dir_button.iconSize())
        buttons.addWidget(self.open_dir_button)
        buttons.addStretch(1)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.button(QDialogButtonBox.Close).setText("关闭")
        box.button(QDialogButtonBox.Close).setObjectName("Primary")
        buttons.addWidget(box)
        root.addLayout(buttons)

        self.open_dir_button.clicked.connect(self._open_dir)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)

        self.open_dir_button.setVisible(any(r.dst for r in results))

    def _open_dir(self) -> None:
        for result in self.results:
            if result.dst and os.path.exists(result.dst):
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(os.path.abspath(result.dst))))
                return
