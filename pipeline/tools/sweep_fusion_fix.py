#!/usr/bin/env python3
"""離線掃描三軌融合的修法參數（V1 前置阻擋）。

不打任何 API：直接讀既有 run 的 topics/<qid>.fusion_scores.json（含 bm25_rank /
ce_rank / dense_rank）與 topics/<qid>.runfile.trec，重算融合排序並用三份 qrels 評分。

掃兩個維度：
  FLOOR —— 每軌保底名額（修法 A）：每一軌自己的 top-FLOOR 保證排進最前面
  K     —— RRF 常數：現行 60 會把名次差距壓平，較小的 K 讓前段名次更有份量

指標定義與 runner 的 evalAll() 一致：nDCG 線性 gain、Recall/MAP/MRR 用 rel>=2。

用法:
  python3 tools/sweep_fusion_fix.py <run_dir> [--qrels-dir DIR] [--focus-topic 515]
"""
import argparse
import json
import math
import os
from collections import defaultdict

QRELS_FILES = [
    "rag25-climbmix-umbrela-codex-gpt5.5-medium-reasoning-v1.qrels",
    "rag25-climbmix-umbrela-ministral-3-14b-instruct-2512-v2.qrels",
    "rag25-climbmix-umbrela-qwen3.5-9b-v2.qrels",
]
REL_THRESHOLD = 2          # runner: recallRelevantThreshold / binaryRelevantThreshold
NDCG_CUTS = [10, 20, 100]
RECALL_CUTS = [100, 1000]


# ---------- 讀資料 ----------

def load_run_topics(run_dir):
    """回傳 {qid: (fusion_rows, full_ranking_docids)}"""
    tdir = os.path.join(run_dir, "topics")
    out = {}
    for name in sorted(os.listdir(tdir)):
        if not name.endswith(".fusion_scores.json"):
            continue
        qid = name[: -len(".fusion_scores.json")]
        fusion = json.load(open(os.path.join(tdir, name), encoding="utf-8"))
        if not fusion:
            continue
        runfile = os.path.join(tdir, f"{qid}.runfile.trec")
        if not os.path.exists(runfile):
            continue
        ranking = []
        for line in open(runfile, encoding="utf-8"):
            parts = line.split()
            if len(parts) >= 3:
                ranking.append(parts[2])
        out[qid] = (fusion, ranking)
    return out


def load_qrels(path, qids):
    q = defaultdict(dict)
    want = set(qids)
    for line in open(path, encoding="utf-8"):
        parts = line.split()
        if len(parts) < 4:
            continue
        qid, _, docid, rel = parts[0], parts[1], parts[2], parts[3]
        if qid not in want:
            continue
        try:
            q[qid][docid] = int(rel)
        except ValueError:
            pass
    return q


# ---------- 融合重算 ----------

def ce_is_dead(fusion, max_ce_threshold):
    """CE 失效偵測：整題最高 ce_calibrated 都達不到門檻 => CE 對這題沒有鑑別力。
    dev22 只有 topic 515 觸發（max_ce=0.362）；其餘 21 題 max_ce 在 0.811-0.998。"""
    ce = [x.get("ce_calibrated") for x in fusion
          if isinstance(x.get("ce_calibrated"), (int, float))]
    return bool(ce) and max(ce) < max_ce_threshold


