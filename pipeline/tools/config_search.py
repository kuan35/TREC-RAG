#!/usr/bin/env python3
"""離線設定搜尋 —— RAG-Stack（arXiv 2608.03487）的演算法設定空間，接到我們的 R 管線上。

為什麼可以離線搜
----------------
`runs/<版本>/topics/*.fusion_scores.json` 已經快取了 head-100 每篇的
`bm25_rank` / `ce_rank` / `dense_rank` / `ce_calibrated`，所以三軌融合權重、rrf_k、
變動 k 的門檻全部可以**重算**，不用重跑檢索、不打任何 API。
一次評估約 0.1 秒，2000 次不到五分鐘 —— 這一塊的評估成本近乎零。

與 RAG-Stack 的對應
-------------------
    RAG-PE   → 這支腳本的搜尋迴圈（他們用 Ax/BoTorch 的多目標 BO；
               我們的評估便宜到不需要 BO，隨機搜尋就會鋪滿空間）
    RAG-IR   → 不需要（我們不做跨硬體遷移）
    RAG-CM   → 不需要（我們的瓶頸是 Pyserini 限流與付費額度，不是 GPU 吞吐，
               roofline 算不出那種成本）

我們加的那一塊：**過擬合檢定**
------------------------------
RAG-Stack 的品質軸是「每個設定跑一次」得到的，論文沒有處理品質量測的噪音
（Figure 3 的 error bar 是跨設定的四分位距，不是同設定重跑的變異）。
而我們實測**同設定重跑 V_strict 差 0.0224，28 個版本的全距只有 0.0323** ——
訊號和噪音同一個量級時，搜尋會收斂到噪音的極大值。

所以本腳本預設把 22 題**切成兩半**：在 A 半搜最佳設定，回報它在 B 半的成績。
    搜尋增益（A 半）  vs  轉移增益（B 半）
兩者的落差就是過擬合的量。**這個數字才是這次實驗真正要看的東西。**

用法
    python3 tools/config_search.py runs/ladder/VFs --trials 2000
    python3 tools/config_search.py runs/ladder/VFs --trials 2000 --no-split   # 全 22 題一起搜
"""
import argparse, glob, json, math, os, random, statistics, sys

REL = 2  # rel>=2 才算相關（TREC 慣例；rel>=1 會讓 nDCG 高 0.015，見 VERSIONS.md §0.2）


def load_qrels(qdir):
    out = {}
    for p in sorted(glob.glob(os.path.join(qdir, "*.qrels"))):
        name = os.path.basename(p)
        if "additions" in name:      # 那份單獨算只有 0.01，不是同一種標註
            continue
        d = {}
        for line in open(p):
            f = line.split()
            if len(f) == 4:
                d.setdefault(f[0], {})[f[2]] = int(f[3])
        out[name] = d
    return out


def load_topics(run_dir):
    """每題 head-100 的三軌名次與信心值。"""
    topics = {}
    for p in sorted(glob.glob(os.path.join(run_dir, "topics", "*.fusion_scores.json"))):
        qid = os.path.basename(p).split(".")[0]
        docs = json.load(open(p))
        if docs:
            topics[qid] = docs
    return topics


def build(docs, w_bm25, w_ce, w_dense, rrf_k, thr, min_k, max_k):
    """用給定權重重算三軌 RRF，再依信心門檻切出 k 篇。回傳 docid 排序。"""
    scored = []
    for d in docs:
        s = (w_bm25 / (rrf_k + d["bm25_rank"] + 1)
             + w_ce / (rrf_k + d["ce_rank"] + 1)
             + w_dense / (rrf_k + d["dense_rank"] + 1))
        scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    dead = bool(docs[0].get("ce_dead"))
    k = min_k if dead else sum(1 for d in docs if (d.get("ce_calibrated") or 0) >= thr)
    k = max(min_k, min(max_k, k))
    return [d["docid"] for _, d in scored[:k]]


def evaluate(ranked_by_qid, qrels, qids):
    """三份 qrels 各評一次再平均。回傳 (nDCG@10, Recall@submitted, 平均 k)。"""
    nd, rc = [], []
    for rel in qrels.values():
        a, b = [], []
        for q in qids:
            if q not in rel or q not in ranked_by_qid:
                continue
            R = rel[q]
            gain = {d: (v if v >= REL else 0) for d, v in R.items()}
            gold = {d for d, v in gain.items() if v > 0}
            if not gold:
                continue
            docs = ranked_by_qid[q]
            dcg = sum(gain.get(d, 0) / math.log2(i + 2) for i, d in enumerate(docs[:10]))
            ideal = sorted(gain.values(), reverse=True)[:10]
            idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
            a.append(dcg / idcg if idcg else 0.0)
            b.append(len(gold & set(docs)) / len(gold))
        if a:
            nd.append(statistics.mean(a)); rc.append(statistics.mean(b))
    if not nd:
        return 0.0, 0.0, 0.0
    ks = statistics.mean(len(ranked_by_qid[q]) for q in qids if q in ranked_by_qid)
    return statistics.mean(nd), statistics.mean(rc), ks


def pareto(points):
    """points: [(obj1, obj2, payload)]，兩軸都是越大越好。回傳非支配集。"""
    out = []
    for p in points:
        if not any(o[0] >= p[0] and o[1] >= p[1] and (o[0] > p[0] or o[1] > p[1]) for o in points):
            out.append(p)
    return sorted(out, key=lambda x: -x[0])


