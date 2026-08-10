#!/usr/bin/env python3
"""每一版自己的架構圖，輸出成一頁 HTML 供截圖。

    /home/intern/miniconda3/bin/python tools/build_version_figs.py
    → docs/figures/version_pipelines.html

為什麼不用同一條「八格指示條」
------------------------------
那條每一版都長一樣，只有紅框位置不同 —— 看不出資料流：三條查詢是平行的、
池子多大、重排在對什麼東西排，全都看不到。所以第 1 版和第 3 版的圖幾乎一樣。
這裡改成每一版畫它當時真正的管線：節點數量不同、連法不同，一眼看得出多了什麼。

配色照 W6 週報：新增的紅框、沿用的灰、池子米色、輸入輸出深藍。
"""
from __future__ import annotations

import html

OUT = "docs/figures/version_pipelines.html"
W = 1240

STYLE = {                       # 邊框, 底色, 文字
    "new":  ("#b0342c", "#fbeaea", "#7d1f19"),   # 這一版新增的
    "old":  ("#b9c2cb", "#f4f6f8", "#4e555d"),   # 前面幾版帶過來的
    "pool": ("#c9a961", "#faf3e0", "#6b5220"),   # 候選池 / 中間產物
    "io":   ("#12314a", "#e8eef4", "#12314a"),   # 輸入與輸出
}


def esc(s: str) -> str:
    return html.escape(str(s))


def node(x, y, w, h, title, sub="", kind="old", sub2=""):
    bd, bg, ink = STYLE[kind]
    lw = 2 if kind == "new" else 1.2
    parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" '
             f'fill="{bg}" stroke="{bd}" stroke-width="{lw}"/>']
    cx = x + w / 2
    if sub2:
        ys = [y + h / 2 - 12, y + h / 2 + 4, y + h / 2 + 19]
        rows = [(title, 13, 600, ink), (sub, 10.5, 400, "#5c666f"),
                (sub2, 10.5, 400, "#5c666f")]
    elif sub:
        ys = [y + h / 2 - 4, y + h / 2 + 13]
        rows = [(title, 13, 600, ink), (sub, 10.5, 400, "#5c666f")]
    else:
        ys = [y + h / 2 + 5]
        rows = [(title, 13, 600, ink)]
    for (txt, size, weight, col), yy in zip(rows, ys):
        parts.append(f'<text x="{cx}" y="{yy}" text-anchor="middle" font-size="{size}" '
                     f'font-weight="{weight}" fill="{col}">{esc(txt)}</text>')
    return "".join(parts)


def arrow(x1, y1, x2, y2, kind="old", label=""):
    col = "#b0342c" if kind == "new" else "#8d969f"
    m = "arN" if kind == "new" else "arO"
    out = (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" '
           f'stroke-width="1.6" marker-end="url(#{m})"/>')
    if label:
        out += (f'<text x="{(x1 + x2) / 2}" y="{min(y1, y2) - 7}" text-anchor="middle" '
                f'font-size="10" fill="#8d969f">{esc(label)}</text>')
    return out


def elbow(x1, y1, x2, y2, kind="old"):
    """直角折線：先水平到中點、再垂直、再水平進目標。只有最後一段有箭頭。"""
    col = "#b0342c" if kind == "new" else "#8d969f"
    m = "arN" if kind == "new" else "arO"
    mid = x1 + (x2 - x1) * 0.55
    return (f'<polyline points="{x1},{y1} {mid},{y1} {mid},{y2} {x2 - 10},{y2}" '
            f'fill="none" stroke="{col}" stroke-width="1.6"/>'
            f'<line x1="{x2 - 10}" y1="{y2}" x2="{x2}" y2="{y2}" stroke="{col}" '
            f'stroke-width="1.6" marker-end="url(#{m})"/>')


def path(points, kind="new"):
    """任意折線，只有最後一段有箭頭。points = [(x, y), ...]"""
    col = "#b0342c" if kind == "new" else "#8d969f"
    m = "arN" if kind == "new" else "arO"
    pts = " ".join(f"{x},{y}" for x, y in points[:-1])
    (px, py), (qx, qy) = points[-2], points[-1]
    return (f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.6"/>'
            f'<line x1="{px}" y1="{py}" x2="{qx}" y2="{qy}" stroke="{col}" '
            f'stroke-width="1.6" marker-end="url(#{m})"/>')


def note(x, y, text, kind="new"):
    col = "#b0342c" if kind == "new" else "#8d969f"
    return (f'<text x="{x}" y="{y}" font-size="11" font-weight="600" fill="{col}">'
            f'{esc(text)}</text>')


