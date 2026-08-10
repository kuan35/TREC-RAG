#!/usr/bin/env python3
"""把長句拆成子句、每個子句配它真正的來源 —— 只改斷句與引用，一個字都不動。

為什麼
------
量出來的取捨曲線非常單調：

    版本   每句詞  每句引用   V_strict     FS
    V2      33.2     1.7      0.4729    18.4%
    V4      ~29       ?       0.4031    75.4%
    V2b     12.3     1.0      0.3311    76.6%
    V4d     14.6     1.0      0.2175    96.4%

句子越短、引用越集中 → FS 越高、涵蓋越低。但**那不是內容的問題，是切割方式的問題**：
V2 的 PS 高達 55.7%（部分支持），因為一句話混了三個 claim、引三篇，
沒有任何一篇能單獨支持整句。

    現在   "A、B、C 都成立" [1][2][3]     → 沒有單篇支持整句 → PS
    改成   "A 成立" [1] / "B 成立" [2] / "C 成立" [3]  → 各自被單篇完全支持 → FS

**涵蓋率是對整篇答案做 nugget 比對，跟斷句無關**，所以文字不動的話涵蓋不該變。
而把每個宣稱標到它真正的出處，本來就是更正確的歸因，不是取巧。

硬性保證
--------
拆完的片段**接回去必須和原句逐字相同**（只容許空白與句尾標點的差異）。
這道驗證由 verify_pieces() 執行，**所有產生片段的路徑都必須經過它** ——
規則切、詞彙歸屬切、LLM 切都一樣。
對不上就整句退回原樣 —— 寧可不拆，也不能讓模型偷改字。
這是本工具唯一的安全機制，也是它敢用 LLM 來拆的前提。

兩種模式
--------
  --mode rule  規則切分（免費、瞬間）：只切明確的並列結構，保守
  --mode llm   交給 Sol 拆（每題 1 次呼叫，22 題 22 次）：懂語意，切得準

用法
    python3 tools/split_citations.py --run runs/ladder/V2 --out runs/ladder/V2split --mode llm
    bash scripts/eval_ladder.sh V2split
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

STOP = set("""a an and are as at be by for from has have in is it its of on or that the to was were will with
this these those there their them they he she his her you your we our i not no but if then than so such can could
would should may might must do does did done being been also more most other some any each which who whom whose
what when where why how all both few many much own same very just only s t don now""".split())


def toks(s):
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2}


def norm(s):
    """比對用的正規化：壓縮空白、去掉頭尾標點。用來驗證『字沒被改』。"""
    return re.sub(r"\s+", " ", s).strip().strip(".,;:").lower()


def letters(s):
    """只留英數字元 —— verify_pieces() 的比對基準。

    標點與空白在切點上本來就要調整，但**一個字母、一個數字都不能變**。
    連接詞、實詞、數字全是英數，所以少一個詞這裡一定抓得到。
    """
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ── 取文件 ────────────────────────────────────────────────
def fetch_doc(docid, base, index, token, cache):
    if docid in cache:
        return cache[docid]
    url = f"{base.rstrip('/')}/v1/{index}/doc/{urllib.parse.quote(docid)}"
    req = urllib.request.Request(url, headers={"authorization": f"Bearer {token}"} if token else {})
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                doc = json.loads(r.read()).get("doc")
            text = doc if isinstance(doc, str) else (doc or {}).get("contents") or json.dumps(doc)
            cache[docid] = text
            return text
        except Exception:
            if attempt == 5:
                cache[docid] = ""
                return ""
            time.sleep(min(20, 2 ** attempt))
    return ""


# ── 規則切分 ──────────────────────────────────────────────
# 只切明確的並列：分號、", and "、", while "、", but " 之類。
# 刻意保守 —— 切壞產生的不通順片段會同時傷涵蓋與引用。
#
# ⚠️ 連接詞用 lookahead 保留，不可以當成分隔符吃掉。
#    舊版寫成 `,\s+(?:and|but|...)\s+`，連接詞在分隔符裡 → 每切一次就少一個詞，
#    22 題實測共蒸發 532 個詞（and×多數、while、but、whereas），而且因為掉的全是虛詞，
#    涵蓋分數看不出來、逐字驗證當時又沒跑在這條路徑上，所以完全無聲。
SPLIT_RE = re.compile(r"(?<=[a-z0-9\)])\s*;\s+|(?<=[a-z0-9\)]),\s+(?=(?:and|but|while|whereas|although|though)\s)")


def split_rule(text):
    parts = [p.strip() for p in SPLIT_RE.split(text) if p and p.strip()]
    # 太短的片段沒有資訊量，合併回前一段
    out = []
    for p in parts:
        if out and len(p.split()) < 5:
            out[-1] = out[-1].rstrip(".") + ", " + p
        else:
            out.append(p)
    return out if len(out) > 1 else [text]


# ── 詞彙歸屬切分（rule 切不動時的第二關）────────────────────
# 為什麼需要
#   V2 的 618 個 PS 裡，**495 個在「一句引兩篇」的句子裡**。這種句子講了兩件事、
#   各有各的出處，但沒有任何一篇撐得住整句 → 判 PS。上面的 SPLIT_RE 只認得分號和
#   ", and / but / while"，碰到沒有連接詞的並列就切不動，所以那 495 個只吃掉約 200 個。
#
# 怎麼切
#   不靠標點，靠**兩篇來源文件自己的詞彙**：掃過每一個詞邊界，把左半配一篇、右半配另一篇，
#   看哪個切點讓「左半像 A、右半像 B」最明顯。這是在問「這句話的前後兩半是不是真的來自
#   不同文件」—— 是的話才切。
#
# 為什麼不會亂切
#   1. 切點必須讓歸屬分數比「整句配最像的那一篇」明顯更好（MARGIN），否則不切
#   2. 每半至少 6 個詞，太短的片段沒有資訊量、也撐不起一個 claim
#   3. 切完仍然要過外層那道逐字驗證：接回去跟原句不同就整句退回
#   切點永遠落在空白處、片段是原字串的連續片段，所以逐字保證是結構性的，不是靠運氣。
MIN_PIECE_WORDS = 6
MARGIN = 0.06


def verify_pieces(sent, pieces, stats):
    """★ 唯一的安全機制：片段接回去必須跟原句逐字相同，引用不得超出原句範圍。

    對不上就整句退回原樣 —— 寧可不拆，也不能讓文字被動到。
    **每一條產生片段的路徑都要呼叫這支**（LLM 切、規則切、詞彙歸屬切）。
    曾經只有 LLM 那條有驗，規則那條沒驗，於是切分正規表示式把連接詞吃掉、
    22 題蒸發 532 個詞，而且因為掉的全是 and/but/while 這種虛詞，
    涵蓋分數毫無變化、log 也毫無異狀 —— 典型的靜默失效。
    """
    # 不變量：**每一個字母與數字都原封不動、順序不變**；標點與空白可以調整。
    # 為什麼不是「整串完全相同」——切點本來就需要合法的標點調整（分號消掉、
    # 過短的片段用 ", " 併回前段）。用全字串比對會把這些正當切分全部誤殺
    # （實測一次退回 404 句，只剩 92 句切得成）。
    # 為什麼這樣仍然安全——連接詞、實詞、數字全都是英數字元，少一個就抓得到；
    # 掉 532 個 and/but/while 的那個 bug 在這條規則下第一時間就會被擋。
    if letters(sent["text"]) != letters(" ".join(p.get("text", "") for p in pieces)):
        stats["拒絕_字被改"] += 1
        return None
    if any(not set(p.get("docids") or []) <= set(sent["docids"]) for p in pieces):
        stats["拒絕_引用超出原範圍"] += 1
        return None
    return pieces


def reattribute(text, cur_docids, pool, cache, min_gain=0.10):
    """把片段重新標到**該題所有引用文件**裡最支持它的那篇。文字絕不更動。

    為什麼值得做
      拆句法原本只在「這句原本引的那 1–2 篇」之間挑，等於放著另外二十幾篇沒看。
      實測 V2split2 的 1230 句裡有 722 句（59%）還沒拿到 FS，而每題有 26 篇可選。

    為什麼這不是「藏爛引用」
      這裡**只換不刪** —— 找不到更好的就原封不動保留原引用，任何句子都不會變成沒有出處。
      Sol 版拆句是把撐不住的引用直接砍掉（1108→902，被砍的 NS 佔 38%），那才是取巧。
      換一個更能支持這句話的來源，是把歸屬改正確，本來就是該做的事。

    為什麼涵蓋不會變
      nugget 涵蓋是拿**整篇答案的文字**去比對，跟引用標到哪裡完全無關。
      這裡連一個字元都沒碰，所以涵蓋在數學上保證不變 —— 這是它跟
      `verify_revise` 的根本差別：那個是靠把句子改弱來換 FS，涵蓋才會掉 8–10pp。
    """
    words = text.split()
    cur = max((_affinity(words, toks(cache.get(d, "")[:20000])) for d in cur_docids), default=0.0)
    best, bs = None, cur + min_gain          # 要明顯更好才換，否則維持原樣
    for d in pool:
        if d in cur_docids:
            continue
        sc = _affinity(words, toks(cache.get(d, "")[:20000]))
        if sc > bs:
            best, bs = d, sc
    return [best] if best else list(cur_docids)


def _affinity(words, doc_toks):
    """這段文字有多像這篇文件：片段裡有多少比例的實詞出現在文件中。"""
    t = {w for w in (re.sub(r"[^a-z0-9]", "", x.lower()) for x in words)
         if w and w not in STOP and len(w) > 2}
    return len(t & doc_toks) / len(t) if t else 0.0


def split_by_attribution(text, docids, cache):
    """一句配多篇來源時，找出「前半來自 A、後半來自 B」的切點。切不動就回 None。"""
    if len(docids) < 2:
        return None
    words = text.split()
    if len(words) < MIN_PIECE_WORDS * 2:
        return None
    dtoks = {d: toks(cache.get(d, "")[:20000]) for d in docids}
    if not any(dtoks.values()):
        return None

    # 不切的基準：整句最像的那一篇有多像
    base = max(_affinity(words, dtoks[d]) for d in docids)

    best = None
    for i in range(MIN_PIECE_WORDS, len(words) - MIN_PIECE_WORDS + 1):
        L, R = words[:i], words[i:]
        for da in docids:
            for db in docids:
                if da == db:
                    continue
                score = (_affinity(L, dtoks[da]) + _affinity(R, dtoks[db])) / 2
                if best is None or score > best[0]:
                    best = (score, i, da, db)
    if best is None or best[0] < base + MARGIN:
        return None          # 切了也沒比較好 —— 這句本來就只講一件事

    _, i, da, db = best
    return [{"text": " ".join(words[:i]), "docids": [da]},
            {"text": " ".join(words[i:]), "docids": [db]}]


# ── LLM 切分 ──────────────────────────────────────────────
def split_llm(sidecar, model, topic, sentences, docs):
    doc_block = "\n\n".join(f"[{d}]\n{docs.get(d,'')[:1500]}" for d in docs)
    sent_block = "\n".join(
        f'{i}. "{s["text"]}"  (candidate sources: {", ".join(s["docids"])})'
        for i, s in enumerate(sentences))
    prompt = f"""You are splitting already-written answer sentences so that each fragment is attributed to the single source document that supports it.

