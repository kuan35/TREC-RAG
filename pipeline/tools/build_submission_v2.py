#!/usr/bin/env python3
"""照候選池順序產生 R 提交檔（取代 head-100 重排的順序）。

為什麼
------
逐題檢定發現：head-100 三軌重排（BM25+CE+dense RRF）的前 10 名**比重排前的候選池差**。
四個獨立的 run 上，池順序贏 6-7 題、輸 0 題，平均 nDCG@10 +0.04~+0.064。
重排改善了深段的召回，但把前段弄壞了。

官方合規
--------
retrieval-task.md 要求「照系統預測的有用程度排序，rank 1 放最有用的」。
融合分數就是我們的預測，照它排完全合規。k 仍然逐題自己決定、不補滿。

兩種取法
--------
  --mode pool-topk   取候選池前 k 篇（k 由 ce_calibrated 門檻決定）
  --mode reorder     沿用重排選出的那 k 篇，只把順序換成池順序
"""
import argparse, glob, json, os
ap = argparse.ArgumentParser()
ap.add_argument("run_dir"); ap.add_argument("--threshold", type=float, default=0.5)
ap.add_argument("--min", type=int, default=4); ap.add_argument("--max", type=int, default=5000)
ap.add_argument("--mode", choices=["pool-topk","reorder"], default="pool-topk")
ap.add_argument("--out", default=None); ap.add_argument("--tag", default="cfda-integrated")
a = ap.parse_args()

pool = {}
pp = os.path.join(a.run_dir, "candidate_pool_top5000.trec")
for line in open(pp):
    x = line.split()
    if len(x) >= 5: pool.setdefault(x[0], []).append((x[2], float(x[4])))

out = a.out or os.path.join(a.run_dir, f"submission_{a.mode}_t{a.threshold}.trec")
lines, ks = [], []
for p in sorted(glob.glob(os.path.join(a.run_dir, "topics", "*.fusion_scores.json"))):
    qid = os.path.basename(p).split(".")[0]
    docs = json.load(open(p))
    dead = bool(docs and docs[0].get("ce_dead"))
    k = a.min if dead else max(a.min, min(a.max, sum(1 for d in docs if (d.get("ce_calibrated") or 0) >= a.threshold)))
    ranked = pool.get(qid, [])
    if a.mode == "reorder":
        keep = {d["docid"] for d in docs[:k]}
        ranked = [(d, s) for d, s in ranked if d in keep]
    ranked = ranked[:k]
    ks.append(len(ranked))
    for i, (d, s) in enumerate(ranked):
        lines.append(f"{qid} Q0 {d} {i+1} {s:.6f} {a.tag}")
open(out, "w").write("\n".join(lines) + "\n")
ks.sort()
print(f"{out}｜{len(ks)} 題 {len(lines)} 列｜k 中位 {ks[len(ks)//2]}（{ks[0]}–{ks[-1]}）")
