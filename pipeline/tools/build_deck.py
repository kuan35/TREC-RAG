#!/usr/bin/env python3
"""產生 TREC RAG 2026 開發歷程簡報（.pptx）。

    /home/intern/miniconda3/bin/python tools/build_deck.py

內容依 SLIDE_BRIEF.md 的結構與硬規則，數字全部取自 VERSIONS.md（不重算）。

為什麼用原生圖形而不是貼 SVG
----------------------------
架構圖用 python-pptx 的 shape 畫，不是把 docs/figures/*.html 的 SVG 轉成點陣圖貼上。
這樣簡報可以直接在 PowerPoint 裡改文字、搬位置、換配色 —— 而貼圖只能整張重做。
節點配色沿用 docs/figures 的角色慣例：綠=輸入/輸出、藍=中間產物、黃=模型元件、白=確定性處理。
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.oxml.ns import qn
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from deck_notes import NOTES, QA, TIMING, TRIM_FIRST  # noqa: E402

OUT = "docs/slides/CFDA_TREC_RAG_2026.pptx"
NOTES_OUT = "docs/slides/SPEAKER_NOTES.md"

INK      = RGBColor(0x1A, 0x1D, 0x21)
SOFT     = RGBColor(0x4E, 0x55, 0x5D)
FAINT    = RGBColor(0x85, 0x8E, 0x97)
RULE     = RGBColor(0xC9, 0xD1, 0xD8)
HL       = RGBColor(0xB0, 0x34, 0x2C)
GOOD     = RGBColor(0x1F, 0x7A, 0x4D)
WARN     = RGBColor(0xA5, 0x66, 0x1C)
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
BAND     = RGBColor(0xF2, 0xF5, 0xF7)

# 角色配色照 RAG-Stack（arXiv 2608.03487）Fig. 5 的 legend 慣例：
#   紫 = 檢索側元件、黃 = 模型側元件（LLM / 重排器）、白 = 確定性處理、綠 = 輸入輸出。
# in/dat/llm/prc 是舊命名，保留給尚未改風格的圖用。
ROLE = {
    "in":  (RGBColor(0xD6,0xEB,0xD9), RGBColor(0x4F,0x80,0x58)),
    "dat": (RGBColor(0xD6,0xE4,0xF4), RGBColor(0x3F,0x6C,0x9E)),
    "llm": (RGBColor(0xFB,0xF0,0xC4), RGBColor(0xB9,0x9A,0x2E)),
    "prc": (WHITE,                    RGBColor(0x8D,0x96,0x9F)),
    "ret": (RGBColor(0xDA,0xD7,0xF0), RGBColor(0x7A,0x70,0xB8)),
    "mdl": (RGBColor(0xFB,0xF0,0xC4), RGBColor(0xB9,0x9A,0x2E)),
    "srv": (RGBColor(0xF6,0xD9,0xDF), RGBColor(0xB9,0x6C,0x7C)),
}
STAR  = RGBColor(0xC2, 0x41, 0x0C)
TINT  = {"a": RGBColor(0xF1,0xEF,0xFA), "b": RGBColor(0xEA,0xF3,0xF7),
         "c": RGBColor(0xFD,0xF6,0xE3), "d": RGBColor(0xEF,0xF6,0xEF)}

LATIN, EA = "Calibri", "Microsoft JhengHei"
MONO_LATIN, MONO_EA = "Consolas", "Microsoft JhengHei"

W, H = Inches(13.333), Inches(7.5)
TOTAL = 21


def _typeface(run, latin, ea):
    """python-pptx 只設 latin typeface，中文要另外塞 <a:ea>，否則 PowerPoint 會用預設字體。"""
    rPr = run._r.get_or_add_rPr()
    for tag, face in (("a:latin", latin), ("a:ea", ea), ("a:cs", latin)):
        for old in rPr.findall(qn(tag)):
            rPr.remove(old)
        el = rPr.makeelement(qn(tag), {"typeface": face})
        rPr.append(el)


def tb(slide, x, y, w, h, *, anchor=MSO_ANCHOR.TOP, wrap=True):
    x, y, w, h = (Emu(int(v)) for v in (x, y, w, h))
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return tf


def para(tf, text, *, size=12, color=SOFT, bold=False, mono=False, first=False,
         space_before=0, space_after=3, align=PP_ALIGN.LEFT, line=1.35, bullet=None):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line
    if bullet:
        text = f"{bullet}  {text}"
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    _typeface(r, MONO_LATIN if mono else LATIN, MONO_EA if mono else EA)
    return p


def rich(tf, parts, *, size=12, first=False, space_before=0, space_after=3, line=1.35):
    """parts = [(文字, {size/color/bold/mono}), ...] —— 同一段裡混排強調。"""
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line
    for text, sty in parts:
        r = p.add_run()
        r.text = text
        r.font.size = Pt(sty.get("size", size))
        r.font.bold = sty.get("bold", False)
        r.font.color.rgb = sty.get("color", SOFT)
        _typeface(r, MONO_LATIN if sty.get("mono") else LATIN,
                  MONO_EA if sty.get("mono") else EA)
    return p


def slide(prs, n, kicker, title, section):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    tf = tb(s, Inches(0.62), Inches(0.42), Inches(12.1), Inches(0.26))
    para(tf, kicker, size=10.5, color=FAINT, first=True, space_after=0)
    tf = tb(s, Inches(0.62), Inches(0.74), Inches(12.1), Inches(0.62))
    para(tf, title, size=27, color=INK, bold=True, first=True, space_after=0, line=1.1)
    # 頁尾
    tf = tb(s, Inches(0.62), Inches(6.95), Inches(6), Inches(0.24))
    para(tf, section, size=9, color=FAINT, first=True, space_after=0)
    tf = tb(s, Inches(11.0), Inches(6.95), Inches(1.75), Inches(0.24))
    para(tf, f"{n} / {TOTAL}", size=9, color=FAINT, first=True, space_after=0,
         align=PP_ALIGN.RIGHT, mono=True)
    return s


def note(slide, x, y, w, h, parts, *, size=11.5, accent=WARN):
    """左側色條的重點框。h 要自己估，PowerPoint 不會回報文字實際高度。"""
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, Emu(26000), h)
    bar.fill.solid(); bar.fill.fore_color.rgb = accent
    bar.line.fill.background(); bar.shadow.inherit = False
    tf = tb(slide, x + Inches(0.16), y, w - Inches(0.16), h)
    rich(tf, parts, size=size, first=True, space_after=0)
    return tf


def takeaway(slide, text, *, delta=Inches(0.46)):
    """標題底下那一句放大的結論。

    口頭報告時觀眾是由上往下讀的，結論放在最後一行沒人看得到。
    這個函式要在該頁所有內容都畫完之後才呼叫 —— 它會先把標題以下、頁尾以上的
    東西整體往下推 delta，再把結論句填進空出來的位置。
    """
    for sh in slide.shapes:
        if sh.top is not None and Inches(1.40) <= sh.top < Inches(6.9):
            sh.top = sh.top + delta
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, X, Inches(1.44), Emu(30000), Inches(0.38))
    bar.fill.solid(); bar.fill.fore_color.rgb = HL
    bar.line.fill.background(); bar.shadow.inherit = False
    tf = tb(slide, X + Inches(0.18), Inches(1.42), CW - Inches(0.18), Inches(0.42),
            anchor=MSO_ANCHOR.MIDDLE)
    para(tf, text, size=17, color=INK, bold=True, first=True, space_after=0, line=1.15)
    return tf


def table(slide, x, y, w, rows, *, col_w=None, size=11, header=True, hi=(),
          num_cols=(), row_h=0.28):
    """rows[0] 是表頭。hi = 要標紅的資料列索引（0-based，不含表頭）。"""
    nr, nc = len(rows), len(rows[0])
    shape = slide.shapes.add_table(nr, nc, x, y, w, Inches(row_h * nr))
    t = shape.table
    if col_w:
        total = sum(col_w)
        for i, cw in enumerate(col_w):
            t.columns[i].width = Emu(int(w * cw / total))
    for ri, row in enumerate(rows):
        t.rows[ri].height = Inches(row_h)
        for ci, val in enumerate(row):
            cell = t.cell(ri, ci)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = BAND if (header and ri == 0) else WHITE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.space_before = p.space_after = Pt(0)
            is_num = ci in num_cols
            p.alignment = PP_ALIGN.RIGHT if is_num else PP_ALIGN.LEFT
            r = p.add_run(); r.text = str(val)
            hdr = header and ri == 0
            is_hi = (not hdr) and ((ri - (1 if header else 0)) in hi)
            r.font.size = Pt(size - 1 if hdr else size)
            r.font.bold = hdr or is_hi
            r.font.color.rgb = FAINT if hdr else (HL if is_hi else INK if is_num else SOFT)
            _typeface(r, MONO_LATIN if is_num else LATIN, MONO_EA if is_num else EA)
    return shape


def box(slide, x, y, w, h, label, sub="", role="prc", *, hi=False, size=11, sub_size=8.5):
    x, y, w, h = (Emu(int(v)) for v in (x, y, w, h))
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    sh.adjustments[0] = 0.08
    fill, line = ROLE[role]
    sh.fill.solid(); sh.fill.fore_color.rgb = fill
    sh.line.color.rgb = HL if hi else line
    sh.line.width = Pt(2.0 if hi else 0.9)
    sh.shadow.inherit = False
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    para(tf, label, size=size, color=INK, first=True, space_after=0,
         align=PP_ALIGN.CENTER, line=1.1)
    if sub:
        para(tf, sub, size=sub_size, color=SOFT, space_after=0,
             align=PP_ALIGN.CENTER, line=1.05)
    return sh


def arrow(slide, x1, y1, x2, y2, *, color=None, dash=False, head=True):
    # 呼叫端常寫 y + h/2，Python 3 的 / 會產生 float；EMU 必須是整數，
    # 否則寫出來的 XML 是 "2176271.0"，PowerPoint 解析失敗（python-pptx 讀回時也會炸）。
    x1, y1, x2, y2 = (Emu(int(v)) for v in (x1, y1, x2, y2))
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    c.line.color.rgb = color or FAINT
    c.line.width = Pt(1.0)
    ln = c.line._get_or_add_ln()
    if head:
        for tag, attrs in (("a:tailEnd", {"type": "triangle", "w": "sm", "len": "sm"}),):
            for old in ln.findall(qn(tag)):
                ln.remove(old)
            ln.append(ln.makeelement(qn(tag), attrs))
    if dash:
        for old in ln.findall(qn("a:prstDash")):
            ln.remove(old)
        ln.append(ln.makeelement(qn("a:prstDash"), {"val": "dash"}))
    return c


def caption(slide, y, text, *, x=Inches(0.62), w=Inches(12.1)):
    tf = tb(slide, x, y, w, Inches(0.5))
    rich(tf, text, size=10, first=True, space_after=0, line=1.3)


def legend(slide, x, y):
    items = [("輸入 / 輸出", "in"), ("中間產物", "dat"), ("模型元件", "llm"), ("確定性處理", "prc")]
    cx = x
    for label, role in items:
        fill, line = ROLE[role]
        sw = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, cx, y + Inches(0.03), Inches(0.16), Inches(0.11))
        sw.fill.solid(); sw.fill.fore_color.rgb = fill
        sw.line.color.rgb = line; sw.line.width = Pt(0.75); sw.shadow.inherit = False
        tf = tb(slide, cx + Inches(0.22), y, Inches(1.25), Inches(0.2))
        para(tf, label, size=9, color=FAINT, first=True, space_after=0)
        cx += Inches(1.55)


def stage_frame(slide, x, y, w, h, title):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    sh.fill.background()
    sh.line.color.rgb = RULE; sh.line.width = Pt(0.75)
    sh.line._get_or_add_ln().append(
        sh.line._get_or_add_ln().makeelement(qn("a:prstDash"), {"val": "dash"}))
    sh.shadow.inherit = False
    tf = tb(slide, x + Inches(0.09), y + Inches(0.05), w - Inches(0.2), Inches(0.2))
    para(tf, title, size=8.5, color=FAINT, first=True, space_after=0, mono=True)
    return sh


def band(slide, x, y, w, h, title, tint="a"):
    """RAG-Stack 式的分組：淡底色圓角區塊 ＋ 左上角 ★ 標題（不是虛線框）。"""
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Emu(int(x)), Emu(int(y)),
                                Emu(int(w)), Emu(int(h)))
    sh.adjustments[0] = 0.04
    sh.fill.solid(); sh.fill.fore_color.rgb = TINT[tint]
    sh.line.fill.background(); sh.shadow.inherit = False
    tf = tb(slide, x + Inches(0.12), y + Inches(0.06), w - Inches(0.2), Inches(0.22))
    para(tf, f"★ {title}", size=9.5, color=STAR, bold=True, first=True, space_after=0)
    return sh


def flow(slide, x1, y1, x2, y2, label="", *, star=False, dash=False):
    """帶標籤的箭頭 —— RAG-Stack 在箭頭上標流過去的是什麼（Retrieval[query] 那種）。"""
    arrow(slide, x1, y1, x2, y2, color=STAR if star else None, dash=dash)
    if label:
        tf = tb(slide, Emu(int(min(x1, x2))), Emu(int(min(y1, y2) - Inches(0.2))),
                Emu(int(abs(x2 - x1) + Inches(1.2))), Inches(0.18))
        para(tf, label, size=7.5, color=STAR if star else FAINT, first=True,
             space_after=0, mono=True)


def minimap(slide, x, y, hi, note_text):
    """七段管線縮圖，hi 是要高亮的階段序號（1-based）。"""
    # 順序照程式碼，不是照直覺：融合 → 前100 三軌重排 → splice → 深度 CE → 切點。
    # Core Facet 不進 Stage 2 的加權 RRF，它另建一池只換 201–5000 名。
    stages = [("①", "錨點 BM25", "prc"), ("②", "Query2Doc", "llm"), ("③", "迴圈追問", "llm"),
              ("④", "加權 RRF", "prc"), ("⑤", "三軌重排 前100", "llm"),
              ("⑥", "facet 池 + splice", "llm"), ("⑥b", "深度 CE", "llm"),
              ("⑦", "變動 k 切點", "prc")]
    bw, bh, gap = Inches(0.74), Inches(0.42), Inches(0.12)
    tf = tb(slide, x, y, Inches(7.5), Inches(0.2))
    para(tf, note_text, size=9, color=FAINT, first=True, space_after=0, mono=True)
    top = y + Inches(0.26)
    for i, (num, label, role) in enumerate(stages):
        bx = x + i * (bw + gap)
        on = (i + 1) in hi
        box(slide, bx, top, bw, bh, num, label, role, hi=on, size=9, sub_size=7.5)
        if i < len(stages) - 1:
            arrow(slide, bx + bw, top + bh / 2, bx + bw + gap, top + bh / 2)
    return top + bh



def rag_minimap(slide, x, y, hi, note_text):
    """RAG 那條線的管線縮圖，hi 是要高亮的階段序號（1-based）。"""
    stages = [("①", "查一次", "prc"), ("②", "重排候選", "llm"), ("③", "讀文件", "prc"),
              ("④", "判斷夠不夠", "llm"), ("⑤", "追問再讀", "llm"),
              ("⑥", "寫答案", "llm"), ("⑦", "逐句驗證", "llm"), ("⑧", "修剪輸出", "prc")]
    bw, bh, gap = Inches(0.74), Inches(0.42), Inches(0.12)
    tf = tb(slide, x, y, Inches(7.5), Inches(0.2))
    para(tf, note_text, size=9, color=FAINT, first=True, space_after=0, mono=True)
    top = y + Inches(0.26)
    for i, (num, label, role) in enumerate(stages):
        bx = x + i * (bw + gap)
        box(slide, bx, top, bw, bh, num, label, role, hi=(i + 1) in hi, size=9, sub_size=7.5)
        if i < len(stages) - 1:
            arrow(slide, bx + bw, top + bh / 2, bx + bw + gap, top + bh / 2)
    return top + bh

# ══════════════════════════════════════════════════════════════════════
#  投影片
# ══════════════════════════════════════════════════════════════════════
X = Inches(0.62)
CW = Inches(12.1)
BODY_Y = Inches(1.52)
HALF = Inches(5.86)
RIGHT = Inches(6.86)


def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H







    # ── 1 封面 ──────────────────────────────────────────────
    s = prs.slides.add_slide(prs.slide_layouts[6])
    tf = tb(s, X, Inches(1.5), CW, Inches(0.3))
    para(tf, "TREC 2026 Retrieval-Augmented Generation Track", size=11, color=FAINT,
         first=True, space_after=0, mono=True)
    tf = tb(s, X, Inches(1.95), Inches(11), Inches(1.6))
    para(tf, "從 V0 到提交檔", size=40, color=INK, bold=True, first=True, space_after=4, line=1.05)
    para(tf, "開發歷程、每一步的理由，與最終選版", size=20, color=SOFT, space_after=0, line=1.2)
    tf = tb(s, X, Inches(3.9), Inches(11), Inches(0.4))
    para(tf, "CFDA Lab　·　整合 pipeline　·　dev22 快照 2026-08-06", size=12, color=FAINT,
         first=True, space_after=0)

    cards = [("R 任務", "VFs-deep", "nDCG@10 0.7456 · Recall@k 0.2343"),
             ("RAG 任務", "W5c-pilot", "V_strict 0.4656 · FS 97.0%"),
             ("量測基準", "22 題", "dev22 · 三份 umbrela qrels 平均"),
             ("提交截止", "08-08", "正式提交為官方 119 題")]
    cx = X
    for i, (t, v, sub) in enumerate(cards):
        sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, cx, Inches(4.6), Inches(2.85), Inches(1.0))
        sh.fill.solid(); sh.fill.fore_color.rgb = WHITE
        sh.line.color.rgb = RULE; sh.line.width = Pt(0.75); sh.shadow.inherit = False
        tf = sh.text_frame
        tf.margin_left = tf.margin_right = Inches(0.14)
        tf.margin_top = Inches(0.1); tf.margin_bottom = Inches(0.06)
        para(tf, t, size=9.5, color=FAINT, first=True, space_after=2, mono=True)
        para(tf, v, size=18, color=HL if i < 2 else INK, bold=True, space_after=2, mono=True)
        para(tf, sub, size=8.5, color=FAINT, space_after=0)
        cx += Inches(3.08)

    note(s, X, Inches(5.9), CW, Inches(0.5),
         [("全篇數字都是 dev22 的結果，不是正式成績。", {"bold": True, "color": INK}),
          ("正式要交的 119 題沒有 qrels、跑完無法自評 —— 所以所有配置必須先在 dev22 上定案。", {})],
         size=12)

    # ── 2 任務定義 ──────────────────────────────────────────
    s = slide(prs, 2, "任務定義", "兩份獨立提交，兩套指標，互不相關", "第一段 · 問題與基準")
    table(s, X, BODY_Y, CW,
          [["任務", "交什麼", "主指標", "評分器"],
           ["R（檢索）", "TREC run 檔，逐題變動深度", "nDCG@10、Recall", "tools/full_metrics.py（離線免費）"],
           ["RAG（生成）", "JSONL 答案 ＋ 句級引用", "V_strict、FS%", "eval/ragdoll_evaluate.py（需呼叫判官模型）"]],
          col_w=[2, 4, 2.6, 4], size=12, row_h=0.38)
    tf = tb(s, X, Inches(3.05), CW, Inches(0.9))
    rich(tf, [("2026 取消了 AG 單獨任務，只剩這兩個。官方 RAG 評分是", {}),
              ("兩套並行", {"bold": True, "color": INK}),
              ("：AutoNuggetizer 的 nugget rubric ＋ ", {}),
              ("系統兩兩對打", {"bold": True, "color": INK}),
              ("，而 Validation Rules 明文要求 ", {}),
              ("Answer claims must be supported by cited references", {"mono": True, "color": INK}),
              ("。", {})], size=13, first=True)
    note(s, X, Inches(4.4), CW, Inches(1.15),
         [("一個版本在兩個任務上的表現沒有相關性。", {"bold": True, "color": INK, "size": 14}),
          ("\nVFs 是 R 任務第一名（nDCG@10 0.7414），RAG 任務卻排第 43（V_strict 0.3939）。", {"size": 13}),
          ("\n挑版本必須分開挑 —— 這是整份簡報所有比較的前提。", {"bold": True, "color": INK, "size": 13})],
         size=13)
    takeaway(s, "同一個版本在兩個任務上的表現沒有相關性 —— 兩邊必須分開挑版本")

    # ── 3 量測規則 ──────────────────────────────────────────
    s = slide(prs, 3, "量測規則", "先講怎麼量，後面的比較才有意義", "第一段 · 問題與基準")
    tf = tb(s, X, BODY_Y, HALF, Inches(0.3))
    para(tf, "① nDCG 一律用 rel≥2", size=15, color=INK, bold=True, first=True, space_after=0)
    tf = tb(s, X, Inches(1.88), HALF, Inches(0.3))
    para(tf, "umbrela 判官給 0–3 分，「相關」從哪一級算起是自己選的：", size=12, first=True, space_after=0)
    table(s, X, Inches(2.24), HALF, [["門檻", "意思", "VFs nDCG@10"],
                                     ["rel≥1", "有提到就算", "0.7563"],
                                     ["rel≥2", "有回答到才算", "0.7414"]],
          col_w=[2, 4, 3], size=12, hi=(1,), num_cols=(2,), row_h=0.3)
    note(s, X, Inches(3.45), HALF, Inches(1.5),
         [("這裡出過錯：", {}), ("ndcg_at()", {"mono": True, "color": INK}),
          (" 的門檻曾寫死 ", {}), (">0", {"mono": True, "color": INK}),
          ("，而同表的 recall/MAP 都用 ", {}), ("thr=2", {"mono": True, "color": INK}),
          (" —— ", {}), ("一張表兩把尺", {"bold": True, "color": INK}),
          ("。已修，現在 thr 是必填，漏傳會直接報錯。", {})], size=12)

    tf = tb(s, RIGHT, BODY_Y, HALF, Inches(0.3))
    para(tf, "② 兩條噪音底線", size=15, color=INK, bold=True, first=True, space_after=0)
    tf = tb(s, RIGHT, Inches(1.88), HALF, Inches(0.3))
    rich(tf, [("小於這個的差異", {}), ("不能講成改進", {"bold": True, "color": INK}), ("：", {})],
         size=12, first=True)
    table(s, RIGHT, Inches(2.24), HALF, [["噪音", "數值", "怎麼量的"],
                                         ["判官噪音（RAG）", "0.019", "同一份逐字元相同的答案送判官三次"],
                                         ["重跑噪音（R）", "0.0224", "同一版同設定重跑"]],
          col_w=[3, 1.8, 5], size=11.5, num_cols=(1,), row_h=0.36)
    note(s, RIGHT, Inches(3.6), HALF, Inches(1.35),
         [("R 任務 28 個版本的全距只有 0.0323。", {"bold": True, "color": INK}),
          ("\n除了頭尾，中間那二十幾版統計上分不出高下 —— 這決定了第二段的結論：換版本不是重點。", {})],
         size=12)
    takeaway(s, "小於 0.0224（R）或 0.019（RAG）的差異，一律不算改進")

    # ── 4 R 演進總覽 ───────────────────────────────────────
    s = slide(prs, 4, "R 的版本演進", "五個版本，接下來一頁講一個", "第二段 · R 任務")
    steps = [("起點", "原題目直接查\n撈回來就交", "ret"),
             ("第 1 版", "改寫查詢、撈深一點\n前 100 名重排", "mdl"),
             ("第 2 版", "再多幾種\n查詢寫法", "mdl"),
             ("第 3 版", "另外建一池補後段\n前 200 名凍結", "prc"),
             ("現在這版", "放開交的篇數\n重排延伸到整池", "srv")]
    bw, gap = Inches(2.16), Inches(0.34)
    cx = X
    for i, (name, what, role) in enumerate(steps):
        box(s, cx, Inches(2.5), bw, Inches(1.0), name, what, role, size=13, sub_size=9.5)
        if i < len(steps) - 1:
            arrow(s, cx + bw, Inches(3.0), cx + bw + gap, Inches(3.0))
        cx += bw + gap
    tf = tb(s, X, Inches(3.9), CW, Inches(0.9))
    rich(tf, [("前四版都在改檢索", {"bold": True, "color": INK}),
              ("：換查詢寫法、撈深一點、多建一個池子。", {})], size=13, first=True, space_after=8)
    rich(tf, [("最後一版一行檢索都沒改", {"bold": True, "color": HL}),
              ("，只是把本來就撈到的東西排好、交出去 —— 而它是唯一讓召回大幅上升的一版。", {})],
         size=13, space_after=0)
    note(s, X, Inches(5.05), CW, Inches(1.0),
         [("每一頁的格式都一樣：", {"bold": True, "color": INK, "size": 13}),
          ("上面是這一版的管線圖（改到的地方會標紅），中間寫做了什麼、看到什麼，"
           "右邊是數字。最後一頁把五版放在一起比。", {"size": 12.5})], size=13)
    takeaway(s, "前四版在改檢索，最後一版只改「交出去多少」—— 而那才是有效的")

    # ── 5 起點 ────────────────────────────────────────
    s = slide(prs, 5, "起點", "原題目直接查，撈回來就交", "第二段 · R 任務")
    minimap(s, X, BODY_Y, {1, 4}, "只用 ① 錨點查詢，池深 1000，沒有任何重排")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("題目原文直接送檢索，撈 1000 篇，照原順序交出去。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("撈得淺，而且撈回來的順序完全沒動過 —— 這兩件事下一版一起處理。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["撈得到的（前 1000 名）", "0.2635"],
           ["前 10 名的品質", "0.6155"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "起點：撈得淺、又不重排")

    # ── 6 第 1 版 ────────────────────────────────────────
    s = slide(prs, 6, "第 1 版", "唯一一次真的推動指標的改動", "第二段 · R 任務")
    minimap(s, X, BODY_Y, {2, 4, 5}, "加 ② 模型改寫查詢、池深開到 5000、⑤ 前 100 名重新排過")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("三件事一起做：讓模型把題目改寫成一段假想答案再去查、池深 1000 → 5000、前 100 名用三個模型重新排序。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("前 10 名的品質跳了 0.105。之後 27 個版本加起來都不如這一步的十分之一。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["撈得到的（前 1000 名）", "0.2635 → 0.2945"],
           ["前 10 名的品質", "0.6155 → 0.7202"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "整條線唯一一次超過誤差的改動")

    # ── 7 第 2 版 ────────────────────────────────────────
    s = slide(prs, 7, "第 2 版", "從查詢面繼續拿，但拿不動了", "第二段 · R 任務")
    minimap(s, X, BODY_Y, {1, 2, 3, 4}, "① ② ③ 再多幾種查詢寫法、④ 調融合權重")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("池深已經到頂，只能從查詢面想辦法 —— 再加幾種改寫方式，並調整多路結果合併的權重。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("撈得到的數字是全線最高，但逐題比對是 11 勝 11 敗，而且幾乎全部的好處都來自 22 題裡的同一題 —— 換一批題目就不見了，所以沒選它。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["撈得到的（前 1000 名）", "0.2945 → 0.3067"],
           ["前 10 名的品質", "0.7202 → 0.7408"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "看起來最高，但好處全來自單一一題")

    # ── 8 第 3 版 ────────────────────────────────────────
    s = slide(prs, 8, "第 3 版", "另外建一池補後段，前段要保護", "第二段 · R 任務")
    minimap(s, X, BODY_Y, {6}, "⑥ Core Facet 另外生 14 條查詢建一個獨立的池，只換 201–5000 名")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("把題目拆成幾個面向，各自去查，建成第二個池子補後段。但直接換會把前段弄壞，所以前 200 名凍結不動。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("補後段有效（前 5000 名 22 題全勝），但前段排序會被弄壞 —— 前 100 名的品質從 0.633 掉到 0.47，所以才需要凍結。之後只換了寫答案的模型，檢索沒動，前 10 名品質 0.7414。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["撈得到的（前 5000 名）", "0.441 → 0.532"],
           ["撈得到的（前 1000 名）", "0.3067 → 0.3005"],
           ["前 10 名的品質", "0.7408 → 0.7389"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "補後段有效，但前段必須凍結保護")

    # ── 9 現在這版 ────────────────────────────────────────
    s = slide(prs, 9, "現在這版", "這週做的兩件事 —— 都沒有改檢索", "第二段 · R 任務")
    minimap(s, X, BODY_Y, {7, 8}, "⑥b 重排延伸到整個池、⑦ 放開每題交的篇數")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("第一，每題交的篇數從 47 篇放開到 100–1000 篇。第二，重新排序從只做前 100 名延伸到整個池子。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("檢索一行都沒改。那些文件本來就在池子裡，只是以前沒被交出去。不能再往上放 —— 官方規定每題交的篇數要不一樣，全部交滿 1000 篇算違規。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["實際交出去的召回", "0.0563 → 0.2204"],
           ["再加上重排延伸", "0.2204 → 0.2343"],
           ["撈得到的（前 1000 名）", "0.2937 → 0.3159"],
           ["前 10 名的品質", "0.7456"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "召回變 4.2 倍，而且一行檢索程式都沒改")

    # ── 10 R 版本演進 ───────────────────────────────────────
    s = slide(prs, 10, "R · 五個版本總比較", "把剛才五頁放在一起看", "第二段 · R 任務")
    table(s, X, BODY_Y, CW,
          [["", "這一版做了什麼（白話）", "撈得到的\n（前 1000 名）", "前 10 名\n的品質", "實際交出去\n的召回"],
           ["起點", "原題目直接查，只撈 1000 篇，撈回來不重排", "0.2635", "0.6155", "—"],
           ["第 1 版", "讓模型改寫查詢、改撈 5000 篇、前 100 名重新排過", "0.2945", "0.7202", "—"],
           ["第 2 版", "再多幾種查詢寫法", "0.3067", "0.7408", "—"],
           ["第 3 版", "另外建一個池子補後段（前 200 名保護不動）", "0.3005", "0.7389", "—"],
           ["第 4 版", "檢索端跟第 3 版一樣，只把生成端換乾淨", "0.2937", "0.7414", "0.0563"],
           ["＋放開篇數", "每題交的篇數從 47 篇放開到 100–1000 篇", "0.2937", "0.7456", "0.2204"],
           ["現在這版", "重排從前 100 名延伸到整個池子", "0.3159", "0.7456", "0.2343"]],
          col_w=[1.9, 6.1, 2.2, 1.9, 2.2], size=11.5, hi=(5, 6), num_cols=(2, 3, 4), row_h=0.36)
    note(s, X, Inches(4.62), Inches(6.1), Inches(1.1),
         [("前五版之間分不出高下。", {"bold": True, "color": INK, "size": 13}),
          ("\n前 10 名的品質從第 1 版之後就沒再動過 —— 彼此差不到 0.01，"
           "而同一版重跑兩次本來就會差 0.0224。", {"size": 12})], size=13)
    note(s, Inches(6.9), Inches(4.62), Inches(5.8), Inches(1.1),
         [("這週做的是最後兩列。", {"bold": True, "color": INK, "size": 13}),
          ("\n檢索一行都沒改，交出去的召回從 0.0563 變成 0.2343 —— 4.2 倍。"
           "後面三頁講這兩件事。", {"size": 12})], size=13)
    note(s, X, Inches(5.92), CW, Inches(0.44),
         [("最能說明前五版問題的一件事：", {"bold": True, "color": INK, "size": 12.5}),
          ("第 3 版換到第 4 版，檢索完全沒動、只換了寫答案的模型，"
           "前 10 名品質就差了 0.032 —— 比五個版本之間的差距還大。", {"size": 12.5})],
         size=12.5, accent=STAR)
    takeaway(s, "前五版差距小於重跑誤差；真正的改變是最後兩列，而它沒動到檢索")

    # ── 11 RAG 演進總覽 ────────────────────────────────────
    s = slide(prs, 11, "RAG 的版本演進", "五個版本，中間換過一次路線", "第三段 · RAG 任務")
    steps = [("起點", "一次寫完\n關鍵字檢查", "ret"),
             ("第 1 版", "拆成幾個面向\n分開查、分開寫", "mdl"),
             ("第 2 版", "寫完之後\n逐句驗證改寫", "mdl"),
             ("第 3 版", "改成一次寫完整篇\n一句配一個引用", "prc"),
             ("現在這版", "讀的文件\n從 12 篇加到 60 篇", "srv")]
    bw, gap = Inches(2.16), Inches(0.34)
    cx = X
    for i, (name, what, role) in enumerate(steps):
        box(s, cx, Inches(2.5), bw, Inches(1.0), name, what, role, size=13, sub_size=9.5)
        if i < len(steps) - 1:
            arrow(s, cx + bw, Inches(3.0), cx + bw + gap, Inches(3.0))
        cx += bw + gap
    tf = tb(s, X, Inches(3.72), Inches(2.5), Inches(0.24))
    para(tf, "← 拆面向這條路走不通，換掉", size=9.5, color=HL, first=True, space_after=0)
    tf = tb(s, X, Inches(4.1), CW, Inches(0.9))
    rich(tf, [("這一段從頭到尾在處理同一個矛盾：", {"bold": True, "color": INK}),
              ("寫得越多，內容涵蓋越好，但每一句都要有引用撐住就越難。", {})],
         size=13, first=True, space_after=8)
    rich(tf, [("前三版都在「寫完再修」，", {}),
              ("修得動引用就修不動涵蓋", {"bold": True, "color": HL}),
              ("。第 3 版改成一次寫完整篇、一句配一個引用，兩邊才同時拿到。", {})],
         size=13, space_after=0)
    takeaway(s, "涵蓋度和引用品質互相拉扯 —— 事後修補解不開，只能換寫法")

    # ── 12 起點 ────────────────────────────────────────
    s = slide(prs, 12, "起點", "一次寫完，用關鍵字檢查", "第三段 · RAG 任務")
    rag_minimap(s, X, BODY_Y, {1, 6}, "查一次就開始寫，寫完只做關鍵字比對")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("檢索一次、把文件丟給模型一次寫完，最後用關鍵字檢查有沒有引用到。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("一半的引用經不起檢查 —— 因為模型是「寫完才補引用」，不是照著證據寫。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["答案涵蓋度", "0.2274"],
           ["引用撐得住的比例", "46.6%"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "起點：一半的引用經不起檢查")

    # ── 13 第 1 版 ────────────────────────────────────────
    s = slide(prs, 13, "第 1 版", "拆成幾個面向分開查、分開寫", "第三段 · RAG 任務")
    rag_minimap(s, X, BODY_Y, {1, 3, 6}, "把題目拆成幾個面向，每個面向各自去查、各自讀，而且不准刪句子")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("題目拆成幾個子面向，每個面向獨立檢索與閱讀，每題總共讀 86 篇；並且禁止模型刪掉自己寫的句子。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("涵蓋度翻倍，但引用崩掉 —— 模型讀了 86 篇之後，寫出來的句子常常是「綜合好幾篇的印象」，貼不回任何一篇。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["每題讀幾篇", "86"],
           ["答案涵蓋度", "0.2274 → 0.4729"],
           ["引用撐得住的比例", "46.6% → 18.3%"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "涵蓋度翻倍，代價是引用從 46.6% 掉到 18.3%")

    # ── 14 第 2 版 ────────────────────────────────────────
    s = slide(prs, 14, "第 2 版", "寫完之後逐句驗證、撐不住就改寫", "第三段 · RAG 任務")
    rag_minimap(s, X, BODY_Y, {7}, "多加一道：把每一句跟它引用的文件對一次，撐不住就改寫")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("答案寫完後逐句檢查：這句話被它引用的文件支持嗎？不支持就把句子改弱到證據撐得住為止。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("引用救回來了，但涵蓋度掉了 0.10 —— 因為它是靠「把話講小」換來的，不是免費的。這條路我們試了五種修補方式，全部都是同一個結果。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["每題讀幾篇", "86"],
           ["答案涵蓋度", "0.4729 → 0.3719"],
           ["引用撐得住的比例", "18.3% → 76.7%"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "事後修補：救得動引用，就救不動涵蓋")

    # ── 15 第 3 版 ────────────────────────────────────────
    s = slide(prs, 15, "第 3 版", "換路線 —— 一次寫完整篇，一句配一個引用", "第三段 · RAG 任務")
    rag_minimap(s, X, BODY_Y, {2, 3, 6}, "不再拆面向。重排候選之後只讀 12 篇，全部證據同時給模型，一句配一個引用")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("改成單次密集寫作：所有證據一次進上下文（不分批），要求模型每寫一句就立刻配一個引用，而不是寫完再補。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("讀的文件少了 7 倍，兩個指標卻同時上升 —— 問題從來不是讀得不夠多，是寫的方式不對。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["每題讀幾篇", "86 → 12"],
           ["答案涵蓋度", "0.3719 → 0.4145"],
           ["引用撐得住的比例", "76.7% → 94.8%"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "讀得更少但兩邊都變好 —— 問題出在寫法不是讀量")

    # ── 16 現在這版 ────────────────────────────────────────
    s = slide(prs, 16, "現在這版", "讀的文件從 12 篇加到 60 篇", "第三段 · RAG 任務")
    rag_minimap(s, X, BODY_Y, {3, 4, 5}, "讓模型自己判斷證據夠不夠，不夠就追問、再讀 —— 上限 60 篇")
    tf = tb(s, X, Inches(2.62), Inches(7.2), Inches(1.5))
    rich(tf, [("這一版做了什麼　", {"color": FAINT, "size": 10, "mono": True}),
              ("加深閱讀量。但關鍵是四個開關要一起放大：只調「最多讀幾篇」沒有用，實際只從 12 篇變 13 篇，因為卡住的是「最多問幾輪」。", {"size": 12.5})], size=12.5, first=True, space_after=8)
    rich(tf, [("看到什麼　　　　", {"color": FAINT, "size": 10, "mono": True}),
              ("涵蓋度 +0.05 而引用沒有掉，逐題 14 勝 3 敗 —— 這是整個專案唯一一個「沒有取捨」的改動。", {"size": 12.5})], size=12.5, space_after=0)
    table(s, Inches(8.0), Inches(2.62), Inches(4.7),
          [["", "數字"],
           ["每題讀幾篇", "12 → 56"],
           ["答案涵蓋度", "0.4145 → 0.4656"],
           ["引用撐得住的比例", "94.8% → 97.0%"]],
          col_w=[3, 1.7], size=12.5, header=False, num_cols=(1,), row_h=0.42)
    takeaway(s, "唯一一個沒有取捨的改動：涵蓋上升、引用沒掉")

    # ── 17 RAG 版本演進 ─────────────────────────────────────
    s = slide(prs, 17, "RAG · 五個版本總比較", "把剛才五頁放在一起看", "第三段 · RAG 任務")
    table(s, X, BODY_Y, CW,
          [["", "這一版做了什麼（白話）", "每題讀幾篇", "答案涵蓋度", "引用撐得住的比例"],
           ["起點", "一次寫完，用關鍵字檢查", "—", "0.2274", "46.6%"],
           ["第 1 版", "把題目拆成幾個面向分開查，不准刪句子", "86", "0.4729", "18.3%"],
           ["第 2 版", "寫完之後逐句驗證，撐不住就改寫", "86", "0.3719", "76.7%"],
           ["換路線", "拆面向的寫法修不好引用，改成一次寫完整篇", "", "", ""],
           ["第 3 版", "一句配一個引用，只讀 12 篇", "12", "0.4145", "94.8%"],
           ["第 4 版", "讀到 60 篇（四個開關一起放大）", "60", "0.4698", "95.0%"],
           ["現在這版", "重跑一次確認，讀 56 篇", "56", "0.4656", "97.0%"]],
          col_w=[1.6, 6.2, 1.8, 2.1, 2.8], size=11.5, hi=(1, 5, 6), num_cols=(2, 3, 4), row_h=0.35)
    note(s, X, Inches(5.0), Inches(6.1), Inches(1.4),
         [("第 2 版是負面結果，但必須講。", {"bold": True, "color": INK, "size": 13}),
          ("\n引用撐得住的比例從 18.3% 拉到 76.7%，代價是涵蓋度掉了 0.10 —— 因為它是靠"
           "「把句子改弱到證據撐得住」換來的，不是免費的。", {"size": 12})], size=13)
    note(s, Inches(6.9), Inches(5.0), Inches(5.8), Inches(1.4),
         [("第 3 版到第 4 版才是真的進步。", {"bold": True, "color": INK, "size": 13}),
          ("\n涵蓋度 +0.052 而引用沒有掉，逐題 14 勝 3 敗。這是整個專案唯一一個「沒有取捨」"
           "的改動。", {"size": 12})], size=13)
    takeaway(s, "涵蓋度和引用品質互相拉扯 —— 換掉寫法才同時拿到")

    # ── 18 現況 ─────────────────────────────────────────────
    s = slide(prs, 18, "狀態與下一步", "已定案的、未決的", "現況")
    tf = tb(s, X, BODY_Y, HALF, Inches(0.3))
    para(tf, "已定案", size=14, color=INK, bold=True, first=True, space_after=7)
    tf = tb(s, X, Inches(1.9), HALF, Inches(1.3))
    for parts in [
        [("R", {"bold": True, "color": INK}), (" → VFs-deep（VFs ＋ 切點 τ=0.20 ＋ ⑥b 深度 CE），13232 列 / 18 種相異 k，格式 0 錯誤", {})],
        [("RAG", {"bold": True, "color": INK}), (" → W5c-pilot，22 題 / 最長 1019 詞，格式驗證 0 錯誤", {})],
        [("同學的 C1B 排序先驗", {"bold": True, "color": INK}), (" → 不採用（下欄）", {})],
    ]:
        rich(tf, [("—　", {"color": FAINT})] + parts, size=12, space_after=6)
    tf = tb(s, X, Inches(3.45), HALF, Inches(0.3))
    para(tf, "C1B 為什麼不採用", size=13, color=INK, bold=True, first=True, space_after=6)
    tf = tb(s, X, Inches(3.8), HALF, Inches(1.5))
    rich(tf, [("表面 +0.002026，但 ΔP@10 = 1/220，等於 22 題前 10 名", {}),
              ("總共多 1 篇", {"bold": True, "color": HL}),
              ("；三份 qrels 方向 −1 / +4 / 0；逐題 ", {}),
              ("6 勝 14 敗", {"bold": True, "color": HL}),
              ("；六次隨機切半 0/6 同向。放寬任一限制（λ 調大、讓它參與選文件）", {}),
              ("全部更差", {"bold": True, "color": HL}), ("。", {})], size=11.5, first=True)

    tf = tb(s, RIGHT, BODY_Y, HALF, Inches(0.3))
    para(tf, "未決", size=14, color=INK, bold=True, first=True, space_after=7)
    tf = tb(s, RIGHT, Inches(1.9), HALF, Inches(1.5))
    for parts in [
        [("119 題正式跑", {"bold": True, "color": INK}), (" —— 唯一擋在提交前面的事，隨時可開始", {})],
        [("「每題固定交 1000 篇」是否合規", {"bold": True, "color": INK}),
         (" —— integrated-v1 就是這樣交，確認後我們可再 +0.073 recall", {})],
        [("池深 5000 以外的召回", {"bold": True, "color": INK}),
         (" —— 目前 R@5000 0.4895 是我們能檢索到的全部，要突破得換檢索後端", {})],
    ]:
        rich(tf, [("—　", {"color": FAINT})] + parts, size=12, space_after=6)
    tf = tb(s, RIGHT, Inches(3.65), HALF, Inches(0.3))
    para(tf, "往下的 research 題目", size=13, color=INK, bold=True, first=True, space_after=6)
    tf = tb(s, RIGHT, Inches(4.0), HALF, Inches(1.6))
    rich(tf, [("相關文件現在的分佈：", {}), ("27.9%", {"bold": True, "color": INK}),
              (" 在 rank 1–1000（拿得到分）、", {}), ("19.1%", {"bold": True, "color": HL}),
              (" 在 1001–5000（在池子裡但交不出去）、", {}), ("52.9%", {"bold": True, "color": INK}),
              (" 從未被檢索到。本輪證明擴查詢對第三塊無效；第二塊已用深度 CE 重排吃掉一部分（+0.0222 @1000），", {}),
              ("但仍離 oracle 0.4895 很遠", {"bold": True, "color": INK}), ("。", {})],
         size=11.5, first=True, space_after=5)
    rich(tf, [("另一個診斷：池子裡 ", {}), ("91% 的文件評審沒看過", {"bold": True, "color": INK}),
              ("，評審判過的我們只涵蓋 ", {}), ("38.3%", {"bold": True, "color": INK}), ("。", {})],
         size=11.5, space_after=0)
    takeaway(s, "唯一擋在提交前面的事：119 題正式跑")

    # ── 19 最終提交版 · R 完整管線 ─────────────────────────
    s = slide(prs, 19, "最終提交版 · R 的完整管線", "把前面五版收斂之後的樣子",
              "第二段 · R 任務")
    tf = tb(s, X, Inches(1.4), CW, Inches(0.2))
    rich(tf, [("紫 = 檢索側　", {"size": 8.5, "color": ROLE["ret"][1], "bold": True}),
              ("黃 = 模型側　", {"size": 8.5, "color": ROLE["mdl"][1], "bold": True}),
              ("白 = 確定性處理　", {"size": 8.5}),
              ("綠 = 輸入 / 輸出　", {"size": 8.5, "color": ROLE["in"][1], "bold": True}),
              ("★ = 反直覺的限制", {"size": 8.5, "color": STAR, "bold": True})], first=True)

    # 上排：查詢建構 → 融合建池
    band(s, Inches(1.4), Inches(1.66), Inches(4.55), Inches(1.62), "Query Construction", "a")
    band(s, Inches(6.05), Inches(1.66), Inches(3.5), Inches(1.62), "Pool Fusion", "b")
    box(s, Inches(0.52), Inches(2.26), Inches(0.82), Inches(0.36), "Narrative", "", "in", size=9)
    routes = [("① Anchor（原文照送）", "prc", "w = 1.0"),
              ("② Query2Doc LLM", "mdl", "w = 1.0"),
              ("③ Follow-up LLM", "mdl", "w = 0.25")]
    for i, (lab, role, w) in enumerate(routes):
        y = Inches(1.96 + i * 0.44)
        box(s, Inches(1.52), y, Inches(1.62), Inches(0.36), lab, "", role, size=9)
        arrow(s, Inches(1.36), Inches(2.44), Inches(1.52), y + Inches(0.18))
        box(s, Inches(3.32), y, Inches(1.0), Inches(0.36),
            "BM25 ×n" if i == 2 else "BM25", "", "ret", size=9)
        arrow(s, Inches(3.16), y + Inches(0.18), Inches(3.32), y + Inches(0.18))
        tf = tb(s, Inches(4.4), y + Inches(0.06), Inches(0.75), Inches(0.2))
        para(tf, w, size=8, color=FAINT, first=True, space_after=0, mono=True)
        arrow(s, Inches(4.34), y + Inches(0.18), Inches(6.18), Inches(2.44))
    tf = tb(s, Inches(4.15), Inches(1.72), Inches(1.8), Inches(0.2))
    para(tf, "each depth 5000", size=8, color=FAINT, first=True, space_after=0, mono=True)

    box(s, Inches(6.2), Inches(2.2), Inches(1.35), Inches(0.48), "④ Weighted RRF",
        "Σwᵢ/(60+rankᵢ)", "prc", size=9.5, sub_size=7)
    box(s, Inches(7.85), Inches(2.2), Inches(1.5), Inches(0.48), "Candidate Pool",
        "top-5000", "ret", size=9.5, sub_size=7)
    flow(s, Inches(7.55), Inches(2.44), Inches(7.85), Inches(2.44), "")
    arrow(s, Inches(9.35), Inches(2.44), Inches(9.62), Inches(2.44), head=False)
    arrow(s, Inches(9.62), Inches(2.44), Inches(9.62), Inches(3.4), head=False)
    arrow(s, Inches(9.62), Inches(3.4), Inches(1.93), Inches(3.4), head=False)
    arrow(s, Inches(1.93), Inches(3.4), Inches(1.93), Inches(3.9))
    tf = tb(s, Inches(2.0), Inches(3.44), Inches(1.4), Inches(0.2))
    para(tf, "pool[5000]", size=7.5, color=FAINT, first=True, space_after=0, mono=True)

    # 下排：兩層重排三步 → 切點
    band(s, Inches(0.52), Inches(3.62), Inches(8.2), Inches(2.2), "Two-Tier Reranking —— 三步依序", "c")
    band(s, Inches(8.85), Inches(3.62), Inches(3.95), Inches(2.2), "⑦ Variable-k Cutoff", "d")

    steps = [(Inches(0.68), "⑤ 三軌重排", "BM25 rank ⊕ MiniLM CE ⊕ bge-m3",
              "rerank_depth = 100", "作用範圍　rank 1–100", "mdl"),
             (Inches(3.4), "⑥ facet 池 ＋ splice-200", "凍結 rank 1–200（含⑤重排過的前 100）",
              "splice_head_keep = 200", "作用範圍　rank 201–5000", "prc"),
             (Inches(6.12), "⑥b 深度 CE 重排", "MiniLM CE 與池順序 1:1 RRF",
              "max_length = 512", "作用範圍　rank 101–5000", "mdl")]
    for i, (bx, t1, t2, t3, rng, role) in enumerate(steps):
        box(s, bx, Inches(3.92), Inches(2.5), Inches(0.72), t1, f"{t2}\n{t3}", role,
            size=10, sub_size=7.5)
        tf = tb(s, bx + Inches(0.04), Inches(4.7), Inches(2.5), Inches(0.2))
        para(tf, rng, size=8, color=STAR, first=True, space_after=0, mono=True)
        if i:
            arrow(s, bx - Inches(0.22), Inches(4.28), bx, Inches(4.28))

    box(s, Inches(3.4), Inches(5.04), Inches(2.5), Inches(0.56), "Core Facet LLM → BM25 ×14",
        "另生 7 rewrite ＋ 7 facet，plain RRF 建獨立池", "mdl", size=9, sub_size=7)
    arrow(s, Inches(4.65), Inches(5.04), Inches(4.65), Inches(4.66))
    tf = tb(s, Inches(4.85), Inches(4.8), Inches(1.7), Inches(0.2))
    para(tf, "facet_pool[5000]", size=7.5, color=FAINT, first=True, space_after=0, mono=True)

    box(s, Inches(9.0), Inches(3.96), Inches(2.35), Inches(0.72), "⑦ 變動 k 切點",
        "k = #{s ≥ 0.2·max}，clamp 4–1000\n分數取自⑤之前那份池 —— 重排不改篇數", "prc",
        size=10, sub_size=7.5)
    arrow(s, Inches(8.68), Inches(4.32), Inches(9.0), Inches(4.32))
    box(s, Inches(11.5), Inches(4.06), Inches(1.15), Inches(0.52), "TREC run",
        "每題 k 篇", "in", size=9.5, sub_size=7.5)
    arrow(s, Inches(11.35), Inches(4.32), Inches(11.5), Inches(4.32))
    tf = tb(s, Inches(9.0), Inches(4.9), Inches(3.7), Inches(0.4))
    para(tf, "門檻相對該題最高分 ⇒ k 逐題不同；官方要求變動 k、不補滿固定深度",
         size=8, color=FAINT, first=True, space_after=0)

    tf = tb(s, X, Inches(5.95), CW, Inches(0.75))
    for parts in [
        [("100 與 200 是兩個不同參數", {"bold": True, "color": INK}),
         ("：⑤ 只重排前 100 名，⑥ 凍結前 200 名 —— rank 101–200 沒被⑤重排、但被⑥保護，之後由 ⑥b 處理。", {})],
        [("順序易看反", {"bold": True, "color": INK}),
         ("：先重排、後 splice。⑥凍結的是「已被⑤重排過」的前 200，不是原始 BM25 的前 200。"
          "Core Facet 的 14 條查詢不進 Pool Fusion ⇒ facet 與 splice 對 nDCG@10 的貢獻恆為零。", {})],
    ]:
        rich(tf, [("★ ", {"bold": True, "color": STAR})] + parts, size=10, space_after=3)

    # ── 20 最終提交版 · RAG 完整管線 ───────────────────────
    s = slide(prs, 20, "最終提交版 · RAG 的完整管線", "終止由模型判斷，合法性由程式檢查",
              "第三段 · RAG 任務")
    tf = tb(s, X, Inches(1.4), CW, Inches(0.2))
    rich(tf, [("紫 = 檢索側　", {"size": 8.5, "color": ROLE["ret"][1], "bold": True}),
              ("黃 = 模型側　", {"size": 8.5, "color": ROLE["mdl"][1], "bold": True}),
              ("白 = 確定性處理　", {"size": 8.5}),
              ("綠 = 輸入 / 輸出", {"size": 8.5, "color": ROLE["in"][1], "bold": True})], first=True)

    band(s, Inches(1.35), Inches(1.68), Inches(3.6), Inches(1.72), "Initial Retrieval & Reading", "b")
    band(s, Inches(5.05), Inches(1.68), Inches(4.35), Inches(3.3), "Agentic Evidence Loop（≤ 6 rounds）", "a")
    band(s, Inches(9.5), Inches(1.68), Inches(3.3), Inches(3.3), "Dense Writing & Verification", "c")

    box(s, Inches(0.52), Inches(2.34), Inches(0.78), Inches(0.36), "Narrative", "", "in", size=9)
    box(s, Inches(1.48), Inches(1.98), Inches(1.5), Inches(0.44), "Anchor BM25", "depth 1000", "ret", size=9.5, sub_size=7)
    box(s, Inches(1.48), Inches(2.54), Inches(1.5), Inches(0.44), "MiniLM CE（前 300）",
        "與 BM25 順序 1:1 RRF", "mdl", size=9.5, sub_size=7)
    arrow(s, Inches(1.32), Inches(2.52), Inches(1.48), Inches(2.2))
    arrow(s, Inches(2.23), Inches(2.42), Inches(2.23), Inches(2.54))
    box(s, Inches(3.12), Inches(2.24), Inches(1.7), Inches(0.52), "Passage Reading",
        "12 篇 × 每篇抽 3 段", "prc", size=9.5, sub_size=7)
    arrow(s, Inches(2.98), Inches(2.5), Inches(3.12), Inches(2.5))
    tf = tb(s, Inches(1.48), Inches(3.06), Inches(3.3), Inches(0.2))
    para(tf, "★ 必須與 BM25 融合，不能取代", size=8, color=STAR, first=True, space_after=0)

    flow(s, Inches(4.82), Inches(2.5), Inches(5.18), Inches(2.5), "evidence[12]")
    box(s, Inches(5.2), Inches(2.24), Inches(1.5), Inches(0.52), "judge LLM", "證據夠不夠？", "mdl",
        size=9.5, sub_size=7)
    flow(s, Inches(5.95), Inches(2.76), Inches(5.95), Inches(3.16), "")
    tf = tb(s, Inches(6.02), Inches(2.84), Inches(1.9), Inches(0.2))
    para(tf, "insufficient[queries]", size=7.5, color=STAR, first=True, space_after=0, mono=True)
    box(s, Inches(5.2), Inches(3.2), Inches(2.05), Inches(0.56), "Query Legality Check",
        "4–12 詞 · 不重複 · 無程式碼符號 · ≤3 條", "prc", size=9.5, sub_size=7)
    box(s, Inches(7.35), Inches(3.2), Inches(1.9), Inches(0.56), "Weighted RRF 併回",
        "anchor 1.0 / new 0.25", "prc", size=9.5, sub_size=7)
    arrow(s, Inches(7.25), Inches(3.48), Inches(7.35), Inches(3.48))
    box(s, Inches(5.2), Inches(4.04), Inches(1.7), Inches(0.5), "Read 10 more", "上限 60 篇", "ret",
        size=9.5, sub_size=7)
    arrow(s, Inches(8.3), Inches(3.76), Inches(8.3), Inches(4.29), head=False)
    arrow(s, Inches(8.3), Inches(4.29), Inches(6.9), Inches(4.29))
    arrow(s, Inches(6.05), Inches(4.04), Inches(6.05), Inches(3.6), head=False)
    arrow(s, Inches(6.05), Inches(3.6), Inches(4.9), Inches(3.6), head=False)
    arrow(s, Inches(4.9), Inches(3.6), Inches(4.9), Inches(2.5), head=False)
    arrow(s, Inches(4.9), Inches(2.5), Inches(5.2), Inches(2.5))
    tf = tb(s, Inches(6.12), Inches(4.6), Inches(2.6), Inches(0.2))
    para(tf, "next round（≤ 6）", size=7.5, color=FAINT, first=True, space_after=0, mono=True)

    flow(s, Inches(6.7), Inches(2.5), Inches(9.62), Inches(2.5), "enough[evidence]", star=True)

    box(s, Inches(9.62), Inches(2.86), Inches(2.0), Inches(0.5), "Dense Writing LLM",
        "全部證據同時在上下文，不分批", "mdl", size=9.5, sub_size=7)
    box(s, Inches(9.62), Inches(3.44), Inches(2.0), Inches(0.28), "Trim ≤ 1020 words",
        "", "prc", size=8.5)
    arrow(s, Inches(10.62), Inches(3.36), Inches(10.62), Inches(3.44))
    box(s, Inches(9.62), Inches(3.8), Inches(2.0), Inches(0.5), "verify_revise LLM",
        "每批 20 句 · fail-open", "mdl", size=9.5, sub_size=7)
    arrow(s, Inches(10.62), Inches(3.72), Inches(10.62), Inches(3.8))
    box(s, Inches(9.62), Inches(4.38), Inches(2.0), Inches(0.28), "Trim ≤ 1020（驗證後會回升）",
        "", "prc", size=8)
    arrow(s, Inches(10.62), Inches(4.3), Inches(10.62), Inches(4.38))
    # 官方每句只判第一個引用，所以最強的必須排第一
    box(s, Inches(9.62), Inches(4.74), Inches(2.0), Inches(0.42), "Citation Reorder",
        "支持最強的排第一", "srv", size=9, sub_size=7)
    arrow(s, Inches(10.62), Inches(4.66), Inches(10.62), Inches(4.74))
    box(s, Inches(11.75), Inches(4.74), Inches(0.95), Inches(0.42), "JSONL",
        "strict validation", "in", size=9, sub_size=6.5)
    arrow(s, Inches(11.62), Inches(4.95), Inches(11.75), Inches(4.95))

    # Checklist 是輸入資料不是流程步驟 —— 前置一次性生成，同一份餵給 judge 與寫手
    box(s, Inches(2.4), Inches(5.25), Inches(2.9), Inches(0.44),
        "Checklist（前置一次性 · 非步驟）", "narrative → 7–9 面向，4–8 個 vital", "in",
        size=8.5, sub_size=6.5)
    arrow(s, Inches(3.85), Inches(5.25), Inches(3.85), Inches(4.9), dash=True, head=False)
    arrow(s, Inches(3.85), Inches(4.9), Inches(4.3), Inches(4.9), dash=True, head=False)
    arrow(s, Inches(4.3), Inches(4.9), Inches(4.3), Inches(3.02), dash=True)
    arrow(s, Inches(5.3), Inches(5.47), Inches(9.2), Inches(5.47), dash=True, head=False)
    arrow(s, Inches(9.2), Inches(5.47), Inches(9.2), Inches(3.11), dash=True, head=False)
    arrow(s, Inches(9.2), Inches(3.11), Inches(9.62), Inches(3.11), dash=True)

    tf = tb(s, X, Inches(5.85), CW, Inches(0.9))
    for parts in [
        [("終止由模型判斷，但查詢合法性由程式檢查", {"bold": True, "color": INK}),
         (" —— 不是再問一次模型。這是它能同時拿到高涵蓋與 97% 引用支持的關鍵。", {})],
        [("讀取深度的四個旗標必須一起放大", {"bold": True, "color": INK}),
         ("：只調 max-documents-read 12→24 時，實際只從 12 篇變 13 篇（卡點換成「最多 3 輪」）。", {})],
    ]:
        rich(tf, [("★ ", {"bold": True, "color": STAR})] + parts, size=10, space_after=4)

    # ── 21 附錄 A1 完整深度表 ─────────────────────────
    s = slide(prs, 21, "附錄 A1 · 完整深度指標表", "三種 recall 口徑，混用會講錯 —— 被問到才翻",
              "附錄 · 不主動講")
    tf = tb(s, X, Inches(1.42), CW, Inches(0.3))
    para(tf, "① 候選池的深度階梯（Recall）　　⚠️ 官方每題上限 1000 篇，2000 以上交不出去，只是診斷用",
         size=11, color=FAINT, first=True, space_after=5)
    table(s, X, Inches(1.72), CW,
          [["候選池", "@10", "@50", "@100", "@200", "@500", "@750", "@1000", "@2000", "@3000", "@5000"],
           ["VFs（原始池）", "0.0140", "0.0589", "0.0977", "0.1504", "0.2313", "0.2667", "0.2937", "0.3736", "0.4258", "0.4895"],
           ["VFs-deep（＋深度 CE）", "0.0140", "0.0589", "0.0977", "0.1512", "0.2417", "0.2827", "0.3159", "0.4012", "0.4512", "0.4895"],
           ["V3", "0.0138", "0.0572", "0.0955", "0.1497", "0.2290", "0.2722", "0.3067", "0.3972", "0.4551", "0.5297"],
           ["V4", "0.0139", "0.0574", "0.0957", "0.1505", "0.2300", "0.2697", "0.3005", "0.3805", "0.4319", "0.4938"],
           ["V1", "0.0136", "0.0572", "0.0952", "0.1437", "0.2180", "0.2611", "0.2945", "0.3813", "0.4383", "0.5155"]],
          col_w=[3.2] + [1.35] * 10, size=9.5, hi=(1,), num_cols=tuple(range(1, 11)), row_h=0.28)
    tf = tb(s, X, Inches(3.5), CW, Inches(0.5))
    rich(tf, [("@100 以內完全相同", {"bold": True, "color": INK}),
              ("（深度 CE 原序保護 head-100），差異從 @200 才出現。", {}),
              ("V3 的 @5000 最高但 @1000 輸給重排後的 VFs", {"bold": True, "color": INK}),
              (" —— 進得了候選池不等於排得進前段。", {})], size=11, first=True)

    tf = tb(s, X, Inches(4.15), Inches(6.0), Inches(0.3))
    para(tf, "② 池在官方上限 @1000 的完整指標", size=11, color=FAINT, first=True, space_after=5)
    table(s, X, Inches(4.45), Inches(6.0),
          [["候選池", "nDCG@10", "Recall", "MAP", "P@10"],
           ["VFs（原始池）", "0.7456", "0.2937", "0.1711", "0.9076"],
           ["VFs-deep", "0.7456", "0.3159", "0.1764", "0.9076"],
           ["integrated-v1", "0.7323", "0.2972", "0.1590", "—"]],
          col_w=[3.4, 2, 1.8, 1.8, 1.8], size=10.5, hi=(1,), num_cols=(1, 2, 3, 4), row_h=0.28)

    tf = tb(s, Inches(7.1), Inches(4.15), Inches(5.6), Inches(0.3))
    para(tf, "③ 實際提交檔（Recall@k，k 逐題不同 —— 不可與 ①② 相減）",
         size=11, color=FAINT, first=True, space_after=5)
    table(s, Inches(7.1), Inches(4.45), Inches(5.6),
          [["提交檔", "平均 k", "nDCG@10", "Recall@k", "MAP"],
           ["最初", "47", "0.7414", "0.0563", "0.0514"],
           ["深化切點 τ=0.20", "601", "0.7456", "0.2204", "0.1389"],
           ["VFs-deep（提交版）", "601", "0.7456", "0.2343", "0.1432"],
           ["固定 1000（未採用）", "1000", "0.7456", "0.3159", "0.1764"]],
          col_w=[3.4, 1.5, 1.9, 1.9, 1.6], size=10.5, hi=(2,), num_cols=(1, 2, 3, 4), row_h=0.28)
    note(s, X, Inches(6.15), CW, Inches(0.6),
         [("固定 1000 比現行多 +0.082 recall，是深度 CE 重排貢獻的 6 倍。", {"bold": True, "color": INK, "size": 12}),
          ("沒採用是因為 22 題只剩 1 種 k —— 待確認合規依據，確認了不需重跑任何東西。", {"size": 11.5})],
         size=12)

    # 講稿寫進備忘稿（簡報者檢視看得到），同時輸出一份可以先讀的 markdown
    for i, sl in enumerate(prs.slides, 1):
        lines = NOTES.get(i)
        if not lines:
            continue
        tf = sl.notes_slide.notes_text_frame
        tf.text = lines[0]
        for extra in lines[1:]:
            tf.add_paragraph().text = extra
    missing = [i for i in range(1, len(prs.slides._sldIdLst) + 1) if i not in NOTES]
    if missing:
        print(f"⚠️  這幾頁還沒有講稿：{missing}")

    with open(NOTES_OUT, "w", encoding="utf-8") as fh:
        wr = fh.write
        total = sum(TIMING.values())
        short = total - sum(TIMING.get(n, 0) for n in TRIM_FIRST)
        n_appendix = len(prs.slides._sldIdLst) - len(TIMING)
        wr("# 講稿　TREC RAG 2026\n\n")
        wr(f"主線 {len(TIMING)} 頁，口頭約 **{total:.0f} 分鐘**；"
           f"時間不夠就整頁略過標 ✂ 的 {len(TRIM_FIRST)} 頁，剩 **{short:.0f} 分鐘**。\n"
           f"附錄 {n_appendix} 頁不主動翻，被問到再跳過去。\n\n"
           "改講稿改 `tools/deck_notes.py` 再重跑 `tools/build_deck.py` —— "
           "同一份內容也會寫進 pptx 的備忘稿。\n\n")
        wr("## 怎麼用這份稿\n\n")
        wr("- 每一條是**可以直接唸出來的句子**，不是提綱關鍵字。\n")
        wr("- 引言那句是投影片上放大的結論 —— 講完它就可以翻頁。\n")
        wr("- 版本卡的講法固定：這一版做了什麼 → 數字 → 看到什麼。\n")
        wr("- 台上不用代號，一律講「第幾版」。\n")
        wr("- 最後一節是**問答準備**，每題答案都壓在 30 秒內。\n\n---\n\n")

        run, last_section = 0.0, None
        for i, sl in enumerate(prs.slides, 1):
            texts = [sh.text_frame.text.splitlines()[0] for sh in sl.shapes
                     if sh.has_text_frame and sh.text_frame.text.strip()]
            title = texts[0] if texts else ""
            section = next((sh.text_frame.text for sh in sl.shapes
                            if sh.has_text_frame and sh.top
                            and abs(sh.top - Inches(6.95)) < Inches(0.02)
                            and sh.left < Inches(1.0)), "")
            if section and section != last_section:
                wr(f"# {section}\n\n")
                last_section = section
            mins = TIMING.get(i)
            if mins:
                run += mins
                mark = "　✂ 時間不夠可略" if i in TRIM_FIRST else ""
                wr(f"## {i}　{title}\n\n`{mins:g} 分`　累計 {run:g} 分{mark}\n\n")
            else:
                wr(f"## {i}　{title}\n\n`附錄 · 不主動講`\n\n")
            key = [sh.text_frame.text for sh in sl.shapes
                   if sh.has_text_frame and sh.top
                   and abs(sh.top - Inches(1.42)) < Inches(0.02)]
            if key and mins:
                wr(f"> **{key[0]}**\n\n")
            for line in NOTES.get(i, ["（尚未撰寫）"]):
                wr(f"{line}\n\n")

        wr("---\n\n# 問答準備\n\n")
        wr("這幾題已經被問過、或一定會被問。答案都壓在 30 秒內。\n\n")
        for q, a in QA:
            wr(f"### Q　{q}\n\n{a}\n\n")

    prs.save(OUT)
    print(f"寫出 {OUT}｜{len(prs.slides.__iter__.__self__._sldIdLst)} 張投影片")


if __name__ == "__main__":
    build()
