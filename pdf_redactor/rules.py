"""规则模型、校验器与规则集持久化。

本模块不依赖任何 GUI 框架，可被 CLI、桌面界面和测试直接复用。
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- #
# 校验器
# --------------------------------------------------------------------------- #

_CNID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_CNID_CHECK = "10X98765432"


def _parse_date(y: int, m: int, d: int) -> Optional[Tuple[int, int, int]]:
    if not (1900 <= y <= 2100):
        return None
    if not (1 <= m <= 12):
        return None
    if not (1 <= d <= 31):
        return None
    try:
        datetime(y, m, d)
    except ValueError:
        return None
    return y, m, d


def valid_cnid(value: str) -> bool:
    """校验中国大陆居民身份证号（18 位含校验位，或 15 位旧版）。"""
    s = value.strip().upper()
    if len(s) == 18:
        body, check = s[:17], s[17]
        if not body.isdigit():
            return False
        if _parse_date(int(body[6:10]), int(body[10:12]), int(body[12:14])) is None:
            return False
        total = sum(int(c) * w for c, w in zip(body, _CNID_WEIGHTS))
        return _CNID_CHECK[total % 11] == check
    if len(s) == 15:
        if not s.isdigit():
            return False
        return _parse_date(1900 + int(s[6:8]), int(s[8:10]), int(s[10:12])) is not None
    return False


def valid_luhn(value: str) -> bool:
    """Luhn 校验，用于银行卡号。"""
    digits = [int(c) for c in value if c.isdigit()]
    if not (12 <= len(digits) <= 19):
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,24}$")
_MOBILE_RE = re.compile(r"^1[3-9]\d{9}$")


def valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.match(value.strip()))


def valid_mobile(value: str) -> bool:
    return bool(_MOBILE_RE.match(value.strip()))


VALIDATORS = {
    "none": ("不校验", lambda _s: True),
    "cnid": ("身份证校验位", valid_cnid),
    "luhn": ("Luhn 校验（银行卡）", valid_luhn),
    "email": ("邮箱格式", valid_email),
    "mobile": ("手机号段", valid_mobile),
}

STYLES = {
    "black": "黑色实心块",
    "white": "白色实心块",
    "label": "文字占位符",
}

# 规则 kind
KIND_REGEX = "regex"
KIND_LITERAL = "literal"  # 每行一个敏感词，按字面量匹配


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


# --------------------------------------------------------------------------- #
# 规则
# --------------------------------------------------------------------------- #


@dataclass
class Rule:
    id: str = field(default_factory=_new_id)
    name: str = "新规则"
    pattern: str = ""
    kind: str = KIND_REGEX
    group: int = 0
    flags: str = ""
    enabled: bool = True
    validator: str = "none"
    style: str = "black"
    label: str = "[已隐去]"
    color: str = "#111111"
    keep_tail: int = 0
    pad: float = 1.2
    builtin: bool = False
    note: str = ""

    # -- 序列化 ---------------------------------------------------------- #
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Rule":
        known = {f.name for f in fields(cls)}
        payload = {k: v for k, v in data.items() if k in known}
        payload.setdefault("id", _new_id())
        rule = cls(**payload)
        rule.sanitize()
        return rule

    def copy(self, *, new_id: bool = True) -> "Rule":
        data = self.to_dict()
        if new_id:
            data["id"] = _new_id()
        data["builtin"] = False
        return Rule.from_dict(data)

    def sanitize(self) -> None:
        if self.kind not in (KIND_REGEX, KIND_LITERAL):
            self.kind = KIND_REGEX
        if self.validator not in VALIDATORS:
            self.validator = "none"
        if self.style not in STYLES:
            self.style = "black"
        try:
            self.group = max(0, int(self.group))
        except (TypeError, ValueError):
            self.group = 0
        try:
            self.keep_tail = max(0, int(self.keep_tail))
        except (TypeError, ValueError):
            self.keep_tail = 0
        try:
            self.pad = min(24.0, max(0.0, float(self.pad)))
        except (TypeError, ValueError):
            self.pad = 1.2
        self.flags = "".join(ch for ch in self.flags if ch in "imx")
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", self.color or ""):
            self.color = "#111111"
        if not self.label:
            self.label = "[已隐去]"
        if not self.name.strip():
            self.name = "未命名规则"

    # -- 其他 ------------------------------------------------------------ #
    @property
    def rgb(self) -> Tuple[float, float, float]:
        value = self.color.lstrip("#")
        return tuple(int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]

    def compile(self) -> "re.Pattern[str]":
        """编译成正则对象；非法正则抛 re.error。"""
        if self.kind == KIND_LITERAL:
            terms = [line.strip() for line in self.pattern.splitlines() if line.strip()]
            if not terms:
                raise re.error("敏感词列表为空")
            # 长词优先，避免短词抢先命中
            terms.sort(key=len, reverse=True)
            body = "|".join(re.escape(t) for t in terms)
            return re.compile(body)
        flags = 0
        if "i" in self.flags:
            flags |= re.IGNORECASE
        if "m" in self.flags:
            flags |= re.MULTILINE
        if "x" in self.flags:
            flags |= re.VERBOSE
        return re.compile(self.pattern, flags)

    def rule_preview(self) -> str:
        if self.kind == KIND_LITERAL:
            count = len([ln for ln in self.pattern.splitlines() if ln.strip()])
            return f"敏感词 ×{count}"
        return self.pattern


# --------------------------------------------------------------------------- #
# 内置预设
# --------------------------------------------------------------------------- #


# 界面上的展示顺序：先把职称评审材料里最常打码的字段排前面
_ORDER = [
    "builtin.cn_name",
    "builtin.employee_id",
    "builtin.unit",
    "builtin.department",
    "builtin.declared_title",
    "builtin.review_no",
    "builtin.cert_no",
    "builtin.review_date",
    "builtin.achievement",
    "builtin.paper",
    "builtin.cn_id",
    "builtin.cn_mobile",
    "builtin.bank_card",
    "builtin.email",
    "builtin.cn_address",
    "builtin.medical_id",
    "builtin.en_name",
    "builtin.ipv4",
    "builtin.passport",
    "builtin.keyword",
    "builtin.wechat",
]


def builtin_rules() -> List[Rule]:
    def make(**kw) -> Rule:
        kw.setdefault("builtin", True)
        rule = Rule(**kw)
        rule.sanitize()
        return rule

    rules: List[Rule] = [
        make(
            id="builtin.cn_id",
            name="身份证号",
            pattern=r"(?<![\dXx])(\d{17}[\dXx]|\d{15})(?![\dXx])",
            group=1,
            validator="cnid",
            note="按国标校验位验证，误报率极低。",
        ),
        make(
            id="builtin.cn_mobile",
            name="手机号",
            pattern=r"(?<!\d)(1[3-9]\d{9})(?!\d)",
            group=1,
            validator="mobile",
            note="中国大陆 11 位手机号，含号段校验。",
        ),
        make(
            id="builtin.bank_card",
            name="银行卡号",
            pattern=r"(?<!\d)((?:\d{4}[ \-]?){3}\d{1,4}(?:[ \-]?\d{1,4})?)(?![\d\-])",
            group=1,
            validator="luhn",
            note="13～19 位，允许空格或短横分隔，经 Luhn 校验。",
        ),
        make(
            id="builtin.email",
            name="电子邮箱",
            pattern=r"(?<![A-Za-z0-9._%+\-])([A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,24})(?![A-Za-z0-9\-])",
            group=1,
            validator="email",
        ),
        make(
            id="builtin.cn_name",
            name="中文姓名（标签引导）",
            pattern=r"(?:姓名|患者姓名|病人姓名|联系人|持卡人|开户人|户名|收款人|签名|签字|审核人|经办人|法定代表人|申报人|评审人|教师姓名|申报教师|申请人)\s*[：:]\s*([\u4e00-\u9fa5·]{2,10})",
            group=1,
            note="仅匹配紧跟“姓名：”一类标签的中文姓名，避免全文误伤。",
        ),
        make(
            id="builtin.cn_address",
            name="中文地址（标签引导）",
            pattern=r"(?:住址|家庭住址|现住址|户籍地址|通讯地址|联系地址|收货地址|地址)\s*[：:]\s*([^\n，。；;、]{5,60})",
            group=1,
        ),
        make(
            id="builtin.medical_id",
            name="医疗编号（标签引导）",
            pattern=r"(?:住院号|病历号|门诊号|病案号|就诊号|检验号|检查号|床位号)\s*[：:]\s*([A-Za-z0-9\-]{3,24})",
            group=1,
        ),
        # ---- 教师 / 职称评审材料常用字段 -------------------------------- #
        make(
            id="builtin.employee_id",
            name="工号（标签引导）",
            pattern=r"(?:工号|职工号|教工号|教师工号|员工号|人事编号|人员编号)\s*[：:]\s*([A-Za-z0-9\-]{2,20})",
            group=1,
            note="只抓“工号：”这类标签后的编号，正文里孤立的数字不受影响。",
        ),
        make(
            id="builtin.unit",
            name="单位（标签引导）",
            pattern=r"(?:工作单位|所在单位|任职单位|申报单位|单位名称|单位)\s*[：:]\s*([^\n，。；;、：:]{2,40}?)(?=\s{3,}|[，。；;、]|$|\n)",
            group=1,
            note="抓“单位：××大学”后的名称；遇到标点或换行即停。",
        ),
        make(
            id="builtin.department",
            name="科室（标签引导）",
            pattern=r"(?:所在科室|科室|所在部门|部门|教研室|教研组|系部)\s*[：:]\s*([^\n，。；;、：:]{2,30}?)(?=\s{3,}|[，。；;、]|$|\n)",
            group=1,
        ),
        make(
            id="builtin.cert_no",
            name="证书编号（标签引导）",
            pattern=r"(?:证书编号|资格证书号|教师资格证号|职称证书号|执业证号|资格证号)\s*[：:]\s*([A-Za-z0-9\-]{4,30})",
            group=1,
        ),
        make(
            id="builtin.review_date",
            name="日期（标签引导）",
            pattern=r"(?:出生日期|出生年月|出生时间|入职日期|入职时间|参加工作(?:日期|时间)|评审日期|申报日期|填表日期|毕业时间)\s*[：:]\s*(\d{4}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}(?:\s*日)?)",
            group=1,
            note="只抓“出生日期：”一类标签后的日期，正文里的年份与页码不会被误伤。",
        ),
        make(
            id="builtin.declared_title",
            name="申报职称（标签引导）",
            pattern=r"(?:申报职称|申报级别|申报等级|申报职务|拟聘职称|拟聘岗位|任职资格|申报学科|申报专业)\s*[：:]\s*([^\n，。；;、：:]{2,30}?)(?=\s{3,}|[，。；;、]|$|\n)",
            group=1,
            note="职称评审材料里的申报级别 / 拟聘岗位，抓标签后的职级名称。",
        ),
        make(
            id="builtin.review_no",
            name="评审编号（标签引导）",
            pattern=r"(?:评审编号|申报编号|受理编号|评审序号|材料编号|推荐编号)\s*[：:]\s*([A-Za-z0-9\-]{3,32})",
            group=1,
        ),
        make(
            id="builtin.achievement",
            name="业绩成果（标签引导）",
            pattern=r"(?:业绩成果|主要业绩|业务成果|科研成果|代表性成果|主要成果|教学成果)\s*[：:]\s*([^\n：:]{2,150}?)(?=\s{3,}|$|\n)",
            group=1,
            note="一整行描述都可能带具体项目与病人信息，所以抓到行尾。",
        ),
        make(
            id="builtin.paper",
            name="论文题目（标签引导）",
            pattern=r"(?:论文题目|论文名称|代表作(?:题目)?|期刊论文|著作名称|专著名称|教材名称)\s*[：:]\s*([^\n：:]{2,150}?)(?=\s{3,}|$|\n)",
            group=1,
            note="论文/著作标题常含未发表的数据线索，一并遮掉。",
        ),
        make(
            id="builtin.en_name",
            name="英文姓名（标签引导）",
            pattern=r"(?:customer\s+name|beneficiary|account\s+holder|contact\s+person|name)\s*[:：]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z\.]*){1,3})",
            group=1,
            flags="i",
            note="需同时有大写开头的名与姓，避免误伤普通单词。",
        ),
        make(
            id="builtin.passport",
            name="护照号",
            enabled=False,
            pattern=r"(?<![A-Za-z0-9])((?:[EGDSPQ]\d{8})|(?:[A-Z]{2}\d{7}))(?![A-Za-z0-9])",
            group=1,
        ),
        make(
            id="builtin.ipv4",
            name="IPv4 地址",
            pattern=r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1\d{2}|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d{2}|[1-9]?\d)(?::\d{1,5})?(?!\d)",
            note="仅匹配合法 0～255 区段。",
        ),
        make(
            id="builtin.keyword",
            name="自定义敏感词",
            pattern="",
            kind=KIND_LITERAL,
            enabled=False,
            note="每行一个词，按字面量精确匹配。",
        ),
        make(
            id="builtin.wechat",
            name="微信号",
            pattern=r"(?:微信号|微信|wechat|WeChat)\s*[：:]?\s*([A-Za-z][-_A-Za-z0-9]{5,19})",
            group=1,
            enabled=False,
            note="默认关闭：短账号可能与正文冲突。",
        ),
    ]
    rank = {rule_id: index for index, rule_id in enumerate(_ORDER)}
    rules.sort(key=lambda rule: rank.get(rule.id, len(_ORDER)))
    return rules


# --------------------------------------------------------------------------- #
# 规则集
# --------------------------------------------------------------------------- #


class RuleSet:
    """一组规则，负责编译缓存与匹配。"""

    VERSION = 1

    def __init__(self, rules: Optional[Iterable[Rule]] = None) -> None:
        self.rules: List[Rule] = list(rules) if rules is not None else builtin_rules()
        self._cache: dict = {}
        self._cache_key: Optional[tuple] = None

    def merge_builtins(self) -> int:
        """把旧配置里缺少的内置规则补进来（升级用），返回补了几条。

        保留用户已有规则的启用状态与顺序，新规则追加在末尾。
        """
        seen: set = set()
        unique: List[Rule] = []
        for rule in self.rules:
            if rule.id in seen:
                continue
            seen.add(rule.id)
            unique.append(rule)
        self.rules = unique

        existing = {rule.id for rule in self.rules}
        added = [rule.copy() for rule in builtin_rules() if rule.id not in existing]
        self.rules.extend(added)
        self._cache_key = None   # 让 compiled() 重新编译
        return len(added)

    def copy(self) -> "RuleSet":
        """独立副本：后台线程拿到快照后，界面继续改规则也不会串味。"""
        return RuleSet([rule.copy(new_id=False) for rule in self.rules])

    # -- 集合操作 -------------------------------------------------------- #
    def add(self, rule: Rule) -> None:
        self.rules.append(rule)
        self._cache_key = None

    def remove(self, rule_id: str) -> None:
        self.rules = [r for r in self.rules if r.id != rule_id]
        self._cache_key = None

    def by_id(self, rule_id: str) -> Optional[Rule]:
        return next((r for r in self.rules if r.id == rule_id), None)

    def index_of(self, rule_id: str) -> int:
        for i, rule in enumerate(self.rules):
            if rule.id == rule_id:
                return i
        return -1

    def move(self, rule_id: str, delta: int) -> None:
        i = self.index_of(rule_id)
        if i < 0:
            return
        j = max(0, min(len(self.rules) - 1, i + delta))
        if i != j:
            self.rules[i], self.rules[j] = self.rules[j], self.rules[i]

    def enabled_rules(self) -> List[Rule]:
        return [r for r in self.rules if r.enabled]

    # -- 编译 ------------------------------------------------------------ #
    def compiled(self) -> List[Tuple[Rule, "re.Pattern[str]"]]:
        """返回 [(rule, pattern)]，非法正则会被跳过并在错误表里记录。"""
        key = tuple(
            (r.id, r.pattern, r.flags, r.kind, r.enabled, r.group, r.validator)
            for r in self.rules
        )
        if key == self._cache_key:
            return self._cache["ok"]  # type: ignore[return-value]
        ok: List[Tuple[Rule, "re.Pattern[str]"]] = []
        errors: List[Tuple[str, str]] = []
        for rule in self.rules:
            if not rule.enabled:
                continue
            if not rule.pattern.strip():
                continue
            try:
                ok.append((rule, rule.compile()))
            except re.error as exc:
                errors.append((rule.name, str(exc)))
        self._cache = {"ok": ok, "errors": errors}
        self._cache_key = key
        return ok

    def errors(self) -> List[Tuple[str, str]]:
        self.compiled()
        return self._cache.get("errors", [])

    # -- 匹配 ------------------------------------------------------------ #
    def find(self, text: str) -> Iterator[Tuple[Rule, int, int, str]]:
        """在 text 中查找命中，产出 (rule, start, end, matched_text)。"""
        if not text:
            return
        min_len = 2
        for rule, pattern in self.compiled():
            try:
                matches = list(pattern.finditer(text))
            except Exception:  # pragma: no cover - 正则回溯异常
                continue
            validator = VALIDATORS.get(rule.validator, VALIDATORS["none"])[1]
            for m in matches:
                try:
                    start, end = m.span(rule.group)
                except (IndexError, re.error):
                    continue
                if start < 0 or end <= start:
                    continue
                value = text[start:end]
                if len(value.strip()) < min_len:
                    continue
                if not validator(value):
                    continue
                yield rule, start, end, value

    # -- 持久化 ---------------------------------------------------------- #
    def to_dict(self) -> dict:
        return {"version": self.VERSION, "rules": [r.to_dict() for r in self.rules]}

    @classmethod
    def from_dict(cls, data: dict) -> "RuleSet":
        rules = []
        for item in data.get("rules", []):
            try:
                rules.append(Rule.from_dict(item))
            except (TypeError, ValueError):
                continue
        if not rules:
            rules = builtin_rules()
        return cls(rules)

    def load(self, path: str) -> None:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        other = RuleSet.from_dict(data)
        self.rules = other.rules
        self._cache_key = None

    def save(self, path: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def summary(self) -> str:
        total = len(self.rules)
        active = len(self.enabled_rules())
        return f"{active}/{total} 条规则已启用"


def default_config_dir() -> str:
    """跨平台的配置目录（不依赖 Qt）。"""
    home = os.path.expanduser("~")
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return os.path.join(base, "PDFRedactor")
    if os.uname().sysname == "Darwin":
        return os.path.join(home, "Library", "Application Support", "PDFRedactor")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(base, "pdf-redactor")
