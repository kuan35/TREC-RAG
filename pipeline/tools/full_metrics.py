#!/usr/bin/env python3
"""完整檢索指標：從存下來的 .trec 檔離線重算，不需要重跑 pipeline。

runner 內建的 metrics.json 只算 nDCG@{10,20,100,1000} / Recall@{20,100,500,1000} / MAP / MRR。
候選池是 Top-5000，深層欄位（R@2000..5000、nDCG@2000..5000、MAP@k）有意義卻沒被算，
而且少華的週報是用那張深層表在比較的。這支工具補齊，並且對任何版本用同一把尺。

兩把尺一起報（團隊內部三種口徑都出現過，所以兩個都列出來避免混淆）：
  rel>=2  預設。與 scripts/eval_submission.ts 的 REL_THRESHOLD=2 一致，也是 TREC 慣例
          （umbrela 的 1 分是「有提到但沒回答」，當成相關會虛胖）
  rel>=1  加 --rel1 切換
**兩把尺都套用到所有指標，包含 nDCG。** 舊版 ndcg_at() 沒有 thr、寫死 rel>=1，
--rel1 也切不動它，導致整張階梯表的 nDCG 是 rel>=1、其餘四欄是 rel>=2。已修，見該函式註解。
nDCG 用線性 gain 的原始分級（與 runner 的 ndcgGainMode:'linear' 一致）。

用法:
  python3 tools/full_metrics.py runs/ladder/V1                    # 讀該版的候選池 + 提交檔
  python3 tools/full_metrics.py runs/ladder/V0 runs/ladder/V1     # 多版並排比較
  python3 tools/full_metrics.py --trec some_run.trec              # 直接指定單一 trec 檔
  python3 tools/full_metrics.py runs/ladder/V1 --tsv out.tsv
"""
import argparse
import glob
import json
import math
import os
from collections import defaultdict

QRELS_FILES = [
    "rag25-climbmix-umbrela-codex-gpt5.5-medium-reasoning-v1.qrels",
    "rag25-climbmix-umbrela-ministral-3-14b-instruct-2512-v2.qrels",
    "rag25-climbmix-umbrela-qwen3.5-9b-v2.qrels",
]
PREC_CUTS = [5, 10, 20]
RECALL_CUTS = [10, 20, 50, 100, 200, 500, 1000, 2000, 3000, 4000, 5000]
NDCG_CUTS = [10, 20, 50, 100, 200, 500, 1000, 2000, 3000, 5000]
MAP_CUTS = [100, 1000, 5000]
JUDGED_CUTS = [10, 100, 1000]


def find_up(rel, start, levels=8):
    d = os.path.abspath(start)
    for _ in range(levels):
        cand = os.path.join(d, rel)
        if os.path.isdir(cand):
            return cand
        p = os.path.dirname(d)
        if p == d:
            break
        d = p
    return None


def load_trec(path):
    """回傳 {qid: [docid, ...]}，依 rank 排序。"""
    run = defaultdict(list)
    for line in open(path, encoding="utf-8"):
        parts = line.split()
        if len(parts) >= 4:
            run[parts[0]].append((int(parts[3]), parts[2]))
    return {q: [d for _, d in sorted(v)] for q, v in run.items()}


def load_qrels(path, qids):
    q = defaultdict(dict)
    want = set(qids)
    for line in open(path, encoding="utf-8"):
        p = line.split()
        if len(p) < 4 or p[0] not in want:
            continue
        try:
            q[p[0]][p[2]] = int(p[3])
        except ValueError:
            pass
    return q


