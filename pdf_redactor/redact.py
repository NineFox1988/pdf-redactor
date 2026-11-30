"""真正的 PDF 打码（redaction）：删除文字而非覆盖色块，并在保存后自检。

关键点
------
1. 使用 ``add_redact_annot`` + ``apply_redactions``，由 MuPDF 从内容流中
   删除被覆盖的字形，因此打码后无法复制、无法搜索、无法被二次提取。
2. 保存时使用 ``garbage=4`` 且绝不做增量保存，确保旧内容流对象被丢弃。
3. 保存后重新打开文件，用同一套规则再扫一遍；任何残留都会作为
   ``leaks`` 报出，界面据此显示"自检未通过"。
"""

from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import pymupdf as fitz

from .detect import _FILLS, Hit, PageScan, Rect, needs_ocr, scan_page
from .ocr import resolve_languages
from .rules import RuleSet

ProgressFn = Callable[[int, int], None]


# --------------------------------------------------------------------------- #
# 选项与结果
# --------------------------------------------------------------------------- #


@dataclass
class Options:
    # 打码方式
    remove_metadata: bool = True
    remove_annotations: bool = True
    form_fields: bool = True
    remove_embedded: bool = True
    remove_links: bool = False
    remove_hidden_text: bool = False
    # 扫描件
    ocr: bool = False
    ocr_language: str = "chi_sim+eng"
    ocr_dpi: int = 200
    burn_image_text: bool = True
    # 自检
    verify: bool = True
    # 输出
    suffix: str = "_已打码"
    overwrite: bool = False

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class FileResult:
    src: str
    dst: Optional[str] = None
    ok: bool = False
    pages: int = 0
    hits: int = 0
    per_rule: Dict[str, int] = field(default_factory=dict)
    samples: List[str] = field(default_factory=list)
    leaks: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None
    elapsed: float = 0.0
    size_before: int = 0
    size_after: int = 0
    ocr_pages: int = 0
    image_only: bool = False
    form_fields_removed: int = 0

    @property
    def verified(self) -> bool:
        return self.ok and not self.leaks


def mask_preview(value: str, keep: int = 2) -> str:
    """把命中内容脱敏后用于日志/界面展示，避免二次泄漏。"""
    s = value.strip()
    if len(s) <= keep * 2:
        return "*" * max(1, len(s))
    return s[:keep] + "*" * max(3, len(s) - keep * 2) + s[-keep:]


def unique_path(dst: str) -> str:
    if not os.path.exists(dst):
        return dst
    stem, ext = os.path.splitext(dst)
    i = 2
    while os.path.exists(f"{stem}_{i}{ext}"):
        i += 1
    return f"{stem}_{i}{ext}"


def output_path(src: str, out_dir: Optional[str], suffix: str) -> str:
    stem, _ext = os.path.splitext(os.path.basename(src))
    name = f"{stem}{suffix}.pdf"
    base = out_dir or os.path.dirname(os.path.abspath(src))
    return os.path.join(base, name)


# --------------------------------------------------------------------------- #
# 单页打码
# --------------------------------------------------------------------------- #

_CJK_FONT = "china-s"
_CJK_FONT_REGISTERED = None


def _font_for(text: str) -> Tuple[Optional[str], bool]:
    """含中文时切换到内置 CJK 字体，否则用默认 Helvetica。"""
    global _CJK_FONT_REGISTERED
    if any(ord(ch) > 127 for ch in text):
        return _CJK_FONT, True
    return None, False


_FONT_CACHE: Dict[str, "fitz.Font"] = {}


def _measure_font(fontname: str) -> "fitz.Font":
    if fontname not in _FONT_CACHE:
        try:
            _FONT_CACHE[fontname] = fitz.Font(fontname)
        except Exception:
            _FONT_CACHE[fontname] = fitz.Font("helv")
    return _FONT_CACHE[fontname]


def _text_units(text: str, fontname: str) -> float:
    """字号为 1pt 时这段文字的宽度（pt），用来反推字号。"""
    try:
        width = float(_measure_font(fontname).text_length(text, 1.0))
        if width > 0:
            return width
    except Exception:
        pass
    cjk = sum(1 for ch in text if ord(ch) > 0x2E80)
    return cjk * 1.0 + (len(text) - cjk) * 0.6


def _label_size(text: str, fontname: str, rect: fitz.Rect, floor: float = 6.0) -> Optional[float]:
    """在矩形里放得下的标签字号；小于可读下限时返回 None。"""
    units = _text_units(text, fontname)
    if units <= 0:
        return None
    avail = rect.width - 4.0
    if avail <= 0:
        return None
    size = min(9.5, rect.height * 0.62, avail / units)
    return None if size < floor else size


