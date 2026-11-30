"""一键打包成各平台可执行文件。

    python scripts/build.py            # 当前平台
    python scripts/build.py --check    # 只检查环境，不打包

产物：
    macOS   dist/职称评审PDF打码工具.app（可拖进“应用程序”）
    Windows dist/PDFRedactor/职称评审PDF打码工具.exe
    Linux   dist/PDFRedactor/PDFRedactor
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "packaging", "pdf_redactor.spec")


def check() -> int:
    print(f"Python {sys.version.split()[0]} · {sys.platform}")
    missing = []
    try:
        import PySide6  # noqa: F401
    except ImportError:
        missing.append("PySide6-Essentials")
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        missing.append("PyMuPDF")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        missing.append("pyinstaller")

    icon = os.path.join(ROOT, "assets", "icon.png")
    if not os.path.exists(icon):
        print("提示：assets/icon.png 不存在，先跑 python tools/make_icon.py")

    if missing:
        print("缺少依赖：" + "、".join(missing))
        print("安装：pip install -e .[dev]")
        return 1
    print("依赖齐备，可以打包。")
    return 0


def build() -> int:
    if check() != 0:
        return 1
    cmd = [sys.executable, "-m", "PyInstaller", SPEC, "--noconfirm", "--clean",
           "--distpath", os.path.join(ROOT, "dist"),
           "--workpath", os.path.join(ROOT, "build")]
    print("执行：" + " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        return result.returncode

    if sys.platform == "darwin":
        target = os.path.join(ROOT, "dist", "职称评审PDF打码工具.app")
        print(f"\n完成：{target}")
        print(f"打开：open '{target}'")
    elif sys.platform == "win32":
        target = os.path.join(ROOT, "dist", "PDFRedactor", "职称评审PDF打码工具.exe")
        print(f"\n完成：{target}")
    else:
        target = os.path.join(ROOT, "dist", "PDFRedactor", "PDFRedactor")
        print(f"\n完成：{target}")
        print("分发时把整个 dist/PDFRedactor 目录打包成 tar.gz 即可。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="职称评审 PDF 打码工具 · 打包脚本")
    parser.add_argument("--check", action="store_true", help="只检查环境")
    parser.add_argument("--clean", action="store_true", help="先删掉旧的 build/dist")
    args = parser.parse_args()
    if args.clean:
        for name in ("build", "dist"):
            shutil.rmtree(os.path.join(ROOT, name), ignore_errors=True)
    return check() if args.check else build()


if __name__ == "__main__":
    raise SystemExit(main())
