# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：三个平台共用，用法见 scripts/build.py。

    pyinstaller packaging/pdf_redactor.spec --noconfirm
"""

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ASSETS = os.path.join(ROOT, "assets")
APP_NAME = "职称评审PDF打码工具"

datas = []
for name in ("icon.png", "icon.ico", "icon.icns"):
    path = os.path.join(ASSETS, name)
    if os.path.exists(path):
        datas.append((path, "assets"))

# 许可与第三方声明随包分发（AGPL 合规：接收者据此获知源码地址与 Qt/Python 许可）
for name in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
    path = os.path.join(ROOT, name)
    if os.path.exists(path):
        datas.append((path, "."))

excludes = [
    "tkinter", "pytest", "setuptools", "pip", "numpy", "PIL.ImageQt",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore",
]

a = Analysis(
    [os.path.join(ROOT, "launcher.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=["PySide6.QtSvg", "PySide6.QtNetwork"],
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

icon_file = None
if sys.platform == "darwin" and os.path.exists(os.path.join(ASSETS, "icon.icns")):
    icon_file = os.path.join(ASSETS, "icon.icns")
elif sys.platform == "win32" and os.path.exists(os.path.join(ASSETS, "icon.ico")):
    icon_file = os.path.join(ASSETS, "icon.ico")

# macOS 上二进制留 ASCII，菜单栏与 Finder 名称由 Info.plist 的 CFBundleName 决定；
# Windows 没有这层元数据，直接把 exe 命名成中文。
EXE_NAME = APP_NAME if sys.platform == "win32" else "PDFRedactor"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=EXE_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PDFRedactor",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=icon_file,
        bundle_identifier="io.local.pdfredactor",
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            "NSRequiresAquaSystemAppearance": False,
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "PDF",
                    "CFBundleTypeExtensions": ["pdf"],
                    "CFBundleTypeRole": "Editor",
                }
            ],
        },
    )