def _iter_manual(entries) -> "List[Tuple[Tuple[float, float, float, float], str]]":
    """手动选区既支持纯矩形，也支持 (矩形, 原文) 二元组。"""
    out = []
    for item in entries or ():
        if (isinstance(item, (tuple, list)) and len(item) == 2
                and isinstance(item[1], str)):
            out.append((tuple(item[0]), item[1]))
        else:
            out.append((tuple(item), ""))
    return out

def _skipped(hit: "Hit", entries) -> bool:
    """命中是否落在被取消的矩形里（用户点掉了这处）。"""
    if not entries or hit.rule_id == "manual":
        return False
    try:
        boxes = [fitz.Rect(rect) for rect in entries]
    except Exception:
        return False
    for rect in hit.rects:
        box = fitz.Rect(rect)
        for other in boxes:
            if box.intersects(other):
                return True
    return False


def _apply_hits(page: fitz.Page, hits: Sequence[Hit], burn_pixels: bool) -> bool:
    """加 redaction 标注并生效；label 样式的文字自己画，位置更可控。"""
    added = 0
    labels: List[Tuple[fitz.Rect, str, str, float]] = []
    for hit in hits:
        for rect in hit.rects:
            r = fitz.Rect(rect)
            if r.is_empty:
                continue
            page.add_redact_annot(r, fill=hit.fill or (0, 0, 0), cross_out=False)
            added += 1
            if hit.style == "label" and hit.label:
                fontname = _font_for(hit.label)[0] or "helv"
                text, size = hit.label, _label_size(hit.label, fontname, r)
                if size is None:
                    # 窄框放不下整句：先用窄体的 ***，再放不下就只留底色块
                    fontname = "helv"
                    text, size = "***", _label_size("***", fontname, r)
                if size is not None:
                    labels.append((r, text, fontname, size))
    if not added:
        return True
    images = fitz.PDF_REDACT_IMAGE_PIXELS if burn_pixels else fitz.PDF_REDACT_IMAGE_NONE
    graphics = fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED
    try:
        ok = bool(page.apply_redactions(images=images, graphics=graphics, text=fitz.PDF_REDACT_TEXT_REMOVE))
    except TypeError:  # 兼容旧版 PyMuPDF
        ok = bool(page.apply_redactions(images=images))

    for rect, text, fontname, size in labels:
        font = _measure_font(fontname)
        width = font.text_length(text, size)
        x = rect.x0 + max(0.5, (rect.width - width) / 2)
        # 按字形视觉中心对齐：CJK 与西文的上下伸部都约在基线上下 0.36 em
        baseline = rect.y0 + rect.height / 2 + size * 0.36
        try:
            page.insert_text((x, baseline), text, fontname=fontname, fontsize=size,
                             color=(0.32, 0.32, 0.32), render_mode=0)
        except Exception:
            pass
    return ok


def _widget_hits(page: fitz.Page, ruleset: RuleSet) -> Tuple[List[Hit], int]:
    """扫描并删除本页表单域。

    表单域的填写值只存在 /V 与外观流里，改文字层根本动不到它；因此这里对每个域
    直接删除对象。返回值分两部分：命中规则的值（用于统计与遮盖提示），以及被删除
    的域数量（包含没有命中规则的域）——勾选“删除批注与表单”就是全部移除。
    """
    hits: List[Hit] = []
    removed = 0
    try:
        widgets = list(page.widgets() or [])
    except Exception:
        return hits, removed
    for widget in widgets:
        raw = widget.field_value
        value = "" if raw is None else (raw if isinstance(raw, str) else str(raw))
        try:
            rect = widget.rect
        except Exception:
            rect = None
        if rect is not None and value.strip():
            matched = list(ruleset.find(value))
            if matched:
                rule, _s, _e, probe = matched[0]
                hits.append(
                    Hit(
                        rule_id=rule.id,
                        rule_name=f"{rule.name}（表单域）",
                        text=probe,
                        rects=[(rect.x0, rect.y0, rect.x1, rect.y1)],
                        style=rule.style,
                        label=rule.label,
                        fill=_FILLS.get(rule.style, (0.0, 0.0, 0.0)),
                    )
                )
        try:
            page.delete_widget(widget)
            removed += 1
        except Exception:
            pass
    return hits, removed


def _cleanup_page(page: fitz.Page, opts: Options) -> None:
    if opts.remove_annotations:
        try:
            for annot in list(page.annots() or []):
                page.delete_annot(annot)
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #


