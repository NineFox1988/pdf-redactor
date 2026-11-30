"""规则编辑对话框：带正则实时校验与示例文本试跑。"""

from __future__ import annotations

import re
from typing import List, Tuple

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..rules import VALIDATORS, Rule
from .theme import Palette, palette_for

_STYLES = [("black", "黑色块（推荐）"), ("white", "白色块"), ("label", "文字标签")]
_VALIDATORS = [
    ("none", "不校验"),
    ("cnid", "中国大陆身份证（GB 11643 校验位）"),
    ("luhn", "银行卡号（Luhn 校验）"),
    ("email", "电子邮箱格式"),
    ("mobile", "手机号号段"),
]


class StylePreview(QWidget):
    """把三种打码样式画出来，让用户一眼看懂差异。"""

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette
        self.style = "black"
        self.label = "[已隐去]"
        self.keep_tail = 0
        self.sample = "13800138000"
        self.setFixedHeight(38)
        self.setMinimumWidth(210)

    def configure(self, style: str, label: str, keep_tail: int) -> None:
        self.style = style
        self.label = label or "[已隐去]"
        self.keep_tail = keep_tail
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        font = QFont(self.font())
        font.setPixelSize(14)
        painter.setFont(font)
        metrics = QFontMetricsF(font)

        keep = max(0, min(self.keep_tail, len(self.sample) - 1))
        head = self.sample[: len(self.sample) - keep] if keep else self.sample
        tail = self.sample[len(self.sample) - keep:] if keep else ""

        box = QRectF(2, 5, metrics.horizontalAdvance(head) + 8, 26)
        if self.style == "black":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#111111"))
            painter.drawRoundedRect(box, 2, 2)
        elif self.style == "white":
            painter.setPen(QPen(QColor(self.palette_.border_strong), 1))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(box, 2, 2)
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(box, 2, 2)
            painter.setPen(QPen(QColor(self.palette_.muted)))
            inner = QFont(font)
            inner.setPixelSize(11)
            painter.setFont(inner)
            painter.drawText(box, Qt.AlignCenter, self.label)
            painter.setFont(font)

        x = box.right() + 4
        if tail:
            painter.setPen(QPen(QColor(self.palette_.text)))
            painter.drawText(QRectF(x, 5, 90, 26), Qt.AlignVCenter | Qt.AlignLeft, tail)
        painter.end()


