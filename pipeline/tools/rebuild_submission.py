#!/usr/bin/env python3
"""用既有的 fusion_scores 重算提交檔 —— 只換 vark_max 的切點，不重跑任何檢索或模型。

為什麼要單獨做這件事
--------------------
官方 R 任務要求每題自己決定 k（variable-k），規則禁止的是**補滿固定深度湊數**，
不是禁止交你相信的東西。目前 vark_max=15 把 22 題裡的 13 題硬夾在 15 篇，
但那 13 題通過信心門檻（ce_calibrated >= vark_threshold）的文件遠多於 15 篇。

nDCG@10 是固定 cutoff，只看前 10 名 —— 加深完全不影響（見 docs/BAKEOFF.md §215）。
所以放寬 vark_max 對前段零風險，純粹是把「本來就相信的文件」交出去。

用法
    python3 tools/rebuild_submission.py runs/ladder/V2 --max 100 --out submission_k100.trec
"""
import argparse, glob, json, os

ap = argparse.ArgumentParser()
ap.add_argument("run_dir")
ap.add_argument("--threshold", type=float, default=0.5, help="ce_calibrated 門檻（同 vark_threshold）")
ap.add_argument("--min", type=int, default=4)
ap.add_argument("--max", type=int, default=100)
ap.add_argument("--out", default=None)
ap.add_argument("--tag", default="cfda-integrated")
a = ap.parse_args()

out = a.out or os.path.join(a.run_dir, f"submission_variable_k_max{a.max}.trec")
lines, ks = [], []
for p in sorted(glob.glob(os.path.join(a.run_dir, "topics", "*.fusion_scores.json"))):
    qid = os.path.basename(p).split(".")[0]
    docs = json.load(open(p))
    # ce_dead 的題目 CE 沒有鑑別力，門檻無意義 -> 沿用原本的下限，不擅自加深
    dead = bool(docs and docs[0].get("ce_dead"))
    if dead:
        k = a.min
    else:
        k = sum(1 for d in docs if (d.get("ce_calibrated") or 0) >= a.threshold)
        k = max(a.min, min(a.max, k))
    ks.append(k)
    for i, d in enumerate(docs[:k]):
        lines.append(f"{qid} Q0 {d['docid']} {i+1} {d['fused']:.6f} {a.tag}")

open(out, "w").write("\n".join(lines) + "\n")
ks.sort()
print(f"{out}\n  {len(ks)} 題，共 {len(lines)} 列｜k 中位 {ks[len(ks)//2]}（{ks[0]}–{ks[-1]}）")