TOPIC: {topic}

SOURCE DOCUMENTS:
{doc_block}

SENTENCES TO SPLIT:
{sent_block}

RULES - these are absolute:
1. DO NOT change, add, remove, paraphrase or reorder ANY word. You may only cut a sentence into pieces at clause boundaries and adjust the final punctuation of each piece.
2. Concatenating the pieces of one sentence back together must reproduce the original sentence exactly.
3. Split ONLY where the resulting pieces each state a self-contained claim. If a sentence states one single claim, return it unsplit.
4. For each piece, choose EXACTLY ONE docid from that sentence's candidate sources - the one whose text supports that specific piece. If no single source supports it, keep all the original candidate sources for that piece.
5. Never invent a docid that is not in that sentence's candidate list.

Return only strict JSON, no prose, no markdown fences:
{{"sentences": [{{"index": 0, "pieces": [{{"text": "...", "docids": ["..."]}}]}}]}}"""
    body = json.dumps({"prompt": prompt, "model": model}).encode()
    req = urllib.request.Request(f"{sidecar}/llm", data=body,
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        text = json.loads(r.read()).get("text", "")
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["rule", "llm"], default="rule")
    ap.add_argument("--reattribute", action="store_true",
                    help="拆完之後，再把每個片段標到該題所有引用文件裡最支持它的那篇（只換不刪，文字不動）")
    ap.add_argument("--reattr-gain", type=float, default=0.10,
                    help="要比原引用好多少才換（預設 0.10，越高越保守）")
    ap.add_argument("--sidecar", default=os.environ.get("SIDECAR_URL", "http://127.0.0.1:8765"))
    ap.add_argument("--model", default="gpt-5.6-sol")
    ap.add_argument("--pyserini-base", default=os.environ.get("PYSERINI_BASE_URL", "http://api.castorini.uwaterloo.ca"))
    ap.add_argument("--index", default=os.environ.get("PYSERINI_INDEX", "climbmix-400b"))
    a = ap.parse_args()

    token = os.environ.get("PYSERINI_API_TOKEN", "").strip()
    src = os.path.join(a.run, "rag_output_trec_rag_2026.jsonl")
    rows = [json.loads(l) for l in open(src)]

    # 檢索端產物直接沿用 —— 本工具只動生成端輸出
    os.makedirs(a.out, exist_ok=True)
    for f in ("submission_variable_k.trec", "candidate_pool_top5000.trec",
              "retrieval.internal.trec-run.tsv", "metrics.json", "config.json"):
        p = os.path.join(a.run, f)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(a.out, f))

    cache = {}
    need = {d for r in rows for d in (r.get("references") or [])}
    print(f"取回 {len(need)} 篇被引用的文件…", flush=True)
    for n, d in enumerate(sorted(need), 1):
        fetch_doc(d, a.pyserini_base, a.index, token, cache)
        if n % 150 == 0:
            print(f"  {n}/{len(need)}", flush=True)

    stats = Counter()
    out_rows = []
    for r in rows:
        refs = r.get("references") or []
        qid = r.get("metadata", {}).get("narrative_id", "?")
        sents = [{"text": s["text"],
                  "docids": [refs[c] for c in (s.get("citations") or []) if isinstance(c, int) and c < len(refs)]}
                 for s in (r.get("answer") or [])]

        plan = None
        if a.mode == "llm":
            docs = {d: cache.get(d, "") for d in refs}
            try:
                plan = split_llm(a.sidecar, a.model, r.get("metadata", {}).get("narrative", ""), sents, docs)
            except Exception as e:
                print(f"  qid {qid}: LLM 失敗（{str(e)[:60]}），退回規則切分", flush=True)

        new_sents = []
        for i, s in enumerate(sents):
            pieces = None
            if plan:
                for entry in plan.get("sentences", []):
                    if entry.get("index") == i:
                        pieces = entry.get("pieces")
                        break
            if pieces:
                pieces = verify_pieces(s, pieces, stats)
            if pieces is None and a.mode == "rule":
                frag = split_rule(s["text"])
                if len(frag) > 1:
                    pieces = []
                    for f in frag:
                        ft = toks(f)
                        best, bs = None, 0.0
                        for d in s["docids"]:
                            sc = len(ft & toks(cache.get(d, "")[:20000])) / max(len(ft), 1)
                            if sc > bs:
                                best, bs = d, sc
                        pieces.append({"text": f, "docids": [best] if best and bs >= 0.15 else s["docids"]})
                else:
                    # 標點切不動 —— 改用兩篇來源的詞彙找切點。
                    # V2 的 PS 有 495 個卡在這種「一句引兩篇、沒有連接詞」的句子裡。
                    pieces = split_by_attribution(s["text"], s["docids"], cache)
                    if pieces:
                        stats["詞彙歸屬切開"] += 1
                # ★ 規則路徑也必須驗 —— 這裡原本是沒驗的，結果切分正規表示式把切點上的
                #   連接詞當分隔符吃掉，22 題蒸發 532 個詞完全無聲（掉的全是虛詞，
                #   涵蓋分數看不出來）。任何產生片段的路徑都要走同一道驗證。
                if pieces:
                    pieces = verify_pieces(s, pieces, stats)
            if pieces:
                stats["拆開的句子"] += 1
                stats["產生的片段"] += len(pieces)
                for p in pieces:
                    new_sents.append({"text": p["text"], "docids": p.get("docids") or s["docids"]})
            else:
                stats["保持原樣"] += 1
                new_sents.append(s)

        # ── 跨全池重新歸屬 ──────────────────────────────────
        # 拆句只在「該句原本引的那幾篇」之間挑；這一步把候選池放大到該題所有引用文件。
        # 只換不刪、文字不動 —— 所以涵蓋保證不變，見 reattribute() 的說明。
        if a.reattribute:
            for s in new_sents:
                nd = reattribute(s["text"], s["docids"], refs, cache, a.reattr_gain)
                if nd != s["docids"]:
                    stats["重新歸屬"] += 1
                    s["docids"] = nd

        # 重建 references（只留真的被引用到的）與 citations 索引
        used = []
        for s in new_sents:
            for d in s["docids"]:
                if d not in used:
                    used.append(d)
        r2 = dict(r)
        r2["references"] = used
        # 同一句裡的重複來源要去重 —— 拆完之後片段可能繼承到重複的 docid，
        # 評分器是逐 (句, 引用) 判的，重複會被判兩次、在 support.jsonl 產生重複列
        # （實測 76 筆），FS/PS/NS 的分母因此被灌水。
        r2["answer"] = [{"text": s["text"],
                         "citations": list(dict.fromkeys(used.index(d) for d in s["docids"] if d in used))}
                        for s in new_sents]
        out_rows.append(r2)

    dst = os.path.join(a.out, "rag_output_trec_rag_2026.jsonl")
    with open(dst, "w") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def prof(rs):
        import statistics
        S = [len(r["answer"]) for r in rs]
        W = [sum(len(s["text"].split()) for s in r["answer"]) for r in rs]
        C = [statistics.mean(len(s["citations"]) for s in r["answer"]) for r in rs]
        return statistics.median(S), statistics.median(W), statistics.median(C)

    a0, a1, a2 = prof(rows)
    b0, b1, b2 = prof(out_rows)
    print()
    print(f"{'':<8}{'句數':>7}{'詞數':>8}{'每句引用':>10}")
    print(f"{'原版':<8}{a0:>7.0f}{a1:>8.0f}{a2:>10.1f}")
    print(f"{'拆開後':<8}{b0:>7.0f}{b1:>8.0f}{b2:>10.1f}")
    print()
    print("統計:", dict(stats))
    print(f"\n輸出：{dst}")
    print("⚠️ 詞數必須與原版幾乎相同 —— 差很多就代表字被改了，不要拿去評分。")


if __name__ == "__main__":
    main()
