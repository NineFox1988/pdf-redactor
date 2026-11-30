"""右侧规则与输出选项面板。"""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..ocr import engine_available
from ..redact import Options
from ..rules import Rule, RuleSet
from .icons import icon
from .theme import Palette
from .widgets import chip, divider, icon_button


class RulesPanel(QWidget):
    rulesChanged = Signal()
    editRequested = Signal(str)
    createRequested = Signal()
    duplicateRequested = Signal(str)
    deleteRequested = Signal(str)
    optionsChanged = Signal()
    manualModeToggled = Signal(bool)
    manualUndoRequested = Signal()
    manualClearPageRequested = Signal()
    manualClearAllRequested = Signal()
    redactSelectionRequested = Signal()

    TAB_SMART = 0
    TAB_MANUAL = 1

    def __init__(self, palette: Palette, ruleset: RuleSet, options: Options,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self.ruleset = ruleset
        self.options = options

        panel = QWidget(self)
        panel.setObjectName("Panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(12, 12, 12, 12)
        panel_layout.setSpacing(9)

        # 规则页的容器：把原来的规则列表 + 输出选项整体装进第一页
        self.rules_page = QWidget()
        layout = QVBoxLayout(self.rules_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("检测规则")
        title.setObjectName("CardTitle")
        head.addWidget(title)
        self.count_chip = chip("—")
        head.addWidget(self.count_chip)
        head.addStretch(1)
        self.add_button = icon_button("plus", "新建规则", palette, 16)
        head.addWidget(self.add_button)
        layout.addLayout(head)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["规则", "命中"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setFrameShape(QTreeWidget.NoFrame)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tree.setIndentation(4)
        self.tree.setStyleSheet(
            f"QTreeWidget {{ border: 0; background: transparent; }}"
            f"QTreeWidget::item {{ border-bottom: 1px solid {palette.border}; padding: 5px 2px; }}"
        )
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.setColumnWidth(1, 44)
        layout.addWidget(self.tree, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(5)
        self.edit_button = QPushButton("编辑")
        self.copy_button = icon_button("copy", "复制规则", palette, 15)
        self.delete_button = icon_button("trash", "删除规则", palette, 15)
        self.up_button = icon_button("up", "上移", palette, 15)
        self.down_button = icon_button("down", "下移", palette, 15)
        buttons.addWidget(self.edit_button)
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.up_button)
        buttons.addWidget(self.down_button)
        buttons.addWidget(self.delete_button)
        layout.addLayout(buttons)

        layout.addWidget(divider())

        options_title = QLabel("输出处理")
        options_title.setObjectName("CardTitle")
        layout.addWidget(options_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.check_metadata = QCheckBox("清除文档元数据")
        self.check_metadata.setToolTip("作者、公司、标题、创建软件等属性，常被忽略却会泄漏身份")
        self.check_annotations = QCheckBox("删除批注与表单")
        self.check_annotations.setToolTip("评论区里经常残留未经打码的原文")
        self.check_embedded = QCheckBox("删除附件与脚本")
        self.check_embedded.setToolTip("移除内嵌文件、JavaScript 与隐藏图层")
        self.check_links = QCheckBox("删除可点击链接")
        self.check_links.setToolTip("链接地址本身可能包含订单号、邮箱")
        self.check_hidden = QCheckBox("清除隐藏文字")
        self.check_hidden.setToolTip("不可见文本层（OCR 底字、白色文字）同样能被复制出来")
        self.check_ocr = QCheckBox("扫描件 OCR")
        self.check_ocr.setToolTip("对没有文字层的图片型 PDF 先识别再打码，需要本机安装 Tesseract")
        self.check_verify = QCheckBox("打码后自检")
        self.check_verify.setToolTip("重新打开成品再扫一遍，确认没有残留")

        grid.addWidget(self.check_metadata, 0, 0)
        grid.addWidget(self.check_annotations, 0, 1)
        grid.addWidget(self.check_embedded, 1, 0)
        grid.addWidget(self.check_links, 1, 1)
        grid.addWidget(self.check_hidden, 2, 0)
        grid.addWidget(self.check_ocr, 2, 1)
        grid.addWidget(self.check_verify, 3, 0)
        layout.addLayout(grid)

        self.ocr_hint = QLabel("")
        self.ocr_hint.setObjectName("Faint")
        self.ocr_hint.setWordWrap(True)
        layout.addWidget(self.ocr_hint)

        # 同步选项与规则
        self.check_metadata.setChecked(options.remove_metadata)
        self.check_annotations.setChecked(options.remove_annotations)
        self.check_embedded.setChecked(options.remove_embedded)
        self.check_links.setChecked(options.remove_links)
        self.check_hidden.setChecked(options.remove_hidden_text)
        self.check_ocr.setChecked(options.ocr)
        self.check_verify.setChecked(options.verify)

        for box in (self.check_metadata, self.check_annotations, self.check_embedded,
                    self.check_links, self.check_hidden, self.check_ocr, self.check_verify):
            box.toggled.connect(self._on_option_toggled)

        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _col: self.editRequested.emit(item.data(0, Qt.UserRole)))
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.add_button.clicked.connect(self.createRequested.emit)
        self.edit_button.clicked.connect(lambda: self._emit_edit())
        self.copy_button.clicked.connect(lambda: self.duplicateRequested.emit(self.selected_rule_id()))
        self.delete_button.clicked.connect(lambda: self.deleteRequested.emit(self.selected_rule_id()))
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button.clicked.connect(lambda: self._move(1))

        self.refresh()
        self._update_ocr_hint()

        # ---- 两页：智能检测 / 手动选区 ---------------------------------- #
        self.manual_page = self._build_manual_page()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.rules_page)
        self.stack.addWidget(self.manual_page)

        seg = QHBoxLayout()
        seg.setSpacing(4)
        self.seg_smart = QPushButton("智能检测")
        self.seg_manual = QPushButton("手动选区")
        self.seg_group = QButtonGroup(self)
        for index, button in enumerate((self.seg_smart, self.seg_manual)):
            button.setCheckable(True)
            button.setObjectName("Seg")
            button.setProperty("seg", True)
            self.seg_group.addButton(button, index)
            seg.addWidget(button, 1)
        self.seg_smart.setChecked(True)
        self.seg_group.idClicked.connect(self._switch_page)
        panel_layout.addLayout(seg)
        panel_layout.addWidget(self.stack, 1)

    # -- 手动选区页 ------------------------------------------------------ #
    def _build_manual_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(9)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("手动选区")
        title.setObjectName("CardTitle")
        head.addWidget(title)
        self.manual_chip = chip("0 处")
        head.addWidget(self.manual_chip)
        head.addStretch(1)
        layout.addLayout(head)

        hint = QLabel("在预览里拖动鼠标框选，或直接单击文字选中；智能检测的命中仍然有效，两者相加。")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.manual_toggle = QPushButton("在预览中选区")
        self.manual_toggle.setCheckable(True)
        self.manual_toggle.setObjectName("Primary")
        self.manual_toggle.setToolTip("打开后预览里会出现十字光标，可拖框或点选文字")
        layout.addWidget(self.manual_toggle)

        self.manual_count = QLabel("手动 本页 0 处 · 全文 0 处")
        self.manual_count.setObjectName("Faint")
        layout.addWidget(self.manual_count)

        self.rule_count = QLabel("规则命中 0 处（与选区叠加）")
        self.rule_count.setObjectName("Faint")
        self.rule_count.setWordWrap(True)
        layout.addWidget(self.rule_count)

        row = QHBoxLayout()
        row.setSpacing(5)
        self.manual_undo = QPushButton("撤销")
        self.manual_clear_page = QPushButton("清空本页")
        self.manual_clear_all = QPushButton("清空全部")
        for button in (self.manual_undo, self.manual_clear_page, self.manual_clear_all):
            button.setObjectName("Ghost")
        row.addWidget(self.manual_undo)
        row.addWidget(self.manual_clear_page)
        row.addWidget(self.manual_clear_all)
        layout.addLayout(row)

        layout.addStretch(1)

        self.manual_redact = QPushButton("打码当前文件")
        self.manual_redact.setObjectName("Primary")
        self.manual_redact.setToolTip("规则命中与手动选区一起打码；被取消的命中会跳过")
        self.manual_redact.setEnabled(False)
        layout.addWidget(self.manual_redact)

        tip = QLabel("规则命中与手动选区是叠加的：单击红色命中框可取消这处（变灰），再单击恢复；"
                     "选区按页记录，翻页不会丢。")
        tip.setObjectName("Faint")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        self.manual_toggle.toggled.connect(self._on_toggle)
        self.manual_toggle.toggled.connect(self.manualModeToggled.emit)
        self.manual_undo.clicked.connect(self.manualUndoRequested.emit)
        self.manual_clear_page.clicked.connect(self.manualClearPageRequested.emit)
        self.manual_clear_all.clicked.connect(self.manualClearAllRequested.emit)
        self.manual_redact.clicked.connect(self.redactSelectionRequested.emit)
        return page

    def _on_toggle(self, checked: bool) -> None:
        self.manual_toggle.setText("结束选区" if checked else "在预览中选区")

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index != self.TAB_MANUAL and self.manual_toggle.isChecked():
            self.manual_toggle.setChecked(False)

    def set_tab(self, index: int) -> None:
        button = self.seg_smart if index == self.TAB_SMART else self.seg_manual
        button.setChecked(True)
        self._switch_page(index)

    def current_tab(self) -> int:
        return self.stack.currentIndex()

    def update_manual_counts(self, total: int, page_count: int, has_file: bool,
                             rule_hits: int = 0, excluded: int = 0) -> None:
        self.manual_chip.setText(f"{total} 处")
        self.manual_count.setText(f"手动 本页 {page_count} 处 · 全文 {total} 处")
        if excluded:
            self.rule_count.setText(
                f"规则命中 {rule_hits} 处 · 已取消 {excluded} 处（单击灰框可恢复）"
            )
        else:
            self.rule_count.setText(f"规则命中 {rule_hits} 处（与选区叠加）")
        self.manual_redact.setEnabled(has_file and (total > 0 or rule_hits > 0))
        self.manual_undo.setEnabled(page_count > 0)
        self.manual_clear_page.setEnabled(page_count > 0)
        self.manual_clear_all.setEnabled(total > 0 or excluded > 0)

    def set_manual_enabled(self, enabled: bool) -> None:
        self.manual_toggle.setEnabled(enabled)
        if not enabled and self.manual_toggle.isChecked():
            self.manual_toggle.setChecked(False)
        if not enabled:
            self.update_manual_counts(0, 0, False)

    def set_manual_mode_checked(self, checked: bool) -> None:
        self.manual_toggle.blockSignals(True)
        self.manual_toggle.setChecked(checked)
        self.manual_toggle.blockSignals(False)

    # -- 公共 ------------------------------------------------------------ #
    def selected_rule_id(self) -> str:
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item is not None else ""

    def refresh(self, counts: Optional[Dict[str, int]] = None) -> None:
        self.tree.blockSignals(True)
        current = self.selected_rule_id()
        self.tree.clear()
        for rule in self.ruleset.rules:
            item = QTreeWidgetItem(self.tree)
            item.setText(0, rule.name)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if rule.enabled else Qt.Unchecked)
            item.setData(0, Qt.UserRole, rule.id)
            item.setToolTip(0, self._tooltip(rule))
            count = counts.get(rule.name, 0) if counts else None
            text = str(count) if count else "—"
            item.setText(1, text)
            item.setTextAlignment(1, Qt.AlignCenter)
            item.setForeground(1, QBrush(QColor(self.palette_.accent if count else self.palette_.faint)))
            if not rule.enabled:
                item.setForeground(0, QBrush(QColor(self.palette_.faint)))
            if rule.id == current:
                self.tree.setCurrentItem(item)
        self.tree.blockSignals(False)
        enabled = len(self.ruleset.enabled_rules())
        self.count_chip.setText(f"{enabled} / {len(self.ruleset.rules)} 启用")
        self._update_buttons()

    def set_counts(self, counts: Optional[Dict[str, int]]) -> None:
        self.tree.blockSignals(True)
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            rule_id = item.data(0, Qt.UserRole)
            rule = self.ruleset.by_id(rule_id)
            if rule is None:
                continue
            count = (counts or {}).get(rule.name, 0)
            item.setText(1, str(count) if count else "—")
            item.setForeground(1, QBrush(QColor(self.palette_.accent if count else self.palette_.faint)))
        self.tree.blockSignals(False)

    def set_enabled(self, enabled: bool) -> None:
        for widget in (self.tree, self.add_button, self.edit_button, self.copy_button,
                       self.delete_button, self.up_button, self.down_button,
                       self.check_metadata, self.check_annotations, self.check_embedded,
                       self.check_links, self.check_hidden, self.check_ocr, self.check_verify):
            widget.setEnabled(enabled)

    # -- 内部 ------------------------------------------------------------ #
    def _tooltip(self, rule: Rule) -> str:
        kind = "字面量" if rule.kind == "literal" else "正则"
        parts = [f"{kind}：{rule.pattern}"]
        if rule.validator and rule.validator != "none":
            parts.append(f"校验：{rule.validator}")
        style = {"black": "黑色块", "white": "白色块", "label": "文字标签"}.get(rule.style, rule.style)
        parts.append(f"样式：{style}")
        if rule.keep_tail:
            parts.append(f"保留末位：{rule.keep_tail}")
        if rule.note:
            parts.append(rule.note)
        return "\n".join(parts)

    def _emit_edit(self) -> None:
        rule_id = self.selected_rule_id()
        if rule_id:
            self.editRequested.emit(rule_id)

    def _move(self, delta: int) -> None:
        rule_id = self.selected_rule_id()
        if not rule_id:
            return
        self.ruleset.move(rule_id, delta)
        self.refresh()
        self.rulesChanged.emit()

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        rule = self.ruleset.by_id(item.data(0, Qt.UserRole))
        if rule is None:
            return
        rule.enabled = item.checkState(0) == Qt.Checked
        item.setForeground(0, QBrush(QColor(self.palette_.text if rule.enabled else self.palette_.faint)))
        enabled = len(self.ruleset.enabled_rules())
        self.count_chip.setText(f"{enabled} / {len(self.ruleset.rules)} 启用")
        self.rulesChanged.emit()

    def _update_buttons(self) -> None:
        has_selection = self.selected_rule_id() != ""
        self.edit_button.setEnabled(has_selection)
        self.copy_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)
        self.up_button.setEnabled(has_selection)
        self.down_button.setEnabled(has_selection)

    def _on_option_toggled(self) -> None:
        self.options.remove_metadata = self.check_metadata.isChecked()
        self.options.remove_annotations = self.check_annotations.isChecked()
        self.options.remove_embedded = self.check_embedded.isChecked()
        self.options.remove_links = self.check_links.isChecked()
        self.options.remove_hidden_text = self.check_hidden.isChecked()
        self.options.ocr = self.check_ocr.isChecked()
        self.options.verify = self.check_verify.isChecked()
        if self.options.ocr:
            self._update_ocr_hint()
        self.optionsChanged.emit()

    def _update_ocr_hint(self) -> None:
        if engine_available():
            self.ocr_hint.setText("已检测到 Tesseract，可识别英文与已安装的中文语言包。")
            self.ocr_hint.setObjectName("Faint")
        else:
            self.ocr_hint.setText("未检测到 Tesseract：纯图片 PDF 请先安装 OCR 引擎，否则将跳过文字识别。")
            self.ocr_hint.setObjectName("Faint")
        self.ocr_hint.style().unpolish(self.ocr_hint)
        self.ocr_hint.style().polish(self.ocr_hint)
