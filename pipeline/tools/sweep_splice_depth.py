#!/usr/bin/env python3
"""⑤ 尾段召回：離線掃 splice 的凍結名額（head_keep），不重跑檢索、不打任何 API。

決定 V4b（head_keep 900）要不要跑。V4 正線是 200。

原理
----
splice 的定義就是「前 K 名照舊 + 後段換成 facet 池」，所以：

    V4 的 runfile  =  V2 的前 200  ++  facet 池（去掉已在前 200 的）

把兩份 runfile 相減就還原得出 facet 池的尾段順序，接著就能重組任意 K：

    模擬(K)  =  V2 的前 K  ++  facet 尾段（去掉已在前 K 的）

⚠️ 只能往**上**調（K > 200）。K < 200 需要「被前 200 吃掉的那些 facet 條目」，
   那些在 V4 的 runfile 裡不存在，還原不出來 —— 真要測得重跑。

⚠️ 只有 facet 分解成功的題有 splice.json；失敗的題 V4 會原封退回 V2 的排序，
   放進來比會稀釋掉差異。預設只比有 splice 的題（paired subset），並印出題數。

用法
----
    python3 tools/sweep_splice_depth.py \\
        --base runs/ladder/V2 --spliced runs/ladder/V4-ronly \\
        --qrels-dir <qrels> [--keeps 200,400,900,1500]
"""
import argparse
import glob
import json
import os
from collections import defaultdict

QRELS_FILES = [
    "rag25-climbmix-umbrela-codex-gpt5.5-medium-reasoning-v1.qrels",
    "rag25-climbmix-umbrela-ministral-3-14b-instruct-2512-v2.qrels",
    "rag25-climbmix-umbrela-qwen3.5-9b-v2.qrels",
]


def read_runfile(path):
    """TREC run -> [docid]（已按 rank 排好）"""
    out = []
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) >= 3:
                out.append(p[2])
    return out


def read_qrels(path, rel_threshold=2):
    """qrels -> {qid: {docid}}，只留 relevance >= 門檻（與 runner 的口徑一致）"""
    rel = defaultdict(set)
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) >= 4 and int(p[3]) >= rel_threshold:
                rel[p[0]].add(p[2])
    return rel


def recall_at(ranked, relevant, k):
    if not relevant:
        return None
    return len(set(ranked[:k]) & relevant) / len(relevant)


def ndcg_at(ranked, relevant, k):
    import math
    if not relevant:
        return None
    dcg = sum(1 / math.log2(i + 2) for i, d in enumerate(ranked[:k]) if d in relevant)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return dcg / idcg if idcg else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="splice 前的 run（V2 / V3）")
    ap.add_argument("--spliced", required=True, help="splice 後的 run（V4）")
    ap.add_argument("--qrels-dir", required=True)
    ap.add_argument("--keeps", default="200,400,600,900,1500,2000")
    ap.add_argument("--all-topics", action="store_true",
                    help="連 facet 失敗的題也算（預設只算有 splice.json 的 paired subset）")
    a = ap.parse_args()

    keeps = [int(x) for x in a.keeps.split(",")]
    spliced_qids = {os.path.basename(p).split(".")[0]
                    for p in glob.glob(os.path.join(a.spliced, "topics", "*.splice.json"))}

    base, spl = {}, {}
    for d, store in ((a.base, base), (a.spliced, spl)):
        for p in glob.glob(os.path.join(d, "topics", "*.runfile.trec")):
            store[os.path.basename(p).split(".")[0]] = read_runfile(p)

    qids = sorted(set(base) & set(spl))
    if not a.all_topics:
        qids = [q for q in qids if q in spliced_qids]
    if not qids:
        print("兩邊沒有共同的題目"); return

    print(f"題數 {len(qids)}（{a.spliced} 有 splice 記錄的題：{len(spliced_qids)}）")
    if not a.all_topics and len(spliced_qids) < len(set(base) & set(spl)):
        print(f"⚠️ 只比 facet 成功的 {len(qids)} 題 —— 失敗的題 V4 會原封退回 base，"
              f"放進來會稀釋差異。要全部比加 --all-topics")

    qrels = [read_qrels(os.path.join(a.qrels_dir, n)) for n in QRELS_FILES if
             os.path.exists(os.path.join(a.qrels_dir, n))]
    if not qrels:
        print(f"讀不到 qrels：{a.qrels_dir}"); return

    # 還原 facet 池尾段：V4 的 runfile 去掉「base 前 200」之後剩下的，順序照舊
    HEAD_IN_SPLICED = 200   # V4 正線的凍結名額
    facet_tail = {}
    for q in qids:
        head = set(base[q][:HEAD_IN_SPLICED])
        facet_tail[q] = [d for d in spl[q] if d not in head]

    def simulate(q, k):
        if k <= HEAD_IN_SPLICED:
            return None                       # 還原不出來，見檔頭
        head = base[q][:k]
        hs = set(head)
        return head + [d for d in facet_tail[q] if d not in hs]

    rows = []
    for label, get in [("base（不 splice）", lambda q, _k: base[q]),
                       # V4 實跑的排序本身就是 head_keep=200，直接量它不用模擬
                       ("head_keep=200（實跑）", lambda q, _k: spl[q]),
                       *[(f"head_keep={k}", (lambda kk: lambda q, _k: simulate(q, kk))(k)) for k in keeps]]:
        vals = defaultdict(list)
        skipped = 0
        for q in qids:
            r = get(q, None)
            if r is None:
                skipped += 1
                continue
            for rel in qrels:
                relevant = rel.get(q, set())
                if not relevant:
                    continue
                vals["R@1000"].append(recall_at(r, relevant, 1000))
                vals["R@5000"].append(recall_at(r, relevant, 5000))
                vals["nDCG@10"].append(ndcg_at(r, relevant, 10))
                vals["nDCG@100"].append(ndcg_at(r, relevant, 100))
        if skipped == len(qids):
            rows.append((label, None, "還原不出來（K ≤ 200）"))
            continue
        rows.append((label, {k: sum(v) / len(v) for k, v in vals.items() if v}, ""))

    cols = ["R@1000", "R@5000", "nDCG@10", "nDCG@100"]
    print()
    print(f"{'設定':<22}" + "".join(f"{c:>11}" for c in cols))
    print("-" * (22 + 11 * len(cols)))
    baseline = None
    for label, m, note in rows:
        if m is None:
            print(f"{label:<22}{note}")
            continue
        if baseline is None:
            baseline = m
        print(f"{label:<22}" + "".join(f"{m[c]:>11.4f}" for c in cols))

    print()
    print("相對 base（不 splice）的差：")
    for label, m, note in rows[1:]:
        if m is None:
            continue
        print(f"  {label:<20}" + "".join(f"  {c} {m[c]-baseline[c]:+.4f}" for c in ("R@1000", "nDCG@10")))
    print()
    print("判讀：nDCG@10 應該幾乎不變（前段被凍結），R@1000 越高越好。")
    print("      nDCG@10 有明顯變化就是凍結名額不夠、facet 池侵蝕到前段了。")


if __name__ == "__main__":
    main()
