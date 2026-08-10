#!/usr/bin/env python3
"""Evidence Ledger 事後檢核（離線版）—— 只改引用，一個字都不刪。

來源
----
學姊的 repro 包（pi-serini @ ea88904a，profile integrated-v1）把引用正確性做成
**結構性約束**而不是事後修補：record_evidence 要求 exact_quote 逐字出現在讀過的
段落裡並指名它支持哪一句，finalize_research 再要求最終每一句逐字等於某筆已登記的
claim。句子若綁不到逐字引文，根本寫不出來 —— FS 不是修出來的，是不可能低。

我們這條線不能整套照搬：那個機制是「單次生成吃固定證據包」，會取代 per-aspect
生成，而同結構我們量過 V_strict 0.2824（V2 是 0.4729，輸 20/22 題）。
所以只搬**檢核**那一半，套在已經跑完的答案上。

與 src/.../evidence_ledger.ts 的 enforceLedger 的唯一差異（重要）
----------------------------------------------------------------
enforceLedger 結尾有 `.filter(s => s.docids.length > 0)` —— 引用全被清掉的句子
會被刪掉（官方 schema 要求每句都有引用）。但那正是我們實測會扣分的 drop 行為：

    V2（不驗證）      V_strict 0.4729
    V2-v（drop 模式） V_strict 0.3873   配對差 +0.0856  CI[+0.048,+0.123]  p=0.000

判官判 NS 的句子**其實有在涵蓋 nugget** —— 刪句就是刪分數。所以這裡改成
**孤兒句保留原引用**：能改指的改指，改不動的原封不動。於是答案文字逐字不變，
涵蓋率數學上不可能改變，只有 FS/NS 會動。這個不變量在最後會被硬檢查。

用法
    python3 tools/apply_ledger.py --run runs/ladder/V2d-split --out runs/ladder/V2d-split-lg
    python3 tools/apply_ledger.py --run ... --min-support 0.45 --max-cites 3
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from split_citations import fetch_doc, toks           # 共用同一個文件快取與斷詞

STOP = set("the a an of and or to in on for with by is are was were be been as at from that this it its "
           "which who whom whose what when where how why not no than then so such also more most some any".split())


def support_score(sentence, doc_text):
    """句子的內容詞有多少比例出現在文件裡 —— 對應 evidence_ledger.ts 的 supportScore。"""
    w = [t for t in toks(sentence) if t not in STOP and len(t) > 2]
    if not w:
        return 0.0
    d = toks(doc_text[:20000])
    return sum(1 for t in w if t in d) / len(w)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-support", type=float, default=0.45)
    ap.add_argument("--max-cites", type=int, default=3)
    ap.add_argument("--pyserini-base", default=os.environ.get("PYSERINI_BASE_URL", "http://api.castorini.uwaterloo.ca"))
    ap.add_argument("--index", default=os.environ.get("PYSERINI_INDEX", "climbmix-400b"))
    a = ap.parse_args()

    token = os.environ.get("PYSERINI_API_TOKEN", "").strip()
    if not token:
        sys.exit("需要 PYSERINI_API_TOKEN")

    src = os.path.join(a.run, "rag_output_trec_rag_2026.jsonl")
    rows = [json.loads(l) for l in open(src)]
    cache, st = {}, dict(pairs=0, kept=0, rewired=0, orphan_kept=0, dropped_cite=0)

    for r in rows:
        for d in r["references"]:
            fetch_doc(d, a.pyserini_base, a.index, token, cache)

    out_rows = []
    for r in rows:
        refs = r["references"]
        # 規則 4：只有真的取得到全文的才算證據，snippet 不算
        readable = [d for d in refs if cache.get(d)]
        sents = []
        for s in r["answer"]:
            orig = [refs[c] for c in s["citations"] if c < len(refs)]
            keep = []
            for docid in orig:
                st["pairs"] += 1
                if support_score(s["text"], cache.get(docid, "")) >= a.min_support:
                    keep.append(docid); st["kept"] += 1
                    continue
                best, bs = "", 0.0
                for cand in readable:
                    if cand == docid or cand in keep:
                        continue
                    sc = support_score(s["text"], cache.get(cand, ""))
                    if sc > bs:
                        bs, best = sc, cand
                if best and bs >= a.min_support:
                    keep.append(best); st["rewired"] += 1
                else:
                    st["dropped_cite"] += 1
            if not keep:                      # 孤兒句 —— 保留原引用，絕不刪句
                keep = orig; st["orphan_kept"] += 1
            sents.append((s["text"], list(dict.fromkeys(keep))[:a.max_cites]))

        new_refs, idx = [], {}
        for _, ds in sents:
            for d in ds:
                if d not in idx:
                    idx[d] = len(new_refs); new_refs.append(d)
        out_rows.append({**r, "references": new_refs,
                         "answer": [{"text": t, "citations": [idx[d] for d in ds]} for t, ds in sents]})

    # ── 硬檢查：文字必須逐字不變，否則整個論證作廢 ──────────────
    for old, new in zip(rows, out_rows):
        if [s["text"] for s in old["answer"]] != [s["text"] for s in new["answer"]]:
            sys.exit(f"❌ 不變量被破壞：{old.get('topic_id') or old.get('qid')} 的句子被改動或刪除")
    print("✅ 不變量成立：每一題的句子逐字相同、數量相同 —— 涵蓋率不可能改變")

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "rag_output_trec_rag_2026.jsonl"), "w") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for name in ("submission_variable_k.trec", "retrieval.internal.trec-run.tsv", "config.json"):
        p = os.path.join(a.run, name)
        if os.path.exists(p):
            open(os.path.join(a.out, name), "w").write(open(p).read())

    print(f"引用 {st['pairs']} 對｜原引用站得住 {st['kept']}｜改指到別篇 {st['rewired']}｜"
          f"改不動而移除 {st['dropped_cite']}｜孤兒句保留原引用 {st['orphan_kept']}")
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
