#!/usr/bin/env python3
"""看門狗：掃兩個正式 run 新完成的題，只印異常。

    python3 tools/qa_scan.py            # 印新異常（配合 monitor 每輪呼叫）
    python3 tools/qa_scan.py --all      # 全量重掃（收尾 QC 用）

已知的三種事故（facet span、重複引用、空證據剁答案）共同點是「完成但產物壞」——
所以這支不看 status，直接驗產物。門檻取自 dev22 分佈再放寬。
狀態檔記錄已回報過的異常，同一條不重複吵。
"""
import json
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "runs", "ladder", ".qa_scan_state.json")


def load_topics():
    out = {}
    path = "/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv"
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.strip():
            qid, narrative = line.split("\t", 1)
            out[qid] = narrative
    return out


def rag_issues():
    out = []
    topics = load_topics()
    for f in sorted(glob.glob(f"{ROOT}/runs/ladder/W5c-official119/topics/*.rag-draft.json")):
        qid = os.path.basename(f).split(".")[0]
        try:
            d = json.load(open(f))
        except json.JSONDecodeError:
            out.append((f"rag:{qid}:json", f"RAG {qid}: rag-draft 不是合法 JSON"))
            continue
        ans = d.get("answer") or []
        refs = d.get("references") or []
        words = sum(len(s.get("text", "").split()) for s in ans)
        cited = sum(1 for s in ans if s.get("citations"))
        ratio = cited / len(ans) if ans else 0
        if words < 600:
            out.append((f"rag:{qid}:words", f"RAG {qid}: 只有 {words} 詞（dev 最低 723）"))
        if not refs:
            out.append((f"rag:{qid}:refs", f"RAG {qid}: references 空"))
        if ratio < 0.8:
            out.append((f"rag:{qid}:cited", f"RAG {qid}: 只有 {ratio:.0%} 句有引用"))
        # 官方硬規則：詞數 ≤1024、引用索引必須有效、narrative 逐字保留
        if words > 1024:
            out.append((f"rag:{qid}:cap", f"RAG {qid}: {words} 詞超過官方上限 1024"))
        for si, s_ in enumerate(ans):
            for c in s_.get("citations", []):
                if isinstance(c, int) and not (0 <= c < len(refs)):
                    out.append((f"rag:{qid}:oob", f"RAG {qid}: 句 {si} 引用索引越界"))
                    break
        md = d.get("metadata", {})
        if qid in topics and md.get("narrative") != topics[qid]:
            out.append((f"rag:{qid}:narr", f"RAG {qid}: metadata.narrative 與題目檔不逐字相同"))
        vt = f"{ROOT}/runs/ladder/W5c-official119/topics/{qid}.verify_trace.json"
        if os.path.exists(vt):
            v = json.load(open(vt))
            if v.get("reason") == "sentence_evidence_unavailable":
                out.append((f"rag:{qid}:noev", f"RAG {qid}: sidecar 證據不可用，verify 已跳過（引用未驗）"))
            elif (v.get("dropped") or 0) > len(ans) * 0.3:
                out.append((f"rag:{qid}:drop", f"RAG {qid}: verify 刪了 {v['dropped']} 句（>30%）"))
    return out


def r_issues():
    out = []
    for f in sorted(glob.glob(f"{ROOT}/runs/ladder/VFs-official119/topics/*.runfile.trec")):
        qid = os.path.basename(f).split(".")[0]
        docids = []
        for line in open(f):
            p = line.split()
            if len(p) >= 3:
                docids.append(p[2])
        if len(docids) < 5000:
            out.append((f"r:{qid}:rows", f"R {qid}: runfile 只有 {len(docids)} 列（該是 5000）"))
        if len(set(docids)) != len(docids):
            out.append((f"r:{qid}:dup", f"R {qid}: runfile 有重複 docid"))
        fq = f"{ROOT}/runs/ladder/VFs-official119/topics/{qid}.facet_queries.json"
        if os.path.exists(fq):
            d = json.load(open(fq))
            if not d.get("ok") and any("narrative slice" in x for x in d.get("failure_reasons", [])):
                out.append((f"r:{qid}:span", f"R {qid}: facet span 失敗（autofix 沒救到）"))
    return out


def main():
    all_mode = "--all" in sys.argv
    seen = set()
    if not all_mode and os.path.exists(STATE):
        try:
            seen = set(json.load(open(STATE)))
        except Exception:
            seen = set()
    issues = rag_issues() + r_issues()
    fresh = [(k, msg) for k, msg in issues if k not in seen]
    for _, msg in fresh:
        print(msg)
    if not all_mode:
        json.dump(sorted(seen | {k for k, _ in issues}), open(STATE, "w"))
    if all_mode:
        print(f"全量掃描：{len(issues)} 條異常")


if __name__ == "__main__":
    main()
