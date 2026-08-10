#!/usr/bin/env python3
"""引用清理探針：我們自己算得出「哪些引用完全沒支持」嗎？

背景
----
V2 的引用分布 FS 18.3% / PS 55.6% / **NS 25.9%**。PS 高是列舉式長句的必然
（一句五個 claim 引五篇，每篇只支持一部分），不算病；**NS 是純粹的錯誤** ——
引用了但完全沒支持到。

關鍵：**涵蓋率只看答案文字，跟引用無關。** 所以「只刪引用、不動文字」是
零涵蓋成本的改動。用評分器的判定當 oracle 算過上限：刪掉全部 NS 之後
FS 18.3% → 24.7%、NS → 0%，而 V_strict 完全不變。

問題是跑的時候拿不到評分器的判定，得自己算。這支就是在問：
**我們自己的支持度分數，跟評分器的 NS 判定對得上嗎？**
對得上才有得做；對不上就別浪費一整跑。

做法
----
1. 讀 V2 的答案與評分器逐句逐引用的判定（FS/PS/NS）
2. 把被引用的文件從 Pyserini 抓回來
3. 用與 runner 相同的關鍵詞重疊分數算每個 (句子, 引用) 的支持度
4. 掃門檻，看「分數低於門檻」與「評分器判 NS」重合多少

判讀
----
要能用，需要在某個門檻上同時做到：
  * 抓到大部分 NS（recall 高）—— 不然清不乾淨
  * 不要誤殺 FS（FS 的誤殺率低）—— 誤殺 FS 會讓引用品質不升反降
兩者無法兼顧就代表本地分數與評分器的判準不同源，這條路行不通。

用法
    python3 tools/citation_prune_probe.py --run runs/ladder/V2 \\
        --support eval/results/V2.nchc-gpt-oss-120b.support.jsonl
"""
import argparse
import json
import os
import re
import time
import urllib.request
from collections import Counter, defaultdict

STOP = set("""a an and are as at be by for from has have in is it its of on or that the to was were will with
this these those there their them they he she his her you your we our i not no but if then than so such can could
would should may might must do does did done being been also more most other some any each which who whom whose
what when where why how all both few many much own same very just only own s t don now""".split())


def tokens(s):
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2]


def fetch_doc(docid, base, index, token, cache):
    if docid in cache:
        return cache[docid]
    url = f"{base.rstrip('/')}/v1/{index}/doc/{urllib.parse.quote(docid)}"
    req = urllib.request.Request(url, headers={"authorization": f"Bearer {token}"} if token else {})
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                doc = json.loads(r.read()).get("doc")
            text = doc if isinstance(doc, str) else (doc or {}).get("contents") or json.dumps(doc)
            cache[docid] = text
            return text
        except Exception as e:
            if attempt == 6:
                cache[docid] = ""
                return ""
            time.sleep(min(30, 2 ** attempt))
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--support", required=True)
    ap.add_argument("--pyserini-base", default=os.environ.get("PYSERINI_BASE_URL", "http://api.castorini.uwaterloo.ca"))
    ap.add_argument("--index", default=os.environ.get("PYSERINI_INDEX", "climbmix-400b"))
    ap.add_argument("--doc-chars", type=int, default=20000)
    a = ap.parse_args()

    token = os.environ.get("PYSERINI_API_TOKEN", "").strip()

    # 評分器的判定：(qid, 句index, docid) -> FS/PS/NS
    labels = {}
    for line in open(a.support):
        d = json.loads(line)
        labels[(str(d["narrative_id"]), int(d["sentence_index"]), d["docid"])] = d["label"]

    answers = {}
    for line in open(os.path.join(a.run, "rag_output_trec_rag_2026.jsonl")):
        d = json.loads(line)
        qid = str(d.get("metadata", {}).get("narrative_id") or d.get("metadata", {}).get("topic_id") or d.get("topic_id"))
        answers[qid] = d

    cache = {}
    rows = []          # (label, score)
    need = set()
    for qid, d in answers.items():
        refs = d.get("references") or []
        for i, s in enumerate(d.get("answer") or []):
            for c in (s.get("citations") or []):
                docid = refs[c] if isinstance(c, int) and c < len(refs) else c
                if (qid, i, docid) in labels:
                    need.add(docid)
    print(f"要抓 {len(need)} 篇被引用的文件…", flush=True)
    for n, docid in enumerate(sorted(need), 1):
        fetch_doc(docid, a.pyserini_base, a.index, token, cache)
        if n % 100 == 0:
            print(f"  {n}/{len(need)}", flush=True)

    for qid, d in answers.items():
        refs = d.get("references") or []
        for i, s in enumerate(d.get("answer") or []):
            st = set(tokens(s.get("text", "")))
            if not st:
                continue
            for c in (s.get("citations") or []):
                docid = refs[c] if isinstance(c, int) and c < len(refs) else c
                lab = labels.get((qid, i, docid))
                if lab is None or lab == "error":
                    continue
                dt = set(tokens(cache.get(docid, "")[: a.doc_chars]))
                score = len(st & dt) / len(st) if st else 0.0
                rows.append((lab, score))

    if not rows:
        print("沒有可比對的資料"); return

    total = Counter(l for l, _ in rows)
    print()
    print(f"可比對的引用 {len(rows)} 個：{dict(total)}")
    print()
    print(f"{'門檻':>6}{'刪掉的NS':>10}{'NS命中率':>10}{'誤殺FS':>9}{'FS誤殺率':>10}{'誤殺PS':>9}")
    print("-" * 56)
    for thr in [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]:
        killed = [l for l, sc in rows if sc < thr]
        k = Counter(killed)
        ns_hit = k["NS"] / total["NS"] * 100 if total["NS"] else 0
        fs_kill = k["FS"] / total["FS"] * 100 if total["FS"] else 0
        print(f"{thr:>6.2f}{k['NS']:>10}{ns_hit:>9.1f}%{k['FS']:>9}{fs_kill:>9.1f}%{k['PS']:>9}")

    print()
    print("判讀：要 NS 命中率高、同時 FS 誤殺率低。")
    print("      兩者無法兼顧 → 本地分數與評分器判準不同源，這條路行不通，別浪費一整跑。")


if __name__ == "__main__":
    import urllib.parse  # noqa: E402  （fetch_doc 用得到）
    main()
