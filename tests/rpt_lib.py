# -*- coding: utf-8 -*-
"""Helpers for building the thesis audit report DOCX (no project code is modified)."""
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

TEAL = "0F766E"
DARK = "1F2937"
GRAY = "4B5563"
MUTED = "6B7280"
LIGHT_TEAL = "EAF6F4"
LIGHT_GRAY = "F3F4F6"
AMBER = "FFF6E5"
AMBER_TXT = "92400E"
LIGHT_RED = "FDECEC"
RED = "B91C1C"
GREEN_TXT = "0F5E56"
BORDER = "D1D5DB"


def _set_rfonts(rpr, east, ascii_):
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), ascii_)
    rfonts.set(qn("w:hAnsi"), ascii_)
    rfonts.set(qn("w:eastAsia"), east)
    rfonts.set(qn("w:cs"), ascii_)


def set_run_font(run, size=10.5, bold=None, color=None, east="宋体",
                 ascii_="Times New Roman", italic=None):
    run.font.name = ascii_
    run.font.size = Pt(size)
    _set_rfonts(run._element.get_or_add_rPr(), east, ascii_)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def rich(par, text, size=10.5, color=DARK, east="宋体", ascii_="Times New Roman",
         bold=False, italic=False):
    """Write text into a paragraph; **bold** and `code` are parsed."""
    tokens = re.split(r"(\*\*.*?\*\*|`.*?`)", str(text))
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            r = par.add_run(tok[2:-2])
            set_run_font(r, size=size, bold=True, color=color, east=east, ascii_=ascii_, italic=italic)
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            r = par.add_run(tok[1:-1])
            set_run_font(r, size=max(size - 0.5, 7.5), bold=False, color=TEAL,
                         east="宋体", ascii_="Consolas")
        else:
            r = par.add_run(tok)
            set_run_font(r, size=size, bold=bold, color=color, east=east, ascii_=ascii_, italic=italic)
    return par


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _cell_margins(table, top=60, bottom=60, left=90, right=90):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for tag, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement("w:" + tag)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tblPr.append(mar)


def _fixed_layout(table, widths_cm):
    table.autofit = False
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblLayout")):
        tblPr.remove(old)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    total = int(sum(widths_cm) * 567)
    for old in tblPr.findall(qn("w:tblW")):
        tblPr.remove(old)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:w"), str(total))
    tw.set(qn("w:type"), "dxa")
    tblPr.append(tw)
    for i, w in enumerate(widths_cm):
        if i < len(table.columns):
            table.columns[i].width = Cm(w)


def _repeat_header(table):
    trPr = table.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    cant = OxmlElement("w:cantSplit")
    cant.set(qn("w:val"), "true")
    trPr.append(cant)


