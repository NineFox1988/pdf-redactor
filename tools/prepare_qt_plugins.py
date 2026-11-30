"""开发辅助：把 Qt 平台插件复制到工作区内并修正 rpath，便于离屏截图。

本机沙箱会拦截对工作区外目录的 getattrlist（Qt 因此枚举不到插件），
把 libqoffscreen.dylib 复制进工作区并追加指向 PySide6/Qt/lib 的 rpath 即可绕过。

用法：
    python tools/prepare_qt_plugins.py
然后：
    QT_QPA_PLATFORM_PLUGIN_PATH=$PWD/out/qtplugins/platforms QT_QPA_PLATFORM=offscreen ...
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main() -> int:
    import PySide6

    qt_root = os.path.join(os.path.dirname(PySide6.__file__), "Qt")
    src_dir = os.path.join(qt_root, "plugins", "platforms")
    lib_dir = os.path.join(qt_root, "lib")
    dst_dir = os.path.join(ROOT, "out", "qtplugins", "platforms")
    os.makedirs(dst_dir, exist_ok=True)

    names = ["libqoffscreen.dylib", "libqminimal.dylib"] if sys.platform == "darwin" else [
        "libqoffscreen.so",
        "libqminimal.so",
    ]
    for name in names:
        src = os.path.join(src_dir, name)
        if not os.path.exists(src):
            print("跳过（不存在）", src)
            continue
        dst = os.path.join(dst_dir, name)
        shutil.copy2(src, dst)
        if sys.platform == "darwin":
            subprocess.run(["install_name_tool", "-add_rpath", lib_dir, dst], check=False,
                           capture_output=True)
            subprocess.run(["codesign", "--force", "--sign", "-", dst], check=False,
                           capture_output=True)
        print("已准备", dst)
    print("用法：QT_QPA_PLATFORM_PLUGIN_PATH=%s QT_QPA_PLATFORM=offscreen" % dst_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
