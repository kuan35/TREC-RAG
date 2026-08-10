#!/usr/bin/env python3
"""獨立重算簡報上的 R 指標，跟 full_metrics.py 對答案。

    /home/intern/miniconda3/bin/python tools/verify_metrics.py

為什麼要有這支
--------------
簡報上的六版四欄數字全部來自 full_metrics.py。一支程式自己說自己對不算證明 ——
如果它的 nDCG 寫錯了，重跑一百次還是同一個錯的數字（那支檔頭就記著一次
「nDCG 門檻寫死」的事故）。這裡照公開定義另外寫一份，兩邊獨立算完再比。

刻意不 import full_metrics 的任何東西，連讀檔都自己來。

三件事一起檢查
--------------
1. 版本身分：各 run 目錄的 config.json 是不是簡報說的那一版
2. 數值：nDCG@10 / P@10 / R@1000 / MAP，六個版本共 24 個數字
3. 可審核性：印出某一題前 10 名的相關標記，讓人可以用手算對一次

指標定義（與 TREC 慣例一致，門檻 rel ≥ 2）
  nDCG@k  gain 用原始分級（linear），折扣 log2(i+2)；理想序取所有 rel≥2 由大到小
  P@k     前 k 名裡 rel≥2 的比例，沒判定的算 0
  R@k     前 k 名裡 rel≥2 的數量 ÷ 該題所有 rel≥2 的數量
  MAP@1000 前 1000 名裡每命中一篇就記一次當下的精確率，總和 ÷ 該題所有 rel≥2 的數量
  三份 qrels 各自算完題目平均，再對三份取算術平均
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys

QRELS = ["rag25-climbmix-umbrela-codex-gpt5.5-medium-reasoning-v1.qrels",
         "rag25-climbmix-umbrela-ministral-3-14b-instruct-2512-v2.qrels",
         "rag25-climbmix-umbrela-qwen3.5-9b-v2.qrels"]
THR = 2

# 簡報上的六列 -> run 目錄，以及簡報印的四個數字
DECK = [
    ("起點",     "V0",         (0.6155, 0.7773, 0.2635, 0.1433)),
    ("第 1 版",  "V1",         (0.7202, 0.8833, 0.2945, 0.1648)),
    ("第 2 版",  "V3",         (0.7444, 0.9000, 0.3067, 0.1726)),
    ("第 3 版",  "V4",         (0.7440, 0.9030, 0.3005, 0.1704)),
    ("第 4 版",  "VFs",        (0.7456, 0.9076, 0.2937, 0.1711)),
    ("現在這版", "VFs_deepce", (0.7456, 0.9076, 0.3159, 0.1764)),
]
COLS = ("nDCG@10", "P@10", "R@1000", "MAP@1000")


def read_run(path):
    """TREC run 檔 -> {qid: [docid 依名次]}。第 4 欄是 rank，照它排而不是照檔案順序。"""
    per = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            f = line.split()
            if len(f) >= 4:
                per.setdefault(f[0], []).append((int(f[3]), f[2]))
    return {q: [d for _, d in sorted(v)] for q, v in per.items()}


def read_qrels(path, qids):
    per = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            f = line.split()
            if len(f) >= 4 and f[0] in qids:
                try:
                    per.setdefault(f[0], {})[f[2]] = int(f[3])
                except ValueError:
                    pass
    return per


def score(ranked, rels):
    """一題的四個指標。"""
    gains = [rels.get(d, 0) for d in ranked]
    n_rel = sum(1 for v in rels.values() if v >= THR)

    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains[:10]) if g >= THR)
    ideal = sorted((v for v in rels.values() if v >= THR), reverse=True)[:10]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    ndcg10 = dcg / idcg if idcg else 0.0

    p10 = sum(1 for g in gains[:10] if g >= THR) / 10 if gains[:10] else None
    r1000 = (sum(1 for g in gains[:1000] if g >= THR) / n_rel) if n_rel else None

    # AP 也截在 1000 —— 與 R@1000 同一個深度，不然會變成拿兩把尺比
    hit, acc = 0, 0.0
    for i, g in enumerate(gains[:1000]):
        if g >= THR:
            hit += 1
            acc += hit / (i + 1)
    ap = acc / n_rel if n_rel else None
    return ndcg10, p10, r1000, ap


def evaluate(run, qdir):
    """三份 qrels 各算一次題目平均，再取三份的算術平均。"""
    per_qrels = []
    for name in QRELS:
        rows = [[], [], [], []]
        qrels = read_qrels(os.path.join(qdir, name), set(run))
        for qid, ranked in run.items():
            rels = qrels.get(qid)
            if not rels:
                continue
            for slot, v in enumerate(score(ranked, rels)):
                if v is not None:
                    rows[slot].append(v)
        per_qrels.append([sum(c) / len(c) if c else 0.0 for c in rows])
    return [sum(q[i] for q in per_qrels) / len(per_qrels) for i in range(4)]


def audit(run, qdir, qid=None):
    """印一題的前 10 名與相關標記，讓 nDCG@10 可以用手驗算。"""
    qrels = read_qrels(os.path.join(qdir, QRELS[0]), set(run))
    qid = qid or sorted(k for k in run if k in qrels)[0]
    ranked, rels = run[qid][:10], qrels[qid]
    print(f"\n人工可驗算的一題（qrels 用第一份，題號 {qid}）")
    print("  名次  相關分  gain/log2(i+2)")
    dcg = 0.0
    for i, d in enumerate(ranked):
        g = rels.get(d, 0)
        c = g / math.log2(i + 2) if g >= THR else 0.0
        dcg += c
        print(f"  {i+1:>4}  {g:>5}   {c:.4f}   {d}")
    ideal = sorted((v for v in rels.values() if v >= THR), reverse=True)[:10]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    print(f"  DCG = {dcg:.4f}　理想序 {ideal}　IDCG = {idcg:.4f}"
          f"　nDCG@10 = {dcg/idcg:.4f}")


def find_qrels():
    d = os.path.abspath("tools")
    for _ in range(8):
        cand = os.path.join(d, "kuan", "TREC-RAG", "data", "qrels")
        if os.path.isdir(cand):
            return cand
        p = os.path.dirname(d)
        if p == d:
            break
        d = p
    raise SystemExit("找不到 qrels 目錄")


def main() -> int:
    qdir = find_qrels()
    print(f"qrels：{qdir}")
    for f in QRELS:
        path = os.path.join(qdir, f)
        print(f"  {os.path.getsize(path):>10,} bytes  {f}")

    print("\n① 版本身分（config.json 的關鍵設定）")
    for label, d, _ in DECK:
        cfg = f"runs/ladder/{d}/config.json"
        if not os.path.exists(cfg):
            print(f"  {label:<8} {d:<11} （沒有 config.json，離線後處理產物）")
            continue
        c = json.load(open(cfg))
        pol = c.get("policy", c)
        keys = ("output_depth", "rerank_depth", "q2d_enabled", "facet_queries",
                "splice_head_keep", "followup_enabled")
        got = "  ".join(f"{k}={pol[k]}" for k in keys if k in pol)
        print(f"  {label:<8} {d:<11} {got}")

    print("\n② 數值：本支獨立重算 vs 簡報印的")
    print(f"  {'版本':<9}{'指標':<9}{'獨立重算':>10}{'簡報':>10}{'差':>9}")
    worst, first_run = 0.0, None
    for label, d, deck_vals in DECK:
        run = read_run(f"runs/ladder/{d}/candidate_pool_top5000.trec")
        first_run = first_run or (run, d)
        mine = evaluate(run, qdir)
        for col, a, b in zip(COLS, mine, deck_vals):
            diff = abs(a - b)
            worst = max(worst, diff)
            flag = "" if diff < 5e-5 else "   ← 不符"
            print(f"  {label:<9}{col:<9}{a:>10.4f}{b:>10.4f}{diff:>9.5f}{flag}")

    print("\n③ 交叉比對 full_metrics.py（簡報數字的來源）")
    out = subprocess.run([sys.executable, "tools/full_metrics.py"]
                         + [f"runs/ladder/{d}" for _, d, _ in DECK],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.split()[:1] and line.split()[0] in ("指標", "題數", "ndcg@10", "P@10", "R@1000", "MAP@1000"):
            print("  " + line)

    audit(*first_run[:1], qdir)
    print(f"\n最大差異 {worst:.5f}　"
          + ("兩份獨立實作全部吻合" if worst < 5e-5 else "有欄位對不上，見上面標記"))
    return 0 if worst < 5e-5 else 1


if __name__ == "__main__":
    sys.exit(main())