def redact_file(
    src: str,
    dst: Optional[str],
    ruleset: RuleSet,
    options: Optional[Options] = None,
    progress: Optional[ProgressFn] = None,
    manual: Optional[Dict[int, Sequence[Rect]]] = None,
    skip: Optional[Dict[int, Sequence[Rect]]] = None,
) -> FileResult:
    opts = options or Options()
    result = FileResult(src=src)
    started = time.time()
    try:
        result.size_before = os.path.getsize(src)
    except OSError:
        result.size_before = 0

    tmp_path: Optional[str] = None
    doc: Optional[fitz.Document] = None
    try:
        doc = fitz.open(src)
        if doc.needs_pass:
            if not doc.authenticate(""):
                raise PermissionError("PDF 已加密，需要密码才能处理")
        if doc.page_count == 0:
            raise ValueError("文档没有任何页面")
        result.pages = doc.page_count

        ocr_language = opts.ocr_language
        if opts.ocr:
            ocr_language, ocr_warnings = resolve_languages(opts.ocr_language)
            result.warnings.extend(ocr_warnings)

        per_rule: Dict[str, int] = {}
        samples: List[str] = []
        total_hits = 0
        ocr_pages = 0
        image_only_pages: List[int] = []
        form_fields_removed = 0

        for index in range(doc.page_count):
            page = doc[index]
            textpage = None
            ocr_used = False
            no_text = needs_ocr(page)
            if no_text and not opts.ocr:
                image_only_pages.append(index + 1)
            if opts.ocr and no_text:
                try:
                    textpage = page.get_textpage_ocr(
                        dpi=opts.ocr_dpi, full=True, language=ocr_language
                    )
                    ocr_used = True
                    ocr_pages += 1
                except Exception as exc:  # Tesseract 缺失或语言包不全
                    result.warnings.append(f"第 {index + 1} 页 OCR 失败：{exc}")
                    textpage = None

            scan = scan_page(page, ruleset, textpage=textpage)
            page_hits: List[Hit] = list(scan.hits)
            for rect, picked in _iter_manual((manual or {}).get(index, ())):
                box = fitz.Rect(rect) & page.rect
                if box.is_empty or box.width <= 0 or box.height <= 0:
                    continue
                page_hits.append(
                    Hit(
                        rule_id="manual",
                        rule_name="手动选区",
                        text=picked,
                        rects=[(box.x0, box.y0, box.x1, box.y1)],
                        style="black",
                    )
                )
            if opts.form_fields:
                widget_hits, widget_removed = _widget_hits(page, ruleset)
                page_hits.extend(widget_hits)
                form_fields_removed += widget_removed
            skips = (skip or {}).get(index) or ()
            if page_hits:
                prepared: List[Hit] = []
                for hit in page_hits:
                    rule = ruleset.by_id(hit.rule_id)
                    if rule is None and hit.rule_id != "manual":
                        continue
                    if _skipped(hit, skips):
                        continue
                    name = rule.name if rule is not None else hit.rule_name
                    prepared.append(hit)
                    per_rule[name] = per_rule.get(name, 0) + 1
                    total_hits += 1
                    if len(samples) < 12:
                        samples.append(f"{name}：{mask_preview(hit.text)}")
                burn = bool(ocr_used and opts.burn_image_text)
                if not _apply_hits(page, prepared, burn):
                    result.warnings.append(f"第 {index + 1} 页打码未完全生效")

            _cleanup_page(page, opts)

            if progress:
                progress(index + 1, doc.page_count)

        result.hits = total_hits
        result.per_rule = per_rule
        result.samples = samples
        result.ocr_pages = ocr_pages
        result.image_only = bool(image_only_pages) and ocr_pages == 0
        result.form_fields_removed = form_fields_removed
        if image_only_pages:
            shown = "、".join(str(n) for n in image_only_pages[:5])
            more = "" if len(image_only_pages) <= 5 else f" 等 {len(image_only_pages)} 页"
            result.warnings.append(
                f"第 {shown}{more}没有可提取的文字层，可能是扫描件；"
                "如需对这类页面打码，请勾选“扫描件 OCR”。"
            )

        _sanitize_document(doc, result, opts)

        target = dst or unique_path(output_path(src, None, opts.suffix))
        os.makedirs(os.path.dirname(os.path.abspath(target)) or ".", exist_ok=True)
        if os.path.exists(target) and not opts.overwrite:
            target = unique_path(target)

        fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(os.path.abspath(target)) or ".", suffix=".part.pdf"
        )
        os.close(fd)
        os.unlink(tmp_path)

        # 绝不增量保存：必须完整重写，确保被删除的内容流对象不再落盘。
        doc.save(tmp_path, garbage=4, deflate=True, clean=False, deflate_fonts=True)
        doc.close()
        doc = None
        os.replace(tmp_path, target)
        tmp_path = None

        result.dst = target
        result.ok = True
        result.size_after = os.path.getsize(target)

        if opts.verify:
            result.leaks, extra = verify_output(target, ruleset, opts, manual, skip)
            result.warnings.extend(extra)
    except Exception as exc:  # noqa: BLE001 - 汇总为界面可读的错误
        result.ok = False
        result.error = f"{type(exc).__name__}: {exc}"
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        result.elapsed = time.time() - started
    return result