def figure(anchor, title, sub, height, body, caption):
    return f'''
<figure id="{anchor}">
  <div class="cap"><span class="tag">{esc(title)}</span><span class="sub">{esc(sub)}</span></div>
  <svg viewBox="0 0 {W} {height}" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <marker id="arO" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6"
              orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#8d969f"/></marker>
      <marker id="arN" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6"
              orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#b0342c"/></marker>
    </defs>
    {body}
  </svg>
  <figcaption>{caption}</figcaption>
</figure>'''


# ══════════════════════════════════════════════════════════════════
#  R 任務的五版
# ══════════════════════════════════════════════════════════════════
def r_start():
    b = [node(40, 70, 130, 60, "題目", "narrative", "io"),
         arrow(170, 100, 250, 100),
         node(250, 70, 190, 60, "BM25 檢索", "撈 1000 篇", "new"),
         arrow(440, 100, 520, 100),
         node(520, 70, 190, 60, "TREC run", "照原順序交出去", "io"),
         note(250, 152, "整條線就這樣 —— 沒有重排、沒有挑篇數"),
         node(790, 62, 410, 76, "這一版的問題", "撈得淺（只有 1000 篇）", "old",
              "而且撈回來的順序完全沒動過")]
    return figure("r0", "R · 起點", "原題目直接查，撈回來就交", 190, "".join(b),
                  "前 1000 召回 <b>0.2635</b>　·　前 10 品質 <b>0.6155</b>")


def r_v1():
    b = [node(24, 118, 100, 60, "題目", "", "io"),
         elbow(124, 148, 164, 85), elbow(124, 148, 164, 205, "new"),
         node(164, 60, 150, 50, "原文查詢", "", "old"),
         node(164, 180, 150, 50, "模型改寫查詢", "Query2Doc", "new"),
         elbow(314, 85, 354, 118), elbow(314, 205, 354, 178, "new"),
         node(354, 118, 140, 60, "BM25 ×2", "撈 5000 篇", "new"),
         arrow(494, 148, 534, 148),
         node(534, 118, 130, 60, "加權合併", "RRF", "old"),
         arrow(664, 148, 704, 148),
         node(704, 118, 120, 60, "候選池", "5000 篇", "pool"),
         arrow(824, 148, 864, 148, "new"),
         node(864, 118, 150, 60, "前 100 名重排", "三個模型投票", "new"),
         arrow(1014, 148, 1054, 148),
         node(1054, 108, 160, 80, "切點 → TREC run", "門檻設得太緊", "old",
              "當時每題只交約 47 篇"),
         note(354, 252, "新增：模型改寫查詢、池深 1000 → 5000、前 100 名重排")]
    return figure("r1", "R · 第 1 版", "改寫查詢、撈深一點、前 100 名重排", 276, "".join(b),
                  "前 1000 召回 0.2635 → <b>0.2945</b>　·　前 10 品質 0.6155 → <b>0.7202</b>"
                  "　—— 整條線唯一一次超過誤差的改動")


def r_v2():
    b = [node(24, 148, 100, 60, "題目", "", "io"),
         elbow(124, 178, 164, 80), elbow(124, 178, 164, 178),
         elbow(124, 178, 164, 268, "new"),
         node(164, 55, 150, 50, "原文查詢", "", "old"),
         node(164, 153, 150, 50, "模型改寫 ×n", "多種寫法", "new"),
         node(164, 243, 150, 50, "迴圈追問", "", "new"),
         elbow(314, 80, 354, 148), elbow(314, 178, 354, 178),
         elbow(314, 268, 354, 208, "new"),
         node(354, 148, 130, 60, "BM25", "每條各撈 5000", "old"),
         arrow(484, 178, 524, 178, "new"),
         node(524, 148, 140, 60, "加權合併", "權重重新調過", "new"),
         arrow(664, 178, 704, 178),
         node(704, 148, 110, 60, "候選池", "5000 篇", "pool"),
         arrow(814, 178, 854, 178),
         node(854, 148, 150, 60, "前 100 名重排", "沒變", "old"),
         arrow(1004, 178, 1044, 178),
         node(1044, 138, 170, 80, "切點 → TREC run", "門檻還是太緊", "old",
              "當時每題只交約 47 篇"),
         note(354, 318, "新增：更多種查詢寫法（含迴圈追問）、合併權重重新調過")]
    return figure("r2", "R · 第 2 版", "從查詢面繼續拿，但拿不穩", 342, "".join(b),
                  "前 1000 召回 0.2945 → <b>0.3067</b>（全線最高）　·　前 10 品質 0.7202 → 0.7408"
                  "　—— 但逐題 11 勝 11 敗，好處幾乎全來自單一一題")


