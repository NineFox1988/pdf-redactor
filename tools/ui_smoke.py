"""离屏冒烟：跑通界面主流程并输出截图，供开发自检。

用法：QT_QPA_PLATFORM=offscreen PDF_REDACTOR_HOME=out/cfg python tools/ui_smoke.py
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from pdf_redactor.store import Store
from pdf_redactor.ui import main_window as mw
from pdf_redactor.ui.results_dialog import ResultsDialog
from pdf_redactor.ui.rule_dialog import RuleDialog
from pdf_redactor.ui.theme import apply_theme

SAMPLES = [
    "samples/sample_登记表.pdf",
    "samples/sample_payment.pdf",
    "samples/sample_扫描件.pdf",
]
OUT = "out/smoke"
captured = {}


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        if name.endswith(".pdf"):
            os.unlink(os.path.join(OUT, name))

    app = QApplication(sys.argv)
    store = Store()
    settings = store.load_settings()
    settings.theme = "dark"
    settings.output_dir = os.path.abspath(OUT)
    settings.suffix = "_已打码"
    store.save_settings(settings)
    apply_theme(app, settings.theme)

    window = mw.MainWindow(SAMPLES)
    window.resize(1360, 880)
    window.show()

    def shoot(name: str) -> None:
        window.grab().save(os.path.join(OUT, name))

    def step1() -> None:
        shoot("01_main.png")

    def step2() -> None:
        QTimer.singleShot(600, step3)

    def step3() -> None:
        window.scan_thread.submit(window._current_path, window.ruleset.copy(), priority=True)
        QTimer.singleShot(600, step4)

    def step4() -> None:
        dialog = RuleDialog(window.palette_, window.ruleset.by_id("builtin.cn_mobile"), window)
        dialog.test_input.setPlainText(
            "我的手机号是 13812345678，座机 010-88886666，身份证 110101198804120037。"
        )
        dialog._run_test()
        dialog.show()
        app.processEvents()
        time.sleep(0.2)
        app.processEvents()
        dialog.grab().save(os.path.join(OUT, "02_rule_dialog.png"))
        captured["rule_ok"] = "命中 2 处" in dialog.test_summary.text() or "命中 1 处" in dialog.test_summary.text()
        captured["rule_text"] = dialog.test_summary.text()
        dialog.close()
        QTimer.singleShot(100, step5)

    def step5() -> None:
        # 跳过模态结果框，直接跑批量
        original = mw.ResultsDialog

        class _Silent(ResultsDialog):
            def exec(self):  # noqa: D401
                captured["results"] = list(self.results)
                return 0

        mw.ResultsDialog = _Silent
        window._start_batch()

        def wait_done() -> None:
            if window._running:
                QTimer.singleShot(120, wait_done)
                return
            mw.ResultsDialog = original
            shoot("03_after_batch.png")
            results = captured.get("results", [])
            dialog = ResultsDialog(window.palette_, results, window)
            dialog.show()
            app.processEvents()
            time.sleep(0.2)
            app.processEvents()
            dialog.grab().save(os.path.join(OUT, "04_results.png"))
            dialog.close()
            captured["done"] = True
            window.shutdown()
            app.quit()

        QTimer.singleShot(400, wait_done)

    QTimer.singleShot(300, step1)
    QTimer.singleShot(500, step2)
    code = app.exec()
    results = captured.get("results", [])
    print("规则试跑：", captured.get("rule_text"))
    for result in results:
        print(
            f"{os.path.basename(result.src)} ok={result.ok} pages={result.pages} hits={result.hits} "
            f"leaks={len(result.leaks)} warn={len(result.warnings)} -> {os.path.basename(result.dst or '')}"
        )
    print("输出目录：", os.path.abspath(OUT))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
