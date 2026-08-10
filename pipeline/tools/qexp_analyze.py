#!/usr/bin/env python3
"""擴查詢到底有沒有撈到「算得到分」的文件。

    python3 tools/qexp_analyze.py

為什麼需要這支
--------------
query_expansion_probe.ts 已經報了聯集召回與 RRF R@1000。這支補上第三個角度，
因為前兩個都答不了「為什麼我們 recall 只有 0.22」：

    我們的 5000 篇候選池，每題只有 445 篇被評審判過（91% 未判 → 自動算不相關），
    而評審判過的 1195 篇裡我們只涵蓋 38.3%。

未判文件在 TREC 的計分規則下等於不相關，所以一條新查詢如果只撈回一堆沒人判過的
文件，聯集會漲、recall 不會動。這支就是在分辨這兩種情況：

    判過涵蓋率 ↑ 且 R@1000 ↑   → 擴查詢有效，值得重跑 Stage 1
    判過涵蓋率 ↑ 但 R@1000 平  → 撈得到但排不上來，該修的是排序不是覆蓋
    判過涵蓋率平               → BM25 已經飽和，換再多查詢也沒用

讀 runs/ladder/qexp_lists.json（探針產生，含每條查詢的完整排名清單），
所以重算不必再打 API。
"""
import collections
import glob
import json
import os

QD = "/tmp2/intern/kuan/TREC-RAG/data/qrels"
LISTS = "runs/ladder/qexp_lists.json"
RRF_K = 60


def load_qrels():
    """三份 qrels 各自回傳 (判過集合, 相關集合)；rel>=2 才算相關。"""
    out = []
    for p in sorted(glob.glob(os.path.join(QD, "*.qrels"))):
        if "additions" in os.path.basename(p):
            continue
        judged, gold = collections.defaultdict(set), collections.defaultdict(set)
        for line in open(p):
            f = line.split()
            if len(f) >= 4:
                judged[f[0]].add(f[2])
                if int(f[3]) >= 2:
                    gold[f[0]].add(f[2])
        out.append((os.path.basename(p).split("umbrela-")[1][:14], judged, gold))
    return out


def fuse(lists, wts, upto):
    """加權 RRF，與 config 一致（anchor 1、query2doc 1、facet 0.25、k=60）。"""
    s = collections.defaultdict(float)
    for j in range(min(upto + 1, len(lists))):
        w = wts[j]
        for r, d in enumerate(lists[j]):
            s[d] += w / (RRF_K + r + 1)
    return [d for d, _ in sorted(s.items(), key=lambda x: -x[1])]


def main():
    blob = json.load(open(LISTS))
    lists, wts, stages = blob["lists"], blob["wts"], blob["stages"]
    qrels = load_qrels()

    print(f"\n擴查詢的三個角度｜{len(lists)} 題｜rel>=2｜三份 qrels 平均\n")
    print(f"{'累積到':<13}{'判過涵蓋率':>11}{'邊際':>9}{'池中未判佔比':>13}"
          f"{'│':>3}{'R@1000':>9}{'邊際':>9}")
    print("─" * 70)

    prev_cov = prev_r = None
    for i, stage in enumerate(stages):
        covs, unjudged, recs = [], [], []
        for _, judged, gold in qrels:
            c, u, r = [], [], []
            for qid, ls in lists.items():
                if qid not in judged:
                    continue
                ranked = fuse(ls, wts[qid], i)
                top = set(ranked[:1000])
                allset = set(ranked)
                c.append(len(allset & judged[qid]) / len(judged[qid]))
                u.append(1 - len(allset & judged[qid]) / max(1, len(allset)))
                if gold[qid]:
                    r.append(len(top & gold[qid]) / len(gold[qid]))
            covs.append(sum(c) / len(c))
            unjudged.append(sum(u) / len(u))
            recs.append(sum(r) / len(r))
        cov, unj, rec = (sum(x) / len(x) for x in (covs, unjudged, recs))
        d = lambda v, p: "—" if p is None else f"{v - p:+.4f}"
        print(f"{stage:<13}{cov * 100:>10.1f}%{d(cov, prev_cov):>9}{unj * 100:>12.1f}%"
              f"{'│':>3}{rec:>9.4f}{d(rec, prev_r):>9}")
        prev_cov, prev_r = cov, rec

    print("\n對照：現行 VFs 池 判過涵蓋率 38.3%、未判佔比 91.0%、R@1000 0.2937。")
    print("判過涵蓋率漲而 R@1000 不漲 = 撈得到排不上來（官方每題上限 1000 篇）。")


if __name__ == "__main__":
    main()