def r_v3():
    b = [node(24, 78, 100, 56, "題目", "", "io"),
         arrow(124, 106, 164, 106),
         node(164, 78, 160, 56, "①②③ 三種查詢", "跟第 2 版相同", "old"),
         arrow(324, 106, 364, 106),
         node(364, 78, 130, 56, "加權合併", "", "old"),
         arrow(494, 106, 534, 106),
         node(534, 78, 110, 56, "候選池", "5000 篇", "pool"),
         arrow(644, 106, 684, 106),
         node(684, 78, 140, 56, "前 100 名重排", "", "old"),
         elbow(74, 134, 164, 240, "new"),
         node(164, 212, 180, 56, "拆成 14 條面向查詢", "Core Facet", "new"),
         arrow(344, 240, 384, 240, "new"),
         node(384, 212, 130, 56, "各自 BM25", "普通合併", "new"),
         arrow(514, 240, 554, 240, "new"),
         node(554, 212, 120, 56, "facet 池", "5000 篇", "pool"),
         elbow(824, 106, 864, 155), elbow(674, 240, 864, 193, "new"),
         node(864, 136, 160, 76, "splice", "凍結 1–200 名", "new", "只換 201–5000 名"),
         arrow(1024, 174, 1064, 174),
         node(1064, 136, 150, 76, "切點 → TREC run", "門檻沒改", "old",
              "每題仍只交約 47 篇"),
         note(164, 302, "新增：整條 facet 支線 ＋ splice —— 只補後段，前段保護不動")]
    return figure("r3", "R · 第 3 版", "另外建一池補後段，前段要保護", 326, "".join(b),
                  "前 5000 召回 0.441 → <b>0.532</b>（22 題全勝）　·　前 1000 召回 0.3005"
                  "　·　前 10 品質 0.7389　—— 價值全在 recall，對前 10 名沒有貢獻")


def r_now():
    b = [node(30, 88, 200, 60, "第 3 版的一切", "查詢 → 合併 → 池 → splice", "old"),
         arrow(230, 118, 300, 118),
         node(300, 88, 190, 60, "候選池 5000 篇", "已 splice 過", "pool"),
         arrow(490, 118, 560, 118, "new"),
         node(560, 88, 200, 76, "深度 CE 重排", "作用範圍 101–5000", "new",
              "前 100 名維持原序"),
         arrow(760, 118, 830, 118, "new"),
         node(830, 88, 200, 76, "變動 k 切點", "每題交 100–1000 篇", "new",
              "門檻相對該題最高分"),
         arrow(1030, 118, 1090, 118),
         node(1090, 88, 120, 60, "TREC run", "", "io"),
         note(560, 196, "新增：這兩格 —— 而它們一行檢索程式都沒改"),
         node(30, 176, 480, 60, "為什麼不能再往上放", "官方規定每題交的篇數要不一樣；"
              "全部交滿 1000 篇算違規", "old")]
    return figure("r4", "R · 現在這版", "這週做的兩件事 —— 都沒有改檢索", 258, "".join(b),
                  "實際交出去的召回 0.0563 → <b>0.2204</b> → <b>0.2343</b>（4.2 倍）"
                  "　·　前 1000 召回 0.2937 → 0.3159　·　前 10 品質 0.7456")


# ══════════════════════════════════════════════════════════════════
#  RAG 任務的五版
# ══════════════════════════════════════════════════════════════════
def g_start():
    b = [node(40, 70, 120, 60, "題目", "", "io"),
         arrow(160, 100, 220, 100),
         node(220, 70, 150, 60, "查一次", "", "new"),
         arrow(370, 100, 430, 100),
         node(430, 70, 150, 60, "讀文件", "", "new"),
         arrow(580, 100, 640, 100),
         node(640, 70, 180, 60, "一次寫完整篇", "寫完才補引用", "new"),
         arrow(820, 100, 880, 100),
         node(880, 70, 170, 60, "關鍵字檢查", "只比對字面", "new"),
         arrow(1050, 100, 1105, 100),
         node(1105, 70, 105, 60, "JSONL", "", "io"),
         note(220, 152, "一條直線，沒有迴圈、沒有逐句驗證")]
    return figure("g0", "RAG · 起點", "一次寫完，用關鍵字檢查", 186, "".join(b),
                  "涵蓋度 <b>0.2274</b>　·　引用撐得住 <b>46.6%</b>"
                  "　—— 一半的引用經不起檢查")