class RuleDialog(QDialog):
    def __init__(self, palette: Palette, rule: Rule | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_ = palette or palette_for("dark")
        self._editing = rule is not None
        self._rule = rule.copy(new_id=False) if rule is not None else Rule(
            name="", pattern="", kind="regex"
        )
        self.setWindowTitle("编辑规则" if self._editing else "新建规则")
        self.setMinimumWidth(600)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(10)

        # -- 匹配 ------------------------------------------------------- #
        group_match = QGroupBox("匹配条件")
        form = QFormLayout(group_match)
        form.setContentsMargins(14, 16, 14, 12)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.name_edit = QLineEdit(self._rule.name)
        self.name_edit.setPlaceholderText("例如：员工工号")
        form.addRow("规则名称", self.name_edit)

        self.kind_combo = QComboBox()
        self.kind_combo.addItem("正则表达式", "regex")
        self.kind_combo.addItem("固定文本", "literal")
        self.kind_combo.setCurrentIndex(0 if self._rule.kind == "regex" else 1)
        form.addRow("匹配方式", self.kind_combo)

        self.pattern_edit = QPlainTextEdit(self._rule.pattern)
        self.pattern_edit.setPlaceholderText("正则示例：\\bEMP[- ]?\\d{6}\\b")
        self.pattern_edit.setFixedHeight(64)
        self.pattern_edit.setTabChangesFocus(True)
        form.addRow("表达式 / 文本", self.pattern_edit)

        self.case_box = QCheckBox("忽略大小写")
        self.case_box.setChecked("i" in (self._rule.flags or ""))
        form.addRow("", self.case_box)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.group_spin = QSpinBox()
        self.group_spin.setRange(0, 9)
        self.group_spin.setValue(max(0, self._rule.group))
        self.group_spin.setFixedWidth(64)
        group_hint = QLabel("第 0 组为整段匹配，需要只遮括号内的部分就填 1")
        group_hint.setObjectName("Faint")
        row.addWidget(self.group_spin)
        row.addWidget(group_hint, 1)
        form.addRow("提取分组", row)

        self.validator_combo = QComboBox()
        for key, text in _VALIDATORS:
            self.validator_combo.addItem(text, key)
        index = self.validator_combo.findData(self._rule.validator or "none")
        self.validator_combo.setCurrentIndex(max(0, index))
        form.addRow("二次校验", self.validator_combo)

        root.addWidget(group_match)

        # -- 样式 ------------------------------------------------------- #
        group_style = QGroupBox("打码样式")
        style_form = QFormLayout(group_style)
        style_form.setContentsMargins(14, 16, 14, 12)
        style_form.setSpacing(8)
        style_form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.style_combo = QComboBox()
        for key, text in _STYLES:
            self.style_combo.addItem(text, key)
        self.style_combo.setCurrentIndex(max(0, self.style_combo.findData(self._rule.style)))
        style_form.addRow("遮盖方式", self.style_combo)

        self.label_edit = QLineEdit(self._rule.label)
        self.label_edit.setPlaceholderText("例如：[已隐去] 或 *")
        style_form.addRow("标签文字", self.label_edit)

        numbers = QHBoxLayout()
        numbers.setSpacing(8)
        self.tail_spin = QSpinBox()
        self.tail_spin.setRange(0, 8)
        self.tail_spin.setValue(max(0, self._rule.keep_tail))
        self.tail_spin.setFixedWidth(64)
        pad_label = QLabel("保留末尾位数")
        pad_label.setObjectName("Faint")
        self.pad_spin = QSpinBox()
        self.pad_spin.setRange(0, 8)
        self.pad_spin.setValue(max(0, int(round(self._rule.pad))))
        self.pad_spin.setFixedWidth(64)
        pad_hint = QLabel("块外扩点数")
        pad_hint.setObjectName("Faint")
        numbers.addWidget(self.tail_spin)
        numbers.addWidget(pad_label)
        numbers.addSpacing(10)
        numbers.addWidget(self.pad_spin)
        numbers.addWidget(pad_hint)
        numbers.addStretch(1)
        style_form.addRow("细节", numbers)

        self.preview = StylePreview(self.palette_)
        style_form.addRow("预览", self.preview)
        root.addWidget(group_style)

        # -- 试跑 ------------------------------------------------------- #
        group_test = QGroupBox("示例文本试跑")
        test_layout = QVBoxLayout(group_test)
        test_layout.setContentsMargins(12, 14, 12, 10)
        test_layout.setSpacing(6)
        self.test_input = QPlainTextEdit()
        self.test_input.setFixedHeight(56)
        self.test_input.setPlaceholderText("粘贴一段文本，验证规则会不会误伤或漏抓")
        test_layout.addWidget(self.test_input)
        test_row = QHBoxLayout()
        self.test_button = QPushButton("试跑")
        self.test_button.setFixedWidth(80)
        self.test_summary = QLabel("")
        self.test_summary.setObjectName("Muted")
        test_row.addWidget(self.test_button)
        test_row.addWidget(self.test_summary, 1)
        test_layout.addLayout(test_row)
        self.test_result = QTextEdit()
        self.test_result.setReadOnly(True)
        self.test_result.setFixedHeight(72)
        test_layout.addWidget(self.test_result)
        root.addWidget(group_test)

        self.button_box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.button_box.button(QDialogButtonBox.Save).setText("保存")
        self.button_box.button(QDialogButtonBox.Cancel).setText("取消")
        self.button_box.button(QDialogButtonBox.Save).setObjectName("Primary")
        root.addWidget(self.button_box)

        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self.reject)
        self.kind_combo.currentIndexChanged.connect(self._sync_kind)
        self.style_combo.currentIndexChanged.connect(self._sync_style)
        self.label_edit.textChanged.connect(self._sync_style)
        self.tail_spin.valueChanged.connect(self._sync_style)
        self.test_button.clicked.connect(self._run_test)

        self._sync_kind()
        self._sync_style()
        self.name_edit.setFocus()
        self._fit_to_screen()

    def _fit_to_screen(self) -> None:
        """按内容给高度，但不超过屏幕可用区域（小屏笔记本也能完整显示）。"""
        screen = QApplication.primaryScreen()
        hint = self.sizeHint()
        width = max(hint.width(), 620)
        height = hint.height()
        if screen is not None:
            avail = screen.availableGeometry()
            width = min(width, max(520, avail.width() - 80))
            height = min(height, max(480, avail.height() - 80))
        self.resize(width, height)

    # -- 状态同步 -------------------------------------------------------- #
    def _sync_kind(self) -> None:
        is_regex = self.kind_combo.currentData() == "regex"
        self.group_spin.setEnabled(is_regex)
        self.validator_combo.setEnabled(is_regex)
        self.case_box.setEnabled(is_regex)
        self.pattern_edit.setPlaceholderText(
            "正则示例：\\bEMP[- ]?\\d{6}\\b" if is_regex else "需要整段遮盖的固定文本，例如：某某科技有限公司"
        )

    def _sync_style(self) -> None:
        style = self.style_combo.currentData()
        self.label_edit.setEnabled(style == "label")
        self.preview.configure(style, self.label_edit.text(), self.tail_spin.value())

    # -- 收集 ------------------------------------------------------------ #
    def _collect(self) -> Rule:
        rule = self._rule
        rule.name = self.name_edit.text().strip() or "未命名规则"
        rule.kind = self.kind_combo.currentData()
        rule.pattern = self.pattern_edit.toPlainText()
        rule.group = int(self.group_spin.value())
        rule.validator = self.validator_combo.currentData()
        rule.style = self.style_combo.currentData()
        rule.label = self.label_edit.text().strip() or "[已隐去]"
        rule.keep_tail = int(self.tail_spin.value())
        rule.pad = float(self.pad_spin.value())
        rule.flags = "i" if self.case_box.isChecked() else ""
        rule.builtin = False
        return rule

    def _validate(self) -> str:
        pattern = self.pattern_edit.toPlainText()
        if not pattern.strip():
            return "表达式不能为空。"
        if not self.name_edit.text().strip():
            return "请填写规则名称。"
        if self.kind_combo.currentData() == "regex":
            try:
                compiled = re.compile(pattern, re.IGNORECASE if self.case_box.isChecked() else 0)
            except re.error as exc:
                return f"正则语法有误：{exc}"
            if compiled.groups and self.group_spin.value() > compiled.groups:
                return f"该正则只有 {compiled.groups} 个分组。"
        return ""

    def _on_accept(self) -> None:
        message = self._validate()
        if message:
            self.test_summary.setText(message)
            self.test_summary.setStyleSheet(f"color: {self.palette_.danger};")
            return
        self._collect()
        self.accept()

    # -- 试跑 ------------------------------------------------------------ #
    def _run_test(self) -> None:
        text = self.test_input.toPlainText()
        if not text.strip():
            self.test_summary.setText("先在下方输入一段示例文本。")
            self.test_result.clear()
            return
        message = self._validate()
        if message:
            self.test_summary.setText(message)
            self.test_result.clear()
            return
        rule = self._collect()
        accepted, rejected = self._match(rule, text)
        if not accepted and not rejected:
            self.test_summary.setText("没有匹配到任何内容。")
            self.test_result.clear()
            return
        self.test_summary.setText(f"命中 {len(accepted)} 处，被校验过滤 {len(rejected)} 处")
        self.test_summary.setStyleSheet(f"color: {self.palette_.success if accepted else self.palette_.warn};")

        html = ["<div style='line-height:1.6'>"]
        ranges = sorted([(s, e, True) for s, e, _ in accepted] + [(s, e, False) for s, e, _ in rejected])
        cursor = 0
        for start, end, ok in ranges:
            start = max(start, cursor)
            if end <= start:
                continue
            html.append(self._escape(text[cursor:start]))
            color = "#B42318" if ok else "#8A5A00"
            bg = "rgba(240,68,56,0.20)" if ok else "rgba(227,160,8,0.22)"
            html.append(
                f"<span style='background:{bg};color:{color};border-radius:2px'>"
                f"{self._escape(text[start:end])}</span>"
            )
            cursor = end
        html.append(self._escape(text[cursor:]))
        html.append("</div>")
        self.test_result.setHtml("".join(html))

    @staticmethod
    def _escape(value: str) -> str:
        return (
            value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\n", "<br/>").replace(" ", "&nbsp;")
        )

    @staticmethod
    def _match(rule: Rule, text: str) -> Tuple[List[Tuple[int, int, str]], List[Tuple[int, int, str]]]:
        accepted: List[Tuple[int, int, str]] = []
        rejected: List[Tuple[int, int, str]] = []
        validator = VALIDATORS.get(rule.validator or "none", VALIDATORS["none"])[1]
        if rule.kind == "literal":
            needle = rule.pattern
            if not needle:
                return accepted, rejected
            start = text.find(needle)
            while start >= 0:
                accepted.append((start, start + len(needle), needle))
                start = text.find(needle, start + len(needle))
            return accepted, rejected
        try:
            pattern = re.compile(rule.pattern, re.IGNORECASE if "i" in rule.flags else 0)
        except re.error:
            return accepted, rejected
        for match in pattern.finditer(text):
            try:
                start, end = match.span(rule.group)
            except (IndexError, re.error):
                continue
            if start < 0 or end <= start:
                continue
            value = text[start:end]
            if validator(value):
                accepted.append((start, end, value))
            else:
                rejected.append((start, end, value))
        return accepted, rejected

    # -- 结果 ------------------------------------------------------------ #
    def result_rule(self) -> Rule:
        return self._rule
