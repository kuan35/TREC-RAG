#!/usr/bin/env python3
"""稽核 eval/results/ 的完整性 —— 在拿數字下結論之前先跑這支。

為什麼需要
----------
評分結果會在三個地方安靜地壞掉，壞掉之後表格照樣印得出漂亮數字：

1. **summary.json 被覆寫**
   `ragdoll_evaluate.py` 只帶 `--support` 重跑時，summary 會整個重寫，
   `coverage` / `refs_metrics` 欄位直接消失。補判引用之後很容易踩到。

2. **引用沒判完，但比率照算**
   判引用要抓原文件，Pyserini 429 會讓那一筆記成 `label:"error"`。
   `summarize_support()` 的分母只算 FS+PS+NS，所以**未判的部分是被靜靜丟掉的**，
   FS_rate 看起來完全正常。實測有一份 1315 個引用只判到 980 個（25% 沒判），
   FS_rate 還是印出 33.6%。

3. **同一個引用被判兩次**
   support.jsonl 是 append 的，resume 只跳過 FS/PS/NS。理論上不該重複，
   但只要 resume 的 key 定義變了就會雙重計數，而且完全看不出來。

所以這支不看 summary 寫了什麼，一律**回頭數原始 jsonl**，再跟答案檔裡實際的
引用數對帳。

用法
    python3 tools/audit_eval.py              # 稽核全部
    python3 tools/audit_eval.py --fix        # 印出補判用的指令
"""
import argparse
import collections
import glob
import json
import os

JUDGE_TAG = "nchc-gpt-oss-120b"


def audit_one(summary_path):
    v = os.path.basename(summary_path).split(f".{JUDGE_TAG}")[0]
    s = json.load(open(summary_path))
    sup_path = summary_path.replace(".summary.json", ".support.jsonl")
    cov_path = summary_path.replace(".summary.json", ".coverage.jsonl")

    judged, errors, dup = 0, 0, 0
    if os.path.exists(sup_path):
        seen = collections.Counter()
        for line in open(sup_path):
            r = json.loads(line)
            if r.get("label") in ("FS", "PS", "NS"):
                seen[(r["narrative_id"], r["sentence_index"], r["docid"])] += 1
                judged += 1
            else:
                errors += 1
        dup = sum(c - 1 for c in seen.values() if c > 1)

    # 應該要判幾個 —— 直接數答案檔，不信 summary
    ans = f"runs/ladder/{v}/rag_output_trec_rag_2026.jsonl"
    want = 0
    if os.path.exists(ans):
        want = sum(len(x["citations"]) for line in open(ans)
                   for x in json.loads(line)["answer"])

    # 涵蓋也會重複 —— 兩個評分行程同時跑時，resume 只在開檔時讀一次，兩邊都會 append。
    # 這裡必須比對「行數」與「不重複題數」，只數不重複的話會漂亮地看不出問題。
    cov_topics, cov_rows = 0, 0
    if os.path.exists(cov_path):
        qids = [json.loads(l)["qid"] for l in open(cov_path)]
        cov_rows, cov_topics = len(qids), len(set(qids))

    issues = []
    if "coverage" not in s:
        issues.append("summary 缺 coverage（被 --support 覆寫過）")
    if "support" not in s:
        issues.append("summary 缺 support")
    if "refs_metrics" not in s:
        issues.append("summary 缺 refs_metrics")
    if dup:
        issues.append(f"重複判定 {dup} 筆（會雙重計數）")
    if want and judged < want:
        miss = want - judged
        issues.append(f"未判 {miss}/{want}（{miss / want * 100:.0f}%）—— FS_rate 是用 {judged} 個算的")
    if cov_topics and cov_topics < 22:
        issues.append(f"涵蓋只評了 {cov_topics}/22 題")
    if cov_rows > cov_topics:
        issues.append(f"涵蓋重複 {cov_rows - cov_topics} 行（{cov_rows} 行 / {cov_topics} 題）"
                      f"—— 平均值被重複計數污染，去重只留每題第一次")

    return {"version": v, "judged": judged, "want": want, "errors": errors,
            "dup": dup, "cov_topics": cov_topics, "cov_rows": cov_rows, "issues": issues}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true", help="印出補判指令")
    ap.add_argument("--threshold", type=float, default=0.0,
                    help="未判比例超過多少才算問題（預設 0 = 一個都不能少）")
    a = ap.parse_args()

    rows = [audit_one(p) for p in sorted(glob.glob(f"eval/results/*.{JUDGE_TAG}.summary.json"))]
    print(f"{'版本':<16}{'涵蓋題數':>9}{'已判引用':>10}{'應判':>7}{'未判':>7}{'重複':>6}  狀態")
    print("-" * 78)
    broken = []
    for r in rows:
        miss = r["want"] - r["judged"] if r["want"] else 0
        ok = not r["issues"] or (r["want"] and miss / r["want"] <= a.threshold and not r["dup"]
                                 and r["cov_rows"] == r["cov_topics"] and len(r["issues"]) == 1)
        if r["issues"] and not ok:
            broken.append(r)
        print(f"{r['version']:<16}{r['cov_topics']:>9}{r['judged']:>10}{r['want']:>7}"
              f"{miss:>7}{r['dup']:>6}  {'✅' if not r['issues'] else '❌'}")
    print()
    for r in rows:
        for i in r["issues"]:
            print(f"  {r['version']}: {i}")
    if not any(r["issues"] for r in rows):
        print("  全部乾淨。")

    if a.fix and broken:
        print("\n補判指令（evaluator 會 resume，只重判沒判到的；跑完務必再跑一次不帶旗標的\n"
              "完整版把 summary 的 coverage/refs 欄位補回來）：")
        for r in broken:
            print(f"  bash scripts/eval_ladder.sh {r['version']}")


if __name__ == "__main__":
    main()
