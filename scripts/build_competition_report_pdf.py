#!/usr/bin/env python3
from __future__ import annotations

from datetime import date
from pathlib import Path

import fitz
from markdown import markdown


ROOT = Path("/home/lbf/huaqi2/huaqi")
DOCS_DIR = ROOT / "docs"
MD_PATH = DOCS_DIR / "DeepCrudeCN_技术文档.md"
PDF_PATH = DOCS_DIR / "DeepCrudeCN_比赛技术报告_排版增强版.pdf"
REPORT_DATE = date.today().isoformat()

ABSTRACT = (
    "本文围绕 DeepCrudeCN 原油智能决策平台的需求来源、系统架构、核心算法、前后端实现、"
    "测试验证与用户使用流程进行说明。平台面向原油研究与量化分析场景，集成库存监控、价差套利、"
    "风险推演和本土舆情雷达四类功能，通过统一 Web 界面将分散脚本和模型结果转化为可演示、可联调、"
    "可扩展的产品形态。文档同时给出系统截图、模型可视化结果、接口测试数据以及本地演示脚本说明。"
)

KEYWORDS = "原油智能决策；库存监控；价差套利；风险推演；舆情分析；FastAPI；数据可视化"


def build_html() -> str:
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    start_idx = 0
    for idx, line in enumerate(lines):
        if line.startswith("## 1. 项目概述"):
            start_idx = idx
            break
    body_md = "\n".join(lines[start_idx:])
    body_html = markdown(body_md, extensions=["tables", "fenced_code"])

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>DeepCrudeCN 比赛技术报告</title>
  <style>
    @page {{
      size: A4;
      margin: 2.2cm 1.8cm 2.2cm 1.8cm;
    }}
    body {{
      font-family: "Noto Serif CJK SC", "Noto Sans CJK SC", "Source Han Serif SC", serif;
      color: #1f2937;
      font-size: 11.5pt;
      line-height: 1.75;
    }}
    .cover {{
      height: 92vh;
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: center;
      text-align: center;
      page-break-after: always;
    }}
    .cover .brand {{
      font-size: 30pt;
      font-weight: 700;
      color: #1f4e79;
      margin-bottom: 18px;
    }}
    .cover .title {{
      font-size: 23pt;
      font-weight: 700;
      margin-bottom: 14px;
    }}
    .cover .subtitle {{
      font-size: 13pt;
      color: #4b5563;
      margin-bottom: 60px;
    }}
    .cover-table {{
      width: 80%;
      border-collapse: collapse;
      margin-top: 22px;
      font-size: 11pt;
    }}
    .cover-table td {{
      border: 1px solid #9fb3c8;
      padding: 10px 14px;
    }}
    .cover-table td:first-child {{
      width: 28%;
      font-weight: 700;
      background: #dce6f1;
    }}
    .page-break {{
      page-break-after: always;
    }}
    h1 {{
      font-size: 18pt;
      color: #0f172a;
      border-bottom: 2px solid #1f4e79;
      padding-bottom: 6px;
      margin-top: 26px;
      margin-bottom: 12px;
    }}
    h2 {{
      font-size: 15pt;
      color: #1f4e79;
      margin-top: 22px;
      margin-bottom: 10px;
    }}
    h3 {{
      font-size: 12.8pt;
      color: #1f4e79;
      margin-top: 18px;
      margin-bottom: 8px;
    }}
    p {{
      text-align: justify;
      margin: 8px 0;
      text-indent: 2em;
    }}
    ul, ol {{
      margin: 8px 0 10px 1.8em;
    }}
    li {{
      margin: 4px 0;
    }}
    code {{
      font-family: "Noto Sans Mono CJK SC", "Courier New", monospace;
      background: #f3f4f6;
      padding: 2px 5px;
      border-radius: 4px;
      font-size: 10pt;
    }}
    pre {{
      background: #f8fafc;
      border: 1px solid #d1d5db;
      border-radius: 6px;
      padding: 12px 14px;
      white-space: pre-wrap;
      font-size: 9.5pt;
      line-height: 1.55;
      overflow-wrap: anywhere;
    }}
    pre code {{
      background: transparent;
      padding: 0;
      border-radius: 0;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin: 14px 0 18px;
      font-size: 10.2pt;
    }}
    th, td {{
      border: 1px solid #bfc9d4;
      padding: 7px 9px;
      vertical-align: top;
    }}
    th {{
      background: #1f4e79;
      color: #ffffff;
      font-weight: 700;
    }}
    img {{
      max-width: 100%;
      height: auto;
      margin: 12px auto 18px;
      display: block;
      border: 1px solid #d1d5db;
    }}
    .summary-title {{
      font-size: 18pt;
      color: #0f172a;
      border-bottom: 2px solid #1f4e79;
      padding-bottom: 6px;
      margin-top: 0;
      margin-bottom: 12px;
    }}
    .keyword-line {{
      margin-top: 10px;
      text-indent: 0;
    }}
    .keyword-line strong {{
      color: #0f172a;
    }}
  </style>
</head>
<body>
  <section class="cover">
    <div class="brand">DeepCrudeCN</div>
    <div class="title">原油智能决策平台比赛技术报告</div>
    <div class="subtitle">Technical Report</div>
    <table class="cover-table">
      <tr><td>项目名称</td><td>DeepCrudeCN 原油智能决策平台</td></tr>
      <tr><td>文档类型</td><td>比赛技术报告 PDF 版</td></tr>
      <tr><td>版本号</td><td>v1.0</td></tr>
      <tr><td>生成日期</td><td>{REPORT_DATE}</td></tr>
      <tr><td>项目目录</td><td>{ROOT}</td></tr>
    </table>
  </section>
  <section class="page-break">
    <h1 class="summary-title">摘  要</h1>
    <p>{ABSTRACT}</p>
    <p class="keyword-line"><strong>关键词：</strong>{KEYWORDS}</p>
  </section>
  {body_html}
</body>
</html>"""


def build_pdf():
    html = build_html()
    archive = fitz.Archive(str(DOCS_DIR))
    story = fitz.Story(html=html, archive=archive)
    writer = fitz.DocumentWriter(str(PDF_PATH))

    page_rect = fitz.paper_rect("a4")
    content_rect = fitz.Rect(46, 46, page_rect.width - 46, page_rect.height - 46)

    more = 1
    while more:
      dev = writer.begin_page(page_rect)
      more, _ = story.place(content_rect)
      story.draw(dev)
      writer.end_page()

    writer.close()


if __name__ == "__main__":
    build_pdf()
