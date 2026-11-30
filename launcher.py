"""PyInstaller 入口：绝对导入，避免 `__main__.py` 相对导入在冻结后失效。"""

from __future__ import annotations

import multiprocessing
import sys

from pdf_redactor.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
