#!/usr/bin/env python3
"""版面自動檢查：出界、重疊、字級過小。

    /home/intern/miniconda3/bin/python tools/check_deck.py

用眼睛看 26 張投影片會漏掉，尤其是加了一列表格之後下面的區塊被推擠到重疊。
這支只看幾何，不看內容 —— 它不會判斷「話講得對不對」，只會抓「東西疊在一起」。
"""
from __future__ import annotations

import sys

from pptx import Presentation
from pptx.enum.text import PP_ALIGN

DECK = "docs/slides/CFDA_TREC_RAG_2026.pptx"
EMU = 914400
TOL = 0.02          # 英吋；小於這個距離的重疊當成貼齊，不算錯
MIN_PT = 6.5        # 架構圖的註記字本來就小；小於這個才是真的看不到


def box(sh):
    if None in (sh.left, sh.top, sh.width, sh.height):
        return None
    return (sh.left / EMU, sh.top / EMU,
            (sh.left + sh.width) / EMU, (sh.top + sh.height) / EMU)


def has_ink(sh):
    """有沒有文字。純色塊、線條、箭頭不算 —— 它們本來就會被壓在別的東西下面。"""
    return sh.has_text_frame and sh.text_frame.text.strip() != ""


def ink_box(sh, b):
    """把方框縮到文字實際佔的寬度。

    圖上的標籤方框都開得比字寬，直接拿方框比對會噴一堆假警報。
    寬度用字級估：中日韓字元約一個字級寬，ASCII 約 0.55 倍。
    """
    if sh.has_table or not sh.has_text_frame:
        return b
    box_pt = (b[2] - b[0]) * 72
    widest, align = 0.0, None
    for p in sh.text_frame.paragraphs:
        w = 0.0
        for r in p.runs:
            pt = r.font.size.pt if r.font.size else 12.0
            for ch in r.text:
                w += pt * (1.0 if ord(ch) > 0x2E80 else 0.55)
        if w > widest:
            widest, align = w, p.alignment
    if widest == 0 or widest >= box_pt:
        return b
    w_in = widest / 72
    slack = (b[2] - b[0]) - w_in
    if align == PP_ALIGN.CENTER:
        return (b[0] + slack / 2, b[1], b[2] - slack / 2, b[3])
    if align == PP_ALIGN.RIGHT:
        return (b[0] + slack, b[1], b[2], b[3])
    return (b[0], b[1], b[0] + w_in, b[3])


def overlap(a, b):
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return dx > TOL and dy > TOL


def main() -> int:
    prs = Presentation(DECK)
    W, H = prs.slide_width / EMU, prs.slide_height / EMU
    bad = 0

    for i, s in enumerate(prs.slides, 1):
        items = []
        for sh in s.shapes:
            b = box(sh)
            if b is None:
                continue
            if sh.has_table:
                # 表格的 height 是宣告值，實際會被內容撐高；用列高總和重算
                th = sum(r.height for r in sh.table.rows) / EMU
                b = (b[0], b[1], b[2], b[1] + th)
            items.append((sh, b))

            if b[0] < -TOL or b[1] < -TOL or b[2] > W + TOL or b[3] > H + TOL:
                print(f"投影片 {i:>2}：出界 {label(sh)} "
                      f"[{b[0]:.2f},{b[1]:.2f}]→[{b[2]:.2f},{b[3]:.2f}]")
                bad += 1

            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size and r.font.size.pt < MIN_PT:
                            print(f"投影片 {i:>2}：字級 {r.font.size.pt}pt 太小 "
                                  f"— {r.text[:30]!r}")
                            bad += 1

        inked = [(sh, ink_box(sh, b)) for sh, b in items
                 if has_ink(sh) or sh.has_table]
        for j in range(len(inked)):
            for k in range(j + 1, len(inked)):
                (sa, ba), (sb, bb) = inked[j], inked[k]
                if overlap(ba, bb):
                    print(f"投影片 {i:>2}：重疊 {label(sa)} × {label(sb)} "
                          f"y {max(ba[1], bb[1]):.2f}–{min(ba[3], bb[3]):.2f}")
                    bad += 1

    print(f"\n{len(prs.slides._sldIdLst)} 張投影片，{bad} 個問題"
          if bad else f"\n{len(prs.slides._sldIdLst)} 張投影片，版面無誤")
    return 1 if bad else 0


def label(sh):
    if sh.has_table:
        return f"表格({sh.table.cell(0, 0).text[:8]})"
    if sh.has_text_frame and sh.text_frame.text.strip():
        return f"「{sh.text_frame.text.strip().splitlines()[0][:18]}」"
    return str(sh.shape_type)


if __name__ == "__main__":
    sys.exit(main())
