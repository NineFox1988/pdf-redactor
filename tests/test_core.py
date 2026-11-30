"""核心逻辑测试：规则、定位、打码、自检、规则集读写。

跑法：
    .venv/bin/python -m pytest tests -q        # 有 pytest
    .venv/bin/python tests/test_core.py        # 无 pytest 也能跑
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymupdf as fitz

from pdf_redactor.detect import locate, needs_ocr, pick_token, scan_page
from pdf_redactor.ocr import available_languages, engine_available
from pdf_redactor.redact import Options, output_path, redact_file, scan_file, unique_path
from pdf_redactor.rules import Rule, RuleSet, builtin_rules, valid_cnid, valid_luhn

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")


def _ruleset(*names: str) -> RuleSet:
    wanted = set(names)
    rules = [r for r in builtin_rules() if r.name in wanted]
    return RuleSet(rules)


class TestValidators(unittest.TestCase):
    def test_cnid(self):
        self.assertTrue(valid_cnid("110101198804120037"))
        self.assertFalse(valid_cnid("110101198804120038"))  # 校验位错
        self.assertFalse(valid_cnid("110101198804320037"))  # 日期不存在
        self.assertFalse(valid_cnid("11010119880412003"))  # 位数不足

    def test_luhn(self):
        self.assertTrue(valid_luhn("6222021234567890110"))
        self.assertTrue(valid_luhn("4111 1111 1111 1111"))
        self.assertFalse(valid_luhn("6222021234567890111"))


class TestRuleSet(unittest.TestCase):
    def test_builtin_ids_are_stable(self):
        ids = [r.id for r in builtin_rules()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(i.startswith("builtin.") for i in ids))

    def test_find_with_group_and_validator(self):
        ruleset = _ruleset("身份证号")
        text = "好号 110101198804120037，错号 110101198804120031。"
        hits = list(ruleset.find(text))
        self.assertEqual(len(hits), 1)
        rule, start, end, value = hits[0]
        self.assertEqual(value, "110101198804120037")
        self.assertEqual(text[start:end], value)

    def test_literal_rule_escapes_regex(self):
        rule = Rule(name="工号", kind="literal", pattern="EMP-001\nEMP-002")
        ruleset = RuleSet([rule])
        text = "EMP-001 与 EMP-002，以及 emP-003"
        hits = [h[3] for h in ruleset.find(text)]
        self.assertEqual(hits, ["EMP-001", "EMP-002"])
        # 字面量按子串匹配（敏感词就该宁可多遮）：EMP-0012 里也含 EMP-001
        self.assertEqual([h[3] for h in ruleset.find("EMP-0012")], ["EMP-001"])

    def test_copy_is_independent(self):
        ruleset = _ruleset("手机号")
        clone = ruleset.copy()
        clone.rules[0].enabled = False
        self.assertTrue(ruleset.rules[0].enabled)
        self.assertIsNot(clone.rules[0], ruleset.rules[0])

    def test_roundtrip_json(self):
        ruleset = _ruleset("手机号", "电子邮箱")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rules.json")
            ruleset.save(path)
            loaded = RuleSet([])
            loaded.load(path)
            self.assertEqual([r.id for r in loaded.rules], [r.id for r in ruleset.rules])
            self.assertEqual([r.name for r in loaded.rules], [r.name for r in ruleset.rules])

    def test_bad_rule_is_sanitized(self):
        rule = Rule(name="  ", pattern="x", kind="??", validator="??", style="??", flags="iq")
        rule.sanitize()
        self.assertEqual(rule.kind, "regex")
        self.assertEqual(rule.validator, "none")
        self.assertEqual(rule.style, "black")
        self.assertEqual(rule.flags, "i")
        self.assertTrue(rule.name.strip())


class TestLocate(unittest.TestCase):
    def test_rects_cover_text_and_stay_on_page(self):
        path = os.path.join(SAMPLES, "sample_登记表.pdf")
        doc = fitz.open(path)
        page = doc[0]
        ruleset = _ruleset("身份证号")
        scan = scan_page(page, ruleset)
        self.assertEqual(len(scan.hits), 1)
        hit = scan.hits[0]
        self.assertTrue(hit.rects)
        rects = [fitz.Rect(*raw) for raw in hit.rects]
        for rect in rects:
            self.assertTrue(page.rect.contains(rect) or rect.intersects(page.rect))
            self.assertGreater(rect.width, 1)
            self.assertGreater(rect.height, 1)
        # 命中的矩形应当贴在文字上，而不是整页
        self.assertLess(sum(r.get_area() for r in rects), page.rect.get_area() * 0.2)
        doc.close()

    def test_needs_ocr(self):
        text_doc = fitz.open(os.path.join(SAMPLES, "sample_登记表.pdf"))
        scan_doc = fitz.open(os.path.join(SAMPLES, "sample_扫描件.pdf"))
        self.assertFalse(needs_ocr(text_doc[0]))
        self.assertTrue(needs_ocr(scan_doc[0]))
        text_doc.close()
        scan_doc.close()


class TestRedaction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_layer_really_removed(self):
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        dst = os.path.join(self.tmp.name, "out.pdf")
        ruleset = _ruleset("身份证号", "手机号", "电子邮箱", "银行卡号",
                           "中文姓名（标签引导）", "中文地址（标签引导）", "医疗编号（标签引导）")
        result = redact_file(src, dst, ruleset, Options())
        self.assertTrue(result.ok, result.error)
        self.assertGreater(result.hits, 8)
        self.assertEqual(result.leaks, [])

        doc = fitz.open(dst)
        text = "\n".join(page.get_text() for page in doc)
        doc.close()
        for secret in ("110101198804120037", "13812345678", "zhang.wei@example.com",
                       "6222 0212 3456 7890 110", "北京市海淀区中关村南大街", "张伟", "ZY20240415001"):
            self.assertNotIn(secret, text, f"{secret} 仍能提取到")
        self.assertIn("员工入职登记表", text)  # 非敏感内容必须保留

    def test_keep_tail(self):
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        dst = os.path.join(self.tmp.name, "tail.pdf")
        rule = Rule(name="手机号", pattern=r"(?<!\d)(1[3-9]\d{9})(?!\d)", group=1,
                    validator="mobile", keep_tail=4)
        result = redact_file(src, dst, RuleSet([rule]), Options())
        self.assertTrue(result.ok)
        doc = fitz.open(dst)
        text = "".join(page.get_text() for page in doc)
        doc.close()
        self.assertNotIn("13812345678", text)
        self.assertIn("5678", text.replace(" ", ""))

    def test_widgets_removed(self):
        src = os.path.join(SAMPLES, "sample_payment.pdf")
        dst = os.path.join(self.tmp.name, "pay.pdf")
        ruleset = _ruleset("银行卡号", "电子邮箱", "护照号", "IPv4 地址", "英文姓名（标签引导）")
        result = redact_file(src, dst, ruleset, Options())
        self.assertTrue(result.ok, result.error)
        doc = fitz.open(dst)
        widgets = sum(len(list(page.widgets())) for page in doc)
        text = "".join(page.get_text() for page in doc)
        doc.close()
        self.assertEqual(widgets, 0, "表单域应被删除")
        self.assertGreater(result.form_fields_removed, 0)
        self.assertNotIn("4111 1111 1111 1111", text)

    def test_metadata_cleared(self):
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        dst = os.path.join(self.tmp.name, "meta.pdf")
        before = fitz.open(src)
        self.assertTrue(before.metadata.get("author"))
        before.close()
        result = redact_file(src, dst, _ruleset("手机号"), Options(remove_metadata=True))
        self.assertTrue(result.ok, result.error)
        doc = fitz.open(dst)
        meta = doc.metadata
        doc.close()
        for key in ("author", "producer", "creator", "title", "subject"):
            self.assertIn(meta.get(key) or "", ("", None), f"{key} 未清空")
        # 关掉该选项时应保留原元数据
        keep = os.path.join(self.tmp.name, "meta_keep.pdf")
        redact_file(src, keep, _ruleset("手机号"), Options(remove_metadata=False))
        doc = fitz.open(keep)
        self.assertEqual(doc.metadata.get("author"), "人力资源部")
        doc.close()

    def test_scan_detection_without_ocr(self):
        src = os.path.join(SAMPLES, "sample_扫描件.pdf")
        dst = os.path.join(self.tmp.name, "scan.pdf")
        result = redact_file(src, dst, _ruleset("手机号"), Options(ocr=False))
        self.assertTrue(result.ok)
        self.assertTrue(result.image_only)
        self.assertTrue(any("扫描件" in w for w in result.warnings))

    @unittest.skipUnless(engine_available(), "本机没有 Tesseract")
    def test_ocr_finds_text_in_scanned_pdf(self):
        if "eng" not in available_languages():
            self.skipTest("缺少 eng 语言包")
        src = os.path.join(SAMPLES, "sample_扫描件.pdf")
        dst = os.path.join(self.tmp.name, "scan_ocr.pdf")
        result = redact_file(src, dst, _ruleset("手机号", "身份证号"),
                             Options(ocr=True, ocr_language="eng", burn_image_text=True))
        self.assertTrue(result.ok)
        self.assertGreater(result.ocr_pages, 0)
        self.assertGreater(result.hits, 0)
        self.assertEqual(result.leaks, [])

    def test_output_path_and_unique(self):
        self.assertEqual(output_path("/a/b/报告.pdf", "/out", "_已打码"), "/out/报告_已打码.pdf")
        self.assertTrue(output_path("/a/b/报告.pdf", None, "_x").endswith("b/报告_x.pdf"))
        with tempfile.TemporaryDirectory() as tmp:
            first = os.path.join(tmp, "a.pdf")
            open(first, "w").close()
            second = unique_path(first)
            self.assertNotEqual(second, first)
            self.assertTrue(second.endswith("_2.pdf"))

    def test_broken_pdf_reports_error(self):
        bad = os.path.join(self.tmp.name, "坏文件.pdf")
        with open(bad, "wb") as handle:
            handle.write(b"not a pdf at all")
        dst = os.path.join(self.tmp.name, "out.pdf")
        result = redact_file(bad, dst, RuleSet(), Options())
        self.assertFalse(result.ok)
        self.assertTrue(result.error)
        self.assertFalse(os.path.exists(dst))

    def test_scan_file_counts(self):
        scans = scan_file(os.path.join(SAMPLES, "sample_登记表.pdf"), _ruleset("手机号"))
        self.assertEqual(len(scans), 2)
        self.assertEqual(sum(len(s.hits) for s in scans), 2)




REVIEW_TEXT = (
    "申报人：张伟    工号：JS2018034\n"
    "工作单位：北京协和医学院\n"
    "所在科室：外科学教研室\n"
    "出生日期：1988-04-12    评审日期：2026-11-20\n"
    "教师资格证号：2018110001234\n"
    "申报职称：副教授    评审编号：2026JS-0417\n"
    "业绩成果：主持国家自然科学基金面上项目 1 项，发表 SCI 论文 12 篇。\n"
    "论文题目：腹腔镜胰十二指肠切除术中血管处理策略的临床研究\n"
    "手机：13812345678"
)


class TeacherRulesTest(unittest.TestCase):
    """教师 / 职称评审材料常用字段。"""

    def test_teacher_fields_are_matched(self) -> None:
        ruleset = RuleSet(builtin_rules())
        found = {}
        for rule, _start, _end, value in ruleset.find(REVIEW_TEXT):
            found.setdefault(rule.name, []).append(value.strip())
        self.assertIn("JS2018034", found.get("工号（标签引导）", []))
        self.assertIn("北京协和医学院", found.get("单位（标签引导）", []))
        self.assertIn("外科学教研室", found.get("科室（标签引导）", []))
        self.assertIn("2018110001234", found.get("证书编号（标签引导）", []))
        self.assertIn("张伟", found.get("中文姓名（标签引导）", []))
        dates = found.get("日期（标签引导）", [])
        self.assertIn("1988-04-12", dates)
        self.assertIn("2026-11-20", dates)
        self.assertIn("副教授", found.get("申报职称（标签引导）", []))
        self.assertIn("2026JS-0417", found.get("评审编号（标签引导）", []))
        self.assertIn(
            "腹腔镜胰十二指肠切除术中血管处理策略的临床研究",
            found.get("论文题目（标签引导）", []),
        )
        self.assertTrue(any("面上项目" in item for item in found.get("业绩成果（标签引导）", [])))

    def test_label_value_stops_before_next_label(self) -> None:
        """同一行两个标签时，不能把下一个标签一起吞掉。"""
        ruleset = RuleSet(builtin_rules())
        text = "所在科室：外科学教研室          现任职称：副教授"
        values = [v for rule, _s, _e, v in ruleset.find(text) if rule.id == "builtin.department"]
        self.assertEqual(values, ["外科学教研室"])

        text2 = "申报职称：副教授                评审编号：2026JS-0417"
        names = {rule.name: v for rule, _s, _e, v in ruleset.find(text2)}
        self.assertEqual(names.get("申报职称（标签引导）"), "副教授")
        self.assertEqual(names.get("评审编号（标签引导）"), "2026JS-0417")

    def test_plain_sentence_not_hit(self) -> None:
        ruleset = RuleSet(builtin_rules())
        text = "本年度评审工作于 2026 年 11 月完成，参评教师共 42 人。"
        names = {rule.name for rule, _s, _e, _v in ruleset.find(text)}
        self.assertNotIn("工号（标签引导）", names)
        self.assertNotIn("单位（标签引导）", names)
        self.assertNotIn("日期（标签引导）", names)

    def test_passport_off_by_default(self) -> None:
        rules = {r.id: r for r in builtin_rules()}
        self.assertFalse(rules["builtin.passport"].enabled)


class ManualRegionTest(unittest.TestCase):
    """手动选区：只涂抹框住的区域。"""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()

    def _blank_ruleset(self) -> RuleSet:
        ruleset = RuleSet(builtin_rules())
        for rule in ruleset.rules:
            rule.enabled = False
        return ruleset

    def test_pick_token_returns_single_token(self) -> None:
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        doc = fitz.open(src)
        point = None
        for block in doc[0].get_text("rawdict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    chars = span.get("chars", [])
                    joined = "".join(c.get("c", "") for c in chars)
                    if "张伟" in joined:
                        bbox = chars[joined.index("张伟")]["bbox"]
                        point = ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
                        break
                if point:
                    break
            if point:
                break
        self.assertIsNotNone(point)
        rects, picked = pick_token(doc[0], point)
        doc.close()
        self.assertEqual(picked, "张伟")
        self.assertEqual(len(rects), 1)

    def test_only_selected_area_is_redacted(self) -> None:
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        rect = (110.0, 140.0, 320.0, 160.0)
        dst = os.path.join(self.tmp, "manual.pdf")
        result = redact_file(
            src, dst, self._blank_ruleset(), Options(verify=True), manual={0: [rect]}
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.hits, 1)
        self.assertEqual(result.leaks, [])

        doc = fitz.open(dst)
        inside = doc[0].get_text("text", clip=fitz.Rect(rect)).strip()
        whole = doc[0].get_text("text")
        doc.close()
        self.assertEqual(inside, "")
        self.assertIn("员工入职登记表", whole)
        self.assertIn("13812345678", whole.replace(" ", ""))

    def test_skip_keeps_cancelled_hit(self) -> None:
        """被取消的命中不该打码，也不该报残留。"""
        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        doc = fitz.open(src)
        from pdf_redactor.detect import scan_page

        scan = scan_page(doc[0], RuleSet(builtin_rules()))
        victim = next(h for h in scan.hits if h.rule_name == "手机号")
        skip_rect = victim.rects[0]
        doc.close()

        dst = os.path.join(self.tmp, "skipped.pdf")
        result = redact_file(
            src, dst, RuleSet(builtin_rules()), Options(verify=True),
            skip={0: [skip_rect]},
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.leaks, [])
        doc = fitz.open(dst)
        text = doc[0].get_text().replace(" ", "")
        doc.close()
        self.assertIn("13812345678", text)          # 被取消的还在
        self.assertNotIn("110101198804120037", text)  # 其余照常打码

    def test_selection_text_avoids_false_leak(self) -> None:
        """选区边界捎带相邻字符时，不该报成残留。"""
        src = os.path.join(SAMPLES, "sample_评审表.pdf")
        rect = (152.0, 363.0, 185.0, 376.2)
        dst = os.path.join(self.tmp, "picked.pdf")
        result = redact_file(
            src, dst, self._blank_ruleset(), Options(verify=True),
            manual={0: [(rect, "外科学")]},
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.hits, 1)
        self.assertEqual(result.leaks, [])

        doc = fitz.open(dst)
        line = [l for l in doc[0].get_text("text").splitlines() if "任现职" in l]
        doc.close()
        self.assertTrue(line and "《" in line[0])
        self.assertNotIn("外科学》", " ".join(line))

    def test_verify_reports_manual_leftover(self) -> None:
        from pdf_redactor.redact import verify_output

        src = os.path.join(SAMPLES, "sample_登记表.pdf")
        leaks, _warn = verify_output(
            src, self._blank_ruleset(), Options(), {0: [(110.0, 140.0, 320.0, 160.0)]}
        )
        self.assertTrue(any("手动选区" in item for item in leaks))




class RulesMigrationTest(unittest.TestCase):
    """旧配置升级后要自动补上新版内置规则。"""

    def test_merge_builtins_keeps_user_state(self) -> None:
        old = builtin_rules()[:12]
        for rule in old:
            rule.enabled = False
        ruleset = RuleSet(old)
        added = ruleset.merge_builtins()
        self.assertEqual(added, len(builtin_rules()) - 12)
        self.assertEqual(len(ruleset.rules), len(builtin_rules()))
        self.assertFalse(any(r.enabled for r in ruleset.rules[:12]))
        self.assertEqual(len({r.id for r in ruleset.rules}), len(ruleset.rules))

    def test_merge_is_idempotent(self) -> None:
        ruleset = RuleSet(builtin_rules())
        self.assertEqual(ruleset.merge_builtins(), 0)


if __name__ == "__main__":
    unittest.main()
