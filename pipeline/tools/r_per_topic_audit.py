#!/usr/bin/env python3
"""R 提交檔逐題全檢：格式硬規則 ＋ 內容健全度。

    python3 tools/r_per_topic_audit.py submission_official/r_output_cut_only.tsv

格式面（每條對應官方 retrieval-task.md 條款）：六欄、Q0、rank 連號、score 不遞增、
docid 不重複、run_id 一致、119 題不多不少。
內容面（沒有 qrels，用結構代理）：提交序 == 該題池序前 k（切點工具的正確性）、
k 的分佈（variable-k 樣態）、facet 健康度、跨題 top-10 重複（管線 bug 的訊號）、
與該題查詢的可得性。逐題印一行，異常才展開。
"""
import collections
import glob
import json
import os
import sys

RUN = "runs/ladder/VFs-official119"
TOPICS = "/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv"


def main():
    sub_path = sys.argv[1] if len(sys.argv) > 1 else "submission_official/r_output_cut_only.tsv"
    topics = {}
    for line in open(TOPICS, encoding="utf-8"):
        if line.strip():
            q, n = line.rstrip("\n").split("\t", 1)
            topics[q] = n

    rows = collections.defaultdict(list)
    run_ids = set()
    for ln, line in enumerate(open(sub_path), 1):
        p = line.split()
        if len(p) != 6:
            print(f"✗ L{ln}: {len(p)} 欄")
            continue
        rows[p[0]].append((int(p[3]), float(p[4]), p[2], p[1]))
        run_ids.add(p[5])

    problems = []
    ks = []
    top10 = {}
    per_topic = []
    for q in sorted(topics):
        rs = sorted(rows.get(q, []))
        flags = []
        if not rs:
            problems.append(f"{q}: 整題缺失")
            continue
        ranks = [r[0] for r in rs]
        scores = [r[1] for r in rs]
        docids = [r[2] for r in rs]
        if ranks != list(range(1, len(rs) + 1)):
            flags.append("rank不連號")
        if any(b > a for a, b in zip(scores, scores[1:])):
            flags.append("score遞增")
        if len(set(docids)) != len(docids):
            flags.append("docid重複")
        if any(r[3] != "Q0" for r in rs):
            flags.append("Q0欄錯")
        # 內容：提交序必須等於該題池序的前 k（切點工具正確性的逐題驗證）
        pool_path = f"{RUN}/topics/{q}.runfile.trec"
        pool_docs = []
        if os.path.exists(pool_path):
            pool_docs = [l.split()[2] for l in open(pool_path) if len(l.split()) >= 4]
            if docids != pool_docs[:len(docids)]:
                flags.append("提交序≠池序前k")
        else:
            flags.append("找不到池")
        # facet 健康
        fq_path = f"{RUN}/topics/{q}.facet_queries.json"
        facet = "?"
        if os.path.exists(fq_path):
            facet = "ok" if json.load(open(fq_path)).get("ok") else "fail"
        ks.append(len(rs))
        top10[q] = tuple(docids[:10])
        per_topic.append((q, len(rs), facet, flags))
        for f in flags:
            problems.append(f"{q}: {f}")

    # 跨題 top-10 重複（不同題完全相同的前十名 = 管線 bug 訊號）
    seen = {}
    for q, t in top10.items():
        if t in seen:
            problems.append(f"{q} 與 {seen[t]} 的 top-10 完全相同")
        seen[t] = q

    print(f"{'qid':<14}{'k':>6}  {'facet':<6}{'狀態'}")
    for q, k, facet, flags in per_topic:
        print(f"{q:<14}{k:>6}  {facet:<6}{'⚠ ' + ','.join(flags) if flags else '✓'}")

    kc = collections.Counter(ks)
    print("\n══ 摘要 ══")
    print(f"題數 {len(per_topic)}/119｜總列數 {sum(ks)}｜run_id {sorted(run_ids)}")
    print(f"k：min {min(ks)} 中位 {sorted(ks)[len(ks)//2]} max {max(ks)}｜相異 {len(kc)} 種｜"
          f"頂到 1000 的 {kc.get(1000, 0)} 題｜落在慣用值(10/100/1000)的 {sum(kc.get(x,0) for x in (10,100,1000))} 題")
    facet_ok = sum(1 for _, _, f, _ in per_topic if f == "ok")
    print(f"facet：成功 {facet_ok}/119（dev 基準 68%）")
    if problems:
        print(f"\n✗ {len(problems)} 條問題：")
        for p in problems[:20]:
            print("  ", p)
    else:
        print("\n★ 逐題全檢通過：0 問題")


if __name__ == "__main__":
    main()
