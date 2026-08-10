#!/usr/bin/env python3
"""段落級 CE 重排 head-100 —— 唯一能動 nDCG@10 的地方。

    /home/intern/miniconda3/bin/python tools/head_passage_rerank.py runs/ladder/VFs

為什麼是這裡
------------
nDCG@10 從 V1 之後就沒動過（0.7202 → 0.7456，28 版全距 0.0323 < 噪音 0.0224），
因為前 100 名的順序一直是同一個三軌重排。這輪的兩個改動在設計上都碰不到它：
深化切點只決定交幾篇、⑥b 深度 CE 只作用在 rank 101 以後。

而空間是有的：把我們**已經交出去**的 601 篇完美重排，nDCG@10 會到 0.9737（+0.228）。
前 10 名有 25–47% 的格子放的是 rel=2，而該題池子裡有 23–158 篇更高等級的文件。

為什麼是段落級
--------------
現行 CE 只看文件前 512 token（≈2000 字元），而快取裡的文件平均 12,202 字元 ——
**只讀了前 16%**。相關段落在後半就完全看不到。這支把文件切成重疊視窗逐段打分、
取最大值當文件分數。

必須有的對照組
--------------
「段落級」和「多跑一次 CE」是兩件事。如果只比 baseline vs 段落級，分不出增益是來自
段落切分還是單純多了一軌 CE。所以一定要有 `full-512` 這個控制組（同樣多一軌 CE，
但只看前 512 token）—— 兩者的差才是段落切分的真實貢獻。

重排只改前 100 名的順序，集合不變 ⇒ Recall 構造上完全不動，只有 nDCG@10 / P@10 /
MRR / MAP 會變。
"""
import argparse
import collections
import glob
import hashlib
import json
import math
import os
import statistics

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
INDEX = os.environ.get("PYSERINI_INDEX", "climbmix-400b")
CACHE = os.environ.get("DOC_CACHE_DIR", os.path.join(".cache", "docs"))
QD = "/tmp2/intern/kuan/TREC-RAG/data/qrels"
RRF_K = 60


def read_doc(docid):
    # 分隔字元是 NUL 不是空格 —— 見 doc_cache.ts 第 40 行（不可見的 0x00）。
    h = hashlib.sha1(f"{INDEX}\x00{docid}".encode()).hexdigest()
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in INDEX)
    try:
        with open(os.path.join(CACHE, safe, h[:2], f"{h}.json")) as f:
            v = json.load(f)
        return v.get("text", "") if v.get("found") else ""
    except Exception:
        return ""


