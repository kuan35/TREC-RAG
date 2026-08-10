#!/usr/bin/env python3
"""所有版本的候選池 recall / nDCG 深度階梯（@1000 ~ @5000）。

為什麼要單獨一張表
------------------
VERSIONS.md §2.2 那張表的 R@100 是**提交檔**的 recall（每題只有 ~47 篇），
不是池 recall —— 兩者差 8.7 倍，很容易誤讀成「我們召回很差」。
提交深度是可以調的（見 §2.2 的深化版），池深才是檢索本身的天花板。

這張表量的是池，也就是「檢索階段最多能撈回多少」。
和學長 2025 報告 Table 2 同一個口徑（他們報 R@1000 / R@2000 / R@5000），
所以可以拿來對照架構差異 —— 但**絕對值不可比**（他們 301 題 TREC 2024，我們 22 題 2026 dev）。

    python3 tools/depth_ladder.py                 # 全部有池檔的版本
    python3 tools/depth_ladder.py VFs V3 V1       # 指定版本
"""
import glob, math, os, statistics, sys

QD = "/tmp2/intern/kuan/TREC-RAG/data/qrels"
CUTS = [10, 100, 1000, 2000, 3000, 4000, 5000]
REL = 2   # 官方口徑：rel>=2 才算相關（見 VERSIONS.md §0.2）

def load_qrels():
    out = {}
    for p in sorted(glob.glob(os.path.join(QD, "*.qrels"))):
        if "additions" in os.path.basename(p):
            continue
        d = {}
        for l in open(p):
            f = l.split()
            if len(f) == 4:
                d.setdefault(f[0], {})[f[2]] = int(f[3])
        out[os.path.basename(p)] = d
    return out

def load_run(p):
    r = {}
    for l in open(p):
        f = l.split()
        if len(f) >= 4:
            r.setdefault(f[0], []).append((int(f[3]), f[2]))
    return {q: [d for _, d in sorted(v)] for q, v in r.items()}

def metrics(run, Q):
    """三份 qrels 各算一次再平均。回傳 {指標名: 值}。"""
    acc = {}
    for rel in Q.values():
        per = {}
        for q, docs in run.items():
            if q not in rel:
                continue
            g = {d: (v if v >= REL else 0) for d, v in rel[q].items()}
            gold = {d for d, v in g.items() if v > 0}
            if not gold:
                continue
            ideal = sorted(g.values(), reverse=True)
            for c in CUTS:
                dcg = sum(g.get(d, 0) / math.log2(i + 2) for i, d in enumerate(docs[:c]))
                idcg = sum(v / math.log2(i + 2) for i, v in enumerate(ideal[:c]))
                per.setdefault(f"nDCG@{c}", []).append(dcg / idcg if idcg else 0.0)
                per.setdefault(f"R@{c}", []).append(len(gold & set(docs[:c])) / len(gold))
        for k, v in per.items():
            acc.setdefault(k, []).append(statistics.mean(v))
    return {k: statistics.mean(v) for k, v in acc.items()}

def main():
    Q = load_qrels()
    want = sys.argv[1:]
    dirs = sorted(glob.glob("runs/ladder/*/"))
    rows = []
    for d in dirs:
        name = os.path.basename(d.rstrip("/"))
        if want and name not in want:
            continue
        p = os.path.join(d, "candidate_pool_top5000.trec")
        if not os.path.exists(p):
            continue
        run = load_run(p)
        if not run:
            continue
        m = metrics(run, Q)
        m["_k"] = statistics.mean(len(v) for v in run.values())
        rows.append((name, m))

    rows.sort(key=lambda r: -r[1].get("R@5000", 0))
    hdr = ["R@1000", "R@2000", "R@3000", "R@4000", "R@5000", "nDCG@10", "nDCG@1000", "nDCG@5000"]
    print(f"候選池深度階梯｜{len(rows)} 版｜rel>={REL}｜{len(Q)} 份 qrels 平均｜依 R@5000 排序\n")
    print(f"{'版本':<16}{'池深':>7}" + "".join(f"{h:>11}" for h in hdr))
    print("─" * (23 + 11 * len(hdr)))
    for name, m in rows:
        print(f"{name:<16}{m['_k']:>7.0f}" + "".join(f"{m.get(h, 0):>11.4f}" for h in hdr))

if __name__ == "__main__":
    main()