def ndcg_at(ranked, rels, k, thr):
    """⚠️ thr 是必填,不要給預設值。

    這支原本簽名是 (ranked, rels, k),門檻寫死 `> 0`(rel>=1),而同檔的
    recall_at / ap_at / rr 都收 thr 且都以 thr=2 呼叫 —— 同一張表裡四欄一把尺、
    nDCG 另一把。main() 的 --rel1 也只切換 Recall/MAP/MRR,nDCG 永遠是 rel>=1,
    標頭卻照印「rel>=2」。VFs 在兩把尺下差 0.0149(0.7563 vs 0.7414),
    整張階梯表因此高估,還跟外部拿到的 0.756291 並列比較過。
    留必填參數就是要讓任何漏傳的呼叫端在 import 時就炸掉,不要靜默沿用舊行為。
    """
    dcg = sum(rels.get(d, 0) / math.log2(i + 2) for i, d in enumerate(ranked[:k]) if rels.get(d, 0) >= thr)
    ideal = sorted((v for v in rels.values() if v >= thr), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else 0.0


def precision_at(ranked, rels, k, thr):
    """P@k —— 前 k 名裡有幾成是相關的。未判定的文件算成 0(不是跳過)。"""
    if not ranked[:k]:
        return None
    return sum(1 for d in ranked[:k] if rels.get(d, 0) >= thr) / k


def recall_at(ranked, rels, k, thr):
    total = sum(1 for v in rels.values() if v >= thr)
    if total == 0:
        return None
    return sum(1 for d in ranked[:k] if rels.get(d, 0) >= thr) / total


def ap_at(ranked, rels, k, thr):
    total = sum(1 for v in rels.values() if v >= thr)
    if total == 0:
        return None
    hits, s = 0, 0.0
    for i, d in enumerate(ranked[:k]):
        if rels.get(d, 0) >= thr:
            hits += 1
            s += hits / (i + 1)
    return s / total


def rr(ranked, rels, thr):
    for i, d in enumerate(ranked):
        if rels.get(d, 0) >= thr:
            return 1.0 / (i + 1)
    return 0.0


def judged_at(ranked, rels, k):
    if not ranked[:k]:
        return None
    return sum(1 for d in ranked[:k] if d in rels) / len(ranked[:k])


def evaluate(run, qrels_list):
    """對三份 qrels 各評一次再算術平均。"""
    per = []
    for qrels in qrels_list:
        acc = defaultdict(list)
        for qid, ranked in run.items():
            rels = qrels.get(qid, {})
            if not rels:
                continue
            for thr, tag in ((2, ""), (1, "_rel1")):
                # nDCG 跟其他指標同一組門檻,兩把尺都算,不再各走各的。
                for k in NDCG_CUTS:
                    acc[f"ndcg@{k}{tag}"].append(ndcg_at(ranked, rels, k, thr))
                acc[f"ndcg{tag}"].append(ndcg_at(ranked, rels, len(ranked), thr))
                for k in PREC_CUTS:
                    v = precision_at(ranked, rels, k, thr)
                    if v is not None:
                        acc[f"P@{k}{tag}"].append(v)
                for k in RECALL_CUTS:
                    v = recall_at(ranked, rels, k, thr)
                    if v is not None:
                        acc[f"R@{k}{tag}"].append(v)
                for k in MAP_CUTS:
                    v = ap_at(ranked, rels, k, thr)
                    if v is not None:
                        acc[f"MAP@{k}{tag}"].append(v)
                v = ap_at(ranked, rels, len(ranked), thr)
                if v is not None:
                    acc[f"MAP{tag}"].append(v)
                acc[f"MRR{tag}"].append(rr(ranked, rels, thr))
            for k in JUDGED_CUTS:
                v = judged_at(ranked, rels, k)
                if v is not None:
                    acc[f"judged@{k}"].append(v)
        per.append({k: sum(v) / len(v) for k, v in acc.items() if v})
    keys = sorted(set().union(*(p.keys() for p in per)))
    return {k: sum(p.get(k, 0) for p in per) / len(per) for k in keys}


def resolve_runs(target):
    """一個版本目錄 -> {標籤: trec 路徑}；也接受直接給 .trec。"""
    if target.endswith(".trec"):
        return {os.path.basename(target): target}
    out = {}
    name = os.path.basename(os.path.normpath(target))
    for fn, tag in (("candidate_pool_top5000.trec", "pool"),
                    ("candidate_pool_top1000.trec", "pool"),
                    ("submission_variable_k.trec", "submission")):
        p = os.path.join(target, fn)
        if os.path.exists(p) and f"{name}/{tag}" not in out:
            out[f"{name}/{tag}"] = p
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+", help="版本目錄或 .trec 檔")
    ap.add_argument("--qrels-dir", default=None)
    ap.add_argument("--tsv", default=None)
    ap.add_argument("--rel1", action="store_true", help="改列 rel>=1 那把尺")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    qdir = args.qrels_dir or os.path.join(find_up(os.path.join("kuan", "TREC-RAG"), here) or "", "data", "qrels")
    if not os.path.isdir(qdir):
        raise SystemExit(f"找不到 qrels 目錄：{qdir}（用 --qrels-dir 指定）")

    runs = {}
    for t in args.targets:
        runs.update(resolve_runs(t))
    if not runs:
        raise SystemExit("沒有找到任何 .trec")

    results = {}
    for label, path in runs.items():
        run = load_trec(path)
        qrels_list = [load_qrels(os.path.join(qdir, f), list(run)) for f in QRELS_FILES]
        results[label] = evaluate(run, qrels_list)
        results[label]["_topics"] = len(run)
        results[label]["_depth"] = max((len(v) for v in run.values()), default=0)

    tag = "_rel1" if args.rel1 else ""
    rows = ([f"ndcg@{k}{tag}" for k in NDCG_CUTS] + [f"ndcg{tag}"]
            + [f"P@{k}{tag}" for k in PREC_CUTS]
            + [f"R@{k}{tag}" for k in RECALL_CUTS]
            + [f"MAP@{k}{tag}" for k in MAP_CUTS] + [f"MAP{tag}", f"MRR{tag}"]
            + [f"judged@{k}" for k in JUDGED_CUTS])
    labels = list(results)
    w = max(14, max(len(x) for x in labels) + 2)

    print(f"qrels: 3 份（{os.path.basename(qdir)}）｜三份各評一次再算術平均")
    print(f"相關門檻: {'rel>=1' if args.rel1 else 'rel>=2'}（含 nDCG，全部指標同一把尺）｜nDCG 線性 gain\n")
    print("指標".ljust(14) + "".join(l.rjust(w) for l in labels))
    print("題數".ljust(14) + "".join(str(results[l]["_topics"]).rjust(w) for l in labels))
    print("最大深度".ljust(12) + "".join(str(results[l]["_depth"]).rjust(w) for l in labels))
    print("-" * (14 + w * len(labels)))
    for r in rows:
        if not any(r in results[l] for l in labels):
            continue
        print(r.ljust(14) + "".join(
            (f"{results[l][r]:.4f}" if r in results[l] else "-").rjust(w) for l in labels))

    print(f"\n提示：pool = 完整候選池（診斷用）｜submission = 變深度提交檔（R 任務實際被評的）")
    print(f"      加 --rel1 看另一把尺；深層欄位（R@2000+）只有 Top-5000 的池子才有意義")

    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8") as f:
            f.write("metric\t" + "\t".join(labels) + "\n")
            for r in rows:
                if any(r in results[l] for l in labels):
                    f.write(r + "\t" + "\t".join(
                        (f"{results[l][r]:.6f}" if r in results[l] else "") for l in labels) + "\n")
        print(f"TSV -> {args.tsv}")


if __name__ == "__main__":
    main()
