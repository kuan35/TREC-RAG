#!/usr/bin/env python3
"""把兩份已經寫好的答案合併成一份 —— 從聯集裡選句，不重寫任何文字。

為什麼這個做法可能同時拿到兩個指標
----------------------------------
兩個指標的計算方式完全不同，而合併正好各取所長：

    V_strict   拿**整篇答案的文字**去比對官方 nugget → 只看內容涵蓋，跟斷句、引用無關
    FS         **逐句**判「這句有沒有被它引的文件完全支持」→ 只看句子與引用的對應

所以：
  * 涵蓋要好 → 選的句子加起來要涵蓋最多不同的 nugget（內容互補，不是誰寫得長）
  * FS 要好  → 優先選已經被判 FS 的句子

現有兩份答案的互補性非常明顯（22 題實測）：

    來源       句數    詞數    FS 句   PS 句   NS 句     V_strict     FS
    V2          648   21728     180     408      60      0.4729   18.3%
    W5Final    1394   20317    1361      15      18      0.4137   96.4%

V2 涵蓋高但引用差，W5Final 引用近乎完美但涵蓋低。兩邊的句子都是現成的、
都已經被同一個判官評過，所以可以直接按判定結果挑，不必再猜。

為什麼要選而不是全都要
----------------------
官方上限 1024 詞。兩份加起來每題約 1900 詞，裝不下，所以這是個**預算內的覆蓋問題**：
每一個詞的位置都該拿來換最多的新內容。

選句規則
--------
貪婪法，每一輪選「單位詞數帶來最多**新內容詞**」的句子：

    分數 = 這句帶來的新內容詞數 / 這句的詞數 × 引用品質加權

  * 新內容詞：這句有、但已選的句子都沒有的實詞（去停用詞）。這是涵蓋的代理指標 ——
    重複講同一件事的句子第二次分數會掉到接近 0，自然被排到後面。
  * 引用品質加權：FS ×1.0／未評 ×0.85／PS ×0.7／NS ×0.4。
    不直接排除 PS/NS —— 它們可能扛著別處沒有的內容，讓分數決定，不要硬砍。

硬性保證
--------
**只選句，不改字**。每個句子連同它原本的 docid 一起搬過來，
輸出的每一句都能在來源答案裡逐字找到。輸出前會驗證這件事。

⚠️⚠️ `--labels` 會讓分數無法轉移到新題目 ⚠️⚠️
------------------------------------------------
那些 FS/PS/NS 標籤是**用同一個判官在同一批題目上評出來的**。拿它們來挑句子，
等於用考卷答案挑答案 —— dev22 上會非常好看，但正式的 119 題沒有標籤，
到時候每一句都是「未評」、權重全部一樣，FS 偏好完全不存在。

**所以一定要兩個版本都跑**：

    有標籤  上界（這批題目上最好能到哪裡），不可以當成會轉移的成績
    無標籤  真正會轉移到新題目的部分 ← **報告與繳交都該用這個**

兩者的差距就是「靠答案吃了多少」。差距大就代表這個做法本身沒那麼強，
只是在這批題目上過擬合。

用法
    python3 tools/merge_answers.py \\
        --runs runs/ladder/V2 ../kuan/kuan/team-stack-w4/runs/ladder/W5Final \\
        --labels eval/results/V2.nchc-gpt-oss-120b.support.jsonl \\
                 ../kuan/kuan/team-stack-w4/runs/eval/W5Final.nchc-gpt-oss-120b.support.jsonl \\
        --out runs/ladder/VMerge
    bash scripts/eval_ladder.sh VMerge
"""
import argparse
import collections
import json
import os
import re
import shutil

STOP = set("""a an and are as at be by for from has have in is it its of on or that the to was were will with
this these those there their them they he she his her you your we our i not no but if then than so such can could
would should may might must do does did done being been also more most other some any each which who whom whose
what when where why how all both few many much own same very just only s t don now""".split())

WEIGHT = {"FS": 1.0, None: 0.85, "PS": 0.7, "NS": 0.4}


def content(text):
    """句子的內容詞集合 —— 涵蓋的代理指標，所以要去掉停用詞。"""
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def load_labels(path):
    """(qid, 句索引) → 這句最好的引用判定。一句有多個引用時取最好的那個。"""
    rank = {"NS": 0, "PS": 1, "FS": 2}
    best = {}
    if not path or not os.path.exists(path):
        return best
    for line in open(path):
        r = json.loads(line)
        k = (r["narrative_id"], r["sentence_index"])
        lab = r.get("label")
        if lab in rank and (k not in best or rank[lab] > rank[best[k]]):
            best[k] = lab
    return best


def load_run(path, labels):
    """把一份答案拆成可挑選的句子清單，每句帶著自己的 docid 與判定。"""
    out = collections.defaultdict(list)
    for line in open(os.path.join(path, "rag_output_trec_rag_2026.jsonl")):
        r = json.loads(line)
        q = r["metadata"]["narrative_id"]
        refs = r["references"]
        for i, s in enumerate(r["answer"]):
            docids = [refs[c] for c in s["citations"] if isinstance(c, int) and c < len(refs)]
            out[q].append({"text": s["text"], "docids": docids,
                           "label": labels.get((q, i)), "meta": r["metadata"]})
    return out


def pick(sentences, budget):
    """貪婪選句：每輪選單位詞數帶來最多新內容詞的那句，直到吃滿詞數預算。"""
    chosen, seen, used_words = [], set(), 0
    pool = list(sentences)
    while pool:
        best, best_score, best_new = None, 0.0, None
        for s in pool:
            n = len(s["text"].split())
            if used_words + n > budget:
                continue
            new = content(s["text"]) - seen
            score = (len(new) / n) * WEIGHT.get(s["label"], 0.85)
            if score > best_score:
                best, best_score, best_new = s, score, new
        if best is None:
            break
        chosen.append(best)
        seen |= best_new
        used_words += len(best["text"].split())
        pool.remove(best)
    return chosen