def g_v1():
    b = [node(30, 148, 110, 60, "題目", "", "io"),
         arrow(140, 178, 200, 178, "new"),
         node(200, 148, 160, 60, "拆成幾個面向", "", "new"),
         elbow(360, 178, 430, 75, "new"), elbow(360, 178, 430, 178, "new"),
         elbow(360, 178, 430, 281, "new"),
         node(430, 50, 190, 50, "面向 A：查 → 讀", "", "new"),
         node(430, 153, 190, 50, "面向 B：查 → 讀", "", "new"),
         node(430, 256, 190, 50, "面向 C：查 → 讀", "", "new"),
         elbow(620, 75, 690, 148, "new"), elbow(620, 178, 690, 178, "new"),
         elbow(620, 281, 690, 208, "new"),
         node(690, 148, 170, 60, "每題讀 86 篇", "各面向各自寫", "new"),
         arrow(860, 178, 920, 178, "new"),
         node(920, 148, 150, 60, "合併成一篇", "禁止刪句", "new"),
         arrow(1070, 178, 1120, 178),
         node(1120, 148, 90, 60, "JSONL", "", "io"),
         note(430, 336, "新增：整個「拆面向、分開查、分開寫」的結構")]
    return figure("g1", "RAG · 第 1 版", "拆成幾個面向分開查、分開寫", 360, "".join(b),
                  "涵蓋度 0.2274 → <b>0.4729</b>　·　引用撐得住 46.6% → <b>18.3%</b>"
                  "　—— 涵蓋翻倍，但引用崩掉")


def g_v2():
    b = [node(30, 88, 300, 60, "第 1 版的一切", "拆面向 → 分開查 → 分開寫 → 合併", "old"),
         arrow(330, 118, 400, 118, "new"),
         node(400, 78, 230, 80, "逐句驗證", "每句跟它引用的文件對一次", "new",
              "撐不住就把句子改寫到撐得住"),
         arrow(630, 118, 700, 118),
         node(700, 88, 150, 60, "JSONL", "", "io"),
         note(400, 186, "新增：只多了這一格 —— 但它把每一句都改小了"),
         node(900, 78, 310, 80, "代價", "引用 18.3% → 76.7%", "old",
              "但涵蓋度掉了 0.10（0.4729 → 0.3719）")]
    return figure("g2", "RAG · 第 2 版", "寫完之後逐句驗證、撐不住就改寫", 216, "".join(b),
                  "涵蓋度 0.4729 → <b>0.3719</b>　·　引用撐得住 18.3% → <b>76.7%</b>"
                  "　—— 這條路試了五種修補方式，全部是同一個結果")


def g_v3():
    b = [node(30, 88, 110, 60, "題目", "", "io"),
         arrow(140, 118, 195, 118),
         node(195, 88, 140, 60, "查一次", "", "old"),
         arrow(335, 118, 390, 118, "new"),
         node(390, 88, 170, 60, "重排前 300 名", "跟原順序合併", "new"),
         arrow(560, 118, 615, 118, "new"),
         node(615, 88, 170, 60, "只讀 12 篇", "每篇抽 3 段", "new"),
         arrow(785, 118, 840, 118, "new"),
         node(840, 78, 200, 80, "一次寫完整篇", "全部證據同時進上下文", "new",
              "每寫一句就立刻配一個引用"),
         arrow(1040, 118, 1095, 118),
         node(1095, 88, 115, 60, "JSONL", "", "io"),
         note(390, 186, "換掉整條路線：不再拆面向，改成單一寫作流"),
         node(30, 176, 320, 60, "讀的文件反而變少", "86 篇 → 12 篇（少了 7 倍）", "old")]
    return figure("g3", "RAG · 第 3 版", "換路線 —— 一次寫完整篇，一句配一個引用", 258,
                  "".join(b),
                  "涵蓋度 0.3719 → <b>0.4145</b>　·　引用撐得住 76.7% → <b>94.8%</b>"
                  "　—— 讀得更少但兩邊都變好：問題出在寫法，不是讀量")


