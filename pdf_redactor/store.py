"""跨平台配置与规则持久化。"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from typing import List, Optional

from .redact import Options
from .rules import RuleSet, builtin_rules, default_config_dir

APP_NAME = "职称评审 PDF 打码工具"
APP_ID = "PDFRedactor"
VERSION = "1.0.0"


def config_dir() -> str:
    """配置目录；环境变量 PDF_REDACTOR_HOME 可把它指到任意位置（便携模式）。"""
    candidates = []
    override = os.environ.get("PDF_REDACTOR_HOME", "").strip()
    if override:
        candidates.append(os.path.abspath(os.path.expanduser(override)))
    candidates.append(default_config_dir())
    candidates.append(os.path.join(tempfile.gettempdir(), "pdf_redactor_config"))
    for path in candidates:
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, ".writable")
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.unlink(probe)
            return path
        except OSError:
            continue
    return tempfile.gettempdir()


def rules_path() -> str:
    return os.path.join(config_dir(), "rules.json")


def settings_path() -> str:
    return os.path.join(config_dir(), "settings.json")


@dataclass
class Settings:
    output_dir: str = ""
    suffix: str = "_已打码"
    theme: str = "dark"
    window_width: int = 1280
    window_height: int = 820
    splitter: List[int] = field(default_factory=lambda: [330, 620, 330])
    ocr_language: str = "chi_sim+eng"
    ocr_dpi: int = 200
    recent: List[str] = field(default_factory=list)
    last_rule_file: str = ""

    def to_dict(self) -> dict:
        return {
            "output_dir": self.output_dir,
            "suffix": self.suffix,
            "theme": self.theme,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "splitter": self.splitter,
            "ocr_language": self.ocr_language,
            "ocr_dpi": self.ocr_dpi,
            "recent": self.recent[:12],
            "last_rule_file": self.last_rule_file,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        s = cls()
        for key in ("output_dir", "suffix", "theme", "ocr_language", "last_rule_file"):
            value = data.get(key)
            if isinstance(value, str):
                setattr(s, key, value)
        for key in ("window_width", "window_height", "ocr_dpi"):
            value = data.get(key)
            if isinstance(value, int) and value > 0:
                setattr(s, key, value)
        splitter = data.get("splitter")
        if isinstance(splitter, list) and len(splitter) == 3:
            s.splitter = [int(x) for x in splitter]
        recent = data.get("recent")
        if isinstance(recent, list):
            s.recent = [x for x in recent if isinstance(x, str)]
        return s


class Store:
    """规则与设置的读写器，失败时静默回退到默认值。"""

    def __init__(self, directory: Optional[str] = None) -> None:
        self.dir = directory or config_dir()
        os.makedirs(self.dir, exist_ok=True)
        self._rules_file = os.path.join(self.dir, "rules.json")
        self._settings_file = os.path.join(self.dir, "settings.json")

    # -- 规则 ------------------------------------------------------------ #
    def load_rules(self) -> RuleSet:
        ruleset = RuleSet()
        try:
            if os.path.exists(self._rules_file):
                ruleset.load(self._rules_file)
        except Exception:
            ruleset = RuleSet()
        if not ruleset.rules:
            return RuleSet(builtin_rules())
        # 升级时把新版新增的内置规则补齐，用户已有的启停状态与顺序保持不变
        if ruleset.merge_builtins():
            self.save_rules(ruleset)
        return ruleset

    def save_rules(self, ruleset: RuleSet) -> None:
        try:
            ruleset.save(self._rules_file)
        except OSError:
            pass

    def import_rules(self, path: str) -> RuleSet:
        ruleset = RuleSet()
        ruleset.load(path)
        ruleset.merge_builtins()
        return ruleset

    def export_rules(self, ruleset: RuleSet, path: str) -> None:
        ruleset.save(path)

    # -- 设置 ------------------------------------------------------------ #
    def load_settings(self) -> Settings:
        try:
            if os.path.exists(self._settings_file):
                with open(self._settings_file, "r", encoding="utf-8") as fh:
                    return Settings.from_dict(json.load(fh))
        except Exception:
            pass
        return Settings()

    def save_settings(self, settings: Settings, options: Optional[Options] = None) -> None:
        # 设置与选项写入同一文件；未显式给出选项时保留磁盘上的旧值。
        payload = settings.to_dict()
        payload["options"] = (options or self.load_options()).to_dict()
        try:
            directory = os.path.dirname(self._settings_file)
            os.makedirs(directory, exist_ok=True)
            tmp = self._settings_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self._settings_file)
        except OSError:
            pass

    # -- 选项 ------------------------------------------------------------ #
    def load_options(self) -> Options:
        options = Options()
        try:
            if os.path.exists(self._settings_file):
                with open(self._settings_file, "r", encoding="utf-8") as fh:
                    data = json.load(fh).get("options") or {}
                for key, value in data.items():
                    if hasattr(options, key) and isinstance(value, type(getattr(options, key))):
                        setattr(options, key, value)
        except Exception:
            pass
        return options

    def save_options(self, options: Options, settings: Settings) -> None:
        self.save_settings(settings, options)