def _sanitize_document(doc: fitz.Document, result: FileResult, opts: Options) -> None:
    try:
        if opts.remove_metadata:
            doc.set_metadata({})
            try:
                doc.del_xml_metadata()
            except Exception:
                pass
        if opts.remove_embedded:
            for name in list(doc.embfile_names() or []):
                try:
                    doc.embfile_del(name)
                except Exception:
                    pass
        doc.scrub(
            attached_files=opts.remove_embedded,
            clean_pages=False,
            embedded_files=opts.remove_embedded,
            hidden_text=opts.remove_hidden_text,
            javascript=True,
            metadata=opts.remove_metadata,
            redactions=True,
            redact_images=0,
            remove_links=opts.remove_links,
            reset_fields=False,
            reset_responses=True,
            thumbnails=True,
            xml_metadata=opts.remove_metadata,
        )
    except TypeError:
        # 旧版本 PyMuPDF 参数不同：退化为最小清理
        try:
            if opts.remove_metadata:
                doc.set_metadata({})
        except Exception:
            pass
    except Exception as exc:
        result.warnings.append(f"深度清理未完全执行：{exc}")


# --------------------------------------------------------------------------- #
# 自检
# --------------------------------------------------------------------------- #


def verify_output(path: str, ruleset: RuleSet, opts: Options,
                  manual: Optional[Dict[int, Sequence[Rect]]] = None,
                  skip: Optional[Dict[int, Sequence[Rect]]] = None) -> Tuple[List[str], List[str]]:
    """重新打开产物，检查是否还有命中、批注与元数据残留。"""
    leaks: List[str] = []
    warnings: List[str] = []
    doc = None
    try:
        doc = fitz.open(path)
        for index in range(doc.page_count):
            page = doc[index]
            skips = (skip or {}).get(index) or ()
            scan = scan_page(page, ruleset)
            for hit in scan.hits:
                if _skipped(hit, skips):
                    continue
                leaks.append(
                    f"第 {index + 1} 页 · {hit.rule_name} · {mask_preview(hit.text)}"
                )
            for rect, picked in _iter_manual((manual or {}).get(index, ())):
                box = fitz.Rect(rect)
                if not picked:
                    box = fitz.Rect(box.x0 + 1.0, box.y0 + 1.0, box.x1 - 1.0, box.y1 - 1.0)
                try:
                    left = page.get_text("text", clip=box).strip()
                except Exception:
                    left = ""
                if not left:
                    continue
                if picked:
                    # 选区边界常会捎带相邻字符（书名号、空格），只按选区自身的字判定
                    wanted = {ch for ch in picked if not ch.isspace()}
                    if not any(ch in wanted for ch in left):
                        continue
                leaks.append(f"第 {index + 1} 页 · 手动选区 · {mask_preview(left)}")
            try:
                for annot in list(page.annots() or []):
                    info = annot.info or {}
                    content = (info.get("content") or "") + (info.get("title") or "")
                    if content.strip() and opts.remove_annotations:
                        warnings.append(f"第 {index + 1} 页仍有批注文本")
                        break
            except Exception:
                pass
        if opts.remove_metadata:
            meta = doc.metadata or {}
            dirty = {k: v for k, v in meta.items() if v and k != "format"}
            if dirty:
                warnings.append("文档信息仍含非空字段：" + "、".join(sorted(dirty)))
        if len(leaks) > 40:
            leaks = leaks[:40] + [f"……另有 {len(leaks) - 40} 处"]
    except Exception as exc:
        warnings.append(f"自检失败：{exc}")
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
    return leaks, warnings


# --------------------------------------------------------------------------- #
# 预览辅助
# --------------------------------------------------------------------------- #


def open_document(path: str) -> fitz.Document:
    doc = fitz.open(path)
    if doc.needs_pass and not doc.authenticate(""):
        doc.close()
        raise PermissionError("PDF 已加密，需要密码才能打开")
    return doc


def render_page(path: str, index: int, zoom: float = 1.5) -> Tuple[bytes, Tuple[int, int]]:
    """把指定页渲染为 PNG 字节流，返回 (png, (w, h))。"""
    doc = open_document(path)
    try:
        page = doc[index]
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png"), (pix.width, pix.height)
    finally:
        doc.close()


def scan_file(path: str, ruleset: RuleSet, max_pages: int = 0) -> List[PageScan]:
    doc = open_document(path)
    try:
        scans: List[PageScan] = []
        count = doc.page_count if max_pages <= 0 else min(max_pages, doc.page_count)
        for i in range(count):
            scans.append(scan_page(doc[i], ruleset))
        return scans
    finally:
        doc.close()
