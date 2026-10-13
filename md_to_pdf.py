#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
md_to_pdf.py - 将 Markdown 转换为带 TOC、页码、样式的 PDF
使用 markdown-it-py 渲染 HTML，再用 Edge headless 模式打印 PDF。
"""
import re
import sys
import subprocess
from pathlib import Path
from markdown_it import MarkdownIt

# --- 渲染配置 ---
CSS = """
@page {
    size: A4;
    margin: 22mm 18mm 22mm 18mm;
    @top-left {
        content: "坐席辅助系统技术设计文档 v2.0";
        font-family: "Microsoft YaHei", "Noto Sans SC", sans-serif;
        font-size: 9pt;
        color: #666;
    }
    @top-right {
        content: "正式版 · 2026-08-20";
        font-family: "Microsoft YaHei", "Noto Sans SC", sans-serif;
        font-size: 9pt;
        color: #666;
    }
    @bottom-center {
        content: counter(page) " / " counter(pages);
        font-family: "Microsoft YaHei", "Noto Sans SC", sans-serif;
        font-size: 9pt;
        color: #888;
    }
}

@page :first {
    @top-left { content: ""; }
    @top-right { content: ""; }
    @bottom-center { content: ""; }
}

* { box-sizing: border-box; }

body {
    font-family: "Microsoft YaHei", "Noto Sans SC", "PingFang SC", "Hiragino Sans GB", sans-serif;
    font-size: 10.5pt;
    line-height: 1.65;
    color: #1a1a1a;
    margin: 0;
    padding: 0;
}

.cover {
    page-break-after: always;
    padding: 80px 0 0 0;
    text-align: center;
}
.cover h1 {
    font-size: 32pt;
    margin: 0 0 20px 0;
    color: #0a3d62;
    font-weight: 700;
    letter-spacing: 1px;
}
.cover .subtitle {
    font-size: 14pt;
    color: #555;
    margin: 0 0 60px 0;
}
.cover .meta {
    font-size: 11pt;
    color: #777;
    line-height: 2;
    margin: 40px auto;
    text-align: left;
    display: inline-block;
}
.cover .footer-info {
    margin-top: 120px;
    font-size: 10pt;
    color: #999;
    border-top: 1px solid #ccc;
    padding-top: 20px;
}

