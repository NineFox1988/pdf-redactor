"""资源定位：源码运行与 PyInstaller 打包后都能找到 assets。"""

from __future__ import annotations

import os
import sys


def app_dir() -> str:
    """打包后是解包目录，源码运行时是包所在目录。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return base
    return os.path.dirname(os.path.abspath(__file__))


def asset_path(*parts: str) -> str:
    """找 assets 下的文件：先看包内 assets，再看打包根目录。"""
    candidates = [
        os.path.join(app_dir(), "assets", *parts),
        os.path.join(os.path.dirname(app_dir()), "assets", *parts),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]
