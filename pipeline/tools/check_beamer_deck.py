#!/usr/bin/env python3
"""版面自動檢查（Beamer 版）：出界、字太小、文字實際高度超出預留空間。

    /home/intern/miniconda3/bin/python tools/check_beamer_deck.py [檔案...]

跟 check_deck.py 的差別
----------------------
check_deck.py 比的是「宣告的方框」。但這份簡報的段落是自己排的 textbox，
宣告高度都開得很寬鬆 —— 真正會出事的是「這段話換行之後比我預留的位置還高，
撞到下面那一段」。所以這裡不看宣告高度，而是照字級與寬度估算換行後的高度，
再拿估出來的方框去比重疊。

估算是粗的（中日韓字元算一個字級寬、ASCII 算 0.55 倍），寧可誤報也不要漏報。
"""
from __future__ import annotations

import math
import sys

from pptx import Presentation
from pptx.enum.text import PP_ALIGN

EMU = 914400
TOL = 0.03          # 英吋
MIN_PT = 6.5


def run_width_pt(text: str, pt: float) -> float:
    return sum(pt * (1.0 if ord(ch) > 0x2E80 else 0.55) for ch in text)


def measure(sh, b):
    """回傳 (估算的墨水方框, 估算高度)。純圖形回傳 None。"""
    if not sh.has_text_frame or not sh.text_frame.text.strip():
        return None
    box_w_pt = max((b[2] - b[0]) * 72 - 6, 12)
    total_h, widest = 0.0, 0.0
    for p in sh.text_frame.paragraphs:
        pt = max([r.font.size.pt for r in p.runs if r.font.size] or [12.0])
        w = sum(run_width_pt(r.text, r.font.size.pt if r.font.size else 12.0)
                for r in p.runs)
        widest = max(widest, min(w, box_w_pt))
        lines = max(1, math.ceil(w / box_w_pt))
        ls = p.line_spacing if isinstance(p.line_spacing, float) else 1.2
        total_h += lines * pt * ls
        total_h += (p.space_after.pt if p.space_after else 0)
        total_h += (p.space_before.pt if p.space_before else 0)
    h_in = total_h / 72
    w_in = widest / 72

    # 水平方向照對齊方式收窄，避免寬方框造成假重疊
    align = sh.text_frame.paragraphs[0].alignment
    slack = max(0.0, (b[2] - b[0]) - w_in)
    if align == PP_ALIGN.CENTER:
        x0, x1 = b[0] + slack / 2, b[2] - slack / 2
    elif align == PP_ALIGN.RIGHT:
        x0, x1 = b[0] + slack, b[2]
    else:
        x0, x1 = b[0], b[2] - slack
    return (x0, b[1], x1, b[1] + max(h_in, b[3] - b[1] if _is_shape(sh) else 0)), h_in


def _is_shape(sh):
    """有填色的方塊 —— 文字被垂直置中在方塊裡，方塊本身就是它的高度。"""
    return sh.shape_type is not None and sh.has_text_frame and not _is_textbox(sh)


def _is_textbox(sh):
    return sh.shape_type == 17  # MSO_SHAPE_TYPE.TEXT_BOX


def label(sh):
    if sh.has_text_frame and sh.text_frame.text.strip():
        return f"「{sh.text_frame.text.strip().splitlines()[0][:20]}」"
    return str(sh.shape_type)


def overlap(a, b):
    return (min(a[2], b[2]) - max(a[0], b[0]) > TOL
            and min(a[3], b[3]) - max(a[1], b[1]) > TOL)


def check(path: str) -> int:
    prs = Presentation(path)
    W, H = prs.slide_width / EMU, prs.slide_height / EMU
    bad = 0
    for i, s in enumerate(prs.slides, 1):
        inked = []
        for sh in s.shapes:
            if None in (sh.left, sh.top, sh.width, sh.height):
                continue
            b = (sh.left / EMU, sh.top / EMU,
                 (sh.left + sh.width) / EMU, (sh.top + sh.height) / EMU)
            if b[0] < -TOL or b[1] < -TOL or b[2] > W + TOL or b[3] > H + TOL:
                print(f"  p{i:>2} 出界　{label(sh)} "
                      f"[{b[0]:.2f},{b[1]:.2f}]→[{b[2]:.2f},{b[3]:.2f}]")
                bad += 1
            for p in sh.text_frame.paragraphs if sh.has_text_frame else []:
                for r in p.runs:
                    if r.font.size and r.font.size.pt < MIN_PT:
                        print(f"  p{i:>2} 字級 {r.font.size.pt}pt 太小 — {r.text[:24]!r}")
                        bad += 1
            m = measure(sh, b)
            if m:
                eb, h_in = m
                if eb[3] > H + TOL:
                    print(f"  p{i:>2} 文字撐出頁面底部　{label(sh)} 到 y={eb[3]:.2f}")
                    bad += 1
                inked.append((sh, eb))
        for j in range(len(inked)):
            for k in range(j + 1, len(inked)):
                (sa, ba), (sb, bb) = inked[j], inked[k]
                if overlap(ba, bb):
                    print(f"  p{i:>2} 重疊　{label(sa)} × {label(sb)}　"
                          f"y {max(ba[1], bb[1]):.2f}–{min(ba[3], bb[3]):.2f}")
                    bad += 1
    print(f"{path}：{len(prs.slides._sldIdLst)} 頁，"
          + (f"{bad} 個疑慮" if bad else "版面無誤"))
    return bad


def main() -> int:
    paths = sys.argv[1:] or [
        "docs/slides/CFDA_TREC_RAG_2026_beamer_zh.pptx",
        "docs/slides/CFDA_TREC_RAG_2026_beamer_en.pptx",
    ]
    return 1 if sum(check(p) for p in paths) else 0


if __name__ == "__main__":
    sys.exit(main())