def refuse(fusion, K, floor, weights=(1.0, 1.0, 1.0), fallback_max_ce=None,
           fallback_mode="bm25"):
    """依 K 與 FLOOR 重算 head 排序，回傳 docid 清單。

    fallback_max_ce: 非 None 時啟用「CE 失效退回」——該題最高 ce_calibrated 低於此值，
    就改用 fallback_mode 排序（bm25 = 純 BM25 名次；drop_ce = BM25+dense 兩軌）。
    """
    if fallback_max_ce is not None and ce_is_dead(fusion, fallback_max_ce):
        n = len(fusion)
        if fallback_mode == "bm25":
            key = lambda r: (r.get("bm25_rank") if r.get("bm25_rank") is not None else n)
            return [r["docid"] for r in sorted(fusion, key=key)]
        # drop_ce: 只用 BM25 + dense 兩軌 RRF
        def two_track(r):
            rb = r.get("bm25_rank"); rd = r.get("dense_rank")
            rb = n if rb is None else rb
            s = weights[0] / (K + rb + 1)
            if rd is not None:
                s += weights[2] / (K + rd + 1)
            return -s
        return [r["docid"] for r in sorted(fusion, key=two_track)]

    wb, wc, wd = weights
    n = len(fusion)
    scored = []
    for r in fusion:
        rb = r.get("bm25_rank")
        rc = r.get("ce_rank")
        rd = r.get("dense_rank")
        rb = n if rb is None else rb
        rc = n if rc is None else rc
        s = wb / (K + rb + 1) + wc / (K + rc + 1)
        use_dense = rd is not None
        if use_dense:
            s += wd / (K + rd + 1)
        best = min([x for x in (r.get("bm25_rank"), r.get("ce_rank"), r.get("dense_rank"))
                    if x is not None] or [n])
        scored.append({"docid": r["docid"], "fused": s, "best": best,
                       "bm25": r.get("bm25_rank"), "ce": r.get("ce_rank"),
                       "dense": r.get("dense_rank")})
    scored.sort(key=lambda x: -x["fused"])

    if floor <= 0:
        return [x["docid"] for x in scored]

    # 每軌保底：每一軌自己的 top-FLOOR 進 floorSet
    floor_set = set()
    for key in ("bm25", "ce", "dense"):
        for x in scored:
            r = x[key]
            if r is not None and r < floor:
                floor_set.add(x["docid"])
    # floorSet 依「最佳單軌名次」排前面（同名次以 fused 高者優先），其餘維持 fused 順序
    head = sorted([x for x in scored if x["docid"] in floor_set],
                  key=lambda x: (x["best"], -x["fused"]))
    rest = [x for x in scored if x["docid"] not in floor_set]
    return [x["docid"] for x in head + rest]


# ---------- 指標 ----------

