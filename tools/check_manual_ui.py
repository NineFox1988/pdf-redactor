"""离屏检查：手动选区页与画布上的琥珀色选框。"""

from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdf_redactor.detect import pick_token  # noqa: E402
from pdf_redactor.store import Store  # noqa: E402
from pdf_redactor.ui.main_window import MainWindow  # noqa: E402
from pdf_redactor.ui.theme import apply_theme  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "out", "manual")


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    app = QApplication(sys.argv)
    store = Store()
    settings = store.load_settings()
    apply_theme(app, settings.theme)
    window = MainWindow([os.path.join(HERE, "samples", "sample_登记表.pdf")])
    window.resize(1360, 880)
    window.show()
    for _ in range(60):
        app.processEvents()
        time.sleep(0.03)

    # 切到手动页
    window.rules_panel.set_tab(window.rules_panel.TAB_MANUAL)
    window.rules_panel.manual_toggle.setChecked(True)
    app.processEvents()
    time.sleep(0.2)

    # 用真实的点选逻辑挑两个词，再用一个拖框矩形
    doc = window.preview._doc
    page = doc[window.preview.current_page()]
    for word in ("张伟", "13812345678"):
        text = page.get_text("text")
        index = text.find(word)
        if index < 0:
            continue
        rects, picked = [], ""
        for block in page.get_text("rawdict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    chars = span.get("chars", [])
                    joined = "".join(c.get("c", "") for c in chars)
                    if word[:2] in joined and not rects:
                        pos = joined.find(word[:2])
                        bbox = chars[pos]["bbox"]
                        rects, picked = pick_token(page, ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2))
        if rects:
            window.preview.add_manual(rects, picked)
    window.preview.add_manual([(110.0, 196.0, 330.0, 214.0)], "邮箱一行")
    app.processEvents()
    time.sleep(0.2)

    print("选区总数", window.preview.manual_total(), "本页", window.preview.page_manual_count())
    window.grab().save(os.path.join(OUT, "01_manual_tab.png"))
    window.rules_panel.set_tab(window.rules_panel.TAB_SMART)
    app.processEvents()
    time.sleep(0.2)
    window.grab().save(os.path.join(OUT, "02_smart_tab.png"))

    window.shutdown()
    print("已写出", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
