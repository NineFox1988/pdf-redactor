"""主窗口：文件、预览、规则三栏 + 底部执行条。"""

from __future__ import annotations

import os
from typing import List, Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ..jobs import BatchThread, ScanSummary, ScanThread
from ..redact import FileResult, Options, output_path, unique_path
from ..rules import Rule, RuleSet
from ..resources import asset_path
from ..store import APP_NAME, VERSION, Settings, Store
from .files_panel import FileEntry, FilesPanel
from .icons import icon
from .preview import PreviewPane
from .results_dialog import ResultsDialog
from .rule_dialog import RuleDialog
from .rules_panel import RulesPanel
from .theme import LIGHT, apply_theme, palette_for
from .widgets import ElidedLabel, LogoTitle, chip, icon_button, icon_role_color


class MainWindow(QMainWindow):
    def __init__(self, initial_files: Optional[List[str]] = None) -> None:
        super().__init__()
        self.store = Store()
        self.settings: Settings = self.store.load_settings()
        self.options: Options = self.store.load_options()
        self.options.ocr_language = self.settings.ocr_language
        self.options.ocr_dpi = self.settings.ocr_dpi
        self.ruleset: RuleSet = self.store.load_rules()
        self.palette_ = palette_for(self.settings.theme)

        self._scans: dict[str, ScanSummary] = {}
        self._current_path = ""
        self._running = False

        self.scan_thread = ScanThread(self)
        self.scan_thread.scanned.connect(self._on_scanned)
        self.scan_thread.start()

        self.batch_thread = BatchThread(self)
        self.batch_thread.fileStarted.connect(self._on_file_started)
        self.batch_thread.fileProgress.connect(self._on_file_progress)
        self.batch_thread.fileFinished.connect(self._on_file_finished)
        self.batch_thread.finishedAll.connect(self._on_batch_done)

        self.setAcceptDrops(True)
        self.setWindowTitle(f"{APP_NAME}")
        icon_file = asset_path("icon.png")
        if os.path.exists(icon_file):
            self.setWindowIcon(QIcon(icon_file))
        self.setMinimumSize(QSize(1080, 680))
        self.resize(QSize(self.settings.window_width, self.settings.window_height))

        self._build_ui()
        self._install_shortcuts()

        if initial_files:
            QTimer.singleShot(80, lambda: self._add_paths(initial_files))

    # ------------------------------------------------------------------ #
    # 构建界面
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.palette_ = palette_for(self.settings.theme)
        root = QWidget()
        root.setObjectName("Root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_header())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 12, 12, 6)
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(8)

        self.files_panel = FilesPanel(self.palette_)
        self.files_panel.setMinimumWidth(270)
        self.splitter.addWidget(self.files_panel)

        self.preview = PreviewPane(self.palette_)
        preview_card = QWidget()
        preview_card.setObjectName("Panel")
        card_layout = QVBoxLayout(preview_card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.addWidget(self.preview)
        preview_card.setMinimumWidth(380)
        self.splitter.addWidget(preview_card)

        self.rules_panel = RulesPanel(self.palette_, self.ruleset, self.options)
        self.rules_panel.setMinimumWidth(290)
        self.splitter.addWidget(self.rules_panel)

        sizes = self.settings.splitter or [330, 620, 330]
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes(sizes)
        body_layout.addWidget(self.splitter, 1)
        layout.addWidget(body, 1)

        layout.addWidget(self._build_footer())
        self.setCentralWidget(root)

        status = QStatusBar()
        status.setSizeGripEnabled(False)
        self.status_label = QLabel("就绪")
        self.status_right = QLabel(f"{VERSION} · 全程本地处理")
        self.status_right.setObjectName("Faint")
        status.addWidget(self.status_label, 1)
        status.addPermanentWidget(self.status_right)
        self.setStatusBar(status)

        self._wire()
        self._refresh_icons()
        self._update_summary()
        self._update_output_label()
        self._set_status("就绪 · 拖入 PDF 即可开始")

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("Header")
        header.setFixedHeight(66)
        layout = QHBoxLayout(header)
        layout.setContentsMargins(18, 10, 14, 10)
        layout.setSpacing(10)
        layout.addWidget(LogoTitle(self.palette_))
        layout.addStretch(1)

        self.rule_chip = chip("本地处理 · 不联网")
        layout.addWidget(self.rule_chip)

        self.theme_button = QPushButton()
        self.theme_button.setObjectName("Ghost")
        self.theme_button.setToolTip("切换深色 / 浅色")
        self.theme_button.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.theme_button)

        self.help_button = QPushButton()
        self.help_button.setObjectName("Ghost")
        self.help_button.setToolTip("使用说明与原理")
        self.help_button.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.help_button)
        self._refresh_theme_button()
        return header

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setObjectName("Header")
        footer.setStyleSheet(
            f"#Header {{ background: {self.palette_.surface};"
            f" border-top: 1px solid {self.palette_.border}; border-bottom: 0; }}"
        )
        outer = QVBoxLayout(footer)
        outer.setContentsMargins(16, 10, 16, 10)
        outer.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)

        out_label = QLabel("输出到")
        out_label.setObjectName("Muted")
        row.addWidget(out_label)
        self.out_button = QPushButton()
        self.out_button.setObjectName("Ghost")
        self.out_button.setCursor(Qt.PointingHandCursor)
        self.out_button.setToolTip("选择输出文件夹")
        self.out_button.setMinimumWidth(190)
        self.out_button.setMaximumWidth(320)
        row.addWidget(self.out_button)
        self.out_reset = icon_button("refresh", "恢复为源文件所在目录", self.palette_, 15)
        row.addWidget(self.out_reset)

        suffix_label = QLabel("后缀")
        suffix_label.setObjectName("Muted")
        row.addWidget(suffix_label)
        self.suffix_edit = QLineEdit(self.settings.suffix)
        self.suffix_edit.setFixedWidth(110)
        self.suffix_edit.setToolTip("输出文件名后缀，例如 _已打码")
        row.addWidget(self.suffix_edit)

        row.addStretch(1)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("Muted")
        row.addWidget(self.summary_label)

        self.start_button = QPushButton("  开始打码")
        self.start_button.setObjectName("Primary")
        self.start_button.setIcon(icon("play", "#FFFFFF", 15))
        self.start_button.setIconSize(QSize(15, 15))
        self.start_button.setCursor(Qt.PointingHandCursor)
        self.start_button.setMinimumWidth(132)
        row.addWidget(self.start_button)
        outer.addLayout(row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setVisible(False)
        outer.addWidget(self.progress)

        self._footer = footer
        return footer

    # ------------------------------------------------------------------ #
    # 信号连接
    # ------------------------------------------------------------------ #
    def _wire(self) -> None:
        self.files_panel.add_filesRequested.connect(self._pick_files)
        self.files_panel.addFolderRequested.connect(self._pick_folder)
        self.files_panel.selectionChanged.connect(self._on_selection)
        self.files_panel.filesChanged.connect(self._on_files_changed)
        self.files_panel.add_files_button.clicked.connect(self._pick_files)
        self.files_panel.add_folder_button.clicked.connect(self._pick_folder)

        self.rules_panel.createRequested.connect(self._new_rule)
        self.rules_panel.editRequested.connect(self._edit_rule)
        self.rules_panel.duplicateRequested.connect(self._duplicate_rule)
        self.rules_panel.deleteRequested.connect(self._delete_rule)
        self.rules_panel.rulesChanged.connect(self._on_rules_changed)
        self.rules_panel.optionsChanged.connect(self._on_options_changed)
        self.rules_panel.manualModeToggled.connect(self._on_manual_mode)
        self.rules_panel.manualUndoRequested.connect(self.preview.undo_manual)
        self.rules_panel.seg_group.idClicked.connect(lambda *_: self._refresh_manual_counts())
        self.rules_panel.manualClearPageRequested.connect(self._clear_page_picks)
        self.rules_panel.manualClearAllRequested.connect(self._clear_all_picks)
        self.rules_panel.redactSelectionRequested.connect(self._redact_selection)
        self.preview.manualChanged.connect(self._on_manual_changed)
        self.preview.excludedChanged.connect(self._on_excluded_changed)
        self.preview.pageChanged.connect(lambda _i: self._refresh_manual_counts())

        self.out_button.clicked.connect(self._choose_output_dir)
        self.out_reset.clicked.connect(self._reset_output_dir)
        self.suffix_edit.textEdited.connect(self._on_suffix_edited)
        self.start_button.clicked.connect(self._on_primary)
        self.theme_button.clicked.connect(self._toggle_theme)
        self.help_button.clicked.connect(self._show_help)

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+O"), self, self._pick_files)
        QShortcut(QKeySequence("Ctrl+Shift+O"), self, self._pick_folder)
        QShortcut(QKeySequence("Ctrl+R"), self, self._on_primary)
        QShortcut(QKeySequence("F5"), self, self._on_primary)
        QShortcut(QKeySequence("Ctrl+E"), self, lambda: self._edit_rule(self.rules_panel.selected_rule_id()))

    # ------------------------------------------------------------------ #
    # 主题
    # ------------------------------------------------------------------ #
    def _refresh_theme_button(self) -> None:
        dark = self.settings.theme != "light"
        self.theme_button.setIcon(icon("sun" if dark else "moon", self.palette_.muted, 17))
        self.theme_button.setIconSize(QSize(17, 17))
        self.theme_button.setText("")
        self.help_button.setIcon(icon("help", self.palette_.muted, 17))
        self.help_button.setIconSize(QSize(17, 17))

    def _refresh_icons(self) -> None:
        for button in self.findChildren(QPushButton):
            name = button.property("iconName")
            if not name:
                continue
            role = button.property("iconRole") or "muted"
            size = button.property("iconPx") or 18
            button.setIcon(icon(name, icon_role_color(self.palette_, role), int(size)))

    def _toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme != "light" else "dark"
        self.store.save_settings(self.settings, self.options)
        self._rebuild_for_theme()

    def _rebuild_for_theme(self) -> None:
        entries = list(self.files_panel.entries)
        current = self._current_path
        page = self.preview.current_page()
        self.preview.close_document()

        palette = apply_theme(QApplication.instance(), self.settings.theme)
        self.palette_ = palette
        self._build_ui()
        self.files_panel.restore(entries, current)
        self.rules_panel.set_counts(self._scans.get(current).per_rule if current in self._scans else None)
        self._refresh_icons()
        if current:
            self.preview.open_document(current, self.ruleset)
            summary = self._scans.get(current)
            if summary:
                self.preview.set_scans(summary.scans)
            self.preview.goto_page(page)
        self._update_summary()

    # ------------------------------------------------------------------ #
    # 文件
    # ------------------------------------------------------------------ #
    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 PDF 文件", "", "PDF 文件 (*.pdf)")
        if paths:
            self._add_paths(paths)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择包含 PDF 的文件夹")
        if folder:
            self._add_paths([folder])

    def _add_paths(self, paths: List[str]) -> None:
        added = self.files_panel.add_paths(paths)
        if added == 0:
            self._set_status("没有新增可处理的 PDF 文件")
            return
        self._set_status(f"已添加 {added} 个文件，正在统计命中…")
        for entry in self.files_panel.entries:
            if entry.path not in self._scans and not entry.scanned:
                self.scan_thread.submit(entry.path, self.ruleset.copy(), priority=False)
        if not self._current_path:
            self.files_panel.table.selectRow(0)

    def _on_files_changed(self) -> None:
        self._update_summary()

    def _on_selection(self, path: str) -> None:
        if not path:
            self._current_path = ""
            self.preview.close_document()
            self.rules_panel.set_counts(None)
            self.rules_panel.set_manual_enabled(False)
            return
        if path == self._current_path and self.preview.path == path:
            return
        self._current_path = path
        if not self.preview.open_document(path, self.ruleset):
            self._set_status("该文件无法打开，可能已加密或损坏")
            self.rules_panel.set_counts(None)
            return
        self.rules_panel.set_manual_enabled(True)
        self._refresh_manual_counts()
        summary = self._scans.get(path)
        if summary is not None:
            self.preview.set_scans(summary.scans)
            self.rules_panel.set_counts(summary.per_rule)
            self._refresh_manual_counts()
        else:
            self.rules_panel.set_counts(None)
            self.scan_thread.submit(path, self.ruleset.copy(), priority=True)
        entry = next((e for e in self.files_panel.entries if e.path == path), None)
        if entry is not None and entry.scanned:
            self._set_status(f"{os.path.basename(path)} · {entry.pages} 页 · 命中 {entry.hits} 处")

    def _on_scanned(self, summary: ScanSummary) -> None:
        self._scans[summary.path] = summary
        self.files_panel.apply_scan(summary)
        if summary.path == self._current_path:
            self.preview.set_scans(summary.scans)
            self.rules_panel.set_counts(summary.per_rule)
            if summary.image_only and not summary.hits:
                self._set_status("该文件没有文字层（可能是扫描件），勾选“扫描件 OCR”后才能识别")
            elif summary.error:
                self._set_status(f"扫描失败：{summary.error}")
            else:
                self._set_status(
                    f"{os.path.basename(summary.path)} · {summary.pages} 页 · 命中 {summary.hits} 处"
                )
        self._update_summary()

    # ------------------------------------------------------------------ #
    # 规则
    # ------------------------------------------------------------------ #
    def _new_rule(self) -> None:
        dialog = RuleDialog(self.palette_, None, self)
        if dialog.exec() == RuleDialog.Accepted:
            rule = dialog.result_rule()
            self.ruleset.add(rule)
            self._after_rule_change(select=rule.id)

    def _edit_rule(self, rule_id: str) -> None:
        rule = self.ruleset.by_id(rule_id)
        if rule is None:
            return
        dialog = RuleDialog(self.palette_, rule, self)
        if dialog.exec() == RuleDialog.Accepted:
            edited = dialog.result_rule()
            index = self.ruleset.index_of(rule_id)
            if index >= 0:
                self.ruleset.rules[index] = edited
            self._after_rule_change(select=edited.id)

    def _duplicate_rule(self, rule_id: str) -> None:
        rule = self.ruleset.by_id(rule_id)
        if rule is None:
            return
        clone = rule.copy(new_id=True)
        clone.name = f"{rule.name} 副本"
        clone.builtin = False
        self.ruleset.add(clone)
        self._after_rule_change(select=clone.id)

    def _delete_rule(self, rule_id: str) -> None:
        rule = self.ruleset.by_id(rule_id)
        if rule is None:
            return
        answer = QMessageBox.question(
            self, "删除规则", f"确定删除规则「{rule.name}」吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.ruleset.remove(rule_id)
        self._after_rule_change(select="")

    def _after_rule_change(self, select: str = "") -> None:
        self.rules_panel.refresh(self._scans.get(self._current_path).per_rule
                                 if self._current_path in self._scans else None)
        if select:
            for index in range(self.rules_panel.tree.topLevelItemCount()):
                item = self.rules_panel.tree.topLevelItem(index)
                if item.data(0, Qt.UserRole) == select:
                    self.rules_panel.tree.setCurrentItem(item)
                    break
        self.store.save_rules(self.ruleset)
        self._on_rules_changed()

    def _on_rules_changed(self) -> None:
        self.store.save_rules(self.ruleset)
        self.preview.set_rules(self.ruleset)
        current = self._current_path
        if current:
            self._scans.pop(current, None)
            self.scan_thread.submit(current, self.ruleset.copy(), priority=True)
        self._set_status(f"规则已更新 · {self.ruleset.summary()}")

    def _on_options_changed(self) -> None:
        self.store.save_settings(self.settings, self.options)
        self._set_status("输出选项已保存")

    # ------------------------------------------------------------------ #
    # 输出位置
    # ------------------------------------------------------------------ #
    def _update_output_label(self) -> None:
        if self.settings.output_dir:
            path = self.settings.output_dir
            name = os.path.basename(path.rstrip(os.sep)) or path
            self.out_button.setText(f"  {name}")
            self.out_button.setToolTip(path)
        else:
            self.out_button.setText("  与源文件相同目录")
            self.out_button.setToolTip("输出到每个 PDF 所在的文件夹")

    def _choose_output_dir(self) -> None:
        start = self.settings.output_dir or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "选择输出文件夹", start)
        if folder:
            self.settings.output_dir = folder
            self._update_output_label()
            self.store.save_settings(self.settings, self.options)

    def _reset_output_dir(self) -> None:
        self.settings.output_dir = ""
        self._update_output_label()
        self.store.save_settings(self.settings, self.options)

    def _on_suffix_edited(self, text: str) -> None:
        self.settings.suffix = text
        self.options.suffix = text

    # ------------------------------------------------------------------ #
    # 执行
    # ------------------------------------------------------------------ #
    def _on_primary(self) -> None:
        if self._running:
            self.batch_thread.cancel()
            self.start_button.setEnabled(False)
            self._set_status("正在停止，当前文件处理完即中止")
            return
        self._start_batch()

    def _start_batch(self) -> None:
        files = self.files_panel.paths()
        if not files:
            self._warn("还没有文件", "先把 PDF 拖进左侧列表，或点击“添加文件”。")
            return
        if not self.ruleset.enabled_rules():
            self._warn("没有启用的规则", "至少勾选一条检测规则，否则不会遮住任何内容。")
            return
        suffix = self.suffix_edit.text().strip()
        if not suffix and not self.settings.output_dir:
            self._warn(
                "会覆盖原文件",
                "后缀为空且输出目录与源文件相同，将直接覆盖原始 PDF。\n"
                "请填写后缀，或另外指定一个输出目录。",
            )
            return
        if any(ch in suffix for ch in "/\\:*?\"<>|"):
            self._warn("后缀不合法", "文件名后缀不能包含 / \\ : * ? \" < > | 这些字符。")
            return
        self.options.suffix = suffix
        self.settings.suffix = suffix
        self.store.save_settings(self.settings, self.options)

        self.files_panel.reset_status()
        self._begin_run()
        self._set_status(f"开始处理 {len(files)} 个文件…")

        self._launch(files, None, self._manual_map(),
                     None, self._excluded_map())

    # -- 手动选区 -------------------------------------------------------- #
    def _manual_map(self, with_text: bool = False) -> dict:
        """当前文档的选区，只对它自己生效。"""
        if not self._current_path or self.preview.path != self._current_path:
            return {}
        manual = self.preview.manual_map(with_text=with_text)
        return {self._current_path: manual} if manual else {}

    def _excluded_map(self) -> dict:
        """被用户取消的智能检测命中，同样只对当前文档生效。"""
        if not self._current_path or self.preview.path != self._current_path:
            return {}
        dropped = self.preview.excluded_map()
        return {self._current_path: dropped} if dropped else {}

    def _refresh_manual_counts(self) -> None:
        self.rules_panel.update_manual_counts(
            self.preview.manual_total() if self.preview.path else 0,
            self.preview.page_manual_count() if self.preview.path else 0,
            bool(self._current_path),
            self.preview.rule_hit_count() if self.preview.path else 0,
            self.preview.excluded_count() if self.preview.path else 0,
        )
        if self._current_path:
            self.files_panel.set_hits(self._current_path, self.preview.rule_hit_count())
            self._update_summary()

    def _on_manual_mode(self, active: bool) -> None:
        if active and not self._current_path:
            self.rules_panel.set_manual_mode_checked(False)
            self._warn("还没有打开文件", "先在左侧选择一份 PDF，再在预览里框选。")
            return
        self.preview.set_manual_mode("box" if active else "off")
        self._set_status("选区模式：在预览里拖框或点选文字" if active else "就绪")

    def _clear_page_picks(self) -> None:
        self.preview.clear_manual(True)
        self.preview.clear_excluded(True)

    def _clear_all_picks(self) -> None:
        self.preview.clear_manual(False)
        self.preview.clear_excluded(False)

    def _on_manual_changed(self, total: int, page_count: int) -> None:
        self._refresh_manual_counts()

    def _on_excluded_changed(self) -> None:
        self._refresh_manual_counts()
        dropped = self.preview.excluded_count()
        if dropped:
            self._set_status(f"已取消 {dropped} 处智能检测命中（单击灰框可恢复）")
        else:
            self._set_status("已恢复全部智能检测命中")

    def _redact_selection(self) -> None:
        """只处理手动选中的区域（规则不参与）。"""
        if self._running:
            return
        path = self._current_path
        manual = self._manual_map(with_text=True).get(path or "", {})
        if not path or not manual:
            self._warn("还没有选区", "用「在预览中选区」在页面上拖框或点选文字，然后再打码。")
            return
        if self.preview.path != path:
            self._warn("请先选中该文件", "手动选区只对打开在预览里的文件有效。")
            return
        suffix = self.suffix_edit.text().strip()
        if not suffix and not self.settings.output_dir:
            self._warn("会覆盖原文件", "后缀为空且输出目录与源文件相同，将直接覆盖原始 PDF。")
            return
        self.options.suffix = suffix
        self.settings.suffix = suffix
        self.store.save_settings(self.settings, self.options)

        target = unique_path(output_path(path, self.settings.output_dir or None, suffix))
        dropped = self._excluded_map()
        self._begin_run()
        rule_hits = self.preview.rule_hit_count()
        picked = sum(len(v) for v in manual.values())
        self._set_status(f"正在打码：规则命中 {rule_hits} 处 + 手动选区 {picked} 处…")
        self._launch([path], [target], {path: manual}, None, dropped)

    def _begin_run(self) -> None:
        self._running = True
        self.start_button.setText("  停止")
        self.start_button.setIcon(icon("x", "#FFFFFF", 15))
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.splitter.setEnabled(False)
        self.out_button.setEnabled(False)
        self.out_reset.setEnabled(False)
        self.suffix_edit.setEnabled(False)
        self.rules_panel.set_enabled(False)

    def _launch(self, files, targets, manual, ruleset=None, skip=None) -> None:
        self.batch_thread.configure(
            files,
            ruleset if ruleset is not None else self.ruleset,
            self.options,
            self.settings.output_dir or None,
            targets,
            manual,
            skip,
        )
        self.batch_thread.start()

    def _on_file_started(self, index: int, path: str) -> None:
        self.files_panel.mark_busy(index)
        self._set_status(f"正在处理 {index + 1}/{len(self.files_panel.entries)}：{os.path.basename(path)}")

    def _on_file_progress(self, index: int, done: int, total: int) -> None:
        count = max(1, len(self.files_panel.entries))
        overall = (index + (done / max(1, total))) / count
        self.progress.setValue(int(overall * 1000))

    def _on_file_finished(self, index: int, result: FileResult) -> None:
        self.files_panel.apply_result(index, result)
        if result.dst and result.ok:
            self._scans.pop(result.src, None)

    def _on_batch_done(self, results: list) -> None:
        self._running = False
        self.start_button.setEnabled(True)
        self.start_button.setText("  开始打码")
        self.start_button.setIcon(icon("play", "#FFFFFF", 15))
        self.progress.setVisible(False)
        self.splitter.setEnabled(True)
        self.out_button.setEnabled(True)
        self.out_reset.setEnabled(True)
        self.suffix_edit.setEnabled(True)
        self.rules_panel.set_enabled(True)
        if self.preview.path:
            self.preview.clear_manual(False)
            self.preview.clear_excluded(False)
        self._refresh_manual_counts()

        ok = [r for r in results if r.ok]
        hits = sum(r.hits for r in ok)
        failed = [r for r in results if not r.ok]
        leaks = [r for r in ok if r.leaks]
        if failed:
            self._set_status(f"完成 {len(ok)} 个，失败 {len(failed)} 个 · 共打码 {hits} 处")
        elif leaks:
            self._set_status(f"完成 {len(ok)} 个，但 {len(leaks)} 个文件自检有残留，请检查")
        else:
            self._set_status(f"全部完成 · {len(ok)} 个文件 · 共打码 {hits} 处")
        self._update_summary()

        for entry in self.files_panel.entries:
            self._scans.pop(entry.path, None)
        current = self._current_path
        if current:
            self._scans.pop(current, None)
            self.scan_thread.submit(current, self.ruleset.copy(), priority=True)

        if results:
            ResultsDialog(self.palette_, results, self).exec()

    # ------------------------------------------------------------------ #
    # 状态与提示
    # ------------------------------------------------------------------ #
    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    def _update_summary(self) -> None:
        total, hits, done = self.files_panel.summary()
        scanned = sum(1 for e in self.files_panel.entries if e.scanned)
        if total == 0:
            self.summary_label.setText("")
        elif scanned < total:
            self.summary_label.setText(f"{total} 个文件 · 已统计 {scanned} 个")
        else:
            self.summary_label.setText(f"{total} 个文件 · 命中 {hits} 处")
        if hasattr(self, "start_button") and not self._running:
            self.start_button.setEnabled(total > 0)

    def _warn(self, title: str, text: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Information)
        box.exec()

    def _show_help(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("使用说明")
        box.setTextFormat(Qt.RichText)
        box.setText(
            "<b>三步完成打码</b><br>"
            "1. 把 PDF 拖进左侧列表（可整批拖文件夹）。<br>"
            "2. 在右侧确认要遮的规则；点开文件可预览红框位置。<br>"
            "3. 点“开始打码”，成品默认存到源文件旁。"
        )
        box.setInformativeText(
            "打码不是盖个黑块了事：工具会把原文字形、图片像素一并从 PDF 里删除，"
            "复制、搜索、OCR 都拿不到被遮的内容；同时清除元数据、批注与隐藏文字。\n\n"
            "规则支持正则表达式与二次校验（身份证校验位、银行卡 Luhn），"
            "例如“员工工号：EMP-20240117”这种内部编号可以自己加一条固定文本规则。\n\n"
            f"{APP_NAME} v{VERSION} · 处理全程在本机完成，不联网、不上传。"
        )
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    # ------------------------------------------------------------------ #
    # 窗口
    # ------------------------------------------------------------------ #
    def _save_layout(self) -> None:
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        self.settings.splitter = self.splitter.sizes()
        self.settings.suffix = self.suffix_edit.text()
        self.options.suffix = self.settings.suffix
        try:
            self.store.save_settings(self.settings, self.options)
            self.store.save_rules(self.ruleset)
        except OSError:
            pass

    def shutdown(self) -> None:
        """退出前的兜底清理：任何路径退出都不要留下跑着的线程。

        Qt 在 QThread 仍运行时销毁会直接 abort，所以这里必须等到线程真的结束；
        实在停不下来才 terminate（极端情况：MuPDF 卡在某个大文件上）。
        """
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True

        if self._running:
            self.batch_thread.cancel()
            if not self.batch_thread.wait(5000):
                self.batch_thread.terminate()
                self.batch_thread.wait(1000)
        self.scan_thread.stop()
        if not self.scan_thread.wait(3000):
            self.scan_thread.terminate()
            self.scan_thread.wait(1000)

    def closeEvent(self, event) -> None:
        if self._running:
            answer = QMessageBox.question(
                self, "仍在处理", "还有文件正在打码，确定要退出吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        self._save_layout()
        self.shutdown()
        self.preview.close_document()
        event.accept()

    # -- 拖放整个窗口 ---------------------------------------------------- #
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        if paths:
            self._add_paths(paths)
            event.acceptProposedAction()
