#!/usr/bin/env python3
"""離線消融：④ head 重排的三軌融合，每一軌到底有沒有用。

不打任何 API、不重跑檢索、不跑 CE —— 直接讀既有 run 的
topics/<qid>.fusion_scores.json（裡面已經有 bm25_rank / ce_rank / dense_rank）
重算 RRF 排序並用三份 qrels 評分。幾秒鐘的事。

回答的問題：V1b 想移除 dense 那一軌（少打一次 embedding API、少一個失敗點），
在「深度不變」的前提下這樣做會變好還是變壞？

⚠️ 這裡**只能**比軌數，不能比深度。V1 的 rerank_depth=100，所以凍結檔只有前 100 名
   —— 101–300 名的文件從來沒被 CE / dense 打過分，要那個數字只能真的重跑。

用法:
  python3 tools/ablate_tracks.py runs/ladder/V1
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sweep_fusion_fix import (  # noqa: E402
    QRELS_FILES, load_run_topics, load_qrels, refuse, evaluate,
    evaluate_submission, variable_k,
)

# (標籤, 權重 bm25/ce/dense)  —— 權重 0 等同於把那一軌拿掉
COMBOS = [
    ("三軌 BM25+CE+dense（V1 正線）", (1.0, 1.0, 1.0)),
    ("雙軌 BM25+CE（V1b 想測的）", (1.0, 1.0, 0.0)),
    ("雙軌 BM25+dense", (1.0, 0.0, 1.0)),
    ("雙軌 CE+dense", (0.0, 1.0, 1.0)),
    ("單軌 BM25", (1.0, 0.0, 0.0)),
    ("單軌 CE", (0.0, 1.0, 0.0)),
    ("單軌 dense", (0.0, 0.0, 1.0)),
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run_dir")
    p.add_argument("--qrels-dir", default=None)
    p.add_argument("--k", type=int, default=60, help="RRF 常數，與 runner 的 fusion_rrf_k 一致")
    args = p.parse_args()

    # qrels 預設往上逐層找 team-copies/kuan/TREC-RAG/data/qrels（本資料夾可能被放在任何深度）
    qrels_dir = args.qrels_dir
    if not qrels_dir:
        d = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for _ in range(6):
            cand = os.path.join(d, "kuan", "TREC-RAG", "data", "qrels")
            if os.path.isdir(cand):
                qrels_dir = cand
                break
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    if not qrels_dir or not os.path.isdir(qrels_dir):
        raise SystemExit("找不到 qrels，用 --qrels-dir 指定")

    topics = load_run_topics(args.run_dir)
    if not topics:
        raise SystemExit(f"沒有讀到任何 fusion_scores.json：{args.run_dir}")
    qids = list(topics)
    qrels_list = [load_qrels(os.path.join(qrels_dir, f), qids) for f in QRELS_FILES]
    head_sizes = sorted(len(f) for f, _ in topics.values())

    print(f"run: {args.run_dir}")
    print(f"topics: {len(qids)}｜qrels: {len(qrels_list)} 份｜"
          f"重排深度（head 大小）中位數: {head_sizes[len(head_sizes)//2]}")
    print("不打任何 API：只讀凍結的 fusion_scores.json 重算融合\n")

    sub_ks = {qid: variable_k(fusion) for qid, (fusion, _) in topics.items()}

    base_top10 = None
    rows = []
    for label, w in COMBOS:
        rankings = {}
        for qid, (fusion, full) in topics.items():
            head = refuse(fusion, args.k, 0, weights=w)
            rankings[qid] = head + full[len(head):]
        m = evaluate(rankings, qrels_list)
        m.update(evaluate_submission(rankings, sub_ks, qrels_list))
        top10 = {q: r[:10] for q, r in rankings.items()}
        if base_top10 is None:
            base_top10 = top10
            changed = 0
        else:
            changed = sum(1 for q in top10 if top10[q] != base_top10[q])
        rows.append((label, m, changed))

    hdr = f"{'融合方式':<30}{'提交nDCG@k':>12}{'nDCG@10':>10}{'nDCG@100':>10}{'R@1000':>9}{'MAP':>8}{'動到幾題':>9}"
    print(hdr)
    print("-" * len(hdr))
    base = rows[0][1]
    for label, m, changed in rows:
        print(f"{label:<30}{m['sub_ndcg']:>12.4f}{m['ndcg_10']:>10.4f}"
              f"{m['ndcg_100']:>10.4f}{m['recall_1000']:>9.4f}{m['map']:>8.4f}{changed:>9}")
    print()
    print("相對三軌正線的差：")
    for label, m, _ in rows[1:]:
        d = m['sub_ndcg'] - base['sub_ndcg']
        print(f"  {label:<30} 提交 nDCG@k {d:+.4f}"
              f"｜nDCG@10 {m['ndcg_10']-base['ndcg_10']:+.4f}")
    print()
    print("註：R@1000 / nDCG@100 在各組之間幾乎不會變 —— 重排只動前 100 名的順序，"
          "不換候選集合。這也是 ④ 的驗收條件。")


if __name__ == "__main__":
    main()
