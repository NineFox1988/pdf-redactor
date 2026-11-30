"""生成用于自测的样例 PDF（含中文、表单、扫描件、元数据残留）。

用法：python tools/make_samples.py [输出目录]
"""

from __future__ import annotations

import os
import sys

import pymupdf as fitz

CJK = "china-s"

DOC_A = [
    ("h", "员工入职登记表"),
    ("p", "姓名：张伟          性别：男          出生日期：1988-04-12"),
    ("p", "身份证号：110101198804120037"),
    ("p", "手机号：13812345678"),
    ("p", "电子邮箱：zhang.wei@example.com"),
    ("p", "家庭住址：北京市海淀区中关村南大街 5 号院 3 号楼 1201 室"),
    ("p", "银行卡号：6222 0212 3456 7890 110"),
    ("p", "开户人：张伟"),
    ("p", "住院号：ZY20240415001"),
    ("p", "紧急联系人：李静          联系电话：13900001111"),
    ("p", ""),
    ("p", "本人承诺以上信息真实有效，如有变更将及时告知人力资源部。"),
    ("p", "签名：张伟          日期：2024-04-15"),
]

DOC_B = [
    ("h", "Payment Instruction"),
    ("p", "Beneficiary: Acme Holdings Ltd."),
    ("p", "Card number: 4111 1111 1111 1111"),
    ("p", "Contact e-mail: billing@acme-holdings.com"),
    ("p", "Server address: 192.168.31.24:8443"),
    ("p", "Passport No. E12345678"),
    ("p", "Customer name: Robert John Smith"),
    ("p", "Invoice total: USD 12,480.00"),
]


DOC_C = [
    ("h", "教师职称评审申报表"),
    ("p", "申报人：张伟                  工号：JS2018034"),
    ("p", "工作单位：北京协和医学院"),
    ("p", "所在科室：外科学教研室          现任职称：副教授"),
    ("p", "申报职称：副教授                评审编号：2026JS-0417"),
    ("p", "出生日期：1988-04-12            评审日期：2026-11-20"),
    ("p", "教师资格证号：2018110001234"),
    ("p", "身份证号：110101198804120037"),
    ("p", "手机号：13812345678"),
    ("p", "业绩成果：主持国家自然科学基金面上项目 1 项，发表 SCI 论文 12 篇。"),
    ("p", "论文题目：腹腔镜胰十二指肠切除术中血管处理策略的临床研究"),
    ("p", ""),
    ("p", "任现职以来承担《外科学》本科教学 216 学时，参评教师共 42 人，均按期提交材料。"),
    ("p", "本人承诺以上信息真实有效。          签名：张伟          日期：2026-11-18"),
]


def _text_page(doc: fitz.Document, lines, title_size=18):
    page = doc.new_page(width=595, height=842)  # A4
    y = 90
    for kind, text in lines:
        if kind == "h":
            page.insert_text((64, y), text, fontname=CJK, fontsize=title_size)
            y += 16
            page.draw_line((64, y), (531, y), color=(0.6, 0.6, 0.6), width=0.8)
            y += 26
        else:
            if text:
                page.insert_text((64, y), text, fontname=CJK, fontsize=11)
            y += 22
    return page


def build(out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    paths = []

    # 1) 中文登记表
    doc = fitz.open()
    _text_page(doc, DOC_A)
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((64, 110), "附页：体检结论", fontname=CJK, fontsize=16)
    p2.insert_text((64, 150), "体检机构：北京市第一医院健康管理中心", fontname=CJK, fontsize=11)
    p2.insert_text((64, 172), "医生签名：王建国", fontname=CJK, fontsize=11)
    doc.set_metadata({"author": "人力资源部", "title": "入职材料", "subject": "内部资料"})
    path = os.path.join(out_dir, "sample_登记表.pdf")
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    paths.append(path)

    # 2) 英文付款指令（带表单域）
    doc = fitz.open()
    page = _text_page(doc, DOC_B)
    widget = fitz.Widget()
    widget.field_name = "holder"
    widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect = fitz.Rect(380, 700, 531, 726)
    widget.field_value = "Robert John Smith"
    page.add_widget(widget)
    path = os.path.join(out_dir, "sample_payment.pdf")
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    paths.append(path)

    # 3) 教师评审申报表（教师 / 职称评审字段）
    doc = fitz.open()
    _text_page(doc, DOC_C)
    doc.set_metadata({"author": "教务处", "title": "职称评审材料", "subject": "内部"})
    path = os.path.join(out_dir, "sample_评审表.pdf")
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    paths.append(path)

    # 4) 扫描件：把 1) 渲染成图片再放回 PDF，模拟没有文字层的扫描稿
    src = fitz.open(paths[0])
    pix = src[0].get_pixmap(dpi=160)
    src.close()
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(0, 0, 595, 842), stream=pix.tobytes("png"))
    path = os.path.join(out_dir, "sample_扫描件.pdf")
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    paths.append(path)

    return paths


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "samples")
    for p in build(os.path.abspath(out)):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
