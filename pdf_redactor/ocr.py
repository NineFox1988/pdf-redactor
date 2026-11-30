"""OCR 支持探测。

PyMuPDF 自带 OCR 接口，但依赖本机的 Tesseract 语言包。这里只做能力探测与
语言回退，避免"以为开了 OCR 其实什么都没识别"。
"""

from __future__ import annotations

import os
import re
import shutil
from typing import List, Tuple

import pymupdf as fitz

# 常用的语言显示名
LANGUAGE_LABELS = {
    "chi_sim": "简体中文",
    "chi_tra": "繁体中文",
    "eng": "英文",
    "jpn": "日文",
    "kor": "韩文",
    "deu": "德文",
    "fra": "法文",
    "rus": "俄文",
    "spa": "西班牙文",
}


def _candidate_tessdata() -> List[str]:
    """常见安装位置：双击启动的 .app 拿不到 shell 的 PATH，得自己找。"""
    home = os.path.expanduser("~")
    return [
        os.environ.get("TESSDATA_PREFIX", ""),
        "/opt/homebrew/share/tessdata",
        "/usr/local/share/tessdata",
        "/usr/share/tesseract-ocr/5/tessdata",
        "/usr/share/tesseract-ocr/4.00/tessdata",
        "/usr/share/tessdata",
        "/opt/local/share/tessdata",
        os.path.join(home, "tessdata"),
        r"C:\Program Files\Tesseract-OCR\tessdata",
        r"C:\Program Files (x86)\Tesseract-OCR\tessdata",
    ]


def tessdata_dir() -> str:
    """定位 tessdata：先问 MuPDF，再按常见路径找，找到就写回 TESSDATA_PREFIX。"""
    try:
        found = fitz.get_tessdata() or ""
        if found and os.path.isdir(found):
            return found
    except Exception:
        pass
    for path in _candidate_tessdata():
        if path and os.path.isdir(path) and any(
            name.endswith(".traineddata") for name in os.listdir(path)
        ):
            os.environ.setdefault("TESSDATA_PREFIX", path)
            return path
    return ""


def tesseract_binary() -> str:
    """找 tesseract 可执行文件，供界面提示与排查用。"""
    for name in ("tesseract", "tesseract.exe"):
        found = shutil.which(name)
        if found:
            return found
    for path in (
        "/opt/homebrew/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/usr/bin/tesseract",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(path):
            return path
    return ""


def engine_available() -> bool:
    return bool(tessdata_dir()) or bool(tesseract_binary())


def available_languages() -> List[str]:
    directory = tessdata_dir()
    if not directory or not os.path.isdir(directory):
        return []
    out = []
    for name in os.listdir(directory):
        if name.endswith(".traineddata"):
            code = name[: -len(".traineddata")]
            if code in ("osd", "equ", "osd_best"):
                continue  # 方向检测数据，不是可识别语言
            out.append(code)
    return sorted(out)


def resolve_languages(requested: str) -> Tuple[str, List[str]]:
    """把用户请求的语言串裁成实际可用的子集，返回 (语言串, 警告)。"""
    warnings: List[str] = []
    available = available_languages()
    if not available:
        return requested or "eng", ["未检测到 Tesseract 语言包，OCR 可能失败"]
    wanted = [x for x in re.split(r"[+,]", requested or "") if x]
    if not wanted:
        wanted = ["chi_sim", "eng"]
    usable = [w for w in wanted if w in available]
    missing = [w for w in wanted if w not in available]
    if missing:
        names = "、".join(LANGUAGE_LABELS.get(m, m) for m in missing)
        warnings.append(f"缺少 OCR 语言包：{names}；已用可用语言继续")
    if not usable:
        usable = ["eng"] if "eng" in available else available[:1]
    return "+".join(usable), warnings


def status_text() -> str:
    if not engine_available():
        return "未检测到 Tesseract，扫描件将无法识别"
    langs = available_languages()
    if not langs:
        return "已检测到 Tesseract，但缺少语言包"
    names = "、".join(LANGUAGE_LABELS.get(x, x) for x in langs[:6])
    more = f" 等 {len(langs)} 种" if len(langs) > 6 else ""
    return f"OCR 可用：{names}{more}"


def install_hint() -> str:
    return {
        "darwin": "brew install tesseract tesseract-lang",
        "win32": "下载 UB-Mannheim Tesseract 安装包，并勾选中文语言包",
    }.get(__import__("sys").platform, "apt install tesseract-ocr tesseract-ocr-chi-sim")