def g_now():
    b = [node(30, 118, 100, 60, "題目", "", "io"),
         arrow(130, 148, 170, 148),
         node(170, 118, 160, 60, "查 → 重排 → 讀", "先讀 12 篇", "old"),
         arrow(330, 148, 370, 148, "new"),
         node(370, 118, 150, 60, "證據夠不夠？", "模型判斷", "new"),
         arrow(410, 178, 410, 240, "new"),
         note(418, 214, "不夠"),
         node(370, 240, 180, 56, "查詢合法性檢查", "程式檢查，不是再問模型", "new"),
         arrow(550, 268, 590, 268, "new"),
         node(590, 240, 160, 56, "再讀 10 篇", "上限 60 篇 · 最多 6 輪", "new"),
         path([(750, 268), (780, 268), (780, 206), (445, 206), (445, 178)], "new"),
         arrow(520, 148, 570, 148),
         note(526, 138, "夠了", "old"),
         node(570, 118, 160, 60, "一次寫完整篇", "一句配一個引用", "old"),
         arrow(730, 148, 770, 148),
         node(770, 118, 130, 60, "逐句驗證", "撐不住保留原句", "old"),
         arrow(900, 148, 940, 148, "new"),
         node(940, 108, 160, 80, "修剪 ＋ 引用排序", "裁到 1020 詞", "new",
              "支持最強的引用排第一"),
         arrow(1100, 148, 1140, 148),
         node(1140, 118, 80, 60, "JSONL", "", "io"),
         note(370, 330, "新增：中間這個「不夠就再讀」的迴圈，以及最後的引用排序"),
         node(30, 240, 320, 56, "四個開關要一起放大", "只調「最多讀幾篇」實際只從 12 變 13", "old")]
    return figure("g4", "RAG · 現在這版", "讀的文件從 12 篇加到 60 篇", 352, "".join(b),
                  "涵蓋度 0.4145 → <b>0.4656</b>　·　引用撐得住 94.8% → <b>97.0%</b>"
                  "　—— 整個專案唯一一個「沒有取捨」的改動")


FIGS = [("R 任務", [r_start, r_v1, r_v2, r_v3, r_now]),
        ("RAG 任務", [g_start, g_v1, g_v2, g_v3, g_now])]

CSS = """
*{box-sizing:border-box}
body{margin:0;padding:36px 40px 60px;background:#fff;color:#12314a;
     font-family:"Microsoft JhengHei","Segoe UI",system-ui,sans-serif}
h1{font-size:22px;margin:0 0 4px}
h1+p{margin:0 0 30px;color:#6b757e;font-size:13px}
h2{font-size:15px;letter-spacing:.08em;color:#fff;background:#12314a;
   margin:38px 0 18px;padding:8px 14px;border-radius:3px}
figure{margin:0 0 34px;border:1px solid #dde3e9;border-radius:6px;overflow:hidden;
       background:#fff;page-break-inside:avoid}
.cap{background:#f4f6f8;border-bottom:1px solid #dde3e9;padding:9px 14px;
     display:flex;align-items:baseline;gap:12px}
.tag{font-size:14px;font-weight:700;color:#12314a}
.sub{font-size:12px;color:#6b757e}
svg{display:block;width:100%;height:auto;padding:14px 10px 4px}
figcaption{border-top:1px solid #eef1f4;padding:9px 14px;font-size:12px;color:#4e555d}
figcaption b{color:#b0342c}
.legend{display:flex;gap:20px;font-size:12px;color:#6b757e;margin:0 0 8px}
.legend i{display:inline-block;width:22px;height:11px;border-radius:3px;
          margin-right:6px;vertical-align:-1px}
@media print{body{padding:0}h2{break-before:page}}
"""


def main() -> int:
    parts = ['<!doctype html><meta charset="utf-8">',
             '<title>每一版的架構圖</title>', f'<style>{CSS}</style>',
             '<h1>每一版自己的架構圖</h1>',
             '<p>紅框＝這一版新增的　·　灰框＝前面幾版帶過來的　·　米色＝候選池／中間產物。'
             '每張圖直接截圖貼進投影片即可。</p>',
             '<p class="legend">'
             '<span><i style="background:#fbeaea;border:2px solid #b0342c"></i>這一版新增</span>'
             '<span><i style="background:#f4f6f8;border:1px solid #b9c2cb"></i>沿用</span>'
             '<span><i style="background:#faf3e0;border:1px solid #c9a961"></i>池／中間產物</span>'
             '<span><i style="background:#e8eef4;border:1px solid #12314a"></i>輸入／輸出</span>'
             '</p>']
    n = 0
    for section, figs in FIGS:
        parts.append(f"<h2>{section}</h2>")
        for f in figs:
            parts.append(f())
            n += 1
    open(OUT, "w", encoding="utf-8").write("\n".join(parts))
    print(f"寫出 {OUT}｜{n} 張圖")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
