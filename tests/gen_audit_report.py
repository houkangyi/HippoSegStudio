# -*- coding: utf-8 -*-
"""Generate the thesis technical audit report DOCX (read-only audit of the app)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import rpt_a
import rpt_b
from rpt_lib import Report

OUT = Path(r"D:\Grade two master\hipseg-system\海马体分割与形态量化分析系统第五章技术核查报告.docx")


def main():
    r = Report(
        header_text="海马体分割与形态量化分析系统 · 第五章技术核查报告（HippoSeg Studio v1.2.0）",
        footer_text="首都师范大学硕士学位论文支撑材料",
    )
    rpt_a.cover(r)
    rpt_a.front_matter(r)
    rpt_a.section1(r)
    rpt_a.section2(r)
    rpt_a.section2_3(r)
    rpt_a.section3(r)
    rpt_b.section4(r)
    rpt_b.section5(r)
    rpt_b.section6(r)
    rpt_b.section7(r)
    rpt_b.section8(r)
    rpt_b.appendices(r)
    r.save(str(OUT))
    doc = r.doc
    print("saved:", OUT)
    print("size MB:", round(OUT.stat().st_size / 1024 / 1024, 2))
    print("paragraphs:", len(doc.paragraphs), "tables:", len(doc.tables),
          "inline_shapes:", len(doc.inline_shapes))


if __name__ == "__main__":
    main()
