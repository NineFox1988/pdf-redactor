"""命令行入口：无界面批量打码，适合放进脚本或定时任务。

    pdf-redactor-cli 报告.pdf 附件目录 -o 输出目录 --ocr
    pdf-redactor-cli scan 报告.pdf --json
    pdf-redactor-cli --list-rules
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional, Sequence

from . import APP_NAME, VERSION
from .jobs import expand_inputs
from .redact import FileResult, Options, output_path, redact_file, scan_file, unique_path
from .rules import RuleSet
from .store import Store


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdf-redactor-cli",
        description=f"{APP_NAME} {VERSION} · 命令行批量打码（全程本地处理，不联网）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  pdf-redactor-cli 报告.pdf -o out\n"
            "  pdf-redactor-cli ~/下载/待处理 -o out --ocr --ocr-lang chi_sim+eng\n"
            "  pdf-redactor-cli scan 报告.pdf --json\n"
        ),
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        metavar="PDF 或目录",
        help="待处理的 PDF 或文件夹；开头写 scan 则只扫描不生成文件",
    )
    parser.add_argument("-o", "--out", metavar="目录", help="输出目录；缺省为源文件所在目录")
    parser.add_argument("-s", "--suffix", default=None, metavar="后缀", help="输出文件名后缀，默认 _已打码")
    parser.add_argument("-r", "--rules", metavar="文件", help="规则集 JSON（界面上导出的那份）")
    parser.add_argument("--ocr", action="store_true", help="对没有文字层的扫描件先做 OCR")
    parser.add_argument("--ocr-lang", default=None, metavar="语言", help="OCR 语言，例如 chi_sim+eng")
    parser.add_argument("--ocr-dpi", type=int, default=None, metavar="DPI", help="OCR 渲染分辨率，默认 200")
    parser.add_argument("--keep-metadata", action="store_true", help="保留文档元数据（默认清除）")
    parser.add_argument("--keep-forms", action="store_true", help="保留表单域与批注（默认删除）")
    parser.add_argument("--remove-links", action="store_true", help="同时删除可点击链接")
    parser.add_argument("--remove-hidden", action="store_true", help="清除不可见文字层")
    parser.add_argument("--no-verify", action="store_true", help="跳过成品自检")
    parser.add_argument("--overwrite", action="store_true", help="允许覆盖已存在的输出文件")
    parser.add_argument("--no-recursive", action="store_true", help="目录只取一层，不递归子目录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果，便于脚本解析")
    parser.add_argument("--quiet", action="store_true", help="只输出错误")
    parser.add_argument("--list-rules", action="store_true", help="列出当前规则后退出")
    parser.add_argument("--export-rules", metavar="文件", help="把当前规则导出为 JSON 后退出")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    return parser


def _load_rules(path: Optional[str]) -> RuleSet:
    ruleset = Store().load_rules()
    if path:
        ruleset.load(path)
    return ruleset


def _options(args: argparse.Namespace) -> Options:
    opts = Options()
    if args.suffix is not None:
        opts.suffix = args.suffix
    opts.remove_metadata = not args.keep_metadata
    opts.remove_annotations = not args.keep_forms
    opts.form_fields = not args.keep_forms
    opts.remove_links = bool(args.remove_links)
    opts.remove_hidden_text = bool(args.remove_hidden)
    opts.ocr = bool(args.ocr)
    if args.ocr_lang:
        opts.ocr_language = args.ocr_lang
    if args.ocr_dpi:
        opts.ocr_dpi = int(args.ocr_dpi)
    opts.verify = not args.no_verify
    opts.overwrite = bool(args.overwrite)
    return opts


def _print_rules(ruleset: RuleSet) -> None:
    enabled = sum(1 for r in ruleset.rules if r.enabled)
    print(f"共 {len(ruleset.rules)} 条规则，{enabled} 条启用")
    for rule in ruleset.rules:
        state = "开" if rule.enabled else "关"
        print(f"  [{state}] {rule.name}  ·  {rule.kind}  ·  {rule.style}")
        if rule.note:
            print(f"        {rule.note}")


def _scan(ruleset: RuleSet, files: Sequence[str], as_json: bool, quiet: bool) -> int:
    report: List[dict] = []
    for path in files:
        try:
            scans = scan_file(path, ruleset)
        except Exception as exc:  # noqa: BLE001 - 单个文件失败不影响其余文件
            print(f"失败  {os.path.basename(path)}：{exc}", file=sys.stderr)
            continue
        counts: dict = {}
        for scan in scans:
            for hit in scan.hits:
                counts[hit.rule_name] = counts.get(hit.rule_name, 0) + 1
        total = sum(len(s.hits) for s in scans)
        report.append({"src": path, "pages": len(scans), "hits": total, "per_rule": counts})
        if not as_json and not quiet:
            detail = "，".join(f"{k} {v}" for k, v in counts.items()) or "无命中"
            print(f"扫描  {os.path.basename(path)}  {len(scans)} 页  命中 {total} 处  （{detail}）")
    if as_json:
        print(json.dumps({"mode": "scan", "files": report}, ensure_ascii=False, indent=2))
    return 0


def _human(result: FileResult) -> str:
    if not result.ok:
        return f"失败  {os.path.basename(result.src)}：{result.error}"
    parts = [f"完成  {os.path.basename(result.src)}", f"{result.pages} 页", f"打码 {result.hits} 处"]
    if result.ocr_pages:
        parts.append(f"OCR {result.ocr_pages} 页")
    if result.leaks:
        parts.append(f"⚠ 自检残留 {len(result.leaks)} 处")
    if result.image_only:
        parts.append("⚠ 疑似扫描件，可加 --ocr")
    parts.append(f"{result.elapsed:.2f}s")
    return "  ".join(parts)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    ruleset = _load_rules(args.rules)

    if args.list_rules:
        _print_rules(ruleset)
        return 0
    if args.export_rules:
        ruleset.save(args.export_rules)
        print(f"已导出 {len(ruleset.rules)} 条规则到 {args.export_rules}")
        return 0

    inputs = list(args.inputs)
    if not inputs:
        parser.error("需要给出 PDF 或目录")
    scan_only = inputs[0] == "scan"
    if scan_only:
        inputs = inputs[1:]
        if not inputs:
            parser.error("scan 后面需要给出 PDF 或目录")

    files = expand_inputs(inputs, recursive=not args.no_recursive)
    if not files:
        print("没有找到可处理的 PDF。", file=sys.stderr)
        return 2
    if scan_only:
        return _scan(ruleset, files, args.json, args.quiet)

    opts = _options(args)
    results: List[FileResult] = []
    for path in files:
        target = output_path(path, args.out, opts.suffix)
        if os.path.exists(target) and not opts.overwrite:
            target = unique_path(target)

        show_progress = not args.quiet and sys.stderr.isatty()

        def progress(index: int, total: int, name: str = os.path.basename(path)) -> None:
            if not show_progress:
                return
            sys.stderr.write(f"\r  {name}  {index}/{total} 页")
            sys.stderr.flush()

        result = redact_file(path, target, ruleset, opts, progress)
        if show_progress:
            sys.stderr.write("\r" + " " * 64 + "\r")
            sys.stderr.flush()
        results.append(result)
        if not args.json:
            print(_human(result))

    if args.json:
        payload = {
            "mode": "redact",
            "files": [
                {
                    "src": r.src,
                    "dst": r.dst,
                    "ok": r.ok,
                    "pages": r.pages,
                    "hits": r.hits,
                    "per_rule": r.per_rule,
                    "leaks": r.leaks,
                    "warnings": r.warnings,
                    "error": r.error,
                    "elapsed": round(r.elapsed, 3),
                }
                for r in results
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))

    failed = [r for r in results if not r.ok]
    leaky = [r for r in results if r.ok and r.leaks]
    if not args.json and not args.quiet:
        total_hits = sum(r.hits for r in results)
        print(
            f"\n合计 {len(results)} 个文件 · 打码 {total_hits} 处 · "
            f"失败 {len(failed)} 个 · 自检残留 {len(leaky)} 个"
        )
    return 1 if (failed or leaky) else 0


if __name__ == "__main__":
    raise SystemExit(main())
