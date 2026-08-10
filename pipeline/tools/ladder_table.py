#!/usr/bin/env python3
"""R 任務階梯總表：一次列出所有版本的檢索指標，**兩個相關門檻並排**。

為什麼要兩欄
------------
umbrela 判官給 0–3 分，「相關」從哪一級起算是自己選的：
  rel>=1  1 分(有提到但沒回答)也算相關 → 門檻鬆 → 分數高
  rel>=2  至少要 2 分(有回答到)才算   → TREC 慣例，也是 eval_submission.ts 的 REL_THRESHOLD

同一個提交檔在兩把尺下 nDCG@10 可以差 0.015（VFs：0.7563 vs 0.7414）。
之前這張表只印一欄、而且 tools/full_metrics.py 的 ndcg_at() 門檻寫死 rel>=1，
結果整張表的 nDCG 是 rel>=1、Recall/MAP/MRR 卻是 rel>=2 —— 同一行兩把尺。
外部拿到的 0.756291 也因此被誤當成「比我們的 0.7414 高」，其實是同一次 run。

⚠️ 對外引用任何一個數字都要標門檻。**預設看 rel>=2 那欄。**

用法
    python3 tools/ladder_table.py                       # 全部版本，依 rel>=2 的 nDCG@10 排序
    python3 tools/ladder_table.py --sort rel1           # 改依 rel>=1 排序
    python3 tools/ladder_table.py --file submission_variable_k.trec
    python3 tools/ladder_table.py --tsv out.tsv
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import full_metrics as F  # noqa: E402

# 只列真的跑完的正式版本；-smoke / 中途夭折的不列。
SKIP_SUFFIX = ("-smoke", "-smoke2")

COLS = [("nDCG@10", "ndcg@10"), ("nDCG@100", "ndcg@100"), ("R@100", "R@100"),
        ("R@1000", "R@1000"), ("MAP", "MAP"), ("MRR", "MRR"), ("P@10", "P@10")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", default="runs/ladder")
    ap.add_argument("--file", default="submission_final_t01.trec",
                    help="每版要評的檔名（R 任務實際提交的是這支）")
    ap.add_argument("--qrels-dir", default=None)
    ap.add_argument("--sort", choices=["rel2", "rel1"], default="rel2")
    ap.add_argument("--tsv", default=None)
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    qdir = args.qrels_dir or os.path.join(
        F.find_up(os.path.join("kuan", "TREC-RAG"), here) or "", "data", "qrels")
    if not os.path.isdir(qdir):
        raise SystemExit(f"找不到 qrels 目錄：{qdir}（用 --qrels-dir 指定）")

    rows = []
    for name in sorted(os.listdir(args.runs_dir)):
        d = os.path.join(args.runs_dir, name)
        if not os.path.isdir(d) or name.endswith(SKIP_SUFFIX):
            continue
        p = os.path.join(d, args.file)
        if not os.path.exists(p):
            continue
        run = F.load_trec(p)
        ql = [F.load_qrels(os.path.join(qdir, f), list(run)) for f in F.QRELS_FILES]
        m = F.evaluate(run, ql)
        rows.append((name, m, len(run)))

    if not rows:
        raise SystemExit(f"{args.runs_dir} 底下沒有任何 {args.file}")

    key = "ndcg@10" if args.sort == "rel2" else "ndcg@10_rel1"
    rows.sort(key=lambda r: -r[1].get(key, 0))

    print(f"qrels: 3 份（{os.path.basename(qdir)}）｜三份各評一次再算術平均｜檔案：{args.file}")
    print("兩個相關門檻並排。rel>=2 是我們的官方口徑（TREC 慣例 / eval_submission.ts）。\n")
    w = max(12, max(len(r[0]) for r in rows) + 2)
    head = "  # " + "版本".ljust(w - 2)
    head += "".join(f"{lbl:>10}" for lbl, _ in COLS) + "   |"
    head += "".join(f"{lbl:>10}" for lbl, _ in COLS)
    print(" " * (5 + w) + "─" * (10 * len(COLS)) + " rel>=2 " + "─" * 3
          + "│" + "─" * 6 + " rel>=1 " + "─" * (10 * len(COLS) - 14))
    print(head)
    print("─" * len(head))
    for i, (name, m, ntop) in enumerate(rows, 1):
        line = f"{i:3d} " + name.ljust(w - 2)
        line += "".join(f"{m.get(k, 0):>10.4f}" for _, k in COLS) + "   |"
        line += "".join(f"{m.get(k + '_rel1', 0):>10.4f}" for _, k in COLS)
        if ntop != rows[0][2]:
            line += f"  ⚠️ {ntop} 題"
        print(line)

    print(f"\n題數：{rows[0][2]}｜⚠️ 標記代表題數不同，不可直接比較")
    print("引用時務必標門檻。R@100 與 R@1000 在提交檔上會相等 —— 提交深度只到 ~94，"
          "\n這是「提交集合的 recall」，不是候選池 recall（那要看 candidate_pool_top5000.trec）。")

    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8") as f:
            f.write("version\ttopics\t" + "\t".join(
                [f"{l}_rel2" for l, _ in COLS] + [f"{l}_rel1" for l, _ in COLS]) + "\n")
            for name, m, ntop in rows:
                f.write(name + f"\t{ntop}\t" + "\t".join(
                    [f"{m.get(k, 0):.6f}" for _, k in COLS]
                    + [f"{m.get(k + '_rel1', 0):.6f}" for _, k in COLS]) + "\n")
        print(f"TSV -> {args.tsv}")


if __name__ == "__main__":
    main()
