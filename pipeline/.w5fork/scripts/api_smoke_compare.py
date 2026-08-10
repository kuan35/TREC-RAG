#!/usr/bin/env python3
"""煙霧測試的結構對比：W5c-apismoke（API 模型）vs W5c-pilot（codex Sol）。

結構相近只是必要條件不是充分條件 —— 結構過了再花判官呼叫去算分數。
差異大就不用浪費判官呼叫了，直接判定不等價。
"""
import json
import os

BASE = os.path.join(os.path.dirname(__file__), "..", "..", "runs", "ladder")
QIDS = ["224", "407", "499"]


def profile(run):
    out = {}
    path = os.path.join(BASE, run, "topics")
    for q in QIDS:
        f = os.path.join(path, f"{q}.rag-draft.json")
        if not os.path.exists(f):
            out[q] = None
            continue
        d = json.load(open(f))
        ans = d.get("answer") or d.get("ragObject", {}).get("answer") or []
        words = sum(len(s.get("text", "").split()) for s in ans)
        cited = {d.get("references", d.get("ragObject", {}).get("references", []))[c]
                 for s in ans for c in s.get("citations", [])}
        rt = os.path.join(path, f"{q}.final_read_docs_trace.json")
        reads = None
        if os.path.exists(rt):
            t = json.load(open(rt))
            reads = t.get("documents_read_successful")
        out[q] = {"句數": len(ans), "詞數": words, "相異引用": len(cited), "讀取": reads}
    return out


def main():
    a, b = profile("W5c-pilot"), profile("W5c-apismoke")
    if all(b[q] is None for q in QIDS):
        print("W5c-apismoke 三題都沒有產物 —— run 沒跑完或掛了，先看 log。")
        return
    print(f"{'題':>4} {'欄位':<8} {'W5c-pilot':>10} {'API':>10} {'差':>8}")
    worst = 0.0
    done = 0
    for q in QIDS:
        if b[q] is None:
            print(f"{q:>4} 尚未完成")
            continue
        done += 1
        for k in a[q]:
            va, vb = a[q][k], b[q][k]
            if va is None or vb is None:
                continue
            rel = abs(vb - va) / max(va, 1)
            worst = max(worst, rel)
            flag = "" if rel <= 0.25 else "  ← 偏很多"
            print(f"{q:>4} {k:<8} {va:>10} {vb:>10} {vb - va:>+8}{flag}")
    print()
    if done < len(QIDS):
        print(f"只完成 {done}/3 題 —— 等全部跑完再下結論。")
        return
    if worst <= 0.25:
        print("結構相近（每欄差 ≤25%）。下一步用判官算分數，跟 W5c-pilot 同 3 題比：")
        print("  bash scripts/eval_rung.sh W5c-apismoke nchc:gpt-oss-120b")
        print("通過標準：V_strict 差 ≤ 0.019（判官噪音）、FS 不低於 90%。")
    else:
        print("結構偏太多 —— 模型行為不等價，不用花判官呼叫了。")
        print("選項：換模型名重試，或 API 只拿來跑 R 端的 facet 查詢。")


if __name__ == "__main__":
    main()
