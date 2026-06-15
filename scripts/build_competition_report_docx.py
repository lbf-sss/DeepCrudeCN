#!/usr/bin/env python3
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path("/home/lbf/huaqi2/huaqi")
DOCS_DIR = ROOT / "docs"
MD_PATH = DOCS_DIR / "DeepCrudeCN_技术文档.md"
OUTPUT_MAIN = DOCS_DIR / "DeepCrudeCN_比赛技术报告_排版增强版.docx"
REPORT_DATE = date.today().isoformat()


ABSTRACT = (
    "本文围绕 DeepCrudeCN 原油智能决策平台的需求来源、系统架构、核心算法、前后端实现、"
    "测试验证与用户使用流程进行说明。平台面向原油研究与量化分析场景，集成库存监控、"
    "价差套利、风险推演和本土舆情雷达四类功能，通过统一 Web 界面将分散脚本和模型结果转化为可演示、"
    "可联调、可扩展的产品形态。文档同时给出系统截图、模型可视化结果、接口测试数据以及本地演示脚本说明，"
    "可直接作为比赛技术报告或项目答辩材料使用。"
)

KEYWORDS = "原油智能决策；库存监控；价差套利；风险推演；舆情分析；FastAPI；数据可视化"


def set_run_font(run, east_asia: str, ascii_font: str, size_pt: float | None = None, bold: bool | None = None):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.font.bold = bold


def set_paragraph_cn_font(paragraph, east_asia: str = "宋体", ascii_font: str = "Times New Roman", size_pt: float = 12):
    for run in paragraph.runs:
        set_run_font(run, east_asia=east_asia, ascii_font=ascii_font, size_pt=size_pt)


