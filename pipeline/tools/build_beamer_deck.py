#!/usr/bin/env python3
"""LaTeX Beamer（metropolis 主題）風格的 TREC RAG 2026 簡報，中英各一份。

    /home/intern/miniconda3/bin/python tools/build_beamer_deck.py

跟 build_deck.py 的差別
----------------------
build_deck.py 是「逐版一頁」的完整版；這一份是口頭報告用的濃縮版：
主線只講五個 insight，逐版細節整批放附錄，被問到再翻。

為什麼像 Beamer
--------------
metropolis 的辨識特徵有四個，這裡都照做：深色標題頁與章節頁、frametitle 下方
一條 progress bar、表格用 booktabs（只有三條橫線、沒有直線也沒有底色）、
右下角 `頁碼/總頁數`。配色直接用 metropolis 的 mDarkTeal 與 mLightBrown。

字體
----
metropolis 原生用 Fira Sans。一般 PowerPoint 沒裝，所以退一步用 Segoe UI
（同樣是人文主義無襯線，形狀最接近）。要換改 LATIN 這個常數就好。
"""
from __future__ import annotations

import math
import sys

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn

OUT = "docs/slides/CFDA_TREC_RAG_2026_beamer_{lang}.pptx"

# ── metropolis 調色盤 ────────────────────────────────────────────────
DARK   = RGBColor(0x23, 0x37, 0x3B)   # mDarkTeal —— 標題頁底色、內文顏色
ACCENT = RGBColor(0xEB, 0x81, 0x1B)   # mLightBrown —— 強調、progress bar
GREEN  = RGBColor(0x14, 0xB0, 0x3D)   # mLightGreen —— 正向結果
MUTED  = RGBColor(0x7D, 0x8A, 0x8E)
RULE   = RGBColor(0xD5, 0xDA, 0xDB)
BLOCK  = RGBColor(0xEF, 0xF1, 0xF1)   # block=fill 的底色
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
PAPER  = RGBColor(0xFA, 0xFA, 0xFA)

# 架構圖的角色配色 —— 保持平面（metropolis 不用陰影、不用圓角）
ROLE = {
    "ret": (RGBColor(0xE3, 0xED, 0xEE), RGBColor(0x7F, 0xA3, 0xA8)),  # 檢索側
    "mdl": (RGBColor(0xFB, 0xEA, 0xD7), ACCENT),                      # 模型側
    "prc": (WHITE,                      RULE),                        # 確定性處理
    "io":  (DARK,                       DARK),                        # 輸入 / 輸出
}

LATIN, EA = "Segoe UI", "Microsoft JhengHei"
MONO_LATIN, MONO_EA = "Consolas", "Microsoft JhengHei"

W, H = Inches(13.333), Inches(7.5)
MX = Inches(0.78)                 # 左右邊界
CW = W - 2 * MX                   # 內容寬度
BODY = Inches(1.62)               # 內文起點
FOOT = Inches(7.02)

LANG = "zh"
MAIN_FRAMES = 0                   # 主線頁數，progress bar 的分母
BODY_PT, BODY_LINE = 12.0, 1.42   # 內文字級／行距，build() 依語言設定
FRAMES: list = []                 # (bar_shape, number_tf) —— 總頁數要等全部畫完才知道


def L(zh: str, en: str) -> str:
    return zh if LANG == "zh" else en


# ══════════════════════════════════════════════════════════════════════
#  基本繪圖
# ══════════════════════════════════════════════════════════════════════
def _typeface(run, latin, ea):
    """python-pptx 只設 latin，中文要另外塞 <a:ea>，否則 PowerPoint 用預設字體。"""
    rPr = run._r.get_or_add_rPr()
    for tag, face in (("a:latin", latin), ("a:ea", ea), ("a:cs", latin)):
        for old in rPr.findall(qn(tag)):
            rPr.remove(old)
        rPr.append(rPr.makeelement(qn(tag), {"typeface": face}))


def tb(slide, x, y, w, h, *, anchor=MSO_ANCHOR.TOP, wrap=True):
    x, y, w, h = (Emu(int(v)) for v in (x, y, w, h))
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return tf


def para(tf, text, *, size=12, color=DARK, bold=False, mono=False, first=False,
         space_before=0, space_after=3, align=PP_ALIGN.LEFT, line=1.35):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    _typeface(r, MONO_LATIN if mono else LATIN, MONO_EA if mono else EA)
    return p


def rich(tf, parts, *, size=12, first=False, space_before=0, space_after=3,
         line=1.35, align=PP_ALIGN.LEFT):
    """parts = [(文字, {size/color/bold/mono}), ...] —— 同一段裡混排強調。"""
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line
    for text, sty in parts:
        r = p.add_run()
        r.text = text
        r.font.size = Pt(sty.get("size", size))
        r.font.bold = sty.get("bold", False)
        r.font.color.rgb = sty.get("color", DARK)
        _typeface(r, MONO_LATIN if sty.get("mono") else LATIN,
                  MONO_EA if sty.get("mono") else EA)
    return p


def rect(slide, x, y, w, h, fill=None, line=None, lw=0.75):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(int(x)), Emu(int(y)),
                                Emu(int(w)), Emu(int(h)))
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(lw)
    sh.shadow.inherit = False
    return sh


def arrow(slide, x1, y1, x2, y2, *, color=MUTED, dash=False, head=True, pt=1.0):
    x1, y1, x2, y2 = (Emu(int(v)) for v in (x1, y1, x2, y2))
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    c.line.color.rgb = color
    c.line.width = Pt(pt)
    ln = c.line._get_or_add_ln()
    if head:
        for old in ln.findall(qn("a:tailEnd")):
            ln.remove(old)
        ln.append(ln.makeelement(qn("a:tailEnd"),
                                 {"type": "triangle", "w": "sm", "len": "sm"}))
    if dash:
        for old in ln.findall(qn("a:prstDash")):
            ln.remove(old)
        ln.append(ln.makeelement(qn("a:prstDash"), {"val": "dash"}))
    return c


# ══════════════════════════════════════════════════════════════════════
#  Beamer 版面元件
# ══════════════════════════════════════════════════════════════════════
def title_page(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rect(s, 0, 0, W, H, fill=DARK)
    tf = tb(s, MX, Inches(1.70), CW, Inches(0.3))
    para(tf, "TREC 2026 Retrieval-Augmented Generation Track", size=11.5,
         color=RGBColor(0x9A, 0xB0, 0xB4), first=True, space_after=0, mono=True)
    tf = tb(s, MX, Inches(2.20), Inches(11.2), Inches(1.1))
    para(tf, L("從 V0 到提交檔", "From V0 to the Submission"),
         size=40, color=WHITE, first=True, space_after=0, line=1.05)
    rect(s, MX, Inches(3.42), Inches(2.3), Pt(2.6), fill=ACCENT)   # title separator
    tf = tb(s, MX, Inches(3.72), Inches(11.2), Inches(0.5))
    para(tf, L("開發歷程、每一步的理由，與最終選版",
               "What we changed, why we changed it, and which version we ship"),
         size=18, color=RGBColor(0xC6, 0xD3, 0xD5), first=True, space_after=0)
    tf = tb(s, MX, Inches(5.55), Inches(11.2), Inches(1.0))
    para(tf, L("CFDA Lab　·　整合 pipeline", "CFDA Lab　·　Integrated Pipeline"),
         size=13.5, color=WHITE, first=True, space_after=4)
    para(tf, L("提交截止 2026-08-08　·　全篇數字為 dev22 快照 2026-08-06，非正式成績",
               "Due 2026-08-08　·　All numbers are the dev22 snapshot of 2026-08-06, not official scores"),
         size=11, color=RGBColor(0x9A, 0xB0, 0xB4), space_after=0)
    return s


def section_page(prs, num, title, sub=""):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rect(s, 0, 0, W, H, fill=DARK)
    tf = tb(s, MX, Inches(2.95), CW, Inches(0.3))
    para(tf, num, size=13, color=ACCENT, first=True, space_after=0, mono=True)
    tf = tb(s, MX, Inches(3.32), CW, Inches(0.7))
    para(tf, title, size=32, color=WHITE, first=True, space_after=0, line=1.1)
    rect(s, MX, Inches(4.18), Inches(2.3), Pt(2.6), fill=ACCENT)
    if sub:
        tf = tb(s, MX, Inches(4.45), Inches(10.5), Inches(0.5))
        para(tf, sub, size=14, color=RGBColor(0xC6, 0xD3, 0xD5), first=True, space_after=0)
    return s


def frame(prs, title, sub="", foot=""):
    """一般內頁：frametitle ＋ progress bar ＋ 頁尾。"""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rect(s, 0, 0, W, H, fill=PAPER)
    tf = tb(s, MX, Inches(0.46), CW, Inches(0.46))
    para(tf, title, size=23, color=DARK, first=True, space_after=0, line=1.1)
    if sub:
        tf = tb(s, MX, Inches(0.94), CW, Inches(0.3))
        para(tf, sub, size=12, color=MUTED, first=True, space_after=0)
    # progress bar：底線滿版，前段依進度上色 —— metropolis 的 progressbar=frametitle
    bar_y = Inches(1.32)
    rect(s, 0, bar_y, W, Pt(1.6), fill=RULE)
    bar = rect(s, 0, bar_y, Inches(1), Pt(1.6), fill=ACCENT)
    if foot:
        tf = tb(s, MX, FOOT, Inches(7), Inches(0.24))
        para(tf, foot, size=9, color=MUTED, first=True, space_after=0)
    num = tb(s, Inches(10.9), FOOT, Inches(1.66), Inches(0.24))
    FRAMES.append((bar, num))
    return s


def finalize(prs):
    """總頁數要等全部畫完才知道，progress bar 與頁碼最後補。"""
    n = len(prs.slides._sldIdLst)
    denom = MAIN_FRAMES or len(FRAMES)
    for i, (bar, num) in enumerate(FRAMES, 1):
        bar.width = Emu(int(W * min(i, denom) / denom))
        para(num, f"{i} / {n}", size=9, color=MUTED, first=True, space_after=0,
             align=PP_ALIGN.RIGHT, mono=True)


def takeaway(s, text, y=BODY):
    """metropolis 的 alertblock：淺灰底 ＋ 左側一條 accent。"""
    h = Inches(0.52)
    rect(s, MX, y, CW, h, fill=BLOCK)
    rect(s, MX, y, Pt(3.2), h, fill=ACCENT)
    tf = tb(s, MX + Inches(0.20), y, CW - Inches(0.30), h, anchor=MSO_ANCHOR.MIDDLE)
    para(tf, text, size=16.5, color=DARK, bold=True, first=True, space_after=0, line=1.15)
    return y + h


def text_h(parts, w, *, size=12, line=1.35):
    """估算一段混排文字換行後佔的高度。

    中英兩份用同一份版面，而同一句話英文常常比中文多一整行 —— 所以段落之間的
    間距不能寫死，要照實際換行結果堆疊。估法是粗的：中日韓字元算一個字級寬、
    ASCII 算 0.55 倍，寧可高估。
    """
    box_pt = max(w / 914400 * 72 - 4, 12)
    total = sum(sum(sty.get("size", size) * (1.0 if ord(c) > 0x2E80 else 0.55)
                    for c in text)
                for text, sty in parts)
    tallest = max([sty.get("size", size) for _, sty in parts] or [size])
    return Inches(max(1, math.ceil(total / box_pt)) * tallest * line / 72)


def label_block(s, x, y, w, label, parts, *, size=None, line=None,
                gap=Inches(0.24), pad=Inches(0.20)):
    """左邊一個小標籤，下面一段話 —— 取代條列，讓內容讀起來是句子。

    回傳下一段可以開始的 y。
    """
    size = BODY_PT if size is None else size
    line = BODY_LINE if line is None else line
    tf = tb(s, x, y, w, Inches(0.2))
    para(tf, label, size=9.5, color=ACCENT, first=True, space_after=0, mono=True)
    h = text_h(parts, w, size=size, line=line)
    tf = tb(s, x, y + gap, w, h)
    rich(tf, parts, size=size, first=True, space_after=0, line=line)
    return y + gap + h + pad


def booktabs(s, x, y, w, rows, *, col_w, size=11, num_cols=(), hi=(), row_h=0.34,
             header=True, head_size=None):
    """booktabs 表：只有 toprule / midrule / bottomrule，沒有直線、沒有底色。

    用 textbox 自己排而不是 add_table —— pptx 的表格預設樣式帶框線與隔行底色，
    要拆掉的地方比自己畫還多。
    """
    total = sum(col_w)
    xs, cx = [], x
    for cwi in col_w:
        xs.append((cx, w * cwi / total))
        cx += w * cwi / total

    cy = y
    rect(s, x, cy, w, Pt(1.5), fill=DARK)                        # toprule
    cy += Inches(0.10)
    for ri, row in enumerate(rows):
        is_head = header and ri == 0
        is_hi = (not is_head) and ((ri - (1 if header else 0)) in hi)
        for ci, val in enumerate(row):
            cxx, cww = xs[ci]
            tf = tb(s, cxx, cy, cww - Inches(0.10), Inches(row_h),
                    anchor=MSO_ANCHOR.MIDDLE)
            is_num = ci in num_cols
            para(tf, str(val),
                 size=(head_size or size - 0.5) if is_head else size,
                 color=MUTED if is_head else (ACCENT if is_hi else DARK),
                 bold=is_hi, mono=is_num and not is_head, first=True, space_after=0,
                 align=PP_ALIGN.RIGHT if is_num else PP_ALIGN.LEFT, line=1.15)
        cy += Inches(row_h)
        if is_head:
            rect(s, x, cy, w, Pt(0.8), fill=RULE)                # midrule
            cy += Inches(0.08)
    rect(s, x, cy, w, Pt(1.5), fill=DARK)                        # bottomrule
    return cy + Inches(0.06)


def strip(s, x, y, stages, hi, caption=""):
    """簡化流程列 —— 一格一個步驟，這一版新加的那格上色。

    給沒做過檢索的人看的，所以格子裡是白話動作，不是元件名稱。
    """
    n = len(stages)
    bw, gap = Inches(1.36), Inches(0.16)
    bh = Inches(0.60)
    if caption:
        ch = text_h([(caption, {})], CW, size=9.5, line=1.25)
        tf = tb(s, x, y, CW, ch)
        para(tf, caption, size=9.5, color=MUTED, first=True, space_after=0, line=1.25)
        y = y + ch + Inches(0.08)
    for i, (num, text) in enumerate(stages, 1):
        bx = x + (i - 1) * (bw + gap)
        on = i in hi
        sh = rect(s, bx, y, bw, bh,
                  fill=RGBColor(0xFD, 0xF0, 0xE3) if on else WHITE,
                  line=ACCENT if on else RULE, lw=1.75 if on else 0.75)
        tf = sh.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.04)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(tf, num, size=8, color=ACCENT if on else MUTED, first=True,
             space_after=0, align=PP_ALIGN.CENTER, mono=True)
        para(tf, text, size=9.5, color=DARK if on else MUTED, bold=on,
             space_after=0, align=PP_ALIGN.CENTER, line=1.08)
        if i < n:
            arrow(s, bx + bw, y + bh / 2, bx + bw + gap, y + bh / 2, color=RULE)
    return y + bh


def node(s, x, y, w, h, label, sub="", role="prc", *, size=10, sub_size=7.5, hi=False):
    fill, line = ROLE[role]
    sh = rect(s, x, y, w, h, fill=fill, line=ACCENT if hi else line, lw=1.75 if hi else 0.75)
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    fg = WHITE if role == "io" else DARK
    para(tf, label, size=size, color=fg, first=True, space_after=0,
         align=PP_ALIGN.CENTER, line=1.1)
    if sub:
        para(tf, sub, size=sub_size, color=RGBColor(0xC6, 0xD3, 0xD5) if role == "io" else MUTED,
             space_after=0, align=PP_ALIGN.CENTER, line=1.05)
    return sh


def tag(s, x, y, w, text, *, size=8, color=MUTED, mono=True, align=PP_ALIGN.LEFT):
    tf = tb(s, x, y, w, Inches(0.2))
    para(tf, text, size=size, color=color, first=True, space_after=0, mono=mono, align=align)


def star_notes(s, y, items, w=CW, size=10):
    """頁底的「★ 反直覺之處」——每一條都是講的時候會被追問的點。"""
    tf = tb(s, MX, y, w, Inches(0.9))
    for i, parts in enumerate(items):
        rich(tf, [("★ ", {"bold": True, "color": ACCENT})] + parts,
             size=size, first=(i == 0), space_after=4, line=1.3)


# ══════════════════════════════════════════════════════════════════════
#  流程列的步驟名稱
# ══════════════════════════════════════════════════════════════════════
def r_stages():
    return [("1", L("用原題目查", "Query as-is")),
            ("2", L("模型改寫後再查", "LLM-rewritten query")),
            ("3", L("追問後再查", "Follow-up queries")),
            ("4", L("合併成一個池", "Fuse into one pool")),
            ("5", L("前 100 名重排", "Rerank top-100")),
            ("6", L("另建一池補後段", "Second pool for the tail")),
            ("7", L("整池重排", "Rerank the whole pool")),
            ("8", L("決定交幾篇", "Choose k per topic"))]


def rag_stages():
    return [("1", L("查一次", "Retrieve once")),
            ("2", L("重排、讀 12 篇", "Rerank, read 12")),
            ("3", L("證據夠不夠", "Enough evidence?")),
            ("4", L("追問後再讀", "Follow up, read more")),
            ("5", L("寫答案", "Write the answer")),
            ("6", L("逐句驗證", "Verify each sentence")),
            ("7", L("修剪", "Trim")),
            ("8", L("引用重排與輸出", "Reorder citations & emit"))]


