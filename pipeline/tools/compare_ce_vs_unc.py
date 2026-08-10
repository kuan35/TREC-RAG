#!/usr/bin/env python3
"""對照深度 CE 重排池 vs 鬆綁版提交檔：移動幅度、top 重疊率、切點變化。"""
import sys
from collections import defaultdict

ce_path = sys.argv[1]      # deepce/candidate_pool_top5000.trec（重排池）
unc_path = sys.argv[2]     # submission_official/r_output_uncapped.tsv

def load(path):
    by = defaultdict(list)
    for l in open(path):
        x = l.split()
        by[x[0]].append(x[2])
    return by

ce, unc = load(ce_path), load(unc_path)
qids = sorted(set(ce) & set(unc), key=lambda x: (len(x), x))
print(f"共同題數 {len(qids)}（CE {len(ce)}／鬆綁 {len(unc)}）")

o10s, o100s, flags = [], [], []
for q in qids:
    c, u = ce[q], unc[q]
    o10 = len(set(c[:10]) & set(u[:10])) / 10
    o100 = len(set(c[:100]) & set(u[:100])) / 100
    o10s.append(o10); o100s.append(o100)
    if o10 <= 0.2:
        flags.append((q, o10, o100))

import statistics as st
print(f"top-10 重疊率  平均 {st.mean(o10s):.2f}  中位 {st.median(o10s):.2f}  最低 {min(o10s):.2f}")
print(f"top-100 重疊率 平均 {st.mean(o100s):.2f}  中位 {st.median(o100s):.2f}  最低 {min(o100s):.2f}")
print(f"top-10 重疊 ≤0.2 的題（翻動劇烈，需人工看）：{len(flags)}")
for q, a, b in flags[:10]:
    print(f"  {q}: top10 {a:.1f} top100 {b:.2f}")
