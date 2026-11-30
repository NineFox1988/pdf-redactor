"""从 PDF 页面文本层提取字符坐标，并把规则命中映射为可打码的矩形。

PyMuPDF 的 ``rawdict`` 会为每个字符给出精确包围盒，因此即使一条敏感信息
被拆成多个 span（例如数字与单位、粗体与常规体混排），也能得到严格贴合
原文的矩形，避免"打码框没盖全"导致的残留泄漏。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

import pymupdf as fitz

from .rules import Rule, RuleSet

Rect = Tuple[float, float, float, float]

# 视为"扫描件"的文本层字数阈值
_SCANNED_TEXT_THRESHOLD = 24

# 打码块填充色
_FILLS = {
    "black": (0.0, 0.0, 0.0),
    "white": (1.0, 1.0, 1.0),
    "label": (1.0, 1.0, 1.0),
}


@dataclass
class Hit:
    rule_id: str
    rule_name: str
    text: str
    rects: List[Rect]
    start: int = 0
    end: int = 0
    style: str = "black"
    label: str = "[已隐去]"
    fill: Tuple[float, float, float] = (0.0, 0.0, 0.0)

    def as_dict(self) -> dict:
        return {
            "rule": self.rule_name,
            "text": self.text,
            "rects": [list(r) for r in self.rects],
        }


@dataclass
class PageScan:
    page_number: int  # 0 基
    hits: List[Hit]
    text: str
    char_count: int
    is_image_only: bool

    @property
    def rects(self) -> List[Rect]:
        return [r for hit in self.hits for r in hit.rects]


# --------------------------------------------------------------------------- #
# 文本与字符坐标
# --------------------------------------------------------------------------- #


def _iter_chars(page: fitz.Page, textpage: Optional[fitz.TextPage] = None):
    """产出 (char, bbox, line_key)。换行以 bbox=None 表示。"""
    kwargs = {}
    if textpage is not None:
        kwargs["textpage"] = textpage
    raw = page.get_text("rawdict", **kwargs)
    line_key = 0
    out: List[Tuple[str, Optional[Rect], int]] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            line_key += 1
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    bbox = ch.get("bbox")
                    if bbox and (bbox[2] - bbox[0] <= 0):
                        bbox = None
                    out.append((ch.get("c") or "", tuple(bbox) if bbox else None, line_key))
            out.append(("\n", None, line_key))
    return out


def extract_text(page: fitz.Page, textpage: Optional[fitz.TextPage] = None) -> Tuple[str, List[Tuple[str, Optional[Rect], int]]]:
    chars = _iter_chars(page, textpage)
    return "".join(c for c, _b, _l in chars), chars


# --------------------------------------------------------------------------- #
# 命中的矩形定位
# --------------------------------------------------------------------------- #


def _merge_line_rects(bboxes: Sequence[Rect]) -> List[Rect]:
    """把同一行的多个字符盒合并为尽量少的矩形。"""
    items = sorted(bboxes, key=lambda b: (b[1], b[0]))
    clusters: List[List[Rect]] = []
    for box in items:
        y0, y1 = box[1], box[3]
        height = max(1e-6, y1 - y0)
        placed = False
        for cluster in clusters:
            cy0 = min(b[1] for b in cluster)
            cy1 = max(b[3] for b in cluster)
            overlap = min(y1, cy1) - max(y0, cy0)
            if overlap > 0.5 * min(height, max(1e-6, cy1 - cy0)):
                cluster.append(box)
                placed = True
                break
        if not placed:
            clusters.append([box])
    merged = []
    for cluster in clusters:
        merged.append(
            (
                min(b[0] for b in cluster),
                min(b[1] for b in cluster),
                max(b[2] for b in cluster),
                max(b[3] for b in cluster),
            )
        )
    merged.sort(key=lambda r: (round(r[1], 1), round(r[0], 1)))
    return merged


def locate(
    chars,
    start: int,
    end: int,
    pad: float,
    page_rect: fitz.Rect,
    pad_right: float = -1.0,
) -> List[Rect]:
    """把文本区间 [start, end) 映射为页面上的矩形列表（已裁剪到页内）。"""
    if end <= start:
        return []
    bboxes: List[Rect] = []
    for idx in range(start, min(end, len(chars))):
        bbox = chars[idx][1]
        if bbox is not None:
            bboxes.append(bbox)
    if not bboxes:
        return []
    right = pad if pad_right < 0 else pad_right
    rects: List[Rect] = []
    for box in _merge_line_rects(bboxes):
        # 左右可分开留白：保留尾号时右侧不能溢出，否则会吃掉要保留的数字
        r = fitz.Rect(box[0] - pad, box[1] - pad, box[2] + right, box[3] + pad)
        r = fitz.Rect(r) & page_rect
        if r.is_empty or r.width <= 0 or r.height <= 0:
            continue
        rects.append((r.x0, r.y0, r.x1, r.y1))
    return rects


# --------------------------------------------------------------------------- #
# 页面扫描
# --------------------------------------------------------------------------- #


def _dedupe(hits: List[Hit]) -> List[Hit]:
    """去掉被更长命中完全覆盖的短命中，并合并完全相同的区间。"""
    ordered = sorted(hits, key=lambda h: (-(h.end - h.start), h.start))
    kept: List[Hit] = []
    for hit in ordered:
        covered = False
        for other in kept:
            if other.start <= hit.start and hit.end <= other.end:
                covered = True
                break
        if not covered:
            kept.append(hit)
    kept.sort(key=lambda h: (h.start, h.end))
    return kept


def scan_page(
    page: fitz.Page,
    ruleset: RuleSet,
    *,
    textpage: Optional[fitz.TextPage] = None,
    extra_rules: Iterable[Rule] = (),
) -> PageScan:
    text, chars = extract_text(page, textpage)
    page_rect = page.rect
    hits: List[Hit] = []
    if text.strip():
        for rule, start, end, value in ruleset.find(text):
            tail = min(rule.keep_tail, max(0, end - start - 1))
            rects = locate(
                chars,
                start,
                end - tail,
                rule.pad,
                page_rect,
                pad_right=0.0 if tail else -1.0,
            )
            if not rects:
                continue
            hits.append(
                Hit(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    text=value,
                    rects=rects,
                    start=start,
                    end=end,
                    style=rule.style,
                    label=rule.label,
                    fill=_FILLS.get(rule.style, (0.0, 0.0, 0.0)),
                )
            )
    hits = _dedupe(hits)
    stripped = text.strip()
    return PageScan(
        page_number=page.number,
        hits=hits,
        text=text,
        char_count=len(stripped),
        is_image_only=len(stripped) < _SCANNED_TEXT_THRESHOLD,
    )


def scan_document(doc: fitz.Document, ruleset: RuleSet, *, limit: int = 0) -> List[PageScan]:
    out: List[PageScan] = []
    count = doc.page_count if limit <= 0 else min(limit, doc.page_count)
    for i in range(count):
        out.append(scan_page(doc[i], ruleset))
    return out


def needs_ocr(page: fitz.Page, threshold: int = _SCANNED_TEXT_THRESHOLD) -> bool:
    try:
        return len(page.get_text("text").strip()) < threshold
    except Exception:
        return True

# --------------------------------------------------------------------------- #
# 手动点选
# --------------------------------------------------------------------------- #

# 遇到这些字符就断开，保证点选得到的是"一个词"而不是整行
_TOKEN_STOP = set(" \t\u3000:：,，。;；、!！?？()（）[]【】<>《》\"'“”‘’…·|")


def pick_token(
    page: fitz.Page,
    point: Tuple[float, float],
    *,
    textpage: Optional[fitz.TextPage] = None,
    slack: float = 6.0,
) -> Tuple[List[Rect], str]:
    """返回点击位置所在"词"的矩形与文本；点空白处返回空。

    以字符为单位向左右扩张，遇到空白、标点或换行就停，所以点「姓名：张伟」
    里的"张"只会选中"张伟"，不会把标签一起框进去。
    """
    text, chars = extract_text(page, textpage)
    if not text:
        return [], ""
    px, py = float(point[0]), float(point[1])

    index: Optional[int] = None
    for i, (_ch, bbox, _line) in enumerate(chars):
        if bbox and bbox[0] <= px <= bbox[2] and bbox[1] <= py <= bbox[3]:
            index = i
            break
    if index is None:
        best: Optional[Tuple[float, int]] = None
        for i, (_ch, bbox, _line) in enumerate(chars):
            if not bbox:
                continue
            dx = max(bbox[0] - px, px - bbox[2], 0.0)
            dy = max(bbox[1] - py, py - bbox[3], 0.0)
            distance = max(dx, dy)
            if distance <= slack and (best is None or distance < best[0]):
                best = (distance, i)
        if best is None:
            return [], ""
        index = best[1]

    line_key = chars[index][2]
    start = index
    end = index
    while start > 0:
        ch, bbox, line = chars[start - 1]
        if bbox is None or line != line_key or ch in _TOKEN_STOP:
            break
        start -= 1
    while end + 1 < len(chars):
        ch, bbox, line = chars[end + 1]
        if bbox is None or line != line_key or ch in _TOKEN_STOP:
            break
        end += 1

    rects = locate(chars, start, end + 1, 0.0, page.rect)
    if not rects:
        return [], ""
    picked = text[start:end + 1].strip()
    return rects, picked