def hypervolume(front, ref=(0.0, 0.0)):
    """2D hypervolume，參考點 (0,0)。前緣依 obj1 遞減排序。"""
    hv, prev_y = 0.0, ref[1]
    for x, y, _ in sorted(front, key=lambda p: p[0]):
        pass
    pts = sorted([(x, y) for x, y, _ in front], key=lambda p: -p[0])
    prev_y = ref[1]
    for x, y in pts:
        if y > prev_y:
            hv += (x - ref[0]) * (y - prev_y)
            prev_y = y
    return hv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--qrels", default="../kuan/TREC-RAG/data/qrels")
    ap.add_argument("--trials", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-split", action="store_true", help="不切半，全部題目一起搜（會過擬合，只用來對照）")
    a = ap.parse_args()

    random.seed(a.seed)
    qrels = load_qrels(a.qrels)
    topics = load_topics(a.run_dir)
    if not topics:
        sys.exit(f"{a.run_dir} 沒有 topics/*.fusion_scores.json，無法離線搜尋")
    qids = sorted(topics)
    print(f"版本 {os.path.basename(a.run_dir.rstrip('/'))}｜{len(qids)} 題｜{len(qrels)} 份 qrels｜rel>={REL}")

    if a.no_split:
        fit, held = qids, qids
        print("模式：全部題目一起搜（無保留組 —— 這個數字會過擬合）\n")
    else:
        shuffled = qids[:]; random.Random(a.seed).shuffle(shuffled)
        h = len(shuffled) // 2
        fit, held = sorted(shuffled[:h]), sorted(shuffled[h:])
        print(f"模式：切半　搜尋組 {len(fit)} 題　保留組 {len(held)} 題\n")

    # ── 基準線：現行設定 ─────────────────────────────
    BASE = dict(w_bm25=1.0, w_ce=1.0, w_dense=1.0, rrf_k=60, thr=0.1, min_k=4, max_k=100)
    def run_cfg(c, qs):
        ranked = {q: build(topics[q], c["w_bm25"], c["w_ce"], c["w_dense"],
                           c["rrf_k"], c["thr"], c["min_k"], c["max_k"]) for q in qs}
        return evaluate(ranked, qrels, qs)
    b_fit, b_held = run_cfg(BASE, fit), run_cfg(BASE, held)
    print(f"{'基準（現行設定）':<22}搜尋組 nDCG@10 {b_fit[0]:.4f} R {b_fit[1]:.4f}"
          f"　保留組 nDCG@10 {b_held[0]:.4f} R {b_held[1]:.4f}")

    # ── 隨機搜尋 ────────────────────────────────────
    seen, results = set(), []
    for _ in range(a.trials):
        c = dict(
            w_bm25=round(random.uniform(0, 2), 2),
            w_ce=round(random.uniform(0, 2), 2),
            w_dense=round(random.uniform(0, 2), 2),
            rrf_k=random.choice([10, 20, 30, 60, 90, 120]),
            thr=round(random.uniform(0.0, 0.6), 2),
            min_k=random.choice([4, 8, 10, 12]),
            max_k=random.choice([30, 50, 70, 100]),
        )
        if max(c["w_bm25"], c["w_ce"], c["w_dense"]) <= 0:
            continue
        key = tuple(sorted(c.items()))
        if key in seen:
            continue
        seen.add(key)
        nd, rc, k = run_cfg(c, fit)
        results.append((nd, rc, {**c, "k": k}))

    print(f"\n實際評估 {len(results)} 組設定（去重後）")

    front = pareto(results)
    print(f"搜尋組 Pareto 前緣 {len(front)} 個點　hypervolume {hypervolume(front):.5f}")

    # ── 核心：搜尋增益 vs 轉移增益 ──────────────────
    best_nd = max(results, key=lambda r: r[0])
    best_rc = max(results, key=lambda r: r[1])
    print(f"\n{'':22}{'搜尋組':>22}{'保留組':>22}")
    print(f"{'':22}{'nDCG@10':>11}{'Recall':>11}{'nDCG@10':>11}{'Recall':>11}")
    print("─" * 66)
    print(f"{'基準':<22}{b_fit[0]:>11.4f}{b_fit[1]:>11.4f}{b_held[0]:>11.4f}{b_held[1]:>11.4f}")
    for label, cfg in (("搜到的 nDCG 最佳", best_nd[2]), ("搜到的 Recall 最佳", best_rc[2])):
        h = run_cfg(cfg, held)
        f = run_cfg(cfg, fit)
        print(f"{label:<22}{f[0]:>11.4f}{f[1]:>11.4f}{h[0]:>11.4f}{h[1]:>11.4f}")

    gain_fit = best_nd[0] - b_fit[0]
    gain_held = run_cfg(best_nd[2], held)[0] - b_held[0]
    print(f"\nnDCG@10 增益　搜尋組 {gain_fit:+.4f}　保留組 {gain_held:+.4f}"
          f"　→ 過擬合幅度 {gain_fit - gain_held:+.4f}")
    if not a.no_split:
        print("  （保留組增益才是真的。兩者落差大 = 搜尋在追噪音，不是在找方法）")

    print("\n搜尋組 Pareto 前緣（前 10 點）")
    print(f"{'nDCG@10':>9}{'Recall':>9}{'k':>6}{'w_bm25':>8}{'w_ce':>7}{'w_dense':>9}{'rrf_k':>7}{'thr':>6}")
    for nd, rc, c in front[:10]:
        print(f"{nd:>9.4f}{rc:>9.4f}{c['k']:>6.0f}{c['w_bm25']:>8.2f}{c['w_ce']:>7.2f}"
              f"{c['w_dense']:>9.2f}{c['rrf_k']:>7}{c['thr']:>6.2f}")


if __name__ == "__main__":
    main()