def _write_cell(cell, text, size=9, bold=False, color=None, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    lines = str(text).split("\n")
    # use the existing first paragraph
    par = cell.paragraphs[0]
    par.text = ""
    par.alignment = align
    pf = par.paragraph_format
    pf.space_before = Pt(0.5)
    pf.space_after = Pt(0.5)
    pf.line_spacing = 1.18
    rich(par, lines[0], size=size, color=color or DARK, bold=bold)
    for ln in lines[1:]:
        p2 = cell.add_paragraph()
        p2.alignment = align
        pf2 = p2.paragraph_format
        pf2.space_before = Pt(0.5)
        pf2.space_after = Pt(0.5)
        pf2.line_spacing = 1.18
        rich(p2, ln, size=size, color=color or DARK, bold=bold)


def status_color(text):
    t = str(text)
    if "已验证" in t and "未验证" not in t:
        return GREEN_TXT
    if "有缺陷" in t:
        return RED
    if "未验证" in t:
        return AMBER_TXT
    if "未实现" in t:
        return MUTED
    return None


class Report:
    def __init__(self, header_text, footer_text):
        self.doc = Document()
        self._setup(header_text, footer_text)
        self.fig_no = 0

    # ---------------- setup ----------------
    def _setup(self, header_text, footer_text):
        doc = self.doc
        sec = doc.sections[0]
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.35)
        sec.bottom_margin = Cm(2.15)
        sec.left_margin = Cm(2.35)
        sec.right_margin = Cm(2.35)
        sec.header_distance = Cm(1.2)
        sec.footer_distance = Cm(1.0)

        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(10.5)
        _set_rfonts(normal.element.get_or_add_rPr(), "宋体", "Times New Roman")
        pf = normal.paragraph_format
        pf.line_spacing = 1.4
        pf.space_before = Pt(0)
        pf.space_after = Pt(4)

        specs = {
            "Heading 1": (16, "0B3B36", 15, 8),
            "Heading 2": (12.8, TEAL, 11, 4),
            "Heading 3": (11, DARK, 8, 2),
        }
        for name, (size, color, before, after) in specs.items():
            st = doc.styles[name]
            st.font.name = "Arial"
            st.font.size = Pt(size)
            st.font.bold = True
            st.font.color.rgb = RGBColor.from_string(color)
            _set_rfonts(st.element.get_or_add_rPr(), "黑体", "Arial")
            st.paragraph_format.space_before = Pt(before)
            st.paragraph_format.space_after = Pt(after)
            st.paragraph_format.keep_with_next = True
            st.paragraph_format.line_spacing = 1.22

        for name in ("List Bullet", "List Bullet 2", "List Number"):
            st = doc.styles[name]
            st.font.name = "Times New Roman"
            st.font.size = Pt(10.5)
            _set_rfonts(st.element.get_or_add_rPr(), "宋体", "Times New Roman")
            st.paragraph_format.line_spacing = 1.35
            st.paragraph_format.space_after = Pt(2)

        # header
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hp.add_run(header_text)
        set_run_font(r, 8.5, color="9CA3AF")
        pPr = hp._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "4")
        bottom.set(qn("w:space"), "5")
        bottom.set(qn("w:color"), BORDER)
        pbdr.append(bottom)
        pPr.append(pbdr)

        # footer with PAGE field
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = fp.add_run(footer_text + "　·　第 ")
        set_run_font(r1, 8.5, color="9CA3AF")
        run = fp.add_run()
        r = run._r
        f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
        it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " PAGE "
        f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate")
        t = OxmlElement("w:t"); t.text = "1"
        f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end")
        r.append(f1); r.append(it); r.append(f2); r.append(t); r.append(f3)
        set_run_font(run, 8.5, color="9CA3AF")
        r2 = fp.add_run(" 页")
        set_run_font(r2, 8.5, color="9CA3AF")

    # ---------------- text ----------------
    def h1(self, text):
        p = self.doc.add_heading(level=1)
        r = p.add_run(text)
        set_run_font(r, 16, bold=True, color="0B3B36", east="黑体", ascii_="Arial")
        # bottom rule
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single"); bottom.set(qn("w:sz"), "10")
        bottom.set(qn("w:space"), "4"); bottom.set(qn("w:color"), TEAL)
        pbdr.append(bottom); pPr.append(pbdr)
        return p

    def h2(self, text):
        p = self.doc.add_heading(level=2)
        r = p.add_run(text)
        set_run_font(r, 12.8, bold=True, color=TEAL, east="黑体", ascii_="Arial")
        return p

    def h3(self, text):
        p = self.doc.add_heading(level=3)
        r = p.add_run(text)
        set_run_font(r, 11, bold=True, color=DARK, east="黑体", ascii_="Arial")
        return p

    def p(self, text, size=10.5, color=DARK, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
          before=0, after=4, indent=None, bold=False, italic=False, east="宋体",
          ascii_="Times New Roman"):
        par = self.doc.add_paragraph()
        par.alignment = align
        pf = par.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        if indent is not None:
            pf.first_line_indent = Cm(indent)
        rich(par, text, size=size, color=color, bold=bold, italic=italic, east=east, ascii_=ascii_)
        return par

    def bullets(self, items, style="List Bullet", size=10.5, color=DARK):
        if isinstance(items, str):
            items = [items]
        for it in items:
            par = self.doc.add_paragraph(style=style)
            par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            par.paragraph_format.space_after = Pt(2)
            rich(par, it, size=size, color=color)

    def numbered(self, items, size=10.5):
        # manual numbering with hanging indent so every list restarts at 1
        for i, it in enumerate(items, 1):
            par = self.doc.add_paragraph()
            par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = par.paragraph_format
            pf.left_indent = Cm(0.78)
            pf.first_line_indent = Cm(-0.62)
            pf.space_after = Pt(2)
            pf.line_spacing = 1.35
            r = par.add_run(f"{i}. ")
            set_run_font(r, size=size, bold=True, color=TEAL, east="宋体", ascii_="Times New Roman")
            rich(par, it, size=size, color=DARK)

    def spacer(self, pts=4):
        par = self.doc.add_paragraph()
        par.paragraph_format.space_before = Pt(0)
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.line_spacing = 1.0
        r = par.add_run("")
        set_run_font(r, max(pts, 1))
        return par

    def page_break(self):
        p = self.doc.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)

    # ---------------- blocks ----------------
    def callout(self, title, lines, fill=LIGHT_TEAL, bar=TEAL, title_color=None):
        if isinstance(lines, str):
            lines = [lines]
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for tag in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement("w:" + tag)
            if tag == "left":
                el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "22"); el.set(qn("w:color"), bar)
            else:
                el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "2"); el.set(qn("w:color"), fill)
            el.set(qn("w:space"), "0")
            borders.append(el)
        tblPr.append(borders)
        _cell_margins(tbl, top=110, bottom=110, left=160, right=140)
        cell = tbl.cell(0, 0)
        cell.width = Cm(16.3)
        shade(cell, fill)
        par = cell.paragraphs[0]
        par.paragraph_format.space_after = Pt(3)
        par.paragraph_format.line_spacing = 1.25
        r = par.add_run(title)
        set_run_font(r, 10.5, bold=True, color=title_color or bar, east="黑体", ascii_="Arial")
        for ln in lines:
            pp = cell.add_paragraph()
            pp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pp.paragraph_format.space_after = Pt(2)
            pp.paragraph_format.line_spacing = 1.34
            rich(pp, ln, size=10, color=DARK)
        self.spacer(3)
        return tbl

    def quote(self, text, size=10):
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for tag in ("top", "left", "bottom", "right"):
            el = OxmlElement("w:" + tag)
            if tag == "left":
                el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "18"); el.set(qn("w:color"), "9CA3AF")
            elif tag == "top":
                el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "2"); el.set(qn("w:color"), BORDER)
            else:
                el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "2"); el.set(qn("w:color"), BORDER)
            el.set(qn("w:space"), "0")
            borders.append(el)
        tblPr.append(borders)
        _cell_margins(tbl, top=90, bottom=90, left=170, right=140)
        cell = tbl.cell(0, 0)
        cell.width = Cm(16.3)
        shade(cell, "FAFAFA")
        pp = cell.paragraphs[0]
        pp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pp.paragraph_format.line_spacing = 1.35
        pp.paragraph_format.space_after = Pt(0)
        rich(pp, text, size=size, color="374151")
        self.spacer(3)
        return tbl

    def mono(self, lines, title=None, fill="F8FAFC"):
        if isinstance(lines, str):
            lines = lines.split("\n")
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for tag in ("top", "left", "bottom", "right"):
            el = OxmlElement("w:" + tag)
            el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "4"); el.set(qn("w:color"), BORDER)
            el.set(qn("w:space"), "0")
            borders.append(el)
        tblPr.append(borders)
        _cell_margins(tbl, top=80, bottom=80, left=120, right=110)
        cell = tbl.cell(0, 0)
        cell.width = Cm(16.3)
        shade(cell, fill)
        first = True
        if title:
            pp = cell.paragraphs[0]
            r = pp.add_run(title)
            set_run_font(r, 9, bold=True, color=TEAL, east="黑体", ascii_="Arial")
            pp.paragraph_format.space_after = Pt(2)
            first = False
        for ln in lines:
            if first:
                pp = cell.paragraphs[0]
                first = False
            else:
                pp = cell.add_paragraph()
            pp.paragraph_format.space_after = Pt(0)
            pp.paragraph_format.line_spacing = 1.16
            r = pp.add_run(ln)
            set_run_font(r, 8.6, color="334155", east="宋体", ascii_="Consolas")
        self.spacer(3)
        return tbl

    def table(self, headers, rows, widths, font_size=9, header_size=9.2,
              header_fill=TEAL, status_cols=(), first_col_bold=False,
              align_center_cols=(), zebra=True, caption=None, keep_together=False):
        if caption:
            cp = self.doc.add_paragraph()
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            cp.paragraph_format.space_before = Pt(4)
            cp.paragraph_format.space_after = Pt(2)
            cp.paragraph_format.keep_with_next = True
            rich(cp, caption, size=9.3, color=GRAY, bold=True)
        tbl = self.doc.add_table(rows=1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for tag in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement("w:" + tag)
            el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "4"); el.set(qn("w:color"), "CDD5DB")
            el.set(qn("w:space"), "0")
            borders.append(el)
        tblPr.append(borders)
        _cell_margins(tbl, top=55, bottom=55, left=80, right=80)
        _fixed_layout(tbl, widths)
        _repeat_header(tbl)
        hdr = tbl.rows[0]
        for i, h in enumerate(headers):
            c = hdr.cells[i]
            c.width = Cm(widths[i])
            shade(c, header_fill)
            _write_cell(c, h, size=header_size, bold=True, color="FFFFFF",
                        align=WD_ALIGN_PARAGRAPH.CENTER)
        for ri, row in enumerate(rows):
            tr = tbl.add_row()
            trPr = tr._tr.get_or_add_trPr()
            cant = OxmlElement("w:cantSplit")
            cant.set(qn("w:val"), "true")
            trPr.append(cant)
            cells = tr.cells
            for ci, val in enumerate(row):
                c = cells[ci]
                c.width = Cm(widths[ci])
                color = None
                bold = first_col_bold and ci == 0
                if ci in status_cols:
                    color = status_color(val)
                    bold = True
                _write_cell(c, val, size=font_size, bold=bold, color=color,
                            align=WD_ALIGN_PARAGRAPH.CENTER if (ci in align_center_cols or ci in status_cols) else WD_ALIGN_PARAGRAPH.LEFT)
                if ci in status_cols and color == RED:
                    shade(c, LIGHT_RED)
                elif ci in status_cols and color == AMBER_TXT:
                    shade(c, AMBER)
                elif ci in status_cols and color == GREEN_TXT:
                    shade(c, LIGHT_TEAL)
                elif zebra and ri % 2 == 1:
                    shade(c, "F9FAFB")
                else:
                    shade(c, "FFFFFF")
        self.spacer(3)
        return tbl

    def figure(self, path, caption, width_cm=15.8, max_h_cm=19.5):
        path = str(path)
        w, h = Image.open(path).size
        wc = width_cm
        if h / w * wc > max_h_cm:
            wc = max_h_cm * w / h
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.space_before = Pt(4)
        par.paragraph_format.space_after = Pt(2)
        par.paragraph_format.keep_with_next = True
        par.add_run().add_picture(path, width=Cm(wc))
        cap = self.doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before = Pt(0)
        cap.paragraph_format.space_after = Pt(10)
        self.fig_no += 1
        rich(cap, caption, size=9, color=GRAY)
        return cap

    def save(self, path):
        self.doc.save(path)