def shade_cell(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text: str, bold: bool = False, align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT, size_pt: float = 10.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    run = p.add_run(text)
    set_run_font(run, east_asia="宋体", ascii_font="Times New Roman", size_pt=size_pt, bold=bold)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def style_table(table):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for idx, row in enumerate(table.rows):
        for cell in row.cells:
            if idx == 0:
                shade_cell(cell, "1F4E78")
                for p in cell.paragraphs:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for r in p.runs:
                        set_run_font(r, east_asia="黑体", ascii_font="Arial", size_pt=10.5, bold=True)
                        r.font.color.rgb = RGBColor(255, 255, 255)
            else:
                shade_cell(cell, "FFFFFF")
                for p in cell.paragraphs:
                    for r in p.runs:
                        set_run_font(r, east_asia="宋体", ascii_font="Times New Roman", size_pt=10.5)


def parse_table(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        raw_cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if raw_cells and all(re.fullmatch(r":?-{3,}:?", c or "") for c in raw_cells):
            continue
        rows.append(raw_cells)
    return rows


def extract_blocks(lines: list[str]) -> list[tuple]:
    blocks: list[tuple] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("# "):
            blocks.append(("h1", stripped[2:].strip()))
            i += 1
            continue
        if stripped.startswith("## "):
            blocks.append(("h2", stripped[3:].strip()))
            i += 1
            continue
        if stripped.startswith("### "):
            blocks.append(("h3", stripped[4:].strip()))
            i += 1
            continue
        if stripped.startswith("#### "):
            blocks.append(("h4", stripped[5:].strip()))
            i += 1
            continue
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i].rstrip("\n"))
                i += 1
            i += 1
            blocks.append(("code", lang, "\n".join(code_lines)))
            continue
        if stripped.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].rstrip())
                i += 1
            blocks.append(("table", parse_table(table_lines)))
            continue
        if stripped.startswith("!["):
            match = re.match(r"!\[(.*?)\]\((.*?)\)", stripped)
            if match:
                blocks.append(("image", match.group(1).strip(), match.group(2).strip()))
            i += 1
            continue
        if re.match(r"- ", stripped):
            items = []
            while i < len(lines) and re.match(r"- ", lines[i].strip()):
                items.append(lines[i].strip()[2:].strip())
                i += 1
            blocks.append(("bullet_list", items))
            continue
        if re.match(r"\d+\.\s", stripped):
            items = []
            while i < len(lines) and re.match(r"\d+\.\s", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            blocks.append(("number_list", items))
            continue

        para_lines = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt:
                break
            if (
                nxt.startswith("#")
                or nxt.startswith("|")
                or nxt.startswith("```")
                or nxt.startswith("![")
                or re.match(r"- ", nxt)
                or re.match(r"\d+\.\s", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        blocks.append(("paragraph", " ".join(para_lines)))
    return blocks


def add_inline_runs(paragraph, text: str, size_pt: float = 12, bold: bool = False):
    parts = re.split(r"(`[^`]+`|\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            set_run_font(run, east_asia="等线", ascii_font="Consolas", size_pt=size_pt - 0.5)
        elif part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_run_font(run, east_asia="黑体", ascii_font="Arial", size_pt=size_pt, bold=True)
        else:
            run = paragraph.add_run(part)
            set_run_font(run, east_asia="宋体", ascii_font="Times New Roman", size_pt=size_pt, bold=bold)


def add_heading(doc: Document, text: str, level: int):
    p = doc.add_paragraph()
    p.style = doc.styles["Heading 1" if level == 1 else "Heading 2" if level == 2 else "Heading 3"]
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    if level == 1:
        set_run_font(run, east_asia="黑体", ascii_font="Arial", size_pt=16, bold=True)
        run.font.color.rgb = RGBColor(15, 23, 42)
    elif level == 2:
        set_run_font(run, east_asia="黑体", ascii_font="Arial", size_pt=14, bold=True)
        run.font.color.rgb = RGBColor(31, 78, 121)
    else:
        set_run_font(run, east_asia="黑体", ascii_font="Arial", size_pt=12.5, bold=True)
        run.font.color.rgb = RGBColor(31, 78, 121)


def add_image(doc: Document, alt_text: str, path_str: str, fig_no: int):
    img_path = (MD_PATH.parent / path_str).resolve()
    if not img_path.exists():
        p = doc.add_paragraph(f"[缺失图片] {path_str}")
        set_paragraph_cn_font(p)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(img_path), width=Cm(15.8))

    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    run = cap.add_run(f"图 {fig_no}  {alt_text}")
    set_run_font(run, east_asia="楷体", ascii_font="Times New Roman", size_pt=10.5)


def add_code_block(doc: Document, lang: str, code: str):
    if lang:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(f"代码清单（{lang}）")
        set_run_font(r, east_asia="黑体", ascii_font="Arial", size_pt=10.5, bold=True)

    for line in code.splitlines() or [""]:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.right_indent = Cm(0.8)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        shade_cell_like(p, "F6F8FA")
        r = p.add_run(line)
        set_run_font(r, east_asia="等线", ascii_font="Consolas", size_pt=9.5)


def shade_cell_like(paragraph, fill: str):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def add_cover(doc: Document):
    section = doc.sections[0]
    section.top_margin = Cm(2.8)
    section.bottom_margin = Cm(2.6)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.4)

    for _ in range(6):
        doc.add_paragraph("")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("DeepCrudeCN")
    set_run_font(r, east_asia="黑体", ascii_font="Arial", size_pt=28, bold=True)
    r.font.color.rgb = RGBColor(31, 78, 121)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("原油智能决策平台比赛技术报告")
    set_run_font(r, east_asia="黑体", ascii_font="Arial", size_pt=22, bold=True)

    doc.add_paragraph("")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Technical Report")
    set_run_font(r, east_asia="Arial", ascii_font="Arial", size_pt=14)

    for _ in range(8):
        doc.add_paragraph("")

    table = doc.add_table(rows=5, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    labels = ["项目名称", "文档类型", "版本号", "生成日期", "项目路径"]
    values = [
        "DeepCrudeCN 原油智能决策平台",
        "比赛技术报告",
        "v1.0",
        REPORT_DATE,
        str(ROOT),
    ]
    for i in range(5):
        set_cell_text(table.cell(i, 0), labels[i], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, size_pt=11)
        set_cell_text(table.cell(i, 1), values[i], align=WD_ALIGN_PARAGRAPH.LEFT, size_pt=11)
        shade_cell(table.cell(i, 0), "DCE6F1")
    style_table(table)

    for _ in range(6):
        doc.add_paragraph("")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("本报告围绕平台需求、设计、实现、测试与演示进行完整说明。")
    set_run_font(r, east_asia="楷体", ascii_font="Times New Roman", size_pt=12)

    doc.add_page_break()


def collect_toc_items(blocks: list[tuple]) -> list[tuple[int, str]]:
    toc: list[tuple[int, str]] = []
    for block in blocks:
        kind = block[0]
        if kind == "h2":
            toc.append((1, block[1]))
        elif kind == "h3":
            toc.append((2, block[1]))
        elif kind == "h4":
            toc.append((3, block[1]))
    return toc


def build_report():
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(12)

    add_cover(doc)

    add_heading(doc, "摘  要", 1)
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0.84)
    p.paragraph_format.line_spacing = 1.5
    add_inline_runs(p, ABSTRACT, size_pt=12)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run("关键词：")
    set_run_font(r, east_asia="黑体", ascii_font="Arial", size_pt=12, bold=True)
    add_inline_runs(p, KEYWORDS, size_pt=12)

    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    start_idx = 0
    for idx, line in enumerate(lines):
        if line.startswith("## 1. 项目概述"):
            start_idx = idx
            break
    blocks = extract_blocks(lines[start_idx:])
    toc_items = collect_toc_items(blocks)

    add_heading(doc, "目  录", 1)
    for level, title in toc_items:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.7 * (level - 1))
        p.paragraph_format.line_spacing = 1.25
        add_inline_runs(p, title, size_pt=11.5)
    doc.add_page_break()

    figure_no = 1
    table_no = 1
    current_heading = ""
    last_plain_text = ""

    for block in blocks:
        kind = block[0]
        if kind == "h2":
            current_heading = block[1]
            add_heading(doc, block[1], 1)
            last_plain_text = block[1]
        elif kind == "h3":
            current_heading = block[1]
            add_heading(doc, block[1], 2)
            last_plain_text = block[1]
        elif kind == "h4":
            current_heading = block[1]
            add_heading(doc, block[1], 3)
            last_plain_text = block[1]
        elif kind == "paragraph":
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Cm(0.84)
            p.paragraph_format.line_spacing = 1.5
            add_inline_runs(p, block[1], size_pt=12)
            last_plain_text = block[1]
        elif kind == "bullet_list":
            for item in block[1]:
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.line_spacing = 1.35
                add_inline_runs(p, item, size_pt=11.5)
            last_plain_text = ""
        elif kind == "number_list":
            for item in block[1]:
                p = doc.add_paragraph(style="List Number")
                p.paragraph_format.line_spacing = 1.35
                add_inline_runs(p, item, size_pt=11.5)
            last_plain_text = ""
        elif kind == "code":
            add_code_block(doc, block[1], block[2])
            last_plain_text = ""
        elif kind == "table":
            caption_source = current_heading
            if last_plain_text and len(last_plain_text) <= 28 and not last_plain_text.startswith("图"):
                caption_source = last_plain_text
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = cap.add_run(f"表 {table_no}  {caption_source}")
            set_run_font(run, east_asia="楷体", ascii_font="Times New Roman", size_pt=10.5)

            rows = block[1]
            if rows:
                table = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
                for i, row in enumerate(rows):
                    for j, val in enumerate(row):
                        set_cell_text(
                            table.cell(i, j),
                            val,
                            bold=(i == 0),
                            align=WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT,
                        )
                style_table(table)
            table_no += 1
            last_plain_text = ""
        elif kind == "image":
            add_image(doc, block[1], block[2], figure_no)
            figure_no += 1
            last_plain_text = ""

    doc.save(OUTPUT_MAIN)


if __name__ == "__main__":
    build_report()
