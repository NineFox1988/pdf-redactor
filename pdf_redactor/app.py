"""GUI 入口。"""

from __future__ import annotations

import atexit
import os
import sys
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .resources import asset_path
from .store import APP_ID, APP_NAME, VERSION, Store
from .ui.main_window import MainWindow
from .ui.theme import apply_theme


def _pdf_args(argv: List[str]) -> List[str]:
    wanted: List[str] = []
    for arg in argv[1:]:
        if arg.startswith("-"):
            continue
        if os.path.isdir(arg) or arg.lower().endswith(".pdf"):
            wanted.append(arg)
    return wanted


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    QApplication.setAttribute(Qt.AA_DontShowIconsInMenus, False)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_ID)
    app.setApplicationVersion(VERSION)

    icon_file = asset_path("icon.png")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))

    settings = Store().load_settings()
    apply_theme(app, settings.theme)

    window = MainWindow(_pdf_args(argv))
    # 三条退出路径都兜住：正常关窗（closeEvent）、⌘Q（aboutToQuit）、
    # 以及解释器收尾（atexit，早于 PySide 销毁 QApplication）。
    app.aboutToQuit.connect(window.shutdown)
    atexit.register(window.shutdown)
    window.show()
    try:
        return app.exec()
    finally:
        window.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