def order_by_aspect(chosen, aspects):
    """把選出來的句子照面向重新排序 —— 選句只管內容，排序才管讀起來像不像一篇答案。

    為什麼需要
      貪婪選句是照「這句帶多少新內容」挑的，完全不管組織，實測輸出會這樣跳：
        Michael Jordan 代言費 → 身障運動員 → 影像分析軟體 → 荷蘭速滑 → NIL → …
      同一個主題散在四處。V_strict 比對整篇文字、FS 逐句判引用，兩個都不看通順度，
      所以**指標不會抓到這個問題** —— 分數照樣好看，但答案人讀起來是散的。
      兩份來源本來都是按面向寫的，把這個結構還原回來即可。

    怎麼排
      每句歸到跟它內容詞重疊最多的面向，再按面向原本的順序輸出；
      歸不到任何面向的（重疊為 0）放最後，維持原相對順序。
    """
    if not aspects:
        return chosen
    atoks = [content(a) for a in aspects]
    def bucket(s):
        t = content(s["text"])
        scores = [len(t & at) for at in atoks]
        return scores.index(max(scores)) if max(scores) > 0 else len(aspects)
    return sorted(range(len(chosen)), key=lambda i: (bucket(chosen[i]), i)) and \
        [chosen[i] for i in sorted(range(len(chosen)), key=lambda i: (bucket(chosen[i]), i))]


def load_aspects(run_dir, qid):
    """從 run 的 gen_trace 讀該題的面向清單（兩份來源都是按面向寫的）。"""
    p = os.path.join(run_dir, "topics", f"{qid}.gen_trace.json")
    if not os.path.exists(p):
        return []
    try:
        return json.load(open(p)).get("aspects") or []
    except Exception:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="兩個以上的來源 run 目錄")
    ap.add_argument("--labels", nargs="*", default=[], help="各來源對應的 support.jsonl（順序要一致）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--budget", type=int, default=1010, help="每題詞數上限（官方 1024，留一點餘裕）")
    ap.add_argument("--retrieval-from", default=None,
                    help="檢索端產物從哪一個 run 複製（預設第一個）—— 合併只動生成端")
    a = ap.parse_args()

    runs = []
    for i, rp in enumerate(a.runs):
        lp = a.labels[i] if i < len(a.labels) else None
        runs.append((rp, load_run(rp, load_labels(lp))))
        print(f"讀入 {rp}：{sum(len(v) for v in runs[-1][1].values())} 句"
              f"（判定來自 {os.path.basename(lp) if lp else '無 —— 一律以未評計'})")

    os.makedirs(a.out, exist_ok=True)
    src = a.retrieval_from or a.runs[0]
    for f in ("submission_variable_k.trec", "candidate_pool_top5000.trec",
              "retrieval.internal.trec-run.tsv", "metrics.json", "config.json"):
        p = os.path.join(src, f)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(a.out, f))

    qids = sorted({q for _, r in runs for q in r},
                  key=lambda x: int(x) if x.isdigit() else 0)
    stats = collections.Counter()
    rows = []
    for q in qids:
        pool = [s for _, r in runs for s in r.get(q, [])]
        if not pool:
            continue
        chosen = pick(pool, a.budget)
        # 選完再照面向排序 —— 不影響選了哪些句、只影響讀起來的組織
        aspects = next((x for x in (load_aspects(rp, q) for rp, _ in runs) if x), [])
        chosen = order_by_aspect(chosen, aspects)
        for s in chosen:
            stats[s["label"] or "未評"] += 1
        # 來源佔比 —— 合併有沒有真的用到兩邊
        for rp, r in runs:
            ids = {id(x) for x in r.get(q, [])}
            stats["來源:" + os.path.basename(rp)] += sum(1 for s in chosen if id(s) in ids)

        used = []
        for s in chosen:
            for d in s["docids"]:
                if d not in used:
                    used.append(d)
        rows.append({"metadata": pool[0]["meta"],
                     "references": used,
                     "answer": [{"text": s["text"],
                                 "citations": list(dict.fromkeys(
                                     used.index(d) for d in s["docids"] if d in used))}
                                for s in chosen]})

    # ★ 硬性驗證：輸出的每一句都要能在來源裡逐字找到（只選句、不改字）
    srcset = {re.sub(r"[^a-z0-9]", "", s["text"].lower())
              for _, r in runs for v in r.values() for s in v}
    bad = [s["text"] for row in rows for s in row["answer"]
           if re.sub(r"[^a-z0-9]", "", s["text"].lower()) not in srcset]
    if bad:
        raise SystemExit(f"✗ 有 {len(bad)} 句不在來源答案裡 —— 文字被動到了，不要拿去評分\n  例：{bad[0][:120]}")

    dst = os.path.join(a.out, "rag_output_trec_rag_2026.jsonl")
    with open(dst, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    import statistics
    W = [sum(len(s["text"].split()) for s in r["answer"]) for r in rows]
    S = [len(r["answer"]) for r in rows]
    print(f"\n{len(rows)} 題　句數中位 {statistics.median(S):.0f}　詞數中位 {statistics.median(W):.0f}"
          f"（上限 {a.budget}）")
    print("選中句子的引用判定:", {k: v for k, v in stats.items() if not k.startswith("來源:")})
    print("各來源被選中的句數:", {k[3:]: v for k, v in stats.items() if k.startswith("來源:")})
    print(f"★ 逐字驗證通過：{sum(S)} 句全部來自來源答案，一個字都沒改")
    print(f"\n輸出：{dst}")


if __name__ == "__main__":
    main()
