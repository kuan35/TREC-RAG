#!/usr/bin/env bash
# VF 跑完之後的整條收尾：健康檢查 → 評分 → 配對比較 → 套拆句法 → 再評分。
#
#   tmux new-session -d -s vfchain 'bash scripts/chain_vf.sh'
#
# 為什麼要串成一支腳本
# --------------------
# 這幾步之間有依賴、每步又要等很久，用背景 watcher 串會踩到兩個坑（都踩過了）：
#   1. 用 `pgrep -f "ragdoll_evaluate.*<版本>"` 等評分結束 —— 那個 pattern 會比對到
#      watcher 自己的指令列，變成永遠等自己，死鎖。
#   2. 兩個行程同時評同一版 —— evaluator 的 resume 只在開檔時讀一次，兩邊各自 append，
#      實測讓 VFs 的 support.jsonl 變成 1572 行 / 760 個引用。eval_ladder.sh 現在有鎖了。
# 寫成一支循序腳本掛 tmux，兩個坑都不存在。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

V="${1:-VF}"
RUN="runs/ladder/$V"

hr() { echo; echo "════════════════════════════════════════════"; echo "  $*   $(date '+%m-%d %H:%M:%S')"; echo "════════════════════════════════════════════"; }

hr "$V 健康檢查"
python3 - "$RUN" <<'PY'
import json, statistics, sys, collections, os
run = sys.argv[1]
rows = [json.loads(l) for l in open(f"{run}/rag_output_trec_rag_2026.jsonl")]
W = [sum(len(s["text"].split()) for s in r["answer"]) for r in rows]
S = [len(r["answer"]) for r in rows]
D = [len(r["references"]) for r in rows]
print(f"  題數 {len(rows)}｜字數中位 {statistics.median(W):.0f}（V2 是 994）"
      f"｜句數中位 {statistics.median(S):.0f}｜引用文件中位 {statistics.median(D):.0f}（V2 是 27）")
# 生成端是不是照預期走免費模型（VF 應該是；VFs 才走 Sol）
prov = collections.Counter()
for p in os.listdir(f"{run}/topics"):
    if p.endswith(".llm_trace.jsonl"):
        for l in open(f"{run}/topics/{p}"):
            a = json.loads(l)
            if a.get("stage", "").startswith("aspect"):
                prov[a.get("model", "?")] += 1
if prov:
    print(f"  per-aspect 生成用的模型：{dict(prov)}")
    if any("sol" in m for m in prov):
        print("  ⚠️ VF 的 per-aspect 不該走 Sol —— 檢查 aspect_writer 是不是被打開了")
PY

hr "$V 評分"
bash scripts/refill_eval.sh "$V"

hr "$V vs V2 配對比較"
python3 tools/paired_compare.py V2 "$V"
python3 tools/paired_compare.py V2 "$V" --metric A

hr "對 $V 套用拆句法（規則版，一個字都不改）"
python3 tools/split_citations.py --run "$RUN" --out "runs/ladder/${V}split" --mode rule

hr "${V}split 評分"
bash scripts/refill_eval.sh "${V}split"

hr "定案總表"
python3 tools/audit_eval.py
echo
python3 eval/collect_table.py 2>/dev/null | head -20
echo
python3 tools/paired_compare.py "$V" "${V}split"
