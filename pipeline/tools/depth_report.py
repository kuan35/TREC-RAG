#!/usr/bin/env python3
"""R 任務的完整深度指標表（給 VERSIONS.md 與簡報用）。

    /home/intern/miniconda3/bin/python tools/depth_report.py

為什麼要這一份
--------------
我們手上有三種口徑的 recall，混用會講錯：

    Recall@k    實際提交檔的召回，k 逐題不同（現行平均 601）
    R@1000      固定切在 1000 篇 —— 官方每題上限，用來跟別人比
    池 R@5000   候選池裡有多少，受上限所限交不出去

這支把「每個候選池 × 每個深度」的完整矩陣算出來，以及「每個提交檔」的實際指標，
兩張表分開列，避免再被當成同一件事。

nDCG 一律 rel>=2、線性增益（見 VERSIONS.md §0.2），三份 umbrela qrels 各評一次再平均。
"""
import collections
import glob
import math
import os
import statistics

QD = "/tmp2/intern/kuan/TREC-RAG/data/qrels"
DEPTHS = [10, 20, 50, 100, 200, 500, 750, 1000, 2000, 3000, 5000]

POOLS = [
    ("VFs（原始池）", "runs/ladder/VFs/candidate_pool_top5000.trec"),
    ("VFs ＋ 深度 CE 重排", "runs/ladder/VFs_deepce/candidate_pool_top5000.trec"),
    ("V3", "runs/ladder/V3/candidate_pool_top5000.trec"),
    ("V4", "runs/ladder/V4/candidate_pool_top5000.trec"),
    ("V1", "runs/ladder/V1/candidate_pool_top5000.trec"),
]
SUBS = [
    ("最初（k 4–94）", "submission/r_output_trec_rag_2026.k47.bak.tsv"),
    ("深化切點 τ=0.20", "submission/r_output_trec_rag_2026.deep.bak.tsv"),
    ("＋深度 CE 重排（現行）", "submission/r_output_trec_rag_2026.tsv"),
    ("固定 1000（備選）", "submission/r_output_trec_rag_2026.top1000.tsv"),
]


def load_qrels():
    out = []
    for p in sorted(glob.glob(os.path.join(QD, "*.qrels"))):
        if "additions" in os.path.basename(p):
            continue
        rel = collections.defaultdict(dict)
        with open(p) as f:
            for line in f:
                x = line.split()
                if len(x) >= 4:
                    rel[x[0]][x[2]] = int(x[3])
        out.append(rel)
    return out


def load_run(path):
    d = collections.defaultdict(list)
    with open(path) as f:
        for line in f:
            x = line.split()
            if len(x) >= 4:
                d[x[0]].append((int(x[3]), x[2]))
    return {q: [c for _, c in sorted(v)] for q, v in d.items()}


def metrics(run, qrels, cut):
    """回傳 (nDCG@10, Recall, MAP, P@10, MRR)，三份 qrels 平均。"""
    agg = []
    for rel in qrels:
        N, R, M, P, RR = [], [], [], [], []
        for q, docs in run.items():
            g = rel.get(q, {})
            gold = {d for d, v in g.items() if v >= 2}
            if not gold:
                continue
            top = docs[:cut]
            R.append(len(gold & set(top)) / len(gold))
            dcg = sum((g.get(d, 0) if g.get(d, 0) >= 2 else 0) / math.log2(i + 2)
                      for i, d in enumerate(top[:10]))
            ideal = sorted((v for v in g.values() if v >= 2), reverse=True)[:10]
            idcg = sum(v / math.log2(i + 2) for i, v in enumerate(ideal))
            N.append(dcg / idcg if idcg else 0.0)
            P.append(sum(1 for d in top[:10] if d in gold) / 10)
            hits, ap, rr = 0, 0.0, 0.0
            for i, d in enumerate(top):
                if d in gold:
                    hits += 1
                    ap += hits / (i + 1)
                    if rr == 0.0:
                        rr = 1 / (i + 1)
            M.append(ap / len(gold))
            RR.append(rr)
        agg.append([statistics.mean(x) for x in (N, R, M, P, RR)])
    return [statistics.mean(a[i] for a in agg) for i in range(5)]


def main():
    qrels = load_qrels()

    print("① 候選池的深度階梯（Recall，rel≥2，三份 qrels 平均）")
    print("   ⚠️ 官方每題上限 1000 篇，2000 以上那幾欄交不出去，只是診斷用\n")
    head = f"{'候選池':<22}" + "".join(f"{d:>8}" for d in DEPTHS)
    print(head)
    print("─" * len(head))
    for name, path in POOLS:
        if not os.path.exists(path):
            continue
        run = load_run(path)
        row = "".join(f"{metrics(run, qrels, d)[1]:>8.4f}" for d in DEPTHS)
        print(f"{name:<22}{row}")

    print(f"\n\n② 候選池在官方上限（@1000）的完整指標")
    print(f"\n{'候選池':<22}{'nDCG@10':>10}{'Recall':>9}{'MAP':>9}{'P@10':>9}{'MRR':>9}")
    print("─" * 68)
    for name, path in POOLS:
        if not os.path.exists(path):
            continue
        n, r, m, p, rr = metrics(load_run(path), qrels, 1000)
        print(f"{name:<22}{n:>10.4f}{r:>9.4f}{m:>9.4f}{p:>9.4f}{rr:>9.4f}")

    print(f"\n\n③ 實際提交檔的指標（Recall@k，k 逐題不同 —— 與上面兩張表不同口徑）")
    print(f"\n{'提交檔':<24}{'平均 k':>8}{'相異 k':>8}{'nDCG@10':>10}{'Recall@k':>10}{'MAP':>9}{'P@10':>9}{'MRR':>9}")
    print("─" * 87)
    for name, path in SUBS:
        if not os.path.exists(path):
            continue
        run = load_run(path)
        ks = [len(v) for v in run.values()]
        n, r, m, p, rr = metrics(run, qrels, 10 ** 9)
        print(f"{name:<24}{statistics.mean(ks):>8.0f}{len(set(ks)):>8}"
              f"{n:>10.4f}{r:>10.4f}{m:>9.4f}{p:>9.4f}{rr:>9.4f}")

    print("\n讀法：③ 的 Recall@k 不能和 ①② 的 Recall/R@1000 相減 —— 每題交幾篇不同。")
    print("      要跟別隊比，用 ② 的 @1000 欄；要看檢索天花板，用 ① 的 @5000 欄。")


if __name__ == "__main__":
    main()