def passages(text, width, stride, cap):
    """重疊視窗切段。重疊是必要的 —— 否則跨邊界的證據會被切斷。"""
    if len(text) <= width:
        return [text]
    out = [text[i:i + width] for i in range(0, len(text) - width // 2, stride)]
    return [p for p in out if p.strip()][:cap]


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


def evaluate(order, qrels, cut=10):
    """nDCG@10 / P@10 / MRR，三份 qrels 平均。rel<2 歸零、線性增益。"""
    agg = []
    for rel in qrels:
        N, P, RR = [], [], []
        for q, docs in order.items():
            g = rel.get(q, {})
            gold = {d for d, v in g.items() if v >= 2}
            ideal = sorted((v for v in g.values() if v >= 2), reverse=True)[:cut]
            idcg = sum(v / math.log2(i + 2) for i, v in enumerate(ideal))
            if not idcg:
                continue
            top = docs[:cut]
            N.append(sum((g.get(d, 0) if g.get(d, 0) >= 2 else 0) / math.log2(i + 2)
                         for i, d in enumerate(top)) / idcg)
            P.append(sum(1 for d in top if d in gold) / cut)
            rr = 0.0
            for i, d in enumerate(docs):
                if d in gold:
                    rr = 1 / (i + 1)
                    break
            RR.append(rr)
        agg.append([statistics.mean(x) for x in (N, P, RR)])
    return [statistics.mean(a[i] for a in agg) for i in range(3)]


def per_topic_ndcg(order, qrels, cut=10):
    out = {}
    for q, docs in order.items():
        vals = []
        for rel in qrels:
            g = rel.get(q, {})
            ideal = sorted((v for v in g.values() if v >= 2), reverse=True)[:cut]
            idcg = sum(v / math.log2(i + 2) for i, v in enumerate(ideal))
            if not idcg:
                continue
            vals.append(sum((g.get(d, 0) if g.get(d, 0) >= 2 else 0) / math.log2(i + 2)
                            for i, d in enumerate(docs[:cut])) / idcg)
        if vals:
            out[q] = statistics.mean(vals)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--head", type=int, default=100)
    ap.add_argument("--width", type=int, default=1800, help="視窗字元數（≈450 token）")
    ap.add_argument("--stride", type=int, default=900, help="步長，預設 50% 重疊")
    ap.add_argument("--cap", type=int, default=16, help="每篇最多幾段")
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--threads", type=int, default=64)
    args = ap.parse_args()

    pool = collections.defaultdict(list)
    with open(os.path.join(args.run, "candidate_pool_top5000.trec")) as f:
        for line in f:
            x = line.split()
            if len(x) >= 4:
                pool[x[0]].append((int(x[3]), x[2]))
    pool = {q: [d for _, d in sorted(v)] for q, v in pool.items()}
    narr = {}
    with open(os.path.join(args.run, "retrieval_trace.jsonl")) as f:
        for line in f:
            r = json.loads(line)
            narr[str(r["topic_id"])] = r["anchor_query"]
    qrels = load_qrels()

    torch.set_num_threads(args.threads)
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()

    def score(pairs):
        out = []
        with torch.inference_mode():
            for i in range(0, len(pairs), args.batch):
                c = pairs[i:i + args.batch]
                enc = tok([a for a, _ in c], [b for _, b in c], padding=True,
                          truncation=True, max_length=512, return_tensors="pt")
                out.extend(model(**enc).logits.squeeze(-1).float().cpu().tolist())
        return out

    passage_rank, full_rank = {}, {}
    total_pass = 0
    for qid in sorted(pool, key=lambda x: int(x)):
        head = pool[qid][:args.head]
        texts = {d: read_doc(d) for d in head}
        have = [d for d in head if texts[d]]

        # 控制組：只看前 512 token（跟現行 CE 同樣的視野）
        full_scores = score([(narr[qid], texts[d][:2000]) for d in have])
        full_rank[qid] = [d for d, _ in sorted(zip(have, full_scores), key=lambda x: -x[1])]

        # 實驗組：切段逐段打分，取最大值
        segs, owner = [], []
        for d in have:
            ps = passages(texts[d], args.width, args.stride, args.cap)
            segs.extend((narr[qid], p) for p in ps)
            owner.extend([d] * len(ps))
        total_pass += len(segs)
        seg_scores = score(segs)
        best = collections.defaultdict(lambda: -1e9)
        for d, s in zip(owner, seg_scores):
            if s > best[d]:
                best[d] = s
        passage_rank[qid] = [d for d, _ in sorted(best.items(), key=lambda x: -x[1])]
        print(f"  {qid}: {len(have)} 篇 → {len(segs)} 段（每篇 {len(segs)/max(1,len(have)):.1f}）",
              flush=True)

    print(f"\n共打分 {total_pass:,} 段（對照組另外 {sum(len(pool[q][:args.head]) for q in pool):,} 篇）\n")

    def fuse(base, other, w=1.0):
        out = {}
        for qid in pool:
            head = pool[qid][:args.head]
            br = {d: i for i, d in enumerate(head)}
            orr = {d: i for i, d in enumerate(other[qid])}
            fused = sorted(head, key=lambda d: -(1 / (RRF_K + br[d] + 1)
                                                 + w / (RRF_K + orr.get(d, len(head)) + 1)))
            out[qid] = fused + pool[qid][args.head:]
        return out

    variants = {
        "現行三軌（baseline）": {q: pool[q] for q in pool},
        "＋full-512 CE（對照組）": fuse(pool, full_rank),
        "＋段落級 CE": fuse(pool, passage_rank),
        "＋段落級 CE（偏 CE 1:2）": fuse(pool, passage_rank, 2.0),
        "純段落級 CE 取代": {q: passage_rank[q] + pool[q][args.head:] for q in pool},
    }
    print(f"{'設定':<26}{'nDCG@10':>10}{'P@10':>9}{'MRR':>9}{'Δ nDCG':>10}")
    print("─" * 66)
    base = None
    res = {}
    for name, order in variants.items():
        n, p, rr = evaluate(order, qrels)
        res[name] = n
        if base is None:
            base = n
        print(f"{name:<26}{n:>10.4f}{p:>9.4f}{rr:>9.4f}{n - base:>+10.4f}")
    print(f"\n對照：把已交的 601 篇完美重排 = 0.9737（oracle）")

    best = max((k for k in res if k != "現行三軌（baseline）"), key=lambda k: res[k])
    print(f"\n逐題配對：{best} vs baseline（nDCG@10）")
    a = per_topic_ndcg(variants["現行三軌（baseline）"], qrels)
    b = per_topic_ndcg(variants[best], qrels)
    d = [b[q] - a[q] for q in a]
    m = statistics.mean(d)
    se = statistics.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else 0.0
    w = sum(1 for x in d if x > 1e-9)
    l = sum(1 for x in d if x < -1e-9)
    print(f"  平均 {m:+.4f}  95%CI [{m - 1.96 * se:+.4f}, {m + 1.96 * se:+.4f}]  "
          f"{w} 勝 {l} 敗 {len(d) - w - l} 平")
    print(f"  ⚠️ 噪音底線 0.0224 —— 平均值沒有明顯超過它就不能算改進")


if __name__ == "__main__":
    main()
