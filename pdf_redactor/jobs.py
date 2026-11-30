"""后台任务：批量打码与击中预扫描都跑在 QThread 里，界面永不卡死。"""

from __future__ import annotations

import os
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from PySide6.QtCore import QMutex, QThread, QWaitCondition, Signal

from .detect import PageScan
from .redact import FileResult, Options, open_document, output_path, redact_file, scan_page, unique_path
from .rules import RuleSet


@dataclass
class ScanSummary:
    path: str = ""
    pages: int = 0
    hits: int = 0
    per_rule: Dict[str, int] = field(default_factory=dict)
    image_only: bool = False
    error: str = ""
    scans: List[PageScan] = field(default_factory=list)


def scan_summary(path: str, ruleset: RuleSet) -> ScanSummary:
    """全文档扫描，只读不写，供"命中"列与预览高亮使用。"""
    summary = ScanSummary(path=path)
    try:
        doc = open_document(path)
    except Exception as exc:  # noqa: BLE001
        summary.error = str(exc)
        return summary
    try:
        summary.pages = doc.page_count
        image_only = True
        for index in range(doc.page_count):
            scan = scan_page(doc[index], ruleset)
            summary.scans.append(scan)
            if scan.char_count >= 24:
                image_only = False
            for hit in scan.hits:
                summary.hits += 1
                summary.per_rule[hit.rule_name] = summary.per_rule.get(hit.rule_name, 0) + 1
        summary.image_only = image_only
    except Exception as exc:  # noqa: BLE001
        summary.error = str(exc)
    finally:
        doc.close()
    return summary


class ScanThread(QThread):
    """串行扫描队列；新提交的任务会覆盖尚未开始的旧任务。"""

    scanned = Signal(object)  # ScanSummary

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._mutex = QMutex()
        self._wait = QWaitCondition()
        self._queue: Deque[Tuple[str, RuleSet]] = deque()
        self._running = True

    def submit(self, path: str, ruleset: RuleSet, priority: bool = False) -> None:
        """priority=True 插队到最前（用户刚点开的文件），否则排到队尾。"""
        self._mutex.lock()
        pending = {item[0] for item in self._queue}
        if path not in pending:
            item = (path, ruleset)
            if priority:
                self._queue.appendleft(item)
            else:
                self._queue.append(item)
        self._mutex.unlock()
        self._wait.wakeAll()

    def stop(self) -> None:
        self._mutex.lock()
        self._running = False
        self._mutex.unlock()
        self._wait.wakeAll()

    def run(self) -> None:  # noqa: D401
        while True:
            self._mutex.lock()
            while self._running and not self._queue:
                self._wait.wait(self._mutex, 200)
            if not self._running:
                self._mutex.unlock()
                return
            path, ruleset = self._queue.popleft()
            self._mutex.unlock()
            self.scanned.emit(scan_summary(path, ruleset))


class BatchThread(QThread):
    """批量打码；逐个文件推进，并把每页进度回传给进度条。"""

    fileStarted = Signal(int, str)
    fileProgress = Signal(int, int, int)  # 索引, 已处理页, 总页数
    fileFinished = Signal(int, object)  # 索引, FileResult
    finishedAll = Signal(list)  # List[FileResult]

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._files: List[str] = []
        self._ruleset: RuleSet = RuleSet()
        self._options = Options()
        self._out_dir: Optional[str] = None
        self._targets: List[str] = []
        self._manual: Dict[str, Dict[int, List[Tuple[float, float, float, float]]]] = {}
        self._skip: Dict[str, Dict[int, List[Tuple[float, float, float, float]]]] = {}
        self._cancelled = False

    def configure(
        self,
        files: List[str],
        ruleset: RuleSet,
        options: Options,
        out_dir: Optional[str],
        targets: Optional[List[str]] = None,
        manual: Optional[Dict[str, Dict[int, List[Tuple[float, float, float, float]]]]] = None,
        skip: Optional[Dict[str, Dict[int, List[Tuple[float, float, float, float]]]]] = None,
    ) -> None:
        self._files = list(files)
        self._ruleset = ruleset.copy()
        self._options = options
        self._out_dir = out_dir or None
        self._targets = list(targets or [])
        self._manual = dict(manual or {})
        self._skip = dict(skip or {})
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:  # noqa: D401
        results: List[FileResult] = []
        for index, src in enumerate(self._files):
            if self._cancelled:
                break
            self.fileStarted.emit(index, src)
            if index < len(self._targets) and self._targets[index]:
                target = self._targets[index]
            else:
                target = unique_path(output_path(src, self._out_dir, self._options.suffix))

            def _progress(done: int, total: int, _i=index) -> None:
                self.fileProgress.emit(_i, done, total)

            result = redact_file(
                src,
                target,
                self._ruleset,
                self._options,
                progress=None if self._cancelled else _progress,
                manual=self._manual.get(src),
                skip=self._skip.get(src),
            )
            results.append(result)
            self.fileFinished.emit(index, result)
        self.finishedAll.emit(results)


def expand_inputs(paths: List[str], recursive: bool = True) -> List[str]:
    """把文件与文件夹混合的输入展开成去重、稳定的 PDF 路径列表。"""
    found: List[str] = []
    seen = set()

    def _add(path: str) -> None:
        real = os.path.abspath(path)
        if real not in seen:
            seen.add(real)
            found.append(real)

    for raw in paths:
        path = os.path.abspath(raw)
        if os.path.isdir(path):
            if recursive:
                for root, dirs, files in os.walk(path):
                    dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                    for name in sorted(files):
                        if name.lower().endswith(".pdf"):
                            _add(os.path.join(root, name))
            else:
                for name in sorted(os.listdir(path)):
                    full = os.path.join(path, name)
                    if os.path.isfile(full) and name.lower().endswith(".pdf"):
                        _add(full)
        elif os.path.isfile(path) and path.lower().endswith(".pdf"):
            _add(path)
    return found
