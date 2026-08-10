#!/usr/bin/env python3
"""把講稿輸出成 Word。

    /home/intern/miniconda3/bin/python tools/notes_to_docx.py

內容來源是 tools/deck_notes.py（跟 pptx 備忘稿、SPEAKER_NOTES.md 同一份），
頁碼與標題則是從產好的 pptx 讀回來 —— 這樣講稿的頁次不會跟簡報對不上。
所以要先跑過 build_deck.py。

排版是給「拿在手上照著唸」用的：字大、行距寬、每頁一段、換頁分隔，
不是給人在螢幕上讀的。
"""
from __future__ import annotations

import os
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Inches
from pptx import Presentation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from deck_notes import NOTES, QA, TIMING, TRIM_FIRST  # noqa: E402

DECK = "docs/slides/CFDA_TREC_RAG_2026.pptx"
OUT = "docs/slides/講稿_TREC_RAG_2026.docx"

EA = "Microsoft JhengHei"          # Word 的中文要另外指定 eastAsia，否則會挑到細明體
INK = RGBColor(0x1A, 0x1D, 0x21)
SOFT = RGBColor(0x4E, 0x55, 0x5D)
FAINT = RGBColor(0x85, 0x8E, 0x97)
HL = RGBColor(0xB0, 0x34, 0x2C)


def cjk(run):
    run._element.rPr.rFonts.set(qn("w:eastAsia"), EA)


def para(doc, text, *, size=12, bold=False, color=SOFT, space_after=6,
         space_before=0, line=1.5, indent=0.0, align=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.line_spacing = line
    if indent:
        p.paragraph_format.left_indent = Inches(indent)
    if align:
        p.alignment = align
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    r.font.name = "Calibri"
    cjk(r)
    return p


def slide_meta(deck):
    """從 pptx 讀回每一頁的標題、頁尾段名，以及標題下那句放大的結論。"""
    prs = Presentation(deck)
    E, out = 914400, {}
    for i, s in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text for sh in s.shapes
                 if sh.has_text_frame and sh.text_frame.text.strip()]
        title = texts[0].splitlines()[0] if texts else ""
        section = next((sh.text_frame.text for sh in s.shapes
                        if sh.has_text_frame and sh.top
                        and abs(sh.top / E - 6.95) < 0.02 and sh.left / E < 1.0), "")
        key = next((sh.text_frame.text for sh in s.shapes
                    if sh.has_text_frame and sh.top
                    and abs(sh.top / E - 1.42) < 0.02), "")
        out[i] = (title, section, key)
    return out, len(prs.slides._sldIdLst)


def main() -> int:
    meta, total_slides = slide_meta(DECK)
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), EA)

    mins = sum(TIMING.values())
    short = mins - sum(TIMING.get(n, 0) for n in TRIM_FIRST)

    para(doc, "講稿", size=26, bold=True, color=INK, space_after=2, line=1.2)
    para(doc, "TREC RAG 2026　·　CFDA 整合 pipeline", size=13, color=FAINT, space_after=14)
    para(doc, f"主線 {len(TIMING)} 頁，口頭約 {mins:.0f} 分鐘。"
              f"時間不夠就整頁略過標 ✂ 的 {len(TRIM_FIRST)} 頁，剩 {short:.0f} 分鐘。"
              f"附錄 {total_slides - len(TIMING)} 頁不主動翻，被問到再跳過去。",
         size=12, space_after=4)
    para(doc, "每一條都是可以直接唸出來的句子。紅色那句是投影片上放大的結論 —— "
              "講完它就可以翻頁。最後一節是問答準備。", size=12, space_after=4)
    para(doc, "本檔由 tools/notes_to_docx.py 產生，改講稿改 tools/deck_notes.py 再重跑；"
              "直接改這個 Word 檔會被下次重產蓋掉。", size=10.5, color=FAINT, space_after=0)

    last_section = None
    for i in range(1, total_slides + 1):
        title, section, key = meta[i]
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

        if section and section != last_section:
            para(doc, section, size=11, bold=True, color=HL, space_after=10)
            last_section = section

        m = TIMING.get(i)
        para(doc, f"{i}　{title}", size=19, bold=True, color=INK, space_after=3, line=1.2)
        tag = (f"{m:g} 分鐘" + ("　·　✂ 時間不夠可整頁略過" if i in TRIM_FIRST else "")
               if m else "附錄 · 不主動講")
        para(doc, tag, size=10.5, color=FAINT, space_after=12)

        if key and m:
            para(doc, key, size=13, bold=True, color=HL, space_after=12, indent=0.25)

        for line in NOTES.get(i, ["（尚未撰寫）"]):
            para(doc, line, size=12.5, space_after=10, line=1.6)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    para(doc, "問答準備", size=22, bold=True, color=INK, space_after=4, line=1.2)
    para(doc, "這幾題已經被問過、或一定會被問。答案都壓在 30 秒內。",
         size=11.5, color=FAINT, space_after=14)
    for n, (q, a) in enumerate(QA, 1):
        para(doc, f"Q{n}　{q}", size=13, bold=True, color=INK, space_after=6, line=1.4)
        para(doc, a, size=12.5, space_after=16, line=1.6, indent=0.25)

    doc.save(OUT)
    pages = total_slides + 2
    print(f"寫出 {OUT}｜{total_slides} 頁講稿 ＋ {len(QA)} 題問答，約 {pages} 個分頁")
    return 0


if __name__ == "__main__":
    sys.exit(main())
