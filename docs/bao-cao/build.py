"""Ghép các chương Markdown trong docs/bao-cao/ thành bao-cao.docx theo định dạng khoá luận.

Hỗ trợ: tiêu đề #/##/###, đoạn văn, **đậm**, *nghiêng*, `mã`, danh sách - và 1., bảng Markdown
(chú thích ': Bảng ...' ngay sau bảng, đặt lên trên bảng), hình ![Hình ...](đường dẫn) (chú thích dưới hình),
khối mã ```, công thức > ..., khối ::: cover / ::: toc / ::: lists.
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).parent
FONT = "Times New Roman"


def set_font(run_or_style, size=None, bold=None, italic=None, name=FONT):
    font = run_or_style.font
    font.name = name
    rpr = run_or_style.element.get_or_add_rPr() if hasattr(run_or_style.element, "get_or_add_rPr") else None
    if rpr is not None:
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts"); rpr.append(fonts)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            fonts.set(qn(attr), name)
    if size:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if italic is not None:
        font.italic = italic


def field(paragraph, instruction):
    run = paragraph.add_run()
    for kind, text in (("begin", None), (None, instruction), ("separate", None), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = text
        run._r.append(el)
        if kind == "separate":
            placeholder = OxmlElement("w:t"); placeholder.text = "(Mở trong Word, bấm chuột phải → Update Field)"
            run._r.append(placeholder)
    return run


def setup(doc):
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21.0)
    section.top_margin, section.bottom_margin = Cm(2.0), Cm(2.0)
    section.left_margin, section.right_margin = Cm(3.0), Cm(2.0)
    normal = doc.styles["Normal"]
    set_font(normal, 13)
    pf = normal.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_after = Pt(6)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for level, size in ((1, 16), (2, 14), (3, 13)):
        style = doc.styles[f"Heading {level}"]
        set_font(style, size, bold=True, italic=(level == 3))
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.space_before = Pt(18 if level == 1 else 12)
        style.paragraph_format.space_after = Pt(12 if level == 1 else 6)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
        style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    for name in ("Bang", "Hinh"):
        style = doc.styles.add_style(f"ChuThich{name}", 1)
        style.base_style = doc.styles["Normal"]
        set_font(style, 12, bold=(name == "Bang"), italic=(name == "Hinh"))
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style.paragraph_format.first_line_indent = Cm(0)
        style.paragraph_format.space_before = Pt(6)
        style.paragraph_format.keep_with_next = name == "Bang"
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(field(footer, "PAGE"), 12)
    settings = doc.settings.element
    update = OxmlElement("w:updateFields"); update.set(qn("w:val"), "true"); settings.append(update)


INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)")


def add_inline(paragraph, text, size=None, bold=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            run = paragraph.add_run(part[2:-2]); set_font(run, size, bold=True)
        elif part.startswith("`"):
            run = paragraph.add_run(part[1:-1]); set_font(run, (size or 13) - 1, name="Consolas")
        elif part.startswith("*") and len(part) > 2:
            run = paragraph.add_run(part[1:-1]); set_font(run, size, bold=bold, italic=True)
        else:
            run = paragraph.add_run(part); set_font(run, size, bold=bold)


def body(doc, text, indent=True):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(1) if indent else Cm(0)
    add_inline(p, text)
    return p


def caption(doc, text, kind):
    p = doc.add_paragraph(style=f"ChuThich{kind}")
    add_inline(p, text)


def table(doc, rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows if not re.match(r"^\|?\s*:?-{3}", r.strip())]
    t = doc.add_table(rows=len(cells), cols=len(cells[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(cells):
        for j, value in enumerate(row[:len(cells[0])]):
            cell = t.cell(i, j)
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_inline(p, value, size=11, bold=True if i == 0 else None)
            if i == 0:
                shade = OxmlElement("w:shd"); shade.set(qn("w:val"), "clear"); shade.set(qn("w:fill"), "D9E2F3")
                cell._tc.get_or_add_tcPr().append(shade)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def code(doc, lines):
    for line in lines:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(line or " "); set_font(run, 10, name="Consolas")
        shade = OxmlElement("w:shd"); shade.set(qn("w:val"), "clear"); shade.set(qn("w:fill"), "F2F2F2")
        p._p.get_or_add_pPr().append(shade)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def cover(doc, lines):
    lines = [l for l in lines]
    for i, line in enumerate(lines):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        if not line.strip():
            continue
        big = line.isupper() and len(line) > 40
        size = 16 if big else (20 if line.strip() == "KHOÁ LUẬN TỐT NGHIỆP" else 14)
        if i < 2:
            size = 14
        run = p.add_run(line.strip()); set_font(run, size, bold=(big or i < 2 or "KHOÁ LUẬN" in line))
        if big or "KHOÁ LUẬN" in line:
            p.paragraph_format.space_before = Pt(36)
    page_break(doc)


def heading(doc, text, level, first_chapter):
    unnumbered = text.endswith("{-}")
    text = text.replace("{-}", "").strip()
    if level == 1 and not first_chapter:
        page_break(doc)
    h = doc.add_heading(level=level)
    run = h.add_run(text); set_font(run, {1: 16, 2: 14, 3: 13}[level], bold=True, italic=(level == 3))
    run.font.color.rgb = RGBColor(0, 0, 0)
    return unnumbered


def build():
    doc = Document()
    setup(doc)
    files = sorted(HERE.glob("0*.md"))
    first = True
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if stripped.startswith("::: "):
                kind = stripped[4:].strip()
                block = []
                i += 1
                while i < len(lines) and lines[i].strip() != ":::":
                    block.append(lines[i]); i += 1
                i += 1
                if kind == "cover":
                    cover(doc, block); first = True
                elif kind == "toc":
                    page_break(doc)
                    h = doc.add_paragraph(); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    set_font(h.add_run("MỤC LỤC"), 16, bold=True)
                    field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')
                elif kind == "lists":
                    for title, style in (("DANH MỤC BẢNG", "ChuThichBang"), ("DANH MỤC HÌNH", "ChuThichHinh")):
                        page_break(doc)
                        h = doc.add_paragraph(); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        set_font(h.add_run(title), 16, bold=True)
                        field(doc.add_paragraph(), f'TOC \\h \\z \\t "{style},1"')
                continue
            if stripped.startswith("```"):
                block = []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    block.append(lines[i]); i += 1
                i += 1
                code(doc, block)
                continue
            if stripped.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i]); i += 1
                j = i
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].strip().startswith(": "):
                    caption(doc, lines[j].strip()[2:], "Bang"); i = j + 1
                table(doc, rows)
                continue
            m = re.match(r"^(#{1,3}) (.*)", line)
            if m:
                heading(doc, m.group(2), len(m.group(1)), first)
                first = False
                i += 1
                continue
            m = re.match(r"^!\[(.*)\]\((.*)\)", stripped)
            if m:
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.first_line_indent = Cm(0); p.paragraph_format.keep_with_next = True
                p.add_run().add_picture(str(HERE / m.group(2)), width=Cm(15.5))
                caption(doc, m.group(1), "Hinh")
                i += 1
                continue
            m = re.match(r"^(\s*)[-*] (.*)", line)
            if m:
                level = len(m.group(1)) // 2
                p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
                p.paragraph_format.space_after = Pt(3)
                add_inline(p, m.group(2))
                i += 1
                continue
            m = re.match(r"^(\s*)(\d+)\. (.*)", line)
            if m:
                level = len(m.group(1)) // 2
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(1.0 + level * 0.8)
                p.paragraph_format.first_line_indent = Cm(-0.6)
                p.paragraph_format.space_after = Pt(3)
                add_inline(p, f"{m.group(2)}. {m.group(3)}")
                i += 1
                continue
            if stripped.startswith("> "):
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.first_line_indent = Cm(0)
                add_inline(p, stripped[2:])
                i += 1
                continue
            if stripped.startswith("[") and re.match(r"^\[\d+\] ", stripped):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(1); p.paragraph_format.first_line_indent = Cm(-1)
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                add_inline(p, stripped)
                i += 1
                continue
            if stripped:
                body(doc, stripped)
            i += 1
    # A paragraph holding only a page break becomes page_break_before on the next paragraph (no blank pages).
    paragraphs = doc.paragraphs
    for k, paragraph in enumerate(paragraphs[:-1]):
        if not paragraph.text.strip() and paragraph._p.xpath(".//w:br[@w:type='page']"):
            paragraphs[k + 1].paragraph_format.page_break_before = True
            paragraph._p.getparent().remove(paragraph._p)
    for level in (1, 2, 3):
        style = doc.styles[f"TOC {level}"] if f"TOC {level}" in [st.name for st in doc.styles] else None
        if style is None:
            style = doc.styles.add_style(f"TOC {level}", 1); style.base_style = doc.styles["Normal"]
        style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.first_line_indent = Cm(0)
        style.paragraph_format.left_indent = Cm(0.6 * (level - 1))
        set_font(style, 13, bold=(level == 1))
    for paragraph in doc.paragraphs:
        if paragraph.style.name.startswith("List Bullet"):
            for run in paragraph.runs:
                set_font(run, run.font.size.pt if run.font.size else 13)
    out = HERE / "bao-cao.docx"
    doc.save(out)
    print(out)


if __name__ == "__main__":
    build()
