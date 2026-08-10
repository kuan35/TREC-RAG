#!/usr/bin/env python3
"""提交深度掃描 —— 同一個排序換不同切點，直接算出各深度的指標。

為什麼值得單獨做這件事
----------------------
R6（提交深度）是**唯一零成本的旋鈕**：候選池已經排好了，改深度只是換個切點，
不用重跑檢索、不用呼叫任何模型。但它對指標的影響非常大：

    深度      P@k      R@k     nDCG@k
    top-5    0.9303   0.0072   0.7805
    top-50   0.7748   0.0562   0.6806

nDCG 差 0.10、recall 差 8 倍。**選錯深度的代價比大部分方法改動都大。**

為什麼 R@k 看起來慘得離譜
-------------------------
dev22 的 qrels **每題有中位 962 篇相關文件**（rel≥2，範圍 632–1153）。
交 15 篇最多只能拿到 15/962 = 1.6% 的 recall —— 這不是系統爛，是分母的問題。
所以在這批題目上：

  * **P@k / nDCG@k 有鑑別力**，反映「交出去的東西對不對」
  * **R@k 幾乎只反映交了幾篇**，拿來比較版本沒有意義

要看 recall 有沒有進步，要看候選池的 recall（R@1000 / R@5000），不是提交檔的 R@k。

用法
    python3 tools/sweep_depth.py runs/ladder/V2
    python3 tools/sweep_depth.py runs/ladder/V2 --depths 5,10,15,20,30,50,100,200
    python3 tools/sweep_depth.py --all              # 所有跑過的版本，用同一組深度比較
"""
import argparse
import collections
import glob
import math
import os
import statistics
import sys

QRELS_DIR = None


def find_qrels():
    for up in (".", "..", "../..", "../../.."):
        d = os.path.join(up, "kuan/TREC-RAG/data/qrels")
        if os.path.isdir(d):
            return d
    sys.exit("找不到 qrels 目錄（用 --qrels 指定）")


def load_qrels(d, threshold=2):
    """三份 qrels 各自載入 —— 不合併，因為官方是分別評分再平均的。"""
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "rag25-climbmix-umbrela-*"))):
        rel = collections.defaultdict(dict)
        for line in open(p):
            parts = line.split()
            if len(parts) < 4:
                continue
            q, _, doc, r = parts[:4]
            rel[q][doc] = int(r)
        out[os.path.basename(p).replace("rag25-climbmix-umbrela-", "").replace(".qrels", "")] = rel
    return out


def load_run(path):
    r = collections.defaultdict(list)
    for line in open(path):
        parts = line.split()
        if len(parts) < 4:
            continue
        r[parts[0]].append(parts[2])
    return r


def metrics(run, rel, depth, threshold=2):
    """P@k / R@k / nDCG@k，未判定的文件當不相關（TREC 慣例）。"""
    P, R, N, unjudged, total = [], [], [], 0, 0
    for q, docs in run.items():
        if q not in rel:
            continue
        gold = {d for d, v in rel[q].items() if v >= threshold}
        if not gold:
            continue
        top = docs[:depth]
        total += len(top)
        unjudged += sum(1 for d in top if d not in rel[q])
        hits = sum(1 for d in top if d in gold)
        P.append(hits / len(top) if top else 0.0)
        R.append(hits / len(gold))
        dcg = sum((1.0 if d in gold else 0.0) / math.log2(i + 2) for i, d in enumerate(top))
        idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(gold), len(top))))
        N.append(dcg / idcg if idcg else 0.0)
    if not P:
        return None
    return (statistics.mean(P), statistics.mean(R), statistics.mean(N),
            unjudged / total if total else 0.0)


def sweep(run_dir, depths, qrels):
    """對一個 run 掃描各深度，三份 qrels 取算術平均（與 runner 的口徑一致）。"""
    # 用內部完整排序，不是已經切過的提交檔 —— 否則掃不到比現行 k 更深的地方
    for name in ("retrieval.internal.trec-run.tsv", "candidate_pool_top5000.trec",
                 "submission_variable_k.trec"):
        p = os.path.join(run_dir, name)
        if os.path.exists(p):
            run, src = load_run(p), name
            break
    else:
        return None, None
    rows = []
    for d in depths:
        vals = [metrics(run, rel, d) for rel in qrels.values()]
        vals = [v for v in vals if v]
        if not vals:
            continue
        rows.append((d, *[statistics.mean(v[i] for v in vals) for i in range(4)]))
    return rows, src


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", nargs="?")
    ap.add_argument("--depths", default="5,10,15,20,30,50,100,200,500,1000")
    ap.add_argument("--qrels", default=None)
    ap.add_argument("--all", action="store_true", help="所有跑過的版本，用同一組深度比較")
    a = ap.parse_args()

    qd = a.qrels or find_qrels()
    qrels = load_qrels(qd)
    depths = [int(x) for x in a.depths.split(",")]

    ng = [len({d for d, v in rel[q].items() if v >= 2})
          for rel in qrels.values() for q in rel]
    print(f"qrels：{len(qrels)} 份，每題相關文件（rel≥2）中位 {statistics.median(ng):.0f}"
          f"（{min(ng)}–{max(ng)}）")
    print("⚠️ 分母這麼大，提交檔的 R@k 幾乎只反映『交了幾篇』——比版本要看 P@k / nDCG@k。\n")

    if a.all:
        dirs = sorted(d for d in glob.glob("runs/ladder/*")
                      if os.path.exists(os.path.join(d, "submission_variable_k.trec")))
        print(f"{'版本':<16}{'深度':>6}{'P@k':>9}{'nDCG@k':>9}{'R@k':>9}")
        print("-" * 52)
        for d in dirs:
            rows, _ = sweep(d, depths, qrels)
            if not rows:
                continue
            best = max(rows, key=lambda r: r[3])       # 依 nDCG 挑最佳深度
            print(f"{os.path.basename(d):<16}{best[0]:>6}{best[1]:>9.4f}{best[3]:>9.4f}{best[2]:>9.4f}")
        return

    if not a.run_dir:
        ap.error("要給 run 目錄，或用 --all")
    rows, src = sweep(a.run_dir, depths, qrels)
    if not rows:
        sys.exit(f"{a.run_dir} 沒有可用的 run 檔")
    print(f"排序來源：{src}\n")
    print(f"{'深度':>7}{'P@k':>9}{'R@k':>9}{'nDCG@k':>9}{'未判定率':>10}")
    print("-" * 46)
    bp = max(rows, key=lambda r: r[1])[0]
    bn = max(rows, key=lambda r: r[3])[0]
    for d, p, r, n, u in rows:
        mark = "".join(["  ← P@k 最高" if d == bp else "", "  ← nDCG 最高" if d == bn else ""])
        print(f"{d:>7}{p:>9.4f}{r:>9.4f}{n:>9.4f}{u*100:>9.1f}%{mark}")
    print()
    print("怎麼選：")
    print("  評分主看 nDCG / P@k → 交淺一點（前段精準度高）")
    print("  評分主看 recall     → 交深一點，但 nDCG 會掉")
    print("  未判定率飆高的深度要小心 —— 那代表已經撈到 qrels 沒標過的區域，分數會被低估")


if __name__ == "__main__":
    main()