# ══════════════════════════════════════════════════════════════════════
#  投影片
# ══════════════════════════════════════════════════════════════════════
def slide_tasks(prs):
    s = frame(prs, L("兩份獨立的提交", "Two independent submissions"),
              L("2026 取消了 AG 單獨任務，只剩這兩個", "AG was dropped in 2026; these two remain"),
              L("任務定義", "The two tasks"))
    y = takeaway(s, L("同一個版本在兩個任務上的表現沒有相關性 —— 兩邊必須分開挑",
                      "A version that wins one task does not win the other — pick separately"))
    y += Inches(0.30)
    y = booktabs(s, MX, y, CW,
                 [[L("任務", "Task"), L("要交什麼", "What we submit"),
                   L("主要指標", "Primary metrics"), L("誰來評分", "Scored by")],
                  [L("R（檢索）", "R (retrieval)"),
                   L("一份排行榜，每題交幾篇可以不一樣", "A ranked list; the length may differ per topic"),
                   "nDCG@10 · Recall", L("離線程式，免費", "Offline script, free")],
                  [L("RAG（生成）", "RAG (generation)"),
                   L("一段答案，每一句都要標明引用來源", "A written answer; every sentence must cite its source"),
                   L("涵蓋度 · 引用支持率", "Coverage · Citation support"),
                   L("判官模型，要花錢", "A judge model, costs money")]],
                 col_w=[2.1, 5.4, 2.6, 2.6], size=12.5, row_h=0.42)
    y += Inches(0.34)
    tf = tb(s, MX, y, CW, Inches(1.0))
    rich(tf, [(L("最能說明「必須分開挑」的例子：",
                 "The cleanest example of why they must be picked separately: "), {"bold": True}),
              (L("我們 R 任務的第一名，在 RAG 任務上排第 43。",
                 "our best R version ranks 43rd on the RAG task."), {"color": MUTED})],
         size=13, first=True, space_after=10)
    rich(tf, [(L("官方對 RAG 的評分是兩套並行：一套把答案拆成「該講到的重點」逐項打勾，"
                 "另一套讓不同隊伍的答案兩兩對打。而規則裡明文寫著 —— ",
                 "The official RAG scoring runs two schemes in parallel: one checks the answer against a "
                 "list of nuggets it should contain, the other pits systems against each other pairwise. "
                 "And the rules state plainly — "), {"color": MUTED}),
              ("Answer claims must be supported by cited references", {"mono": True, "bold": True}),
              (L("。所以「寫得好」不夠，每一句都要有引用來源支持。",
                 ". Writing well is not enough; every sentence needs a source behind it."),
               {"color": MUTED})],
         size=13, space_after=0)


