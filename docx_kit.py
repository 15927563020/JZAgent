"""Word 文档生成工具：统一中文公文排版、表格、页码与目录域。"""
from __future__ import annotations

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

CN_BODY = "宋体"
CN_HEAD = "黑体"
EN_FONT = "Times New Roman"
GRAY = RGBColor(0x5B, 0x67, 0x72)
DARK = RGBColor(0x1F, 0x2D, 0x3D)
HEADER_FILL = "D9E2EC"
ZEBRA_FILL = "F0F4F8"
ACCENT_FILL = "E6EEF6"


def _style_font(style, cn: str, en: str, size: float, bold: bool | None = None, color: RGBColor | None = None) -> None:
    font = style.font
    font.name = en
    font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if color is not None:
        font.color.rgb = color
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)


def set_run_font(run, cn: str = CN_BODY, en: str = EN_FONT, size: float | None = None,
                 bold: bool | None = None, color: RGBColor | None = None) -> None:
    run.font.name = en
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)


def _bottom_border(paragraph, color: str = "9FB3C8", size: str = "6") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    pbdr.append(bottom)
    p_pr.append(pbdr)


def _add_field(paragraph, instr: str, placeholder: str = "1", cn: str = CN_BODY, size: float = 9) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run._r.append(fld_begin)
    run2 = paragraph.add_run()
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instr} "
    run2._r.append(instr_el)
    run3 = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run3._r.append(fld_sep)
    run4 = paragraph.add_run(placeholder)
    set_run_font(run4, cn, size=size)
    run5 = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run5._r.append(fld_end)


def new_document(title: str, subject: str = "", author: str = "jz-agent", keywords: str = "",
                 header_text: str | None = None, landscape: bool = False) -> Document:
    doc = Document()
    sec = doc.sections[0]
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    else:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(2.8)
    sec.right_margin = Cm(2.6)
    sec.header_distance = Cm(1.5)
    sec.footer_distance = Cm(1.5)

    styles = doc.styles
    normal = styles["Normal"]
    _style_font(normal, CN_BODY, EN_FONT, 12, False, RGBColor(0x1A, 0x1A, 0x1A))
    pf = normal.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)

    for name, size, before, after in (("Heading 1", 16, 16, 10), ("Heading 2", 14, 12, 6), ("Heading 3", 12, 8, 4)):
        st = styles[name]
        _style_font(st, CN_HEAD, EN_FONT, size, False, DARK)
        p = st.paragraph_format
        p.space_before = Pt(before)
        p.space_after = Pt(after)
        p.line_spacing = 1.35
        p.keep_with_next = True
        p.first_line_indent = Pt(0)

    # 页眉
    header = sec.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if header_text:
        hr = hp.add_run(header_text)
        set_run_font(hr, CN_BODY, size=8.5, color=GRAY)
        _bottom_border(hp)

    # 页脚：— 页码 —
    footer_p = sec.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = footer_p.add_run("— ")
    set_run_font(r1, CN_BODY, size=9, color=GRAY)
    _add_field(footer_p, "PAGE")
    r2 = footer_p.add_run(" —")
    set_run_font(r2, CN_BODY, size=9, color=GRAY)

    cp = doc.core_properties
    cp.title = title
    cp.subject = subject
    cp.author = author
    cp.last_modified_by = author
    cp.keywords = keywords
    cp.comments = "由 jz-agent 生成，需经项目技术负责人审核后使用。"
    return doc


def para(container, text: str = "", *, size: float = 12, bold: bool = False, cn: str = CN_BODY,
         align: str | None = None, indent: bool = True, space_before: float = 0, space_after: float = 0,
         color: RGBColor | None = None, line_spacing: float = 1.5, style: str | None = None):
    p = container.add_paragraph(style=style) if style else container.add_paragraph()
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "right":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    elif align == "justify":
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing = line_spacing
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if text:
        run = p.add_run(text)
        set_run_font(run, cn, size=size, bold=bold, color=color)
    return p


def heading(container, text: str, level: int = 1, *, align: str | None = None, page_break_before: bool = False):
    p = container.add_paragraph(style=f"Heading {level}")
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if page_break_before:
        p.paragraph_format.page_break_before = True
    run = p.add_run(text)
    if level == 1:
        set_run_font(run, CN_HEAD, size=16, color=DARK)
    elif level == 2:
        set_run_font(run, CN_HEAD, size=14, color=DARK)
    else:
        set_run_font(run, CN_HEAD, size=12, color=DARK)
    return p


def bullet_line(container, label: str, text: str, *, size: float = 12, indent_cm: float = 0.0):
    """“标签：正文”格式的段落，标签加粗。"""
    p = container.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(size * 2)
    if indent_cm:
        pf.left_indent = Cm(indent_cm)
    if label:
        r1 = p.add_run(label)
        set_run_font(r1, CN_BODY, size=size, bold=True, color=DARK)
    r2 = p.add_run(text)
    set_run_font(r2, CN_BODY, size=size)
    return p


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(table, top: int = 60, bottom: int = 60, left: int = 90, right: int = 90) -> None:
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _write_cell(cell, text, *, size: float, bold: bool, align: str, color: RGBColor | None = None) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.25
    pf.first_line_indent = Pt(0)
    run = p.add_run("" if text is None else str(text))
    set_run_font(run, CN_BODY, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def add_table(container, headers: list[str], rows: list[list], *, widths: list[float] | None = None,
              font_size: float = 9.5, aligns: list[str] | None = None, zebra: bool = True,
              first_col_bold: bool = False, header_fill: str = HEADER_FILL, autofit: bool = False):
    ncols = len(headers) if headers else (len(rows[0]) if rows else 1)
    table = container.add_table(rows=0, cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = autofit
    set_cell_margins(table)

    if headers:
        hr = table.add_row()
        _repeat_header(hr)
        _cant_split(hr)
        for i, h in enumerate(headers):
            c = hr.cells[i]
            set_cell_shading(c, header_fill)
            _write_cell(c, h, size=font_size, bold=True, align="center", color=DARK)

    for r_idx, row in enumerate(rows):
        tr = table.add_row()
        _cant_split(tr)
        for i in range(ncols):
            val = row[i] if i < len(row) else ""
            c = tr.cells[i]
            if zebra and r_idx % 2 == 1:
                set_cell_shading(c, ZEBRA_FILL)
            align = "center"
            if aligns and i < len(aligns):
                align = aligns[i]
            bold = bool(first_col_bold and i == 0)
            _write_cell(c, val, size=font_size, bold=bold, align=align)

    if widths:
        for i, w in enumerate(widths[:ncols]):
            table.columns[i].width = Cm(w)
            for row in table.rows:
                row.cells[i].width = Cm(w)
    return table


def spacer(container, pts: float = 6) -> None:
    p = container.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run("")
    set_run_font(r, size=max(1.0, pts * 0.5))


def add_toc(doc, levels: str = "1-3") -> None:
    p = doc.add_paragraph()
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    fld_begin.set(qn("w:dirty"), "true")
    run._r.append(fld_begin)
    run2 = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f' TOC \\o "{levels}" \\h \\z \\u '
    run2._r.append(instr)
    run3 = p.add_run()
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    run3._r.append(sep)
    r4 = p.add_run("（打开文档后在此处右键选择“更新域”→“更新整个目录”即可生成页码）")
    set_run_font(r4, CN_BODY, size=10.5, color=GRAY)
    run5 = p.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run5._r.append(end)


def page_break(doc) -> None:
    from docx.enum.text import WD_BREAK
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)