h1, h2, h3, h4, h5, h6 {
    font-family: "Microsoft YaHei", "Noto Sans SC", sans-serif;
    color: #0a3d62;
    page-break-after: avoid;
    line-height: 1.3;
    margin-top: 1.2em;
    margin-bottom: 0.5em;
}
h1 {
    font-size: 22pt;
    border-bottom: 3px double #0a3d62;
    padding-bottom: 8px;
    margin-top: 1.5em;
    page-break-before: always;
}
h1:first-of-type, .cover + h1 { page-break-before: avoid; }
h2 {
    font-size: 16pt;
    border-bottom: 1px solid #c8d6e5;
    padding-bottom: 4px;
}
h3 { font-size: 13pt; color: #14517c; }
h4 { font-size: 11.5pt; color: #2c3e50; }
h5 { font-size: 10.5pt; color: #34495e; font-weight: 600; }
h6 { font-size: 10pt; color: #7f8c8d; font-weight: 600; }

p {
    margin: 0.6em 0;
    text-align: justify;
    text-justify: inter-ideograph;
}

ul, ol {
    margin: 0.5em 0;
    padding-left: 1.6em;
}
li { margin: 0.25em 0; }

code {
    font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
    font-size: 9.5pt;
    background: #f4f6f8;
    padding: 1px 5px;
    border-radius: 3px;
    color: #c0392b;
}

pre {
    background: #f8f9fa;
    border: 1px solid #e1e4e8;
    border-left: 4px solid #0a3d62;
    padding: 12px 14px;
    border-radius: 4px;
    overflow-x: auto;
    page-break-inside: avoid;
    font-size: 9pt;
    line-height: 1.5;
}
pre code {
    background: transparent;
    padding: 0;
    color: #1a1a1a;
    font-size: 9pt;
}

blockquote {
    margin: 0.8em 0;
    padding: 8px 16px;
    background: #f9f9f9;
    border-left: 4px solid #95a5a6;
    color: #555;
    font-style: italic;
}
blockquote p { margin: 0.3em 0; }

table {
    border-collapse: collapse;
    width: 100%;
    margin: 1em 0;
    page-break-inside: avoid;
    font-size: 9.5pt;
}
th, td {
    border: 1px solid #c8d6e5;
    padding: 6px 10px;
    text-align: left;
    vertical-align: top;
}
th {
    background: #0a3d62;
    color: #fff;
    font-weight: 600;
    text-align: left;
}
tr:nth-child(even) td { background: #f8f9fb; }

a {
    color: #0a3d62;
    text-decoration: none;
    border-bottom: 1px dotted #0a3d62;
}

hr {
    border: none;
    border-top: 1px dashed #c8d6e5;
    margin: 1.5em 0;
}

strong { color: #0a3d62; font-weight: 700; }
em { color: #2c3e50; }

.toc {
    page-break-after: always;
    padding: 0;
}
.toc h1 {
    page-break-before: avoid;
    border-bottom: 2px solid #0a3d62;
    margin-bottom: 1em;
}
.toc-list {
    list-style: none;
    padding: 0;
    margin: 0;
}
.toc-list li {
    margin: 0.4em 0;
    line-height: 1.5;
}
.toc-list a {
    color: #1a1a1a;
    border: none;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    text-decoration: none;
}
.toc-list a:hover { color: #0a3d62; }
.toc-list .lvl-1 { font-weight: 600; font-size: 11pt; color: #0a3d62; margin-top: 0.5em; }
.toc-list .lvl-2 { padding-left: 1.5em; font-size: 10pt; color: #34495e; }
.toc-list .lvl-3 { padding-left: 3em; font-size: 9.5pt; color: #555; }
.toc-list .page-num {
    color: #999;
    font-size: 9pt;
    font-variant-numeric: tabular-nums;
}
.toc-list .dots {
    flex: 1;
    border-bottom: 1px dotted #ccc;
    margin: 0 6px;
    transform: translateY(-3px);
}

/* ASCII 线框图样式 */
pre:has(code:contains("┌")) {
    background: #fdfdfd;
    font-size: 8.5pt;
    line-height: 1.25;
}
"""


def slugify(text: str) -> str:
    """Generate a stable id for headings."""
    text = re.sub(r'[^\w\u4e00-\u9fff\- ]', '', text)
    text = text.strip().replace(' ', '-')
    return text[:80] or 'h'


def add_heading_ids_and_toc(html: str, skip_first_h1: bool = False) -> tuple[str, str]:
    """Inject id= attributes on h1/h2/h3 and produce a TOC html.
    If skip_first_h1, the leading h1 (the document title) is also removed
    from the body so the cover page is the only place it appears.
    """
    counter = {'h1': 0, 'h2': 0, 'h3': 0}
    toc_items = []
    first_h1_consumed = False

    def repl(match):
        nonlocal first_h1_consumed
        level = int(match.group(1))
        text = re.sub(r'<[^>]+>', '', match.group(2))
        slug = slugify(text)
        key = f'h{level}'
        counter[key] = counter.get(key, 0) + 1
        if skip_first_h1 and level == 1 and not first_h1_consumed:
            first_h1_consumed = True
            return ''  # drop the doc-title h1 entirely
        return f'<h{level} id="{slug}">{match.group(2)}</h{level}>'

    html = re.sub(r'<h([1-3])>(.*?)</h\1>', repl, html, flags=re.DOTALL)

    # Re-parse to collect items
    for m in re.finditer(r'<h([1-3]) id="([^"]+)">(.*?)</h\1>', html, flags=re.DOTALL):
        level, slug, inner = m.group(1), m.group(2), m.group(3)
        text = re.sub(r'<[^>]+>', '', inner).strip()
        toc_items.append((int(level), slug, text))

    # Build TOC
    toc_html = ['<div class="toc">', '<h1>目 录</h1>', '<ul class="toc-list">']
    for level, slug, text in toc_items:
        toc_html.append(
            f'<li class="lvl-{level}"><a href="#{slug}">'
            f'<span>{text}</span><span class="dots"></span></a></li>'
        )
    toc_html.append('</ul></div>')
    return html, '\n'.join(toc_html)


def md_to_html(md_text: str, doc_title: str, doc_subtitle: str) -> str:
    # Strip leading front-matter (first h1, following blockquote(s), and the
    # first horizontal rule) — the cover page already carries that info.
    lines = md_text.split('\n')
    out = []
    skipped_h1 = False
    in_lead_blockquote = True
    for i, line in enumerate(lines):
        if not skipped_h1 and line.startswith('# '):
            skipped_h1 = True
            continue
        if skipped_h1 and in_lead_blockquote:
            if line.startswith('> '):
                continue
            if line.strip() == '':
                continue
            if line.strip() == '---':
                continue
            in_lead_blockquote = False
        out.append(line)
    md_text = '\n'.join(out)

    md = MarkdownIt('commonmark', {'breaks': False, 'html': True, 'linkify': True, 'typographer': True}).enable('table').enable('strikethrough')
    body_html = md.render(md_text)
    body_html, toc_html = add_heading_ids_and_toc(body_html, skip_first_h1=False)

    cover = f"""
<div class="cover">
    <h1>{doc_title}</h1>
    <p class="subtitle">{doc_subtitle}</p>
    <div class="meta">
        <table style="width: 100%; border: none;">
            <tr><td style="border: none; padding: 4px 12px; color: #555;">文档版本</td><td style="border: none; padding: 4px 12px;"><strong>v2.0 正式版</strong></td></tr>
            <tr><td style="border: none; padding: 4px 12px; color: #555;">编制日期</td><td style="border: none; padding: 4px 12px;">2026-08-20</td></tr>
            <tr><td style="border: none; padding: 4px 12px; color: #555;">配套 PRD</td><td style="border: none; padding: 4px 12px;">prd-v0.1.pdf</td></tr>
            <tr><td style="border: none; padding: 4px 12px; color: #555;">技术栈</td><td style="border: none; padding: 4px 12px;">FastAPI + Vue 3 + PostgreSQL + FunASR + 阿里云百炼 + RabbitMQ</td></tr>
            <tr><td style="border: none; padding: 4px 12px; color: #555;">开发模式</td><td style="border: none; padding: 4px 12px;">单人全栈 5 周冲刺</td></tr>
        </table>
    </div>
    <div class="footer-info">
        本文档为坐席辅助系统技术设计的正式版本<br>
        未经授权不得外发
    </div>
</div>
"""

    full = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{doc_title}</title>
<style>{CSS}</style>
</head>
<body>
{cover}
{toc_html}
{body_html}
</body>
</html>"""
    return full


def html_to_pdf(html_path: Path, pdf_path: Path):
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if not edge.exists():
        raise RuntimeError(f"Edge not found at {edge}")
    url = "file:///" + str(html_path).replace('\\', '/')
    # Use --virtual-time-budget so CSS/font loading completes before snapshot
    cmd = [
        str(edge),
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",  # we use @page CSS instead
        f"--print-to-pdf={pdf_path}",
        "--virtual-time-budget=10000",
        url,
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)


def main():
    if len(sys.argv) < 3:
        print("Usage: md_to_pdf.py <input.md> <output.pdf>")
        sys.exit(1)
    md_path = Path(sys.argv[1]).resolve()
    pdf_path = Path(sys.argv[2]).resolve()
    md_text = md_path.read_text(encoding='utf-8')

    # Strip top blockquote (the > meta info) — it's used as cover metadata only
    html = md_to_html(md_text, "坐席辅助系统技术设计文档 v2.0", "AI 原生架构 · 第一阶段 MVP 落地方案")

    html_path = pdf_path.with_suffix('.html')
    html_path.write_text(html, encoding='utf-8')
    print(f"HTML written: {html_path} ({html_path.stat().st_size} bytes)")

    html_to_pdf(html_path, pdf_path)
    print(f"PDF written: {pdf_path} ({pdf_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