def slide_measure(prs):
    s = frame(prs, L("附錄 M · 什麼樣的差異才算改進", "Appendix M · what counts as an improvement"),
              L("兩條噪音底線，低於它的差異一律不採信",
                "Two noise floors — anything below them is not a result"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("小於 0.0224（R）或 0.019（RAG）的差異，一律不算改進",
                      "Differences below 0.0224 (R) or 0.019 (RAG) do not count"))
    y += Inches(0.32)

    half = Inches(5.86)
    right = MX + half + Inches(0.38)

    tf = tb(s, MX, y, half, Inches(0.28))
    para(tf, L("兩條噪音底線", "Two noise floors"),
         size=13.5, color=DARK, bold=True, first=True, space_after=0)
    yb = booktabs(s, MX, y + Inches(0.36), half,
                  [[L("哪一種噪音", "Source of noise"), L("大小", "Size"), L("做法", "How")],
                   [L("重跑噪音（R）", "Rerun noise (R)"), "0.0224",
                    L("同一版、同設定，重跑一次", "Same version, same config, run again")],
                   [L("判官噪音（RAG）", "Judge noise (RAG)"), "0.019",
                    L("同一份答案送判官三次", "Same answer sent to the judge three times")]],
                  col_w=[2.6, 1.3, 3.6], size=11.5, num_cols=(1,), row_h=0.40)
    tf = tb(s, MX, yb + Inches(0.26), half, Inches(1.4))
    rich(tf, [(L("R 任務我們一共跑了 28 個版本，最好與最差只差 0.0323 —— ",
                 "We ran 28 versions on the R task; best minus worst is 0.0323 — "), {"color": MUTED}),
              (L("僅噪音的 1.4 倍", "just 1.4× the noise"), {"bold": True}),
              (L("。第 1 名到第 10 名差 0.0113，第 10 名到最後一名差 0.0210，兩個都在噪音以內。"
                 "換句話說，中間那二十幾版統計上分不出高下。",
                 ". 1st to 10th differ by 0.0113, 10th to last by 0.0210 — both inside the noise. "
                 "The twenty-odd versions in the middle are statistically indistinguishable."),
               {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)

    tf = tb(s, right, y, half, Inches(0.28))
    para(tf, L("「算不算相關」的判定門檻", "Where “relevant” starts"),
         size=13.5, color=DARK, bold=True, first=True, space_after=0)
    tf = tb(s, right, y + Inches(0.36), half, Inches(0.4))
    para(tf, L("判官給 0–3 分，「算不算相關」從哪一級起跳是自己選的：",
               "The judge scores 0–3; where “relevant” starts is our choice:"),
         size=11.5, color=MUTED, first=True, space_after=0)
    yb = booktabs(s, right, y + Inches(0.72), half,
                  [[L("門檻", "Threshold"), L("意思", "Meaning"), "nDCG@10"],
                   ["rel ≥ 1", L("有提到就算", "Merely mentions it"), "0.7563"],
                   ["rel ≥ 2", L("有回答到才算", "Actually answers it"), "0.7414"]],
                  col_w=[1.6, 3.6, 1.7], size=11.5, num_cols=(2,), hi=(1,), row_h=0.36)
    tf = tb(s, right, yb + Inches(0.26), half, Inches(1.2))
    rich(tf, [(L("這裡出過錯：nDCG 的門檻一度寫死成「有提到就算」，而同一張表的 Recall 用的是"
                 "「有回答到才算」—— ",
                 "This bit us once: nDCG was hard-coded to “mentions it” while Recall in the same table "
                 "used “answers it” — "), {"color": MUTED}),
              (L("一張表兩把尺", "two different rulers in one table"), {"bold": True}),
              (L("。修掉之後門檻改成必填，漏傳會直接報錯。全篇一律用 rel ≥ 2。",
                 ". It is now a required argument that raises if omitted. Everything here uses rel ≥ 2."),
               {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)


# ── R ────────────────────────────────────────────────────────────────
def sec_r(prs):
    section_page(prs, "1", L("R 任務 —— 排一份文件清單", "Task R — ranking a list of documents"),
                 L("五個版本，兩個真正有意義的轉折", "Five versions, two turning points that mattered"))


def slide_r_roadmap(prs):
    s = frame(prs, L("R 的版本演進", "How the R pipeline evolved"),
              L("五個版本，其中兩個真的改變了結果",
                "Five versions; two of them actually changed the outcome"),
              L("R 任務", "Task R"))
    y = takeaway(s, L("前四版都在改怎麼找，最後一版改的是交出去多少，而只有後者有效果",
                      "Four versions changed how we search; the last changed how much we submit, and only the last one worked"))
    y += Inches(0.42)

    steps = [(L("起點", "V0"), L("原題目直接查\n撈回來就交", "Query as-is\nsubmit what comes back")),
             (L("第 1 版", "V1"), L("模型改寫查詢\n前 100 名重排", "LLM rewrites the query\nrerank top-100")),
             (L("第 2 版", "V2"), L("檢索沒改\n只換生成端", "retrieval untouched\ngeneration only")),
             (L("第 3 版", "V3"), L("另建一池補後段\n前 200 名凍結", "Second pool for the tail\nfreeze top-200")),
             (L("現在這版", "Current"), L("整池重排\n放開交的篇數", "Rerank the whole pool\nunlock how many we submit"))]
    bw, gap = Inches(2.20), Inches(0.32)
    cx = MX
    for i, (name, what) in enumerate(steps):
        last = i == len(steps) - 1
        sh = rect(s, cx, y, bw, Inches(1.05),
                  fill=RGBColor(0xFD, 0xF0, 0xE3) if last else WHITE,
                  line=ACCENT if last else RULE, lw=1.75 if last else 0.75)
        tf = sh.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.08)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(tf, name, size=13, color=DARK, bold=True, first=True, space_after=3,
             align=PP_ALIGN.CENTER)
        para(tf, what, size=9.5, color=MUTED, space_after=0, align=PP_ALIGN.CENTER, line=1.15)
        if i < len(steps) - 1:
            arrow(s, cx + bw, y + Inches(0.52), cx + bw + gap, y + Inches(0.52), color=RULE)
        cx += bw + gap

    marks = [(MX + Inches(1.10), L("發現一", "Finding 1")),
             (MX + 4 * (bw + gap) + Inches(1.10), L("發現二", "Finding 2"))]
    for mx_, text in marks:
        arrow(s, mx_, y + Inches(1.05), mx_, y + Inches(1.30), color=ACCENT, head=False)
        tag(s, mx_ - Inches(0.6), y + Inches(1.32), Inches(1.2), text,
            size=9.5, color=ACCENT, align=PP_ALIGN.CENTER)

    tf = tb(s, MX, y + Inches(1.85), CW, Inches(1.4))
    rich(tf, [(L("前四版換過查詢寫法、撈深了五倍、多建了一個池子，",
                 "The first four versions rewrote the query, went five times deeper, and built a second pool. "), {"color": MUTED}),
              (L("而前 10 名的品質從第 2 版之後就沒再動過", "Top-10 quality has not moved since V2"), {"bold": True}),
              (L("：彼此差不到 0.002，而同一版重跑兩次本來就會差 0.0224。",
                 " — they differ by less than 0.002, while rerunning the same version twice already differs by 0.0224."),
               {"color": MUTED})],
         size=13, first=True, space_after=10)
    rich(tf, [(L("最後一版一行檢索程式都沒改，交出去的召回卻變成 4.2 倍。",
                 "The last version did not touch a single line of retrieval code, yet recall on what we actually submit went up 4.2×. "), {"bold": True}),
              (L("這兩件事就是接下來兩頁。",
                 "Those two facts are the next two slides."), {"color": MUTED})],
         size=13, space_after=0)


def slide_r_insight1(prs):
    s = frame(prs, L("附錄 A · 發現一　找得到，不代表排得到前面",
                     "Appendix A · Finding 1　Finding it is not ranking it"),
              L("R 任務 · 從起點到第 1 版", "Task R · from V0 to V1"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("五個版本裡唯一超過誤差的改動，而它改的是排序，不是檢索",
                      "The only change across all five versions that beat the noise, and it changed ranking, not retrieval"))
    y += Inches(0.28)
    y = strip(s, MX, y, r_stages(), {2, 5},
              L("這一版動到的地方：② 讓模型改寫查詢、⑤ 把前 100 名重新排過（順便把池深從 1000 開到 5000）",
                "What changed: ② let the model rewrite the query, ⑤ rerank the top 100 (and open the pool from 1000 to 5000)"))
    y += Inches(0.34)

    lw = Inches(8.1)
    y2 = label_block(s, MX, y, lw, L("上一版留下的問題", "The problem left by the previous version"),
                [(L("起點是把題目原文丟去查、撈 1000 篇、照撈回來的順序就交。前 10 名的品質只有 0.6155。"
                    "問題在於 BM25 只看字面重疊 —— 題目裡的用字跟文件裡的用字常常不一樣，"
                    "而且它撈回來的順序完全沒有人檢查過。",
                    "V0 sent the topic text straight to the search engine, took 1000 documents, and submitted them "
                    "in the order they came back. Top-10 quality was 0.6155. BM25 only matches surface wording — "
                    "the words in a question are rarely the words in the document that answers it — and nobody ever "
                    "re-examined the order it returned."), {"color": MUTED})])

    y3 = label_block(s, MX, y2, lw, L("這一版加了什麼", "What this version added"),
                [(L("兩件事。第一，", "Two things. First, "), {"color": MUTED}),
                 (L("讓模型先寫一段「假想的答案」，拿它去查", "let the model draft a hypothetical answer and search with that"), {"bold": True}),
                 (L("——因為答案的用字跟文件的用字比較像，題目的不像。第二，",
                    " — because an answer is worded like the documents, whereas a question is not. Second, "), {"color": MUTED}),
                 (L("前 100 名用交叉編碼器重新排過", "rerank the top 100 with a cross-encoder"), {"bold": True}),
                 (L("：這個模型會把題目和文件一起讀進去、直接判斷相不相關，比 BM25 準很多，"
                    "但也慢很多，所以只能用在前面一小段。",
                    ": that model reads the question and the document together and judges relevance directly. "
                    "Far more accurate than BM25, and far slower — which is why it can only be applied to a short prefix."),
                  {"color": MUTED})])

    booktabs(s, Inches(9.25), y - Inches(0.06), Inches(3.3),
             [["", L("起點 → 第 1 版", "V0 → V1")],
              [L("前 10 名的品質", "Top-10 quality"), "0.6155 → 0.7202"],
              [L("前 1000 名的召回", "Recall @1000"), "0.2635 → 0.2945"]],
             col_w=[1.6, 1.7], size=11, num_cols=(1,), hi=(0,), row_h=0.44, header=True)

    star_notes(s, y3,
               [[(L("之後 27 個版本加起來，不到這一步的十分之一。",
                    "The other 27 versions put together amount to less than a tenth of this one step."), {"bold": True}),
                 (L("排序做對的收益，遠大於再多找一些文件回來。",
                    " Getting the ordering right paid far more than finding more documents."), {"color": MUTED})]])


def slide_r_insight2(prs):
    s = frame(prs, L("附錄 B · 發現二　問題不是找不到，是沒交出去",
                     "Appendix B · Finding 2　We were finding, not submitting"),
              L("R 任務 · 從第 3 版到現在這版", "Task R · from V3 to the current version"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("一行檢索程式都沒改，交出去的召回從 0.0563 變成 0.2343 —— 4.2 倍",
                      "Without touching one line of retrieval code, submitted recall went from 0.0563 to 0.2343 — 4.2×"))
    y += Inches(0.28)
    y = strip(s, MX, y, r_stages(), {7, 8},
              L("這一版動到的地方：⑦ 重排從前 100 名延伸到整個池子、⑧ 每題交幾篇不再固定",
                "What changed: ⑦ extend reranking from the top 100 to the whole pool, ⑧ stop submitting a fixed number per topic"))
    y += Inches(0.34)

    lw = Inches(8.1)
    y2 = label_block(s, MX, y, lw, L("上一版留下的問題", "The problem left by the previous version"),
                [(L("第 2、3 版沒有再改檢索方法（第 2 版只換生成端、第 3 版加了面向查詢）—— "
                    "但前 1000 名的召回一直在 0.29 到 0.31 之間打轉，全部落在重跑噪音裡。"
                    "同時我們算了一件事：相關文件裡有 27.9% 排在前 1000 名（拿得到分）、",
                    "V2 and V3 barely changed retrieval at all (V2 only touched generation, V3 added facet queries) — "
                    "but recall at 1000 just oscillated between 0.29 and 0.31, all of it inside the rerun noise. "
                    "Meanwhile we counted where the relevant documents actually were: 27.9% in the top 1000 (scored), "),
                  {"color": MUTED}),
                 (L("19.1% 卡在 1001–5000 名 —— 已經在池子裡了，只是交不出去",
                    "19.1% stuck between rank 1001 and 5000 — already in our pool, simply never submitted"), {"bold": True}),
                 (L("、剩下 52.9% 從來沒被撈到過。",
                    ", and the remaining 52.9% never retrieved at all."), {"color": MUTED})])

    y3 = label_block(s, MX, y2, lw, L("這一版加了什麼", "What this version added"),
                [(L("同樣兩件事。第一，", "Again two things. First, "), {"color": MUTED}),
                 (L("把交叉編碼器的重排延伸到整個 5000 篇的池子", "extend the cross-encoder rerank to the whole 5000-document pool"), {"bold": True}),
                 (L("（前 100 名維持原序不動，因為那段已經排得夠好了）。第二，",
                    " (the top 100 keeps its existing order — that part is already good). Second, "), {"color": MUTED}),
                 (L("每題交幾篇改成看分數決定", "let the score decide how many documents each topic submits"), {"bold": True}),
                 (L("：把該題最高分乘上 0.20 當門檻，分數過門檻的都交，再夾在 4 到 1000 篇之間。"
                    "以前是不管哪一題都固定交 47 篇。",
                    ": take that topic's best score, multiply by 0.20, submit everything above that line, then clamp to "
                    "between 4 and 1000. Before this, every topic submitted exactly 47 documents."), {"color": MUTED})])

    booktabs(s, Inches(9.25), y - Inches(0.06), Inches(3.3),
             [["", L("第 3 版 → 現在", "V3 → current")],
              [L("實際交出去的召回", "Recall on what we submit"), "0.0563 → 0.2343"],
              [L("前 1000 名的召回", "Recall @1000"), "0.2937 → 0.3159"],
              [L("前 10 名的品質", "Top-10 quality"), "0.7440 → 0.7456"]],
             col_w=[1.7, 1.6], size=11, num_cols=(1,), hi=(0,), row_h=0.42, header=True)

    star_notes(s, y3,
               [[(L("0.20 這個門檻是我們自己掃出來的，不是官方給的。",
                    "The 0.20 threshold is ours, swept on dev22 — it is not an official number."), {"bold": True}),
                 (L("官方只規定「不要為了湊 10、100、1000 這種整數而硬補文件」，而且明講沒有固定的提交上限；"
                    "4 到 1000 的夾制是我們自己加的保險。",
                    " The rules only say not to pad a run just to reach a conventional cutoff such as 10, 100 or 1000, "
                    "and state explicitly that there is no fixed maximum depth. The 4–1000 clamp is our own safeguard."),
                  {"color": MUTED})]])


def slide_queries(prs):
    """實際送出去的查詢長什麼樣。

    簡報上到處寫「模型改寫查詢」「拆成幾個面向」「多幾種寫法」—— 沒看過實際字串的人
    完全無法想像那是什麼。這一頁把第 14 題四種查詢的原文貼出來，不用任何形容詞。
    """
    s = frame(prs, L("附錄 F · 實際送出去的查詢長什麼樣",
                     "Appendix F · what the queries actually look like"),
              L("以第 14 題為例，四種查詢的原文（未經整理）",
                "Topic 14, verbatim — the four kinds of query we send"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("同一個題目最後會變成十幾條長相完全不同的查詢",
                      "One topic ends up as a dozen queries that look nothing alike"))
    y += Inches(0.30)

    blocks = [
        (L("① 原題目（直接送，一個字不改）", "① the topic, sent as-is"), "prc",
         "I'm interested in sports' societal impact, particularly concerning athlete compensation, "
         "inclusion, cultural influence, and the business side…"),
        (L("② 模型先寫的假想答案（節錄）—— 這段是編的，我們只要它的用字。"
           "實際送去查的是「原題目重複 5 次 ＋ 這一段」",
           "② the pseudo-answer the model drafts (excerpt) — invented text, we only want its wording. "
           "What is searched is the topic repeated 5× followed by this passage"), "mdl",
         "Sports shape society through labor, identity, culture, and commerce. The NCAA's 2021 name, image, "
         "and likeness policy expanded compensation opportunities for U.S. college athletes, while professional "
         "leagues negotiate salaries through unions such as the NFL Players Association. Title IX…"),
        (L("③ 模型讀完 5 篇之後補的追問（這題生了 5 條）",
           "③ follow-ups the model adds after reading 5 documents (5 for this topic)"), "mdl",
         "professional athlete salary trends　·　sports equipment technology influence popularity　·　"
         "training methodology evolution athlete performance　·　sports diversity inclusion initiatives　·　"
         "gender equity compensation sports"),
        (L("⑥ 面向查詢：模型把題目拆開後各生一條（這題 7 條改寫 ＋ 5 條面向，節錄 3 條）",
           "⑥ facet queries: one per aspect after the model splits the topic (7 rewrites + 5 facets here, 3 shown)"), "mdl",
         "athlete pay structures salary disparities revenue sharing competitive balance athlete welfare　·　"
         "inclusive sports participation representation marginalized athletes community belonging　·　"
         "sports equipment innovation effects athlete performance safety accessibility participation"),
    ]
    for head, role, text in blocks:
        # 標題在英文版常常換行，高度要量 —— 寫死就會壓到底下的引文
        hh = text_h([(head, {})], CW, size=10, line=1.25)
        tf = tb(s, MX, y, CW, hh)
        para(tf, head, size=10, color=ACCENT if role == "mdl" else MUTED, first=True,
             space_after=0, line=1.25, mono=False)
        h = text_h([(text, {})], CW - Inches(0.24), size=10.5, line=1.30)
        rect(s, MX, y + hh + Inches(0.03), Pt(2.4), h + Inches(0.08), fill=ROLE[role][1])
        tf = tb(s, MX + Inches(0.18), y + hh + Inches(0.04), CW - Inches(0.24), h)
        para(tf, text, size=10.5, color=DARK, first=True, space_after=0, line=1.30, mono=True)
        y = y + hh + h + Inches(0.26)

    star_notes(s, y + Inches(0.04),
               [[(L("③ 和 ⑥ 都是模型生的，但用途不同。",
                    "③ and ⑥ are both model-generated, but they do different jobs. "), {"bold": True}),
                 (L("③ 是讀過文件之後補缺口，權重 0.25，併進同一個池；"
                    "⑥ 是一次把題目拆開，另外建一個池只用來換掉第 201 名之後。",
                    "③ fills gaps after reading and is fused into the same pool at weight 0.25; ⑥ splits the topic "
                    "once and builds a separate pool used only to replace ranks 201 and beyond."), {"color": MUTED})]],
               size=9.5)


def slide_methods(prs):
    """哪些步驟是文獻方法、哪些是我們自己命名的。

    圖上把兩者混在一起，被問「這個是引用哪一篇」會答不出來。分開列反而是加分。
    """
    s = frame(prs, L("附錄 G · 方法出處", "Appendix G · where the methods come from"),
              L("圖上標 ★ 的是我們自己命名的，不是既有方法",
                "Anything marked ★ in the figures is our own name, not an existing method"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("檢索側四個元件都是文獻方法；串接方式與三個後處理步驟是我們自己設計的",
                      "The four retrieval components are all published methods; the way they are wired and the three "
                      "post-processing steps are ours"))
    y += Inches(0.34)
    y = booktabs(s, MX, y, CW,
                 [[L("圖上的名稱", "Name in the figure"), L("出處", "Source"),
                   L("我們沿用了什麼、改了什麼", "What we took, and what we changed")],
                  ["BM25", L("Robertson & Walker, 1994", "Robertson & Walker, 1994"),
                   L("原封不動使用，是整條線的檢索後端", "used unchanged; it is the retrieval backend for both tasks")],
                  ["Query2Doc", L("Wang et al., EMNLP 2023", "Wang et al., EMNLP 2023"),
                   L("照論文做法：原題目重複 5 次再接上模型寫的假想答案。重複次數沒有調過",
                     "as published: the topic repeated 5× followed by the model's pseudo-answer. The repeat count was never tuned")],
                  [L("RRF（Reciprocal Rank Fusion）", "RRF (Reciprocal Rank Fusion)"),
                   L("Cormack et al., SIGIR 2009", "Cormack et al., SIGIR 2009"),
                   L("k = 60 是該篇的預設值。我們加了每一路的權重（1.0 / 1.0 / 0.25），論文原版不加權",
                     "k = 60 is that paper's default. We added per-route weights (1.0 / 1.0 / 0.25); the original is unweighted")],
                  [L("Cross-encoder 重排", "Cross-encoder reranking"),
                   L("Nogueira & Cho, 2019", "Nogueira & Cho, 2019"),
                   L("模型是 ms-marco-MiniLM-L6-v2。我們自己加了「CE 失效就退回原序」的保險",
                     "the model is ms-marco-MiniLM-L6-v2. The “fall back if the CE is dead” safeguard is ours")],
                  [L("Dense（向量）重排", "Dense reranking"),
                   L("bi-encoder 系列", "the bi-encoder line of work"),
                   L("模型是 bge-m3，只當作三軌之一，不單獨使用",
                     "the model is bge-m3; used only as one of three tracks, never on its own")],
                  [L("★ Facet splice", "★ Facet splice"), L("我們自己命名", "our own name"),
                   L("模型拆面向另建一池，換掉第 201 名之後。前 200 名凍結是我們自己加的保護",
                     "the model splits the topic into facets, builds a second pool and replaces ranks 201 onward; freezing the top 200 is our own")],
                  [L("★ Deep-tail reranking", "★ Deep-tail reranking"), L("我們自己命名", "our own name"),
                   L("把 cross-encoder 從前 100 名延伸到整池，離線後處理",
                     "extends the cross-encoder from the top 100 to the whole pool, as offline post-processing")],
                  [L("★ Variable-depth τ = 0.20", "★ Variable-depth τ = 0.20"),
                   L("官方要求變動深度，規則是我們訂的", "the track requires a variable depth; the rule is ours"),
                   L("官方只說「交你認為相關的全部、不要湊整數」。τ 是我們在 22 題上掃出來的",
                     "the rules only say to submit all and only what you predict relevant, without padding to a round number. τ was swept by us on the 22 dev topics")]],
                 col_w=[2.6, 2.7, 6.7], size=10, hi=(5, 6, 7), row_h=0.42)

def slide_k(prs):
    """每題交幾篇 —— 這一步最常被問，值得單獨一頁。

    左邊放真實的分數曲線（讓人看到「沒有天然的切點」），右邊放門檻掃描
    （讓人看到「切在哪裡不影響前 10 名」）。兩件事看完，0.20 就不像是憑空挑的。
    """
    s = frame(prs, L("附錄 H · 每題交幾篇是怎麼決定的", "Appendix H · how we decide how many to submit"),
              L("規則要求每題交的量不一樣，所以這一步必須自己判斷",
                "The rules require a different depth per topic, so this has to be decided, not fixed"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("分數是平滑往下掉的，沒有天然的切點 —— 這條線是我們自己畫的",
                      "The score curve is smooth; there is no natural cut — we draw the line ourselves"))
    y += Inches(0.34)

    half = Inches(5.86)
    right = MX + half + Inches(0.38)

    tf = tb(s, MX, y, half, Inches(0.26))
    para(tf, L("一題的分數長什麼樣（第 58 題，⑦ 之前的池）",
               "One topic's score curve (topic 58, the pool before ⑦)"),
         size=12.5, color=DARK, bold=True, first=True, space_after=0)
    yb = booktabs(s, MX, y + Inches(0.34), half,
                  [[L("名次", "Rank"), L("分數", "Score"),
                    L("是第一名的幾 %", "% of the top score"), ""],
                   ["1", "0.04702", "100 %", ""],
                   ["10", "0.03755", "80 %", ""],
                   ["100", "0.01992", "42 %", ""],
                   ["500", "0.01221", "26 %", ""],
                   ["700", "0.00990", "21 %", L("← 切在這", "← cut here")],
                   ["1000", "0.00752", "16 %", ""],
                   ["5000", "0.00164", "3.5 %", ""]],
                  col_w=[1.2, 1.6, 2.0, 1.4], size=11, hi=(4,), num_cols=(0, 1, 2), row_h=0.27)
    tf = tb(s, MX, yb + Inches(0.20), half, Inches(1.0))
    rich(tf, [(L("規則：拿這題第一名的分數乘 0.20 當及格線，過關的都交。",
                 "The rule: this topic's top score × 0.20 is the line; everything above it goes out. "), {"bold": True}),
              (L("用相對的是因為每題的分數尺度差很多 —— 有的題目第一名 0.047，有的只有 0.021，"
                 "訂固定門檻會讓後者幾乎交不出東西。",
                 "It must be relative: one topic's best scores 0.047, another's only 0.021, so a fixed line would "
                 "leave the second with almost nothing to submit."),
               {"color": MUTED}),
              (L("　分數取自 ⑤⑥ 做完、⑦ 還沒做的那份池，所以做不做 ⑦，k 都一樣 —— ⑦ 只換交出去的是哪 k 篇。",
                 " Scores come from the pool after ⑤⑥ but before ⑦, so ⑦ cannot change k — only which k go out."), {"bold": True})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.36)

    tf = tb(s, right, y, half, Inches(0.26))
    para(tf, L("及格線調高調低會怎樣", "What happens as the line moves"),
         size=12.5, color=DARK, bold=True, first=True, space_after=0)
    yb = booktabs(s, right, y + Inches(0.34), half,
                  [[L("及格線", "Line"), L("平均交幾篇", "Mean k"),
                    L("幾題頂到上限", "Topics at the cap"),
                    L("前 10 名品質", "Top-10"), L("召回", "Recall")],
                   ["0.30", "293", "0", "0.7456", "0.1773"],
                   ["0.25", "406", "0", "0.7456", "0.1960"],
                   [L("0.20（採用）", "0.20 (used)"), "601", "2", "0.7456", "0.2204"],
                   ["0.15", "742", "13", "0.7456", "0.2389"],
                   ["0.10", "807", "16", "0.7456", "0.2561"],
                   [L("0（全交 1000）", "0 (all 1000)"), "1000", "22", "0.7456", "0.2937"]],
                  col_w=[1.9, 1.6, 1.9, 1.6, 1.4], size=11, hi=(2,),
                  num_cols=(1, 2, 3, 4), row_h=0.27)
    tf = tb(s, right, yb + Inches(0.20), half, Inches(1.0))
    rich(tf, [(L("「前 10 名品質」整欄都是 0.7456，動都沒動。",
                 "The top-10 column never moves off 0.7456. "), {"bold": True}),
              (L("切點只決定清單從哪裡截斷，前 10 名永遠是同一批。所以這是在「多交一點提高召回」"
                 "跟「不要每題都交滿 1000 篇」之間取捨 —— 0.20 是最後一個大部分題目還沒頂到上限的位置。",
                 "The cut only truncates the list; the top 10 are always the same documents. So this trades recall "
                 "against not submitting a flat 1000 everywhere — 0.20 is the last point where most topics stay "
                 "below the cap."), {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.36)

    star_notes(s, Inches(6.50),
               [[(L("0.20、4、1000 都是我們自己訂的，官方沒有給公式。",
                    "0.20, 4 and 1000 are ours; the rules give no formula. "), {"bold": True}),
                 (L("官方只規定「交出你認為相關的全部、而且只有那些」，並明講不要為了湊 10 / 100 / 1000 "
                    "這種整數而補滿。實際交出去是 22 題 13232 列，每題 100–1000 篇，共 18 種不同的長度。"
                    "右表的召回是尚未做整池重排的值，最終版是 0.2343。",
                    "They only say to submit all and only what you predict relevant, and not to pad to a conventional cutoff "
                    "like 10, 100 or 1000. We submit 13232 rows over 22 topics, 100–1000 each, 18 distinct lengths. "
                    "Recall above precedes the deep rerank; the final value is 0.2343."), {"color": MUTED})]],
               size=9.5)


def slide_r_table(prs):
    s = frame(prs, L("附錄 I · R 六個版本總比較", "Appendix I · task R, all six versions"),
              L("同一批 22 題、三份 qrels 取平均、同一把尺（rel ≥ 2）",
                "Same 22 topics, averaged over three qrels, same threshold (rel ≥ 2)"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("只有第 1 版的改動明顯超過噪音；第 2 版之後四個指標全部停在原地",
                      "Only V1 moved anything beyond the noise; from V2 onwards all four metrics sit still"))
    y += Inches(0.30)
    # 四欄都是 tools/full_metrics.py 從各版存下來的候選池重算的，同一支工具、同一把尺：
    #   python tools/full_metrics.py runs/ladder/{V0,V1,V3,V4,VFs,VFs_deepce}
    # 舊版簡報這裡混進了「提交檔」的 nDCG@10（0.7408 / 0.7389 / 0.7414），已改回候選池的值。
    y = booktabs(s, MX, y, CW,
                 [["", L("這一版做了什麼", "What this version did"),
                   L("nDCG@10\n前 10 名的排序品質", "nDCG@10\ntop-10 ranking quality"),
                   L("P@10\n前 10 名相關的比例", "P@10\nrelevant in the top 10"),
                   L("R@1000\n前 1000 名的召回", "R@1000\nrecall at 1000"),
                   L("MAP@1000\n前 1000 名的排序品質", "MAP@1000\nranking quality at 1000")],
                  [L("起點", "V0"), L("原題目直接查，撈 1000 篇，撈回來不重排",
                                      "Query as-is, 1000 documents, no reranking"),
                   "0.6155", "0.7773", "0.2635", "0.1433"],
                  [L("第 1 版", "V1"), L("模型改寫查詢、撈 5000 篇、前 100 名重排",
                                         "LLM rewrites the query, pool of 5000, rerank top-100"),
                   "0.7202", "0.8833", "0.2945", "0.1648"],
                  [L("第 2 版", "V2"), L("檢索設定一個都沒改，只換了生成端",
                                         "retrieval settings untouched; only the generation side changed"),
                   "0.7444", "0.9000", "0.3067", "0.1726"],
                  [L("第 3 版", "V3"), L("另建一池補後段（前 200 名保護不動）",
                                         "Second pool for the tail (top 200 protected)"),
                   "0.7440", "0.9030", "0.3005", "0.1704"],
                  [L("第 4 版", "V4"), L("檢索與第 3 版相同，只換寫答案的模型",
                                         "Same retrieval as V3, only the writer model changed"),
                   "0.7456", "0.9076", "0.2937", "0.1711"],
                  [L("現在這版", "Current"), L("重排從前 100 名延伸到整個池子",
                                               "Extend reranking from the top 100 to the whole pool"),
                   "0.7456", "0.9076", "0.3159", "0.1764"]],
                 col_w=[1.7, 4.2, 2.0, 1.9, 1.8, 1.8], size=11, hi=(5,),
                 num_cols=(2, 3, 4, 5), row_h=0.40)
    y += Inches(0.30)

    half = Inches(5.86)
    tf = tb(s, MX, y - Inches(0.22), CW, Inches(0.3))
    rich(tf, [(L("四欄都是用同一支工具、從各版存下來的候選池重算的。",
                 "All four columns are recomputed by the same tool from each version's saved pool. "), {"bold": True, "size": 10}),
              (L("「每題交幾篇」是提交端的設定，不影響這四個數字，所以單獨放在發現二 比。",
                 "How many documents we submit is a submission-side setting that moves none of them, so it is compared separately in Finding 2."),
               {"color": MUTED, "size": 10})],
         size=10, first=True, space_after=0, line=1.3)

    y += Inches(0.16)
    tf = tb(s, MX, y, half, Inches(1.3))
    rich(tf, [(L("第 2 版之後就沒有再動過。", "Nothing has moved since V2. "), {"bold": True}),
              (L("從第 2 版到現在這版，四個指標分別只差 0.001、0.008、0.009、0.004，"
                 "而同一版重跑兩次本來就會差 0.0224。唯一明顯超過噪音的是起點到第 1 版：nDCG@10 +0.105。",
                 "From V2 to the current version the four metrics move by 0.001, 0.008, 0.009 and 0.004, while "
                 "rerunning one version twice already moves nDCG@10 by 0.0224. The only change clearly above the "
                 "noise is V0 to V1: nDCG@10 +0.105."), {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)

    tf = tb(s, MX + half + Inches(0.38), y, half, Inches(1.3))
    rich(tf, [(L("這張表看不出這輪真正的改變。",
                 "This table cannot show what actually changed this round. "), {"bold": True}),
              (L("這四欄量的都是候選池本身好不好，而這輪動的是「交不交得出去」——「每題交幾篇」"
                 "從固定 47 篇改成看分數決定之後，交出去的召回從 0.0563 變成 0.2343。"
                 "發現二 比的就是這件事。",
                 "All four columns measure the pool itself, while this round changed whether we hand documents "
                 "in. Letting the score decide how many to submit instead of a fixed 47 took submitted recall from "
                 "0.0563 to 0.2343 — that is the comparison in Finding 2."),
               {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)


# ── RAG ──────────────────────────────────────────────────────────────
def sec_rag(prs):
    section_page(prs, "2", L("RAG 任務 —— 寫一段有引用來源的答案",
                             "Task RAG — writing an answer with sources"),
                 L("五個版本，中間換過一次路線", "Five versions, and one change of approach in the middle"))


def slide_rag_roadmap(prs):
    s = frame(prs, L("RAG 的版本演進", "How the RAG pipeline evolved"),
              L("五個版本都在處理同一個拉扯：內容涵蓋度與引用支持率",
              "All five versions wrestle with the same tension: coverage against citation support"),
              L("RAG 任務", "Task RAG"))
    y = takeaway(s, L("寫得越多內容越完整，但每一句要有引用支持就越難；寫完再修解決不了，只能改寫法",
                      "The more it writes the more it covers, and the harder each sentence is to support; patching afterwards cannot solve that"))
    y += Inches(0.42)

    steps = [(L("起點", "V0"), L("一次寫完\n關鍵字檢查", "Write in one pass\nkeyword check")),
             (L("第 1 版", "V1"), L("拆成幾個面向\n分開查、分開寫", "Split into aspects\nsearch and write each")),
             (L("第 2 版", "V2"), L("寫完之後\n逐句驗證改寫", "Verify and rewrite\nsentence by sentence")),
             (L("第 3 版", "V3"), L("改成一次寫完整篇\n一句配一個引用", "One dense pass\none source per sentence")),
             (L("現在這版", "Current"), L("讀的文件\n從 12 篇加到 60 篇", "Read 12 → 60\ndocuments per topic"))]
    bw, gap = Inches(2.20), Inches(0.32)
    cx = MX
    for i, (name, what) in enumerate(steps):
        last = i == len(steps) - 1
        sh = rect(s, cx, y, bw, Inches(1.05),
                  fill=RGBColor(0xFD, 0xF0, 0xE3) if last else WHITE,
                  line=ACCENT if last else RULE, lw=1.75 if last else 0.75)
        tf = sh.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.08)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(tf, name, size=13, color=DARK, bold=True, first=True, space_after=3,
             align=PP_ALIGN.CENTER)
        para(tf, what, size=9.5, color=MUTED, space_after=0, align=PP_ALIGN.CENTER, line=1.15)
        if i < len(steps) - 1:
            arrow(s, cx + bw, y + Inches(0.52), cx + bw + gap, y + Inches(0.52), color=RULE)
        cx += bw + gap

    marks = [(MX + bw + gap + Inches(1.10), L("發現三", "Finding 3")),
             (MX + 2 * (bw + gap) + Inches(1.10), L("發現四", "Finding 4")),
             (MX + 3.5 * (bw + gap) + Inches(1.10), L("發現五", "Finding 5"))]
    for mx_, text in marks:
        arrow(s, mx_, y + Inches(1.05), mx_, y + Inches(1.30), color=ACCENT, head=False)
        tag(s, mx_ - Inches(0.6), y + Inches(1.32), Inches(1.2), text,
            size=9.5, color=ACCENT, align=PP_ALIGN.CENTER)

    tf = tb(s, MX, y + Inches(1.85), CW, Inches(1.5))
    rich(tf, [(L("前三版都在「寫完再修」。",
                 "The first three versions all wrote first and patched afterwards. "), {"bold": True}),
              (L("引用修好了內容就變少，內容留住了引用就對不上 —— 我們一共試了五種修補方式，"
                 "全部都是同一個結果。",
                 "Whenever we could fix the citations we lost coverage, and whenever we kept coverage the "
                 "citations fell apart. We tried five different patching schemes and got the same answer every time."),
               {"color": MUTED})],
         size=13, first=True, space_after=10)
    rich(tf, [(L("第 3 版換掉的是寫法本身：不再拆面向，改成把所有證據一次攤在模型面前、"
                 "要求它每寫一句就立刻配一個引用。兩個指標才第一次同時上升。",
                 "V3 changed the way the answer is written: no more per-aspect splitting; put all the evidence in "
                 "front of the model at once and require it to attach a source the moment it writes a sentence. "
                 "That is when both metrics rose together for the first time."), {"color": MUTED})],
         size=13, space_after=0)


def slide_rag_insight1(prs):
    s = frame(prs, L("附錄 C · 發現三　讀得越多，引用越對不上",
                     "Appendix C · Finding 3　More reading, worse citations"),
              L("RAG 任務 · 從起點到第 1 版", "Task RAG · from V0 to V1"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("涵蓋度翻倍，代價是引用支持率從 46.6% 掉到 18.3%",
                      "Coverage doubled, and citation support fell from 46.6% to 18.3%"))
    y += Inches(0.28)
    y = strip(s, MX, y, rag_stages(), {2},
              L("這一版動到的地方：② 把題目拆成幾個面向，每個面向各自去查、各自讀，每題總共讀 86 篇",
                "What changed: ② split the topic into aspects, search and read each one separately — 86 documents per topic"))
    y += Inches(0.34)

    lw = Inches(8.1)
    y2 = label_block(s, MX, y, lw, L("上一版留下的問題", "The problem left by the previous version"),
                [(L("起點是查一次、把文件丟給模型一次寫完，最後用關鍵字比對檢查有沒有引用到。"
                    "結果一半的引用經不起檢查（46.6%）—— 因為模型是",
                    "V0 retrieved once, handed the documents to the model, wrote the answer in one pass, and checked "
                    "citations by keyword matching. Half the citations did not survive inspection (46.6%) — because the model was "),
                  {"color": MUTED}),
                 (L("「寫完才回頭補引用」，不是照著證據寫", "attaching sources after the fact rather than writing from the evidence"), {"bold": True}),
                 (L("。而且只讀那麼幾篇，該講到的重點也涵蓋不了多少（0.2274）。",
                    ". And reading so little, it covered very few of the points it was supposed to make (0.2274)."),
                  {"color": MUTED})])

    y3 = label_block(s, MX, y2, lw, L("這一版加了什麼", "What this version added"),
                [(L("先讓模型把題目拆成幾個子面向（例如一個問題底下的成因、影響、做法），",
                    "First the model breaks the topic into sub-aspects (say: causes, effects, remedies under one question), "), {"color": MUTED}),
                 (L("每個面向獨立去查、獨立讀", "then each aspect is searched and read independently"), {"bold": True}),
                 (L("，一題總共讀到 86 篇。另外禁止模型刪掉自己寫過的句子 —— "
                    "怕它為了安全把有內容的話全砍光。",
                    ", 86 documents per topic in total. We also forbade the model from deleting sentences it had already "
                    "written, in case it played safe and cut everything substantive."), {"color": MUTED})])

    booktabs(s, Inches(9.25), y - Inches(0.06), Inches(3.3),
             [["", L("起點 → 第 1 版", "V0 → V1")],
              [L("每題讀幾篇", "Documents read"), "— → 86"],
              [L("答案涵蓋度", "Answer coverage"), "0.2274 → 0.4729"],
              [L("引用支持率", "Citation support"), "46.6% → 18.3%"]],
             col_w=[1.7, 1.6], size=11, num_cols=(1,), hi=(2,), row_h=0.42, header=True)

    star_notes(s, y3,
               [[(L("讀了 86 篇之後，模型寫出來的句子常常是好幾篇綜合起來的印象，貼不回任何一篇。",
                    "After 86 documents, the model's sentences are often a blend of several sources and trace back to none of them."), {"bold": True}),
                 (L("涵蓋度和引用支持率會互相拉扯 —— 這個矛盾是後面兩頁的主題。",
                    " Coverage and citation support pull against each other; that trade-off is the subject of the next two slides."),
                  {"color": MUTED})]])


def slide_rag_insight2(prs):
    s = frame(prs, L("附錄 D · 發現四　寫完再修，救得回引用就救不回內容",
                     "Appendix D · Finding 4　Patching costs content"),
              L("RAG 任務 · 第 2 版", "Task RAG · V2"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("引用修好了，內容就變少；五種修法都是同一個結果",
                      "Every time the citations improved, the content shrank — five schemes, one outcome"))
    y += Inches(0.28)
    y = strip(s, MX, y, rag_stages(), {6},
              L("這一版動到的地方：⑥ 答案寫完之後，把每一句跟它引用的那篇文件對一次，撐不住就改寫",
                "What changed: ⑥ after the answer is written, check every sentence against the document it cites and rewrite the ones that fail"))
    y += Inches(0.34)

    lw = Inches(8.1)
    y2 = label_block(s, MX, y, lw, L("上一版留下的問題", "The problem left by the previous version"),
                [(L("引用支持率 18.3% 是不能交的。官方規則明文要求每一句話都要有它引用的那份文件支持，"
                    "而且引用要依支持強度由強到弱排序 —— 「大致上有引到相關的東西」不算數。",
                    "18.3% citation support is not submittable. The rules require every claim to be supported by the "
                    "reference it cites, and citations to be sorted by support strength — “roughly cited something "
                    "relevant” does not count."), {"color": MUTED})])

    y3 = label_block(s, MX, y2, lw, L("這一版加了什麼", "What this version added"),
                [(L("答案寫完之後多一道工序：", "One extra pass after the answer is written: "), {"color": MUTED}),
                 (L("逐句去問「這句話，它引用的那篇文件真的支持嗎？」",
                    "for each sentence, ask whether the document it cites really supports it"), {"bold": True}),
                 (L("不支持的句子就改寫 —— 加上限定詞、把沒有證據的部分刪掉，一直改到證據足以支持為止。"
                    "這一步是一批 20 句送出去驗證，驗證失敗時保留原句而不是丟掉整段。",
                    ". Sentences that fail get rewritten — hedged, or stripped of the unsupported part — until the "
                    "evidence covers them. Verification runs in batches of 20 sentences, and a failed batch keeps the "
                    "original text rather than dropping the passage."), {"color": MUTED})])

    booktabs(s, Inches(9.25), y - Inches(0.06), Inches(3.3),
             [["", L("第 1 版 → 第 2 版", "V1 → V2")],
              [L("每題讀幾篇", "Documents read"), "86 → 86"],
              [L("答案涵蓋度", "Answer coverage"), "0.4729 → 0.3719"],
              [L("引用支持率", "Citation support"), "18.3% → 76.7%"]],
             col_w=[1.7, 1.6], size=11, num_cols=(1,), hi=(1,), row_h=0.42, header=True)

    star_notes(s, y3,
               [[(L("引用是靠把話說得更保守換來的，不是免費的。",
                    "The citations were bought by making the claims smaller — they were not free."), {"bold": True}),
                 (L("引用支持率從 18.3% 拉到 76.7%，涵蓋度就掉了 0.10。修補只能刪減既有的內容，"
                    "動不了「當初根本沒寫進去的東西」。",
                    " Citation support rose from 18.3% to 76.7% and coverage fell by 0.10. Patching can only remove "
                    "what is already there; it cannot add what was never written."), {"color": MUTED})]])


def slide_rag_insight3(prs):
    s = frame(prs, L("附錄 E · 發現五　問題出在怎麼寫，不是讀得夠不夠",
                     "Appendix E · Finding 5　The writing, not the reading"),
              L("RAG 任務 · 第 3 版與現在這版", "Task RAG · V3 and the current version"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("要先改寫法，再加讀量；順序反過來就會得到發現三 的結果",
                      "Change the writing first, then read more; reverse the order and you get Finding 3"))
    y += Inches(0.28)
    y = strip(s, MX, y, rag_stages(), {5, 3, 4},
              L("兩步：先改 ⑤ 寫法（不再拆面向、一句配一個引用，讀量先降到 12 篇），"
                "再放 ③④ 讀量（讓模型自己判斷夠不夠、不夠就追問，上限 60 篇）",
                "Two steps: first change ⑤ how we write (no splitting, one source per sentence, reading cut to 12), "
                "then open ③④ how much we read (up to 60)"))
    y += Inches(0.34)

    lw = Inches(8.1)
    # 這一頁被反應「沒說為什麼要這樣改」—— 所以第一段不是講做了什麼，
    # 而是從第 1 版的失敗回推到「綁定證據的時機不對」，做法才跟著出來。
    y2 = label_block(s, MX, y, lw, L("為什麼是換寫法，不是繼續修",
                                     "Why change the writing instead of patching harder"),
                [(L("修補動不了「當初是怎麼寫的」。回頭看第 1 版為什麼引用會爛：模型讀了 86 篇、分批寫，"
                    "每一句都是好幾篇綜合出來的印象 —— ",
                    "Patching cannot reach how a sentence was written. Look again at why V1's citations were bad: the "
                    "model read 86 documents in batches, and each sentence came out a blend of several — "), {"color": MUTED}),
                 (L("寫的當下，模型手上根本沒有「這句話出自哪一篇」",
                    "at the moment of writing it never had one source in hand"), {"bold": True}),
                 (L("。事後再怎麼檢查都補不回來，只能把話講小 —— 那就是發現四 的天花板。"
                    "所以這一版把「綁定證據」移到寫的當下。",
                    ". Nothing checked afterwards can recover that; it can only shrink the claim — which is exactly the "
                    "ceiling in Finding 4. So this version moves the binding to the moment of writing."),
                  {"color": MUTED})], pad=Inches(0.12))

    y2 = label_block(s, MX, y2, lw, L("第一步 · 兩個做法", "Step one · two changes"),
                [(L("一，所有證據一次進上下文、不分批 —— 分批時模型看不到全貌，只寫得出籠統的話，"
                    "而籠統的話貼不回任何單一來源。二，每寫一句先指定一篇來源，寫不出有來源的句子就不要寫。"
                    "讀量同時降到 12 篇：一次只動一個變因，順便驗證「讀太多」不是原因。",
                    "First, all evidence enters the context at once. In batches the model writes generalities, and a "
                    "generality traces back to no single source. Second, it must name a source before writing a "
                    "sentence — no source, no sentence. Reading dropped to 12 at the same time: one variable at a "
                    "time, and a check that “too much reading” was not the cause."),
                  {"color": MUTED})], pad=Inches(0.12))

    label_block(s, MX, y2, lw, L("第二步 · 寫法固定之後才加讀量",
                                 "Step two · read more only once the writing is fixed"),
                [(L("12 篇對難題不夠，固定讀 N 篇對簡單題又浪費，所以改成讓模型自己判斷夠不夠、不夠就再讀 10 篇。"
                    "關鍵是四個上限要一起放大：只把「最多讀幾篇」從 12 調到 24，實際只從 12 變 13 —— "
                    "真正卡住的是「最多問幾輪」。",
                    "12 is too few for hard topics while a fixed N wastes the easy ones, so the model judges sufficiency "
                    "itself. All four limits must rise together: raising only “max documents read” from 12 to 24 "
                    "moved the real count from 12 to 13 — the round cap was binding."), {"color": MUTED})])

    booktabs(s, Inches(9.25), y - Inches(0.06), Inches(3.3),
             [["", L("第 2 版 → 第 3 版", "V2 → V3"), L("→ 現在", "→ now")],
              [L("每題讀幾篇", "Documents read"), "86 → 12", "→ 56"],
              [L("答案涵蓋度", "Answer coverage"), "0.3719 → 0.4145", "→ 0.4656"],
              [L("引用支持率", "Citation support"), "76.7% → 94.8%", "→ 97.0%"]],
             col_w=[1.5, 1.3, 0.9], size=10.5, num_cols=(1, 2), hi=(1, 2), row_h=0.42, header=True)


def slide_rag_table(prs):
    s = frame(prs, L("附錄 J · RAG 六個版本總比較", "Appendix J · task RAG, all six versions"),
              L("同一批 22 題、同一個判官模型", "Same 22 topics, same judge model"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("兩個指標第一次同時上升，是在換掉寫法的那一版",
                      "The first time both metrics rose together was the version that changed how we write"))
    y += Inches(0.34)
    y = booktabs(s, MX, y, CW,
                 [["", L("這一版做了什麼", "What this version did"),
                   L("答案涵蓋度", "Answer\ncoverage"),
                   L("引用支持率", "Citation\nsupport")],
                  [L("起點", "V0"), L("一次寫完，用關鍵字比對檢查引用",
                                      "One writing pass, citations checked by keyword match"),
                   "0.2274", "46.6%"],
                  [L("第 1 版", "V1"), L("拆成幾個面向分開查、分開寫，每題讀 86 篇",
                                         "Split into aspects, write each; 86 documents per topic"),
                   "0.4729", "18.3%"],
                  [L("第 2 版", "V2"), L("寫完之後逐句驗證，不支持就改寫（一樣讀 86 篇）",
                                         "Verify each sentence afterwards and rewrite failures; still 86"),
                   "0.3719", "76.7%"],
                  [L("第 3 版", "V3"), L("所有證據一次給、一句配一個引用，只讀 12 篇",
                                         "All evidence at once, one source per sentence; only 12"),
                   "0.4145", "94.8%"],
                  [L("第 4 版", "V4"), L("四個讀取上限一起放大，每題讀到 60 篇",
                                         "Raise all four reading limits; up to 60 documents"),
                   "0.4698", "95.0%"],
                  [L("現在這版", "Current"), L("重跑一次確認，實際每題讀 56 篇",
                                               "Reran to confirm; 56 documents per topic in practice"),
                   "0.4656", "97.0%"]],
                 col_w=[1.9, 6.6, 1.8, 1.8], size=11.5, hi=(1, 3, 5),
                 num_cols=(2, 3), row_h=0.35)
    y += Inches(0.30)

    half = Inches(5.86)
    tf = tb(s, MX, y - Inches(0.20), CW, Inches(0.3))
    rich(tf, [(L("RAG 只有這兩個指標，是因為它們得送判官模型才算得出來；",
                 "Only two columns here: both need a call to the judge model, "), {"bold": True, "size": 10}),
              (L("R 那邊的四個指標是拿 qrels 離線算的，加幾個不用成本。",
                 "while the four R metrics are computed offline against qrels."),
               {"color": MUTED, "size": 10})],
         size=10, first=True, space_after=0, line=1.3)

    y += Inches(0.06)
    tf = tb(s, MX, y, CW, Inches(0.3))
    rich(tf, [(L("第 2 版與第 3 版之間換過一次路線：", "Between V2 and V3 we changed approach: "), {"bold": True}),
              (L("拆面向的寫法怎麼修都補不好引用，所以改成一次寫完整篇。",
                 "no amount of patching could fix the citations of the aspect-splitting design, so we switched to a single dense pass."),
               {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)

    y += Inches(0.46)
    tf = tb(s, MX, y, half, Inches(1.3))
    rich(tf, [(L("第 2 版是負面結果，但必須講。", "V2 is a negative result, and it has to be reported. "), {"bold": True}),
              (L("引用支持率從 18.3% 拉到 76.7%，代價是涵蓋度掉了 0.10 —— 因為它是靠"
                 "把句子改得更保守、直到證據足以支持換來的。這條路我們試了五種修補方式，全部是同一個結果。",
                 "Citation support went from 18.3% to 76.7% at the cost of 0.10 coverage, because it was bought by "
                 "weakening sentences until the evidence covered them. We tried five patching schemes and got the same "
                 "answer every time."), {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)

    tf = tb(s, MX + half + Inches(0.38), y, half, Inches(1.3))
    rich(tf, [(L("第 3 版到第 4 版才是真的進步。", "V3 to V4 is the real gain. "), {"bold": True}),
              (L("涵蓋度 +0.052 而引用支持率沒有掉，逐題 14 勝 3 敗。第 4 版跟現在這版的差距（0.4698 對 "
                 "0.4656）小於判官噪音 0.019，是同一件事重跑兩次，不是退步。",
                 "Coverage rises 0.052 with no loss in citation support, winning 14 topics and losing 3. The gap "
                 "between V4 and the current run (0.4698 vs 0.4656) is smaller than the 0.019 judge noise — it is the "
                 "same thing measured twice, not a regression."), {"color": MUTED})],
         size=BODY_PT - 0.5, first=True, space_after=0, line=1.34)


# ── 最終提交版 ────────────────────────────────────────────────────────
def timeline(s, x, y, names, marks, *, bw=Inches(1.82), gap=Inches(0.20)):
    """六個版本的時間軸，底下標出哪幾版是這一頁要講的。"""
    for i, (name, what) in enumerate(names):
        bx = x + i * (bw + gap)
        on = i in marks
        sh = rect(s, bx, y, bw, Inches(0.52),
                  fill=RGBColor(0xFD, 0xF0, 0xE3) if on else WHITE,
                  line=ACCENT if on else RULE, lw=1.5 if on else 0.75)
        tf = sh.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.04)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(tf, name, size=10, color=DARK, bold=on, first=True, space_after=1,
             align=PP_ALIGN.CENTER)
        para(tf, what, size=7.5, color=MUTED, space_after=0, align=PP_ALIGN.CENTER, line=1.05)
        if i < len(names) - 1:
            arrow(s, bx + bw, y + Inches(0.26), bx + bw + gap, y + Inches(0.26), color=RULE)
    return y + Inches(0.52)


def finding(s, x, y, w, head, sub, rows, why):
    """一個發現：標題 → 三行「問題 / 做法 / 數字」→ 一句為什麼是這個改法。"""
    # 標題在窄欄裡常常換到兩行，所以高度要量、不能寫死 —— 寫死就會壓到第一列
    head_h = text_h([(head, {})], w, size=13.5, line=1.15) + Inches(0.20)
    tf = tb(s, x, y, w, head_h)
    para(tf, head, size=13.5, color=DARK, bold=True, first=True, space_after=2, line=1.15)
    para(tf, sub, size=9, color=ACCENT, space_after=0, mono=True)
    cy = y + head_h + Inches(0.10)
    for label, text in rows:
        tf = tb(s, x, cy, Inches(0.86), Inches(0.2))
        para(tf, label, size=9, color=MUTED, first=True, space_after=0, mono=True)
        h = text_h([(text, {})], w - Inches(0.92), size=BODY_PT - 1, line=1.34)
        tf = tb(s, x + Inches(0.92), cy - Inches(0.02), w - Inches(0.92), h)
        para(tf, text, size=BODY_PT - 1, color=MUTED, first=True, space_after=0, line=1.34)
        cy += max(h, Inches(0.22)) + Inches(0.12)
    rect(s, x, cy + Inches(0.04), Pt(2.6), Inches(0.34), fill=ACCENT)
    h = text_h([(why, {})], w - Inches(0.20), size=BODY_PT - 1, line=1.34)
    tf = tb(s, x + Inches(0.16), cy + Inches(0.04), w - Inches(0.20), max(h, Inches(0.34)))
    para(tf, why, size=BODY_PT - 1, color=DARK, bold=True, first=True, space_after=0, line=1.34)
    return cy + max(h, Inches(0.34)) + Inches(0.10)


R_VERSIONS = None   # 由 slide_r_findings 建，避免在模組載入時就呼叫 L()


def slide_r_findings(prs):
    s = frame(prs, L("R · 兩個發現", "Task R · two findings"),
              L("六個版本裡，只有這兩處改動真的改變了結果",
                "Across six versions, only these two changes moved anything"),
              L("R 任務", "Task R"))
    y = takeaway(s, L("前四版都在改「怎麼找」，最後一版改的是「交出去多少」—— 而只有後者有效果",
                      "Four versions changed how we search; the last changed how much we submit, and only that worked"))
    y += Inches(0.30)
    y = timeline(s, MX, y,
                 [(L("起點", "V0"), L("原題目直接查", "query as-is")),
                  (L("第 1 版", "V1"), L("改寫查詢 ＋ 重排", "rewrite + rerank")),
                  (L("第 2 版", "V2"), L("只改生成端", "generation only")),
                  (L("第 3 版", "V3"), L("另建一池補後段", "second pool")),
                  (L("第 4 版", "V4"), L("只換寫答案的模型", "new writer model")),
                  (L("現在這版", "Current"), L("整池重排 ＋ 變動 k", "deep rerank + variable k"))],
                 {1, 5})
    y += Inches(0.34)

    cw2 = Inches(5.70)
    finding(s, MX, y, cw2,
            L("附錄 A · 發現一　找得到，不代表排得到前面", "Finding 1　Finding it is not ranking it"),
            L("起點 → 第 1 版", "V0 → V1"),
            [(L("上一版的問題", "The problem"),
              L("原題目直接查、撈 1000 篇，照撈回來的順序就交。搜尋引擎只比對字面，而且那個順序從來沒有人檢查過。",
                "V0 queried as-is, took 1000 documents and submitted them in the order they came back. The engine "
                "only matches wording, and nobody ever re-examined that order.")),
             (L("這一版做了什麼", "What changed"),
              L("讓模型先寫一段假想答案再拿去查，並把前 100 名用三個模型重新排過。",
                "The model drafts a pseudo-answer to search with, and the top 100 are reranked by three models.")),
             (L("數字", "Numbers"),
              L("前 10 名品質 0.6155 → 0.7202，前 1000 名召回 0.2635 → 0.2945。",
                "Top-10 quality 0.6155 → 0.7202; recall@1000 0.2635 → 0.2945."))],
            L("為什麼是這個改法：問題不在「找不到」，在「排不上」—— 所以功夫花在排序，不是再多撈。"
              "這是 28 個版本裡唯一一次超過誤差的改動。",
              "Why this and not more retrieval: the failure was in ranking, not in finding — so the effort went "
              "into ordering. This is the only change across 28 versions that beat the noise."))

    finding(s, MX + cw2 + Inches(0.37), y, cw2,
            L("附錄 B · 發現二　問題不是找不到，是沒交出去", "Finding 2　We were finding, not submitting"),
            L("第 3 版 → 現在這版", "V3 → current"),
            [(L("上一版的問題", "The problem"),
              L("第 2、3 版繼續從查詢面加東西，前 1000 名召回一直在 0.29 到 0.31 之間打轉，全部落在重跑噪音裡。",
                "V2 and V3 kept working the query side, but recall@1000 just oscillated between 0.29 and 0.31 — "
                "all of it inside the rerun noise.")),
             (L("關鍵診斷", "The diagnosis"),
              L("相關文件 27.9% 在前 1000 名（拿得到分）、19.1% 在 1001–5000 名（在池裡但交不出去）、52.9% 從沒撈到。",
                "27.9% of relevant documents sit in the top 1000, 19.1% between 1001 and 5000 (in the pool, never "
                "submitted), and 52.9% were never retrieved at all.")),
             (L("數字", "Numbers"),
              L("交出去的召回 0.0563 → 0.2343，4.2 倍，而檢索一行程式都沒改。",
                "Submitted recall 0.0563 → 0.2343 — 4.2× — without touching one line of retrieval code."))],
            L("為什麼是這個改法：那 19.1% 已經在池子裡了，只是排太後面、交不出去 —— "
              "所以做的是重排整池與放開每題交的篇數，不是再去找新的文件。",
              "Why this: that 19.1% was already in the pool, merely ranked too low to be submitted — so we reranked "
              "the whole pool and unlocked how many we submit, rather than searching for more."))


def slide_rag_findings(prs):
    s = frame(prs, L("RAG · 三個發現", "Task RAG · three findings"),
              L("三個都在處理同一個拉扯：內容涵蓋度與引用支持率",
                "All three wrestle with one tension: coverage against citation support"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("要先改寫法，再加讀量；順序反過來，涵蓋度上去引用就掉下來",
                      "Fix the writing first, then read more; reverse the order and every gain in coverage costs citations"))
    y += Inches(0.30)
    y = timeline(s, MX, y,
                 [(L("起點", "V0"), L("一次寫完", "one pass")),
                  (L("第 1 版", "V1"), L("拆面向、讀 86 篇", "split, read 86")),
                  (L("第 2 版", "V2"), L("寫完再逐句修", "patch afterwards")),
                  (L("第 3 版", "V3"), L("換寫法、讀 12 篇", "new writing, read 12")),
                  (L("第 4 版", "V4"), L("讀量開到 60 篇", "read up to 60")),
                  (L("現在這版", "Current"), L("重跑確認", "reran to confirm"))],
                 {1, 2, 3})
    y += Inches(0.34)

    cw3 = Inches(3.72)
    for i, (head, sub, rows, why) in enumerate([
        (L("附錄 C · 發現三　讀得越多，引用越對不上", "Finding 3　More reading, worse citations"),
         L("起點 → 第 1 版", "V0 → V1"),
         [(L("做法", "Change"), L("把題目拆成幾個面向，各自查、各自讀，每題讀 86 篇。",
                                  "Split the topic into aspects, search and read each — 86 documents per topic.")),
          (L("數字", "Numbers"), L("涵蓋度 0.2274 → 0.4729，引用支持率 46.6% → 18.3%。",
                                   "Coverage 0.2274 → 0.4729; citation support 46.6% → 18.3%."))],
         L("原因：讀 86 篇之後，每一句都是好幾篇綜合出來的印象，貼不回任何一篇。",
           "Why: after 86 documents each sentence is a blend of several, and traces back to none of them.")),
        (L("附錄 D · 發現四　寫完再修，救得回引用就救不回內容", "Finding 4　Patching costs content"),
         L("第 2 版", "V2"),
         [(L("做法", "Change"), L("答案寫完之後逐句驗證，證據撐不住的句子就改弱。",
                                  "Verify every sentence after writing and weaken the ones the evidence cannot carry.")),
          (L("數字", "Numbers"), L("引用支持率 18.3% → 76.7%，涵蓋度 0.4729 → 0.3719。",
                                   "Citation support 18.3% → 76.7%; coverage 0.4729 → 0.3719."))],
         L("原因：修補只能刪減既有內容，動不了「當初是怎麼寫的」。五種修法，同一條曲線。",
           "Why: patching can only cut what is already written; it cannot change how it was written. Five schemes, one curve.")),
        (L("附錄 E · 發現五　問題出在怎麼寫，不是讀得夠不夠", "Finding 5　The writing, not the reading"),
         L("第 3 版 → 現在這版", "V3 → current"),
         [(L("做法", "Change"), L("所有證據一次給、每寫一句先指定一篇來源；讀量先降到 12 篇，寫法固定後才加到 60 篇。",
                                  "All evidence at once and a source named before each sentence; reading cut to 12 first, "
                                  "raised to 60 only after the writing was fixed.")),
          (L("數字", "Numbers"), L("涵蓋度 0.3719 → 0.4145 → 0.4656，引用支持率 76.7% → 94.8% → 97.0%。",
                                   "Coverage 0.3719 → 0.4145 → 0.4656; citation support 76.7% → 94.8% → 97.0%."))],
         L("順序不能反：寫法還沒改之前，讀得越多引用只會越差；改好之後，讀得多才是純粹的加分。",
           "Order matters: before the writing is fixed, reading more only hurts; after, it is pure gain.")),
    ]):
        finding(s, MX + i * (cw3 + Inches(0.30)), y, cw3, head, sub, rows, why)


def slide_data(prs):
    s = frame(prs, L("兩邊的數據", "The numbers on both sides"),
              L("同一批 22 題、三份 qrels 取平均、同一把尺（rel ≥ 2）",
                "Same 22 topics, averaged over three qrels, same threshold (rel ≥ 2)"),
              L("數據", "Numbers"))
    y = takeaway(s, L("R 的六個版本差距全部小於重跑噪音；RAG 是換掉寫法那一版才兩個指標同時上升",
                      "R's six versions all differ by less than the rerun noise; on RAG both metrics rose only when the writing changed"))
    y += Inches(0.36)

    half = Inches(5.70)
    right = MX + half + Inches(0.37)

    tf = tb(s, MX, y, half, Inches(0.26))
    para(tf, L("R · 候選池的品質", "Task R · quality of the pool"),
         size=13, color=DARK, bold=True, first=True, space_after=0)
    booktabs(s, MX, y + Inches(0.34), half,
             [["", L("前 10 名的品質\nnDCG@10", "Top-10\nnDCG@10"),
               L("前 1000 名的召回\nR@1000", "Recall\n@1000")],
              [L("起點", "V0"), "0.6155", "0.2635"],
              [L("第 1 版", "V1"), "0.7202", "0.2945"],
              [L("第 2 版", "V2"), "0.7444", "0.3067"],
              [L("第 3 版", "V3"), "0.7440", "0.3005"],
              [L("第 4 版", "V4"), "0.7456", "0.2937"],
              [L("現在這版", "Current"), "0.7456", "0.3159"]],
             col_w=[2.4, 2.4, 2.4], size=12, hi=(5,), num_cols=(1, 2), row_h=0.34)

    tf = tb(s, right, y, half, Inches(0.26))
    para(tf, L("RAG · 答案的品質", "Task RAG · quality of the answer"),
         size=13, color=DARK, bold=True, first=True, space_after=0)
    booktabs(s, right, y + Inches(0.34), half,
             [["", L("答案涵蓋度", "Answer\ncoverage"), L("引用支持率", "Citation\nsupport")],
              [L("起點", "V0"), "0.2274", "46.6%"],
              [L("第 1 版", "V1"), "0.4729", "18.3%"],
              [L("第 2 版", "V2"), "0.3719", "76.7%"],
              [L("第 3 版", "V3"), "0.4145", "94.8%"],
              [L("第 4 版", "V4"), "0.4698", "95.0%"],
              [L("現在這版", "Current"), "0.4656", "97.0%"]],
             col_w=[2.4, 2.4, 2.4], size=12, hi=(3, 5), num_cols=(1, 2), row_h=0.34)

    star_notes(s, Inches(5.70),
               [[(L("小於這個的差異一律不算改進：", "Anything below these does not count as an improvement: "), {"bold": True}),
                 (L("同一版重跑兩次，R 的 nDCG@10 就會差 0.0224；同一份答案送判官三次，RAG 的分數會差 0.019。"
                    "R 這六版最好與最差只差 0.0301 —— 只有噪音的 1.3 倍。",
                    "rerunning one version moves R's nDCG@10 by 0.0224, and sending the same answer to the judge three "
                    "times moves RAG's score by 0.019. Best minus worst across these six R versions is 0.0301 — "
                    "just 1.3× the noise."), {"color": MUTED})],
                [(L("R 為什麼只放兩欄：四個指標裡有兩對是重複的。",
                    "Why only two columns on the R side: of the four metrics, two pairs say the same thing. "), {"bold": True}),
                 (L("P@10 跟 nDCG@10 量的是同一段（前 10 名）、走勢一樣；MAP@1000 跟 R@1000 也是同一族。"
                    "四欄完整版在附錄 H。交出去的召回（0.0563 → 0.2343）也不在這張表 —— "
                    "它量的是「交不交得出去」，跟這兩欄不同口徑。",
                    "P@10 measures the same top-10 segment as nDCG@10 and moves with it; MAP@1000 belongs to the same "
                    "family as R@1000. The full four-column table is in Appendix H. Submitted recall (0.0563 → 0.2343) "
                    "is also absent here: it measures what we hand in, a different ruler."), {"color": MUTED})]],
               size=9.5)


def slide_arch_r(prs):
    """最終提交版 R 的完整管線。

    版面刻意分成上下兩塊：上面是「會重複的建池迴圈」，下面是「池定案之後各做一次」。
    先前把 ③ 追問跟 ①② 並排畫成三條同時發出的查詢，實際被反覆問「③ 到底接哪一條」——
    ③ 是迴圈的一部分，要畫在迴圈裡才看得懂。
    """
    s = frame(prs, L("R 的完整管線", "The full R pipeline"),
              L("上半是會重複的建池迴圈，下半是池定案之後的四個步驟",
                "The top half is a loop that builds the pool; the bottom half runs once the pool is final"),
              L("R 任務", "Task R"))
    tf = tb(s, MX, Inches(1.42), CW, Inches(0.2))
    rich(tf, [(L("淺綠 = 檢索　", "green = retrieval　"), {"size": 8.5, "color": ROLE["ret"][1], "bold": True}),
              (L("淺橘 = 模型　", "orange = model　"), {"size": 8.5, "color": ACCENT, "bold": True}),
              (L("白 = 純程式　", "white = deterministic code　"), {"size": 8.5, "color": MUTED}),
              (L("深色 = 輸入 / 輸出　", "dark = input / output　"), {"size": 8.5, "color": DARK, "bold": True}),
              (L("橘色線 = 迴圈　", "orange line = the loop　"), {"size": 8.5, "color": ACCENT, "bold": True}),
              (L("★ = 我們自己取的名稱，文獻上沒有這個方法",
                 "★ = our own name, not a method from the literature"), {"size": 8.5, "color": MUTED})],
         first=True, space_after=0)

    # ── 階段一：建池迴圈 ───────────────────────────────────────
    rect(s, Inches(0.52), Inches(1.66), Inches(12.28), Inches(2.48), fill=RGBColor(0xF4, 0xF6, 0xF6))
    tag(s, Inches(0.62), Inches(1.70), Inches(7.0),
        L("階段一 · 建池 —— 這一段會重複，最多 3 輪",
          "Stage 1 · building the pool — this repeats, up to 3 rounds"),
        size=9.5, color=MUTED)

    node(s, Inches(0.62), Inches(2.08), Inches(0.82), Inches(0.36), L("題目原文", "Topic"), "", "io", size=9)
    node(s, Inches(1.66), Inches(1.92), Inches(1.84), Inches(0.34),
         L("① Anchor BM25", "① Anchor BM25"), L("題目原文直接送", "the topic text, unchanged"),
         "prc", size=9, sub_size=7)
    node(s, Inches(1.66), Inches(2.36), Inches(1.84), Inches(0.34),
         L("② Query2Doc", "② Query2Doc"), L("模型先寫假想答案再查", "the model drafts an answer to search with"),
         "mdl", size=9, sub_size=7)
    arrow(s, Inches(1.44), Inches(2.26), Inches(1.66), Inches(2.09), color=RULE)
    arrow(s, Inches(1.44), Inches(2.26), Inches(1.66), Inches(2.53), color=RULE)
    for yy in (Inches(1.92), Inches(2.36)):
        node(s, Inches(3.66), yy, Inches(0.82), Inches(0.34), "BM25", "", "ret", size=9)
        arrow(s, Inches(3.50), yy + Inches(0.17), Inches(3.66), yy + Inches(0.17), color=RULE)
        tag(s, Inches(4.56), yy + Inches(0.05), Inches(0.70), "w = 1.0")
        arrow(s, Inches(4.48), yy + Inches(0.17), Inches(5.54), Inches(2.31), color=RULE)
    tag(s, Inches(3.54), Inches(2.78), Inches(2.2), L("每條各撈 5000 篇", "5000 documents each"))

    node(s, Inches(5.54), Inches(2.06), Inches(1.46), Inches(0.50),
         L("④ Weighted RRF", "④ Weighted RRF"), "Σ wᵢ / (60 + rankᵢ)", "prc", size=9.5, sub_size=7)
    node(s, Inches(7.28), Inches(2.06), Inches(1.38), Inches(0.50),
         L("候選池", "Candidate pool"), L("前 5000 篇", "top 5000"), "ret", size=9.5, sub_size=7)
    arrow(s, Inches(7.00), Inches(2.31), Inches(7.28), Inches(2.31), color=RULE)
    node(s, Inches(8.94), Inches(2.06), Inches(1.32), Inches(0.50),
         L("讀 5 篇", "Read 5 documents"), L("每篇讀前 200 行", "the first 200 lines of each"), "prc",
         size=9.5, sub_size=7)
    arrow(s, Inches(8.66), Inches(2.31), Inches(8.94), Inches(2.31), color=RULE)
    node(s, Inches(10.54), Inches(2.06), Inches(1.60), Inches(0.50),
         L("證據夠不夠", "Enough evidence?"), L("由模型判斷", "the model decides"), "mdl",
         size=9.5, sub_size=7)
    arrow(s, Inches(10.26), Inches(2.31), Inches(10.54), Inches(2.31), color=RULE)

    # 迴圈：不夠 → ③ 追問 → BM25 → 併回 ④（由右往左，看得出是「回去」）
    node(s, Inches(8.94), Inches(3.04), Inches(1.90), Inches(0.44),
         L("③ Follow-up queries", "③ Follow-up queries"),
         L("模型讀完文件後補的 · 每輪最多 3 條 · 權重 0.25",
           "issued after reading · ≤3 per round · weight 0.25"), "mdl", size=9, sub_size=7)
    node(s, Inches(7.62), Inches(3.04), Inches(1.10), Inches(0.44), "BM25 ×n", "", "ret", size=9)
    arrow(s, Inches(8.94), Inches(3.26), Inches(8.72), Inches(3.26), color=ACCENT)
    for a, b, hd in (((Inches(11.34), Inches(2.56)), (Inches(11.34), Inches(3.26)), False),
                     ((Inches(11.34), Inches(3.26)), (Inches(10.84), Inches(3.26)), True),
                     ((Inches(7.62), Inches(3.26)), (Inches(6.27), Inches(3.26)), False),
                     ((Inches(6.27), Inches(3.26)), (Inches(6.27), Inches(2.56)), True)):
        arrow(s, a[0], a[1], b[0], b[1], color=ACCENT, head=hd)
    tag(s, Inches(11.42), Inches(2.66), Inches(0.9), L("不夠", "not enough"),
        size=8, color=ACCENT, mono=False)
    tag(s, Inches(6.34), Inches(2.86), Inches(3.4),
        L("整個池重新合併一次（不是接在後面）", "the entire pool is re-fused — nothing is appended"),
        size=7.5, color=ACCENT, mono=False)

    # 出口：夠了 → 階段二
    for a, b, hd in (((Inches(11.90), Inches(2.56)), (Inches(11.90), Inches(3.78)), False),
                     ((Inches(11.90), Inches(3.78)), (Inches(1.62), Inches(3.78)), False),
                     ((Inches(1.62), Inches(3.78)), (Inches(1.62), Inches(4.32)), True)):
        arrow(s, a[0], a[1], b[0], b[1], color=RULE, head=hd)
    tag(s, Inches(1.80), Inches(3.58), Inches(4.4),
        L("夠了 → 候選池定案，進入階段二", "sufficient → the pool is final; go to stage 2"),
        size=8, mono=False)
    tag(s, Inches(6.60), Inches(3.58), Inches(6.0),
        L("實際跑出來：22 題各用 2–8 條查詢（中位 6），迴圈跑 1–3 輪，上限 12 篇",
          "In practice: 2–8 queries per topic (median 6), 1–3 rounds, at most 12 documents read"),
        size=7.5, mono=False)

    # ── 階段二：池定案之後，各做一次 ────────────────────────────
    rect(s, Inches(0.52), Inches(4.26), Inches(12.28), Inches(1.62), fill=RGBColor(0xF4, 0xF6, 0xF6))
    tag(s, Inches(0.62), Inches(4.30), Inches(8.0),
        L("階段二 · 候選池定案之後，以下四步依序各做一次",
          "Stage 2 · once the pool is final, these four run once each, in order"),
        size=9.5, color=MUTED)

    steps = [(Inches(0.68), L("⑤ Head reranking　前 100 名", "⑤ Head reranking　top 100"),
              L("pool rank ＋ cross-encoder ＋ dense\n三份名次再用 RRF 合併一次",
                "pool rank + cross-encoder + dense\nthe three rankings fused by RRF again"),
              L("動到　第 1–100 名", "applies to　rank 1–100"),
              L("其餘 4900 篇原封不動", "the other 4900 untouched"), "mdl"),
             (Inches(3.16), L("⑥ Facet splice ★　第 201 名之後", "⑥ Facet splice ★　rank 201 onward"),
              L("整段換成面向查詢建的另一個池", "the tail is swapped for a pool built from per-facet queries"),
              L("動到　第 201 名之後", "applies to　rank 201 onward"),
              L("前 200 名逐字保留", "the top 200 kept verbatim"), "prc"),
             (Inches(5.64), L("⑦ Deep-tail reranking ★　第 101 名之後", "⑦ Deep-tail reranking ★　rank 101 onward"),
              L("用交叉編碼器，對象是 ⑥ 換完的那一份", "with the cross-encoder, applied to ⑥'s output"),
              L("動到　第 101 名之後", "applies to　rank 101 onward"),
              L("前 100 名原序保護", "the top 100 keeps its order"), "mdl"),
             (Inches(8.12), L("⑧ Variable-depth selection ★", "⑧ Variable-depth selection ★"),
              L("τ = 0.20　k = #{分數 ≥ τ × 該題最高分}", "τ = 0.20　k = #{score ≥ τ × best}"),
              L("每題　100–1000 篇", "per topic　100–1000 rows"),
              L("分數取自 ⑦ 之前的池", "scores come from the pool before ⑦"), "prc")]
    for i2, (bx, t1, t2, rng, foot, role) in enumerate(steps):
        node(s, bx, Inches(4.60), Inches(2.26), Inches(0.62), t1, t2, role, size=9.5, sub_size=7)
        tag(s, bx + Inches(0.04), Inches(5.28), Inches(2.3), rng, size=8, color=ACCENT)
        tag(s, bx + Inches(0.04), Inches(5.46), Inches(2.3), foot, size=7.5, mono=False)
        if i2:
            arrow(s, bx - Inches(0.22), Inches(4.91), bx, Inches(4.91), color=RULE)
    node(s, Inches(10.60), Inches(4.68), Inches(1.28), Inches(0.46),
         L("提交檔", "Run file"), L("每題 k 篇", "k rows per topic"), "io", size=9, sub_size=7)
    arrow(s, Inches(10.38), Inches(4.91), Inches(10.60), Inches(4.91), color=RULE)

    star_notes(s, Inches(6.00),
               [[(L("⑥ 是「換掉」不是「合併」。", "⑥ replaces, it does not merge. "), {"bold": True}),
                 (L("第 201 名之後整段被面向查詢的池取代。面向查詢不進 ④ 的合併，所以 ⑥ 對前 10 名的貢獻恆為零；"
                    "而且 22 題裡有 7 題根本沒生出面向查詢，⑥ 對那些題等於沒做。",
                    "Everything after rank 200 is swapped for the facet pool. Facet queries never enter the ④ fusion, "
                    "so ⑥ contributes exactly zero to top-10 quality — and on 7 of the 22 topics none are produced, "
                    "so ⑥ does nothing there."), {"color": MUTED})],
                [(L("⑦ 和 ⑧ 是離線後處理。", "⑦ and ⑧ are offline post-processing. "), {"bold": True}),
                 (L("pipeline 跑完之後另外用兩支腳本做的，所以版本設定檔裡看不到它們。"
                    "⑧ 讀的是 ⑦ 之前那份池的分數，所以做不做 ⑦，k 都一樣。",
                    "Two scripts run over the saved pool afterwards, so neither appears in the version config. ⑧ reads "
                    "the pool before ⑦, so ⑦ cannot change k."), {"color": MUTED})]],
               size=9.5)


def slide_arch_rag(prs):
    """最終提交版 RAG 的完整管線。

    這張圖曾經漏掉三件實際有跑的事 —— 錯在只查主 repo 的 policy，
    但這一版是跑 .w5fork 分支、走 sidecar，開關記在 config.json 的 layers 裡：
        layers.rerank    = true   → sidecar /rerank，depth 300，失敗原序放行
        layers.passages  = true   → sidecar /passages，max_passages 3；前 200 行只是退路
        layers.checklist = .w5fork/checklist-dev22.jsonl
    sidecar 那條路徑不寫 fusion_scores.json，所以「沒有那個檔就是沒重排」的推論是錯的。
    """
    s = frame(prs, L("RAG 的完整管線", "The full RAG pipeline"),
              L("上半是湊證據的迴圈，下半是寫完之後的四個步驟",
                "The top half is the evidence loop; the bottom half runs once the evidence is in"),
              L("RAG 任務", "Task RAG"))
    tf = tb(s, MX, Inches(1.42), CW, Inches(0.2))
    rich(tf, [(L("淺綠 = 檢索　", "green = retrieval　"), {"size": 8.5, "color": ROLE["ret"][1], "bold": True}),
              (L("淺橘 = 模型　", "orange = model　"), {"size": 8.5, "color": ACCENT, "bold": True}),
              (L("白 = 純程式　", "white = deterministic code　"), {"size": 8.5, "color": MUTED}),
              (L("深色 = 輸入 / 輸出　", "dark = input / output　"), {"size": 8.5, "color": DARK, "bold": True}),
              (L("橘色線 = 迴圈　", "orange line = the loop　"), {"size": 8.5, "color": ACCENT, "bold": True}),
              (L("虛線 = 前置產生的輸入", "dashed = input produced before the run"), {"size": 8.5, "color": MUTED})],
         first=True, space_after=0)

    # ── 階段一：湊證據的迴圈 ──────────────────────────────────
    rect(s, Inches(0.52), Inches(1.66), Inches(12.28), Inches(2.52), fill=RGBColor(0xF4, 0xF6, 0xF6))
    tag(s, Inches(0.62), Inches(1.70), Inches(7.0),
        L("階段一 · 湊證據 —— 這一段會重複，最多 6 輪",
          "Stage 1 · gathering evidence — this repeats, up to 6 rounds"),
        size=9.5, color=MUTED)

    node(s, Inches(0.60), Inches(2.24), Inches(0.80), Inches(0.36), L("題目原文", "Topic"), "", "io", size=9)
    head = [(Inches(1.48), L("① BM25", "① BM25"),
             L("題目原文直接查，撈 1000 篇", "the topic text as-is, depth 1000"), "ret"),
            (Inches(2.98), L("①b MiniLM 重排", "①b MiniLM rerank"),
             L("融合後的前 300 名，失敗原序放行", "top-300 of the fused pool, fail-open"), "mdl"),
            (Inches(4.48), L("② 讀 12 篇", "② read 12 documents"),
             L("每篇抽最相關的 3 段（整篇掃過）", "top-3 relevant passages per doc (whole doc scanned)"), "prc"),
            (Inches(5.98), L("③ 證據夠不夠", "③ enough evidence?"),
             L("由模型判斷", "the model decides"), "mdl")]
    for i, (bx, lab, sub_, role) in enumerate(head):
        node(s, bx, Inches(2.16), Inches(1.38), Inches(0.56), lab, sub_, role, size=9, sub_size=6.5)
        arrow(s, bx - Inches(0.14) if i else Inches(1.40), Inches(2.44), bx, Inches(2.44), color=RULE)
    tag(s, Inches(1.48), Inches(2.78), Inches(5.6),
        L("★ 只讀 12 篇是刻意的：讀 86 篇那版引用掉到 18.3%。前 200 行只是抽段失敗時的退路",
          "★ reading only 12 is deliberate: at 86 the citation rate fell to 18.3%. The first-200-lines read is only a fallback"),
        size=8, color=ACCENT, mono=False)

    # 迴圈
    node(s, Inches(7.62), Inches(3.06), Inches(1.94), Inches(0.46),
         L("查詢合法性檢查", "query legality check"),
         L("4–12 詞 · 不重複 · 無程式碼符號 · 最多 3 條",
           "4–12 words · no duplicates · no code symbols · at most 3"), "prc", size=9, sub_size=6.8)
    node(s, Inches(9.74), Inches(3.06), Inches(1.62), Inches(0.46),
         L("併回原來的池", "fuse back into the pool"),
         L("新查詢權重 0.25，整池重算", "new queries weight 0.25, pool re-fused"), "prc", size=9, sub_size=6.8)
    node(s, Inches(11.54), Inches(3.06), Inches(1.18), Inches(0.46),
         L("④ 再讀 10 篇", "④ read 10 more"), L("上限 60 篇", "60 at most"), "ret", size=9, sub_size=6.8)
    for a, b, hd in (((Inches(7.02), Inches(2.72)), (Inches(7.02), Inches(3.29)), False),
                     ((Inches(7.02), Inches(3.29)), (Inches(7.62), Inches(3.29)), True),
                     ((Inches(9.56), Inches(3.29)), (Inches(9.74), Inches(3.29)), True),
                     ((Inches(11.36), Inches(3.29)), (Inches(11.54), Inches(3.29)), True),
                     ((Inches(12.13), Inches(3.06)), (Inches(12.13), Inches(2.44)), False),
                     ((Inches(12.13), Inches(2.44)), (Inches(7.36), Inches(2.44)), True)):
        arrow(s, a[0], a[1], b[0], b[1], color=ACCENT, head=hd)
    tag(s, Inches(7.10), Inches(2.80), Inches(1.5), L("不夠 → 出查詢", "not enough → queries"),
        size=8, color=ACCENT, mono=False)
    tag(s, Inches(8.40), Inches(2.20), Inches(3.6),
        L("讀完回到 ③ 再判斷（最多 6 輪）", "back to ③ and judge again (≤6 rounds)"),
        size=7.5, color=ACCENT, mono=False)

    # 前置產生的面向檢查表：餵給 ③ 的判斷與 ⑤ 的寫作
    node(s, Inches(1.48), Inches(3.28), Inches(2.80), Inches(0.40),
         L("面向檢查表（開跑前離線產生）", "Offline facet checklist"),
         L("每題一份，不是流程中的步驟", "generated per topic before the run"), "io", size=8, sub_size=6.5)
    for a, b, hd in (((Inches(2.88), Inches(3.28)), (Inches(2.88), Inches(3.02)), False),
                     ((Inches(2.88), Inches(3.02)), (Inches(6.30), Inches(3.02)), False),
                     ((Inches(6.30), Inches(3.02)), (Inches(6.30), Inches(2.72)), True),
                     ((Inches(2.20), Inches(3.68)), (Inches(2.20), Inches(4.46)), True)):
        arrow(s, a[0], a[1], b[0], b[1], color=MUTED, dash=True, head=hd)
    tag(s, Inches(4.42), Inches(3.34), Inches(3.0),
        L("③ 對照它判斷還缺什麼 · ⑤ 依它分段", "③ judges against it · ⑤ writes to it"),
        size=7.5, mono=False)

    # 出口
    for a, b, hd in (((Inches(6.66), Inches(2.72)), (Inches(6.66), Inches(3.94)), False),
                     ((Inches(6.66), Inches(3.94)), (Inches(1.10), Inches(3.94)), False),
                     ((Inches(1.10), Inches(3.94)), (Inches(1.10), Inches(4.46)), True)):
        arrow(s, a[0], a[1], b[0], b[1], color=RULE, head=hd)
    tag(s, Inches(1.24), Inches(3.74), Inches(3.0),
        L("夠了 → 開始寫", "sufficient → start writing"), size=8, mono=False)
    tag(s, Inches(5.10), Inches(3.74), Inches(7.4),
        L("實際跑出來：16 題模型說「夠了」就停，6 題讀滿 60 篇；每題讀 12–60 篇（中位 56）",
          "In practice: 16 topics stopped when the model said “enough”, 6 hit the 60-document cap; 12–60 read per topic (median 56)"),
        size=7.5, mono=False)

    # ── 階段二 ────────────────────────────────────────────────
    rect(s, Inches(0.52), Inches(4.30), Inches(12.28), Inches(1.52), fill=RGBColor(0xF4, 0xF6, 0xF6))
    tag(s, Inches(0.62), Inches(4.34), Inches(8.0),
        L("階段二 · 證據夠了之後，以下各做一次",
          "Stage 2 · once the evidence is in, these run once each"),
        size=9.5, color=MUTED)

    node(s, Inches(0.68), Inches(4.62), Inches(2.52), Inches(0.62), L("⑤ 寫答案", "⑤ Dense writing"),
         L("所有證據一次進上下文、不分批\n每寫一句先指定一篇來源",
           "all evidence in context at once, never batched\na source is named before each sentence"),
         "mdl", size=9.5, sub_size=7)
    node(s, Inches(3.42), Inches(4.76), Inches(0.92), Inches(0.34), L("⑦ 修剪", "⑦ Trim"), "", "prc", size=8.5)
    arrow(s, Inches(3.20), Inches(4.93), Inches(3.42), Inches(4.93), color=RULE)
    node(s, Inches(4.56), Inches(4.62), Inches(2.52), Inches(0.62), L("⑥ 逐句驗證改寫", "⑥ Verify & revise"),
         L("每批 20 句，驗證失敗保留原句\n1301 句：816 不動、480 改寫、5 刪掉",
           "batches of 20; a failed batch keeps the original\n1301 sentences: 816 kept, 480 rewritten, 5 dropped"),
         "mdl", size=9.5, sub_size=7)
    arrow(s, Inches(4.34), Inches(4.93), Inches(4.56), Inches(4.93), color=RULE)
    node(s, Inches(7.30), Inches(4.76), Inches(0.92), Inches(0.34), L("⑦ 修剪", "⑦ Trim"), "", "prc", size=8.5)
    arrow(s, Inches(7.08), Inches(4.93), Inches(7.30), Inches(4.93), color=RULE)
    node(s, Inches(8.44), Inches(4.62), Inches(2.34), Inches(0.62), L("⑧ 引用重排序", "⑧ Citation reorder"),
         L("依支持強度由強到弱排序\n（官方 validation rule）",
           "citations ordered strongest-first\n(official validation rule)"),
         "prc", size=9.5, sub_size=7)
    arrow(s, Inches(8.22), Inches(4.93), Inches(8.44), Inches(4.93), color=RULE)
    node(s, Inches(11.00), Inches(4.72), Inches(1.20), Inches(0.44), "JSONL",
         L("格式嚴格檢查", "strict validation"), "io", size=9, sub_size=7)
    arrow(s, Inches(10.78), Inches(4.93), Inches(11.00), Inches(4.93), color=RULE)

    tag(s, Inches(0.68), Inches(5.40), Inches(12.0),
        L("⑦ 修剪到 1020 詞在兩個地方各做一次 —— 寫完一次，逐句驗證之後再一次（改寫會加限定詞、句子變長）。"
          "實際輸出 723–1019 詞，中位 1001 詞；每題引用 12–30 篇。",
          "⑦ trims to 1020 words at two points: after writing, and again after verification (rewriting adds hedges). "
          "Output runs 723–1019 words, median 1001; 12–30 references per topic."),
        size=8, mono=False)

    star_notes(s, Inches(5.94),
               [[(L("檢索端就是一個 BM25、一個迴圈、一層 MiniLM 重排，沒有別的。",
                    "One BM25, one loop, one MiniLM rerank — nothing else on the retrieval side. "), {"bold": True}),
                 (L("錨定查詢是題目原文、不經改寫，也沒有面向查詢 —— 所有的進步都來自怎麼讀和怎麼寫。",
                    "The anchor query is the topic text verbatim and there are no facet queries — the gains came from "
                    "how we read and how we write."), {"color": MUTED})],
                [(L("要不要再讀由模型判斷，但它出的查詢合不合法是程式檢查的。",
                    "The model decides whether to read more; whether its queries are legal is checked in code. "), {"bold": True}),
                 (L("不是再問模型一次 —— 這是它能同時拿到高涵蓋度與 97% 引用支持率的關鍵。",
                    "Not by asking the model again — that split is what holds coverage and 97% citation support together."),
                  {"color": MUTED})]],
               size=9.5)


def slide_status(prs):
    s = frame(prs, L("現在的狀態與下一步", "Where we are and what is next"),
              L("已定案的、還沒定的", "Settled, and not yet settled"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("兩份提交檔都已產出、格式零錯誤；擋在前面的只剩官方 119 題跑完",
                      "Both runs are produced and validate cleanly; the only thing left is the official 119-topic run"))
    y += Inches(0.36)

    half = Inches(5.86)
    right = MX + half + Inches(0.38)

    tf = tb(s, MX, y, half, Inches(0.28))
    para(tf, L("已定案", "Settled"), size=14, color=DARK, bold=True, first=True, space_after=8)
    tf = tb(s, MX, y + Inches(0.38), half, Inches(2.0))
    for i, parts in enumerate([
        [(L("R", "R"), {"bold": True}),
         (L("　排行榜加兩層重排、看分數決定每題交幾篇。22 題共 13232 列、18 種相異的 k，格式檢查零錯誤。",
            "　fused pool, two tiers of reranking, score-based cutoff. 13232 rows over 22 topics, 18 distinct values of k, zero format errors."),
          {"color": MUTED})],
        [(L("RAG", "RAG"), {"bold": True}),
         (L("　一次寫完、逐句驗證、引用重排序。22 題、最長 1019 詞，格式檢查零錯誤。",
            "　one dense writing pass, per-sentence verification, citation reordering. 22 topics, longest answer 1019 words, zero format errors."),
          {"color": MUTED})],
        [(L("同學的排序先驗", "A teammate's ranking prior"), {"bold": True}),
         (L("　不採用。表面上 +0.002，但換算下來是 22 題的前 10 名總共多 1 篇；三份 qrels 的方向是 −1 / +4 / 0，"
            "逐題 6 勝 14 敗，六次隨機切半沒有一次同向。",
            "　not adopted. It looks like +0.002, but that works out to one extra document across the top-10 of all 22 topics; "
            "the three qrels disagree (−1 / +4 / 0), it wins 6 topics and loses 14, and none of six random half-splits agree."),
          {"color": MUTED})],
    ]):
        rich(tf, [("—　", {"color": MUTED})] + parts, size=11.5, first=(i == 0), space_after=9, line=1.4)

    tf = tb(s, right, y, half, Inches(0.28))
    para(tf, L("還沒定 / 往下的題目", "Open questions"), size=14, color=DARK, bold=True, first=True, space_after=8)
    tf = tb(s, right, y + Inches(0.38), half, Inches(2.4))
    for i, parts in enumerate([
        [(L("官方 119 題正式跑", "The official 119-topic run"), {"bold": True}),
         (L("　唯一擋在提交前面的事。正式題目沒有答案可以自評，所以所有設定必須先在這 22 題上定案。",
            "　the only thing blocking submission. The official topics have no qrels, so every setting had to be fixed on these 22 first."),
          {"color": MUTED})],
        [(L("相關文件現在的分佈", "Where the relevant documents are"), {"bold": True}),
         (L("　27.9% 在前 1000 名（拿得到分）、19.1% 在 1001–5000 名（在池子裡但交不出去）、"
            "52.9% 從沒被撈到。這輪證明多加查詢改寫對第三塊無效。",
            "　27.9% in the top 1000 (scored), 19.1% between 1001 and 5000 (in the pool, not submitted), "
            "52.9% never retrieved. This round showed that more query rewriting does nothing for the third group."),
          {"color": MUTED})],
        [(L("池子的天花板", "The ceiling of the pool"), {"bold": True}),
         (L("　撈 5000 篇時能拿到的召回上限是 0.4895。要再往上就得換檢索後端，不是再調參數。",
            "　recall over the whole 5000-document pool caps at 0.4895. Going past that means changing the retrieval backend, not tuning parameters."),
          {"color": MUTED})],
    ]):
        rich(tf, [("—　", {"color": MUTED})] + parts, size=11.5, first=(i == 0), space_after=9, line=1.4)


# ── 附錄 ──────────────────────────────────────────────────────────────
def sec_appendix(prs):
    section_page(prs, "3", L("附錄", "Appendix"),
                 L("逐版細節、完整指標、參數出處、名詞對照",
                   "Per-version detail, full metrics, parameter provenance, and a glossary"))


def slide_appendix_r(prs):
    s = frame(prs, L("附錄 K · R 的逐版細節", "Appendix K · per-version detail, task R"),
              L("每一版改了什麼、關鍵設定，以及沒選它的理由",
                "What each version changed, its key settings, and why it is not the one we ship"),
              L("附錄", "Appendix"))
    booktabs(s, MX, Inches(1.72), CW,
             [["", L("改了什麼", "What changed"), L("關鍵設定", "Key settings"),
               L("為什麼沒選它", "Why it is not the one we ship")],
              [L("起點", "V0"), L("原題目直接查", "query as-is"),
               L("池深 1000、不重排", "pool 1000, no reranking"),
               L("前 10 名品質 0.6155，全線最低", "top-10 quality 0.6155, the lowest on the line")],
              [L("第 1 版", "V1"), L("模型改寫查詢、池深 5000、前 100 名重排",
                                     "LLM query rewriting, pool 5000, rerank top-100"),
               L("重排深度 100、合併常數 60", "rerank depth 100, RRF constant 60"),
               L("它是後面所有版本的底，本身沒被淘汰", "it is the base every later version builds on")],
              [L("第 2 版", "V2"), L("檢索與第 1 版完全相同，只換生成端",
                                     "retrieval identical to V1; only the generation side changed"),
               L("檢索參數 0 項變動", "zero retrieval parameters changed"),
               L("跟第 1 版差 nDCG@10 +0.024，就是重跑噪音的量級 —— 檢索沒動、池子卻不同，"
                 "因為模型追問的查詢每次都不一樣",
                 "nDCG@10 +0.024 against V1 — the size of the rerun noise. Retrieval was untouched; the pool differs "
                 "only because the follow-up queries are never the same twice")],
              [L("第 3 版", "V3"), L("面向查詢另建一池補後段", "aspect queries build a second pool for the tail"),
               L("凍結前 200 名、面向池深 1000", "freeze top 200, aspect pool depth 1000"),
               L("直接換會把前段弄壞：前 100 名品質從 0.633 掉到 0.47，所以才需要凍結",
                 "splicing without the freeze wrecks the head: top-100 quality drops from 0.633 to 0.47")],
              [L("第 4 版", "V4"), L("檢索與第 3 版相同，只換寫答案的模型",
                                     "same retrieval as V3, only the writer model changed"),
               L("檢索設定與第 3 版完全相同", "retrieval settings identical to V3"),
               L("檢索沒動，四個指標也幾乎沒動（nDCG@10 +0.0016）—— 版本之間的差距就是這麼小",
                 "retrieval untouched and none of the four metrics moved (nDCG@10 +0.0016) — that is how small the version gaps are")],
              [L("現在這版", "Current"), L("整池深度重排 ＋ 看分數決定交幾篇",
                                           "deep rerank of the whole pool + score-based cutoff"),
               L("門檻 0.20、夾在 4–1000 篇", "threshold 0.20, clamped to 4–1000"),
               L("交出去的召回 0.2343，是前一版的 4.2 倍", "submitted recall 0.2343, 4.2× the previous version")]],
             col_w=[1.5, 3.2, 2.8, 4.7], size=10.5, hi=(5,), row_h=0.52)

    tf = tb(s, MX, Inches(6.10), CW, Inches(0.8))
    rich(tf, [(L("兩個實作上的已知缺口，這裡一起說明：",
                 "Two known gaps in the implementation, stated here for completeness: "), {"bold": True}),
              (L("其一，面向查詢在這 22 題裡有 7 題完全沒生出來（已跑完的官方題目裡也有 18 題），"
                 "那些題目的第 3 版等於沒作用。其二，深度重排與看分數決定篇數是離線後處理，"
                 "不在版本設定檔裡 —— 版本檔裡的門檻仍然是舊值。",
                 "First, the aspect queries fail to generate on 7 of the 22 topics (and on 18 official topics so far), so V3 "
                 "is a no-op on those. Second, the deep rerank and the score-based cutoff are offline post-processing "
                 "steps, not part of the version config file — which still carries the old threshold."), {"color": MUTED})],
         size=11, first=True, space_after=0)


def slide_appendix_rag(prs):
    s = frame(prs, L("附錄 L · RAG 的逐版細節", "Appendix L · per-version detail, task RAG"),
              L("含那五種沒有效果的修補方式", "Including the five patching schemes that did not work"),
              L("附錄", "Appendix"))
    booktabs(s, MX, Inches(1.72), CW,
             [["", L("改了什麼", "What changed"), L("關鍵設定", "Key settings"),
               L("學到什麼", "What we learned")],
              [L("起點", "V0"), L("查一次、一次寫完、關鍵字檢查引用",
                                  "retrieve once, write once, keyword-check the citations"),
               L("沒有分批閱讀，也沒有追問", "no batched reading, no follow-up"),
               L("關鍵字比對抓不出「寫完才補的引用」", "keyword matching cannot catch citations attached after the fact")],
              [L("第 1 版", "V1"), L("拆面向分開查、分開寫，禁止刪句",
                                     "split into aspects, search and write each, deletions forbidden"),
               L("每題讀 86 篇", "86 documents per topic"),
               L("涵蓋度翻倍，引用支持率掉到 18.3% —— 讀太多會讓句子貼不回任何一篇",
                 "coverage doubles, citation support falls to 18.3% — reading too much makes sentences untraceable")],
              [L("第 2 版", "V2"), L("寫完之後逐句驗證、撐不住就改寫",
                                     "verify every sentence afterwards, rewrite the failures"),
               L("每批 20 句、驗證失敗保留原句", "batches of 20, failures keep the original"),
               L("引用救回來了，涵蓋度掉 0.10。同一條路試了五種修補方式，全部同一個結果",
                 "citations recovered, coverage down 0.10. Five patching schemes, the same outcome every time")],
              [L("第 3 版", "V3"), L("換寫法：所有證據一次給，一句配一個引用",
                                     "new approach: all evidence at once, one source per sentence"),
               L("讀 12 篇，每篇抽最相關的 3 段", "12 documents read, top-3 relevant passages each"),
               L("讀得少七倍，兩個指標同時上升 —— 問題出在寫法不在讀量",
                 "seven times less reading and both metrics rise — the problem was the writing, not the reading")],
              [L("現在這版", "Current"), L("模型自己判斷夠不夠、不夠就追問再讀",
                                           "the model judges sufficiency and follows up on its own"),
               L("起始 12 篇 / 每輪 10 篇 / 最多 6 輪 / 上限 60 篇",
                 "start 12 / +10 per round / 6 rounds / cap 60"),
               L("涵蓋度 +0.05 而引用沒掉，逐題 14 勝 3 敗 —— 唯一沒有取捨的改動",
                 "+0.05 coverage at no cost to citations, 14 wins and 3 losses — the only change with no trade-off")]],
             col_w=[1.5, 3.3, 2.7, 4.7], size=10.5, hi=(4,), row_h=0.56)

    tf = tb(s, MX, Inches(5.94), CW, Inches(0.9))
    rich(tf, [(L("那五種修補方式分別是：", "The five patching schemes were: "), {"bold": True}),
              (L("放寬引用比對的標準、只驗證有標引用的句子、驗證失敗就整句刪掉、"
                 "把驗證改成兩輪、以及讓模型自己重寫整段。五種的曲線一模一樣 —— "
                 "引用支持率每拉高 10 個百分點，涵蓋度就掉 0.02 到 0.03。這才是我們決定改寫法的理由。",
                 "loosening the citation match, verifying only sentences that carry a citation, deleting failed "
                 "sentences outright, running verification twice, and letting the model rewrite whole paragraphs. "
                 "All five trace the same curve — every 10 points of citation support costs 0.02 to 0.03 of coverage. "
                 "That curve is why we changed the writing instead."), {"color": MUTED})],
         size=11, first=True, space_after=0)


def slide_appendix_depth(prs):
    s = frame(prs, L("附錄 N · 完整的深度指標表", "Appendix N · full depth metrics"),
              L("三種召回的口徑不同，彼此不能相減", "Three notions of recall, none of them comparable with the others"),
              L("附錄", "Appendix"))
    tf = tb(s, MX, Inches(1.58), CW, Inches(0.26))
    para(tf, L("① 候選池的深度階梯 —— 2000 篇以上只是診斷用，實際不會這樣交",
               "① Recall as the pool deepens — beyond 2000 this is diagnostic only, not something we submit"),
         size=10.5, color=MUTED, first=True, space_after=0)
    booktabs(s, MX, Inches(1.86), CW,
             [[L("候選池", "Pool"), "@10", "@50", "@100", "@200", "@500", "@750", "@1000", "@2000", "@3000", "@5000"],
              [L("現在這版（含整池重排）", "current (with deep rerank)"),
               "0.0140", "0.0589", "0.0977", "0.1512", "0.2417", "0.2827", "0.3159", "0.4012", "0.4512", "0.4895"],
              [L("同一池但不做整池重排", "same pool, no deep rerank"),
               "0.0140", "0.0589", "0.0977", "0.1504", "0.2313", "0.2667", "0.2937", "0.3736", "0.4258", "0.4895"],
              [L("第 2 版", "V2"), "0.0138", "0.0572", "0.0955", "0.1497", "0.2290", "0.2722", "0.3067", "0.3972", "0.4551", "0.5297"],
              [L("第 3 版", "V3"), "0.0139", "0.0574", "0.0957", "0.1505", "0.2300", "0.2697", "0.3005", "0.3805", "0.4319", "0.4938"],
              [L("第 1 版", "V1"), "0.0136", "0.0572", "0.0952", "0.1437", "0.2180", "0.2611", "0.2945", "0.3813", "0.4383", "0.5155"]],
             col_w=[3.4] + [1.3] * 10, size=9.5, hi=(0,), num_cols=tuple(range(1, 11)), row_h=0.30)
    tf = tb(s, MX, Inches(4.02), CW, Inches(0.4))
    rich(tf, [(L("前 100 名以內三行完全相同", "The first three rows are identical up to rank 100"), {"bold": True}),
              (L("（整池重排會保留前 100 名的原序），差異從第 200 名才開始。第 2 版的 @5000 最高，"
                 "但 @1000 輸給重排後的現行版 —— 進得了池子不等於排得進前段。",
                 " (the deep rerank preserves the head), and the differences only start at 200. V2 has the best @5000 "
                 "yet loses at @1000 to the current reranked version — being in the pool is not the same as being near the top."),
               {"color": MUTED})],
         size=11, first=True, space_after=0)

    tf = tb(s, MX, Inches(4.58), Inches(5.9), Inches(0.26))
    para(tf, L("② 整池在 1000 篇深度的完整指標", "② Full metrics for the pool truncated at 1000"),
         size=10.5, color=MUTED, first=True, space_after=0)
    booktabs(s, MX, Inches(4.86), Inches(5.9),
             [[L("候選池", "Pool"), "nDCG@10", "Recall", "MAP", "P@10"],
              [L("現在這版", "current"), "0.7456", "0.3159", "0.1764", "0.9076"],
              [L("不做整池重排", "no deep rerank"), "0.7456", "0.2937", "0.1711", "0.9076"]],
             col_w=[2.4, 1.5, 1.4, 1.4, 1.4], size=10.5, hi=(0,), num_cols=(1, 2, 3, 4), row_h=0.28)

    tf = tb(s, Inches(7.06), Inches(4.58), Inches(5.5), Inches(0.26))
    para(tf, L("③ 實際提交檔（k 每題不同，不可跟 ①② 相減）",
               "③ The actual run file (k varies per topic — not comparable with ① or ②)"),
         size=10.5, color=MUTED, first=True, space_after=0)
    booktabs(s, Inches(7.06), Inches(4.86), Inches(5.5),
             [[L("提交檔", "Run"), L("平均 k", "mean k"), "nDCG@10", "Recall@k", "MAP"],
              [L("最初（固定 47 篇）", "original, fixed 47"), "47", "0.7414", "0.0563", "0.0514"],
              [L("看分數決定 k", "score-based k"), "601", "0.7456", "0.2204", "0.1389"],
              [L("＋整池重排（提交版）", "+ deep rerank (ours)"), "601", "0.7456", "0.2343", "0.1432"],
              [L("每題都交 1000 篇（未採用）", "fixed 1000 (not used)"), "1000", "0.7456", "0.3159", "0.1764"]],
             col_w=[3.0, 1.1, 1.3, 1.3, 1.1], size=10.5, hi=(2,), num_cols=(1, 2, 3, 4), row_h=0.28)

    tf = tb(s, MX, Inches(6.52), CW, Inches(0.4))
    rich(tf, [(L("最後一列為什麼不採用：", "Why the last row is not what we submit: "), {"bold": True}),
              (L("它比現行版多 0.082 召回，但 22 題就只剩一種 k。官方明文要求提交深度要隨題目變動、"
                 "不要為了湊 10 / 100 / 1000 這種整數而硬補文件 —— 全部交滿 1000 篇正好踩在這條規定上。",
                 "it gains 0.082 recall but leaves all 22 topics with one value of k. The rules ask for a variable "
                 "depth and say not to pad a run to reach a conventional cutoff such as 10, 100 or 1000."), {"color": MUTED})],
         size=11, first=True, space_after=0)


def slide_appendix_params(prs):
    s = frame(prs, L("附錄 O · 每個參數是哪來的", "Appendix O · where each parameter came from"),
              L("哪些量過、哪些沿用慣例、哪些沒測過",
                "Which were measured, which follow convention, which were never tested"),
              L("附錄", "Appendix"))
    y = takeaway(s, L("只有左邊那一欄是量出來的；中間是沿用慣例，右邊是沒測過的初值",
                      "Only the left column was measured; the middle follows convention, the right was never tested"))
    y += Inches(0.38)

    cols = [
        (L("量過的", "Measured"),
         L("在這 22 題上掃過或比過的", "swept or compared on the 22 dev topics"), GREEN,
         [L("切點門檻 0.20 —— 掃過 0.10 到 0.50", "cutoff threshold 0.20 — swept 0.10 to 0.50"),
          L("交叉編碼器與池順序 1:1 合併 —— 比過 1:1、1:2、以及完全用交叉編碼器",
            "cross-encoder fused 1:1 with the pool — compared against 1:2 and against pure cross-encoder"),
          L("RAG 那四個讀取上限 —— 一起放大與分開放大都試過",
            "the four RAG reading limits — tried both together and one at a time"),
          L("三份 qrels 取平均 —— 因為單一份的方向會互相矛盾",
            "averaging three qrels — because any single one disagrees with the others")]),
        (L("沿用慣例", "Convention"),
         L("文獻或官方規定的預設值", "defaults from the literature or the task rules"), MUTED,
         [L("合併常數 60 —— RRF 原論文的預設", "RRF constant 60 — the default from the original paper"),
          L("改寫查詢重複 5 次 —— Query2Doc 論文的做法", "repeat the rewritten query 5× — as in the Query2Doc paper"),
          L("交叉編碼器輸入長度 512 —— 模型本身的上限", "cross-encoder input length 512 — the model's own limit"),
          L("答案上限 1024 詞 —— 官方規定，我們留 4 個詞的餘裕",
            "answer capped at 1024 words — a task rule; we leave 4 words of headroom")]),
        (L("沒測過", "Never tested"),
         L("沿用初值，是已知的風險", "inherited initial values — a known risk"), ACCENT,
         [L("前段重排深度 100、凍結前 200 名、面向池深 1000",
            "rerank depth 100, freeze the top 200, aspect pool depth 1000"),
          L("追問查詢權重 0.25、三軌重排的權重",
            "follow-up query weight 0.25, and the three reranker weights"),
          L("RAG 的起始 12 篇 / 每輪 10 篇 / 最多 6 輪 / 上限 60 篇（只確認過要一起放大）",
            "RAG's start-12 / +10-per-round / 6-rounds / cap-60 (we only confirmed they must move together)"),
          L("每篇抽 3 段、重排前 300 名、驗證每批 20 句",
           "the 3-passage cut, the 300-document rerank depth and the 20-sentence batch")]),
    ]
    cw = Inches(3.85)
    for i, (title, sub, color, items) in enumerate(cols):
        cx = MX + i * (cw + Inches(0.42))
        rect(s, cx, y, cw, Pt(3.0), fill=color)
        tf = tb(s, cx, y + Inches(0.14), cw, Inches(0.3))
        para(tf, title, size=15, color=DARK, bold=True, first=True, space_after=2)
        para(tf, sub, size=10, color=MUTED, space_after=0)
        tf = tb(s, cx, y + Inches(0.78), cw, Inches(3.2))
        for j, it in enumerate(items):
            rich(tf, [("·　", {"color": color, "bold": True}), (it, {"color": MUTED})],
                 size=11, first=(j == 0), space_after=11, line=1.35)

    tf = tb(s, MX, Inches(6.18), CW, Inches(0.7))
    rich(tf, [(L("右邊那一欄是目前的實際狀況。",
                 "The right-hand column is where things actually stand. "), {"bold": True}),
              (L("有兩個版本檔（重排深度改成 300、凍結改成 900）已經寫好但從來沒跑過 —— "
                 "在只有 22 題、重跑噪音 0.0224 的情況下，掃這些參數量不出可信的差別，"
                 "時間拿去確認提交格式與跑正式題目比較划算。",
                 "Two config files — rerank depth 300 and freeze 900 — were written and never run. With only 22 topics "
                 "and a rerun noise of 0.0224, sweeping these would not produce a difference we could trust, so the "
                 "time went into validating the submission format and running the official topics instead."),
               {"color": MUTED})],
         size=11.5, first=True, space_after=0)


def slide_glossary(prs):
    s = frame(prs, L("附錄 P · 名詞對照", "Appendix P · glossary"),
              L("報告中出現的名詞，各一句解釋", "One sentence for each term used in this talk"),
              L("附錄", "Appendix"))
    rows = [
        (L("BM25", "BM25"),
         L("最老牌的檢索方法，只看字面上的詞有沒有重疊。非常快，但同義詞、換句話說就抓不到。",
           "The classic retrieval method: it only matches overlapping words. Very fast, but it misses synonyms and paraphrases.")),
        (L("交叉編碼器（Cross-Encoder）", "Cross-encoder"),
         L("把題目和一篇文件一起讀進去、直接輸出「這篇有多相關」。比 BM25 準很多，但每一篇都要跑一次模型，所以只能用在候選階段。",
           "A model that reads the question and one document together and scores relevance directly. Far more accurate than BM25, but it costs one model call per document, so it can only run on a candidate list.")),
        (L("倒數排名融合（RRF）", "Reciprocal Rank Fusion (RRF)"),
         L("把好幾份排行榜合成一份的方法：每份榜上排第 r 名的文件得到 1/(60+r) 分，加起來重排。只看名次不看分數，所以不同來源的分數尺度不一樣也能合併。",
           "A way to merge several ranked lists: a document at rank r on a list earns 1/(60+r), and the sums are re-sorted. It uses only ranks, so lists with incomparable score scales can still be combined.")),
        (L("Query2Doc（模型改寫查詢）", "Query2Doc"),
         L("先讓模型針對題目寫一段「假想的答案」，再拿那段文字去查。因為答案的用字跟文件的用字比較像，題目的用字不像。",
           "Have the model draft a hypothetical answer to the question, then search with that text — because an answer is worded like the documents, whereas a question is not.")),
        (L("池順序", "Pool order"),
         L("步驟 ④ 合併好的那份名次。它代表「好幾條查詢都認同這篇」，但依據仍然只是字面重疊。",
           "The ranking from step ④. It means several queries agreed on this document — but that agreement is "
           "still based on wording overlap alone.")),
        (L("向量相似度（Dense）", "Vector similarity (dense)"),
         L("題目和文件各自轉成一串數字（用 bge-m3），再比距離。意思相近的數字串就接近，所以抓得到換句話說。"
           "文件那串可以事先算好所以很快 —— 但模型沒同時看過兩邊，分不出「相關」和「有回答到」。",
           "Question and document are each turned into a list of numbers (bge-m3) and the distance compared. "
           "Similar meanings give similar lists, so paraphrases are caught, and the document side can be "
           "precomputed. But the model never sees the two together, so it cannot tell “on topic” from “answers it”.")),
        (L("nDCG@10", "nDCG@10"),
         L("前 10 名的排序品質。越前面的位置權重越重，所以把好文件從第 9 名搬到第 2 名是有分的。",
           "The quality of the top 10, weighted so earlier positions count more — moving a good document from rank 9 to rank 2 earns credit.")),
        (L("召回（Recall）", "Recall"),
         L("所有該找到的相關文件裡，我們實際交出去的佔幾成。跟排序無關，只看有沒有交。",
           "Of all the relevant documents that exist, the fraction we actually submitted. Order does not matter — only whether it is in the file.")),
        (L("答案涵蓋度", "Answer coverage"),
         L("判官先列出這一題「該講到的重點」，再看我們的答案講到了幾成。",
           "The judge first lists the points the answer ought to make, then measures how many of them our answer covers.")),
        (L("引用支持率", "Citation support"),
         L("答案裡有幾成的句子，真的被它自己標的那篇文件支持。官方驗證規則要求引用依支持強度排序（每句最多 3 個），所以最有力的排第一。",
           "The fraction of sentences genuinely supported by the source they cite. The validation rules require "
           "citations sorted by support strength (at most three per sentence), so the strongest goes first.")),
    ]
    y = Inches(1.62)
    for i, (term, desc) in enumerate(rows):
        h = max(text_h([(desc, {})], CW - Inches(3.15), size=10.5, line=1.30), Inches(0.24))
        tf = tb(s, MX, y, Inches(3.0), h)
        para(tf, term, size=11.5, color=DARK, bold=True, first=True, space_after=0, line=1.25)
        tf = tb(s, MX + Inches(3.15), y, CW - Inches(3.15), h)
        para(tf, desc, size=10.5, color=MUTED, first=True, space_after=0, line=1.30)
        y += h + Inches(0.16)
        if i < len(rows) - 1:
            rect(s, MX, y - Inches(0.09), CW, Pt(0.5), fill=RULE)


# ══════════════════════════════════════════════════════════════════════
def build(lang: str) -> str:
    global LANG, FRAMES, BODY_PT, BODY_LINE
    LANG, FRAMES = lang, []
    # 同一句話英文比中文長，行數也多；字級小半級、行距收一點，兩份才排得進同一個版面
    BODY_PT, BODY_LINE = (12.0, 1.42) if lang == "zh" else (11.0, 1.34)

    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H

    # 主線 12 頁 —— 口頭 8 分鐘的上限。順序就是講的順序，不要在這裡加東西；
    # 想多講什麼就把它放進附錄，被問到再翻。
    title_page(prs)
    slide_tasks(prs)
    sec_r(prs);   slide_arch_r(prs);   slide_r_findings(prs)
    sec_rag(prs); slide_arch_rag(prs); slide_rag_findings(prs)
    slide_data(prs)
    slide_status(prs)
    global MAIN_FRAMES
    MAIN_FRAMES = len(FRAMES)

    # 附錄 —— 不主動翻。逐版的完整推理放最前面，最常被問到。
    sec_appendix(prs)
    slide_r_insight1(prs);     slide_r_insight2(prs)
    slide_rag_insight1(prs);   slide_rag_insight2(prs);  slide_rag_insight3(prs)
    slide_queries(prs)
    slide_methods(prs)
    slide_k(prs)
    slide_r_table(prs);        slide_rag_table(prs)
    slide_appendix_r(prs);     slide_appendix_rag(prs)
    slide_measure(prs);        slide_appendix_depth(prs)
    slide_appendix_params(prs); slide_glossary(prs)

    finalize(prs)
    out = OUT.format(lang=lang)
    prs.save(out)
    return out


def main() -> int:
    for lang in ("zh", "en"):
        out = build(lang)
        prs = Presentation(out)
        print(f"寫出 {out}｜{len(prs.slides._sldIdLst)} 張投影片")
    return 0


if __name__ == "__main__":
    sys.exit(main())