def ndcg_at(ranked, rels, k):
    dcg = 0.0
    for i, d in enumerate(ranked[:k]):
        g = rels.get(d, 0)
        if g > 0:
            dcg += g / math.log2(i + 2)
    ideal = sorted([v for v in rels.values() if v > 0], reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else 0.0


def recall_at(ranked, rels, k):
    total = sum(1 for v in rels.values() if v >= REL_THRESHOLD)
    if total == 0:
        return None
    hit = sum(1 for d in ranked[:k] if rels.get(d, 0) >= REL_THRESHOLD)
    return hit / total


def ap(ranked, rels):
    total = sum(1 for v in rels.values() if v >= REL_THRESHOLD)
    if total == 0:
        return None
    hits, s = 0, 0.0
    for i, d in enumerate(ranked):
        if rels.get(d, 0) >= REL_THRESHOLD:
            hits += 1
            s += hits / (i + 1)
    return s / total


def rr(ranked, rels):
    for i, d in enumerate(ranked):
        if rels.get(d, 0) >= REL_THRESHOLD:
            return 1.0 / (i + 1)
    return 0.0


def variable_k(fusion, tau=0.5, kmin=4, kmax=15):
    """複製 runner 的 writeVariableKSubmission 邏輯。
    k 只取決於 ce_calibrated（不隨 FLOOR/K 改變），改變的是「哪幾篇」進 top-k。"""
    confident = sum(1 for x in fusion
                    if isinstance(x.get("ce_calibrated"), (int, float))
                    and x["ce_calibrated"] >= tau)
    return max(kmin, min(kmax, confident, len(fusion)))


def evaluate_submission(rankings, ks, qrels_list):
    """變深度提交檔的指標：這才是 R 任務實際被評的東西。"""
    per_qrels = []
    for qrels in qrels_list:
        p_at_k, ndcg_at_k, unjudged = [], [], []
        for qid, ranked in rankings.items():
            rels = qrels.get(qid, {})
            if not rels:
                continue
            k = ks[qid]
            top = ranked[:k]
            p_at_k.append(sum(1 for d in top if rels.get(d, 0) >= REL_THRESHOLD) / k)
            ndcg_at_k.append(ndcg_at(top, rels, k))
            unjudged.append(sum(1 for d in top if d not in rels) / k)
        per_qrels.append({
            "sub_p": sum(p_at_k) / len(p_at_k),
            "sub_ndcg": sum(ndcg_at_k) / len(ndcg_at_k),
            "sub_unjudged": sum(unjudged) / len(unjudged),
        })
    keys = per_qrels[0].keys()
    return {k: sum(p[k] for p in per_qrels) / len(per_qrels) for k in keys}


def evaluate(rankings, qrels_list):
    """對三份 qrels 各評一次再算術平均。"""
    per_qrels = []
    for qrels in qrels_list:
        acc = defaultdict(list)
        for qid, ranked in rankings.items():
            rels = qrels.get(qid, {})
            if not rels:
                continue
            for k in NDCG_CUTS:
                acc[f"ndcg_{k}"].append(ndcg_at(ranked, rels, k))
            for k in RECALL_CUTS:
                v = recall_at(ranked, rels, k)
                if v is not None:
                    acc[f"recall_{k}"].append(v)
            v = ap(ranked, rels)
            if v is not None:
                acc["map"].append(v)
            acc["mrr"].append(rr(ranked, rels))
        per_qrels.append({k: sum(v) / len(v) for k, v in acc.items() if v})
    keys = per_qrels[0].keys()
    return {k: sum(p[k] for p in per_qrels) / len(per_qrels) for k in keys}


# ---------- 主流程 ----------

def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("run_dir")
    ap_.add_argument("--qrels-dir", default=None)
    ap_.add_argument("--focus-topic", default="515")
    ap_.add_argument("--floors", default="0,1,2,3,5")
    ap_.add_argument("--ks", default="60,30,20,10")
    ap_.add_argument("--fallback-thresholds", default="0.5")
    args = ap_.parse_args()

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    qrels_dir = args.qrels_dir or os.path.join(here, "kuan", "TREC-RAG", "data", "qrels")

    topics = load_run_topics(args.run_dir)
    if not topics:
        raise SystemExit(f"沒有讀到任何 fusion_scores.json：{args.run_dir}")
    qids = list(topics)
    qrels_list = [load_qrels(os.path.join(qrels_dir, f), qids) for f in QRELS_FILES]
    print(f"run: {args.run_dir}")
    print(f"topics: {len(qids)}｜qrels: {len(qrels_list)} 份｜"
          f"head 大小中位數: {sorted(len(f) for f, _ in topics.values())[len(topics)//2]}\n")

    floors = [int(x) for x in args.floors.split(",")]
    ks = [int(x) for x in args.ks.split(",")]

    sub_ks = {qid: variable_k(fusion) for qid, (fusion, _) in topics.items()}
    print(f"變深度 k：min={min(sub_ks.values())} median="
          f"{sorted(sub_ks.values())[len(sub_ks)//2]} max={max(sub_ks.values())} "
          f"mean={sum(sub_ks.values())/len(sub_ks):.1f}\n")

    # 條件組合：(K, FLOOR, 標籤, fallback 設定)
    conds = [(K, FL, f"{K}/{FL}", None, None) for K in ks for FL in floors]
    # 修法 C：CE 失效退回（只影響 max_ce 低於門檻的題目）
    for thr in [float(x) for x in args.fallback_thresholds.split(",") if x]:
        for mode in ("bm25", "drop_ce"):
            conds.append((ks[0], 0, f"C:{mode}<{thr}", thr, mode))

    base_key = None
    rows = []
    for K, FL, label, fb_thr, fb_mode in conds:
        rankings = {}
        changed = 0
        for qid, (fusion, full) in topics.items():
            head = refuse(fusion, K, FL, fallback_max_ce=fb_thr,
                          fallback_mode=fb_mode or "bm25")
            rankings[qid] = head + full[len(head):]
            if base_key is not None and rankings[qid][:10] != rows[0][3][qid][:10]:
                changed += 1
        m = evaluate(rankings, qrels_list)
        m.update(evaluate_submission(rankings, sub_ks, qrels_list))
        # 焦點題：前 4 名有幾篇是相關的（變深度最小 k=4）
        f_hits = []
        if args.focus_topic in rankings:
            for qrels in qrels_list:
                rels = qrels.get(args.focus_topic, {})
                f_hits.append(sum(1 for d in rankings[args.focus_topic][:4]
                                  if rels.get(d, 0) >= REL_THRESHOLD))
        if base_key is None:
            base_key = label
        m["changed_topics"] = changed
        rows.append((label, m, f_hits, rankings))

    base = dict(rows[0][1])
    print("【提交檔】變深度 submission —— R 任務實際被評的東西")
    hdr = (f"{'條件':>14s} | {'nDCG@k':>8s} {'Δ':>8s} | {'P@k':>7s} {'Δ':>8s} "
           f"| {'未判定':>7s} | {'動到幾題':>8s} | t{args.focus_topic} P@4")
    print(hdr)
    print("-" * (len(hdr) + 6))
    for label, m, f_hits, _ in rows:
        dn = m.get("sub_ndcg", 0) - base.get("sub_ndcg", 0)
        dp = m.get("sub_p", 0) - base.get("sub_p", 0)
        mark = "  <= 現行" if label == base_key else ""
        fh = "/".join(str(x) for x in f_hits) if f_hits else "-"
        print(f"{label:>14s} | {m.get('sub_ndcg',0):8.4f} {dn:+8.4f} | {m.get('sub_p',0):7.4f} "
              f"{dp:+8.4f} | {m.get('sub_unjudged',0):7.4f} | {m.get('changed_topics',0):8d} "
              f"| {fh:>9s}{mark}")

    print("\n【候選池】完整 top-5000 排序 —— 診斷用，不是繳交檔")
    hdr = (f"{'條件':>14s} | {'nDCG@10':>9s} {'Δ':>8s} | {'nDCG@20':>9s} "
           f"| {'R@100':>7s} | {'R@1000':>8s} | {'MAP':>7s} | {'MRR':>7s}")
    print(hdr)
    print("-" * (len(hdr) + 6))
    for label, m, f_hits, _ in rows:
        d10 = m.get("ndcg_10", 0) - base.get("ndcg_10", 0)
        mark = "  <= 現行" if label == base_key else ""
        print(f"{label:>14s} | {m.get('ndcg_10',0):9.4f} {d10:+8.4f} | {m.get('ndcg_20',0):9.4f} "
              f"| {m.get('recall_100',0):7.4f} | {m.get('recall_1000',0):8.4f} "
              f"| {m.get('map',0):7.4f} | {m.get('mrr',0):7.4f}{mark}")

    print(f"\n條件格式：K/FLOOR = 修法AB；C:<模式><門檻> = 修法C（CE 失效退回）")
    print(f"Δ 相對第一列（{base_key}）｜動到幾題 = top-10 有變動的題數")
    print(f"t{args.focus_topic} P@4 = 焦點題前 4 名有幾篇 rel>=2（三份 qrels 依序），"
          f"變深度最小 k=4 所以這是該題的下限")
    print("指標與 runner evalAll() 同慣例：nDCG 線性 gain、Recall/MAP/MRR 用 rel>=2、三份 qrels 算術平均")


if __name__ == "__main__":
    main()
