#!/usr/bin/env bash
# VFs 立刻開跑（不等 S1）。兩者瓶頸不同：S1 卡在 CE 的 encoder lock，VFs 卡在 Sol。
# Pyserini 用不同 token 分開，避免 429。
#
# VFs = V2 的 per-aspect 生成 + V4 的檢索 + **per-aspect 句子交給 Sol 寫**
# 賭的是：per-aspect 的涵蓋優勢來自證據廣度（每題讀 86 篇），與寫手無關，
#         所以換 Sol 應該保住涵蓋、同時把 FS 從 18.4% 拉上來。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
# 用專案自己的 token（S1 那邊用 .token_kuan），兩邊分開才不會 429
export PYSERINI_TOKENS="$(grep -h '^PYSERINI_API_TOKEN=' .env.local | cut -d= -f2- | tr -d '"'"'"' ')"
stamp(){ date '+%m-%d %H:%M:%S'; }
banner(){ echo; echo "════════════════════════════════════════════"; echo "  $1   $(stamp)"; echo "════════════════════════════════════════════"; }

banner "VFs 開始"
bash scripts/run_ladder_par.sh VFs 2 2>&1 | tee -a runs/ladder/VFs.par.log
echo "── VFs 完成 $(grep -l '"completed"' runs/ladder/VFs/topics/*.status.json 2>/dev/null | wc -l)/22 ──"

banner "健康檢查"
python3 - <<'PY'
import glob, json, collections, statistics, os
m = collections.Counter(); ws = []
for p in glob.glob("runs/ladder/VFs/topics/*.gen_trace.json"):
    m[(json.load(open(p)).get("verify") or {}).get("mode")] += 1
for p in glob.glob("runs/ladder/VFs/topics/*.rag-draft.json"):
    ws.append(sum(len(s["text"].split()) for s in json.load(open(p))["answer"]))
if ws: print(f"  verify.mode {dict(m)}｜字數中位 {statistics.median(ws):.0f}（V2 是 994）")
prov = collections.Counter()
if os.path.exists("runs/ladder/VFs/llm_trace.jsonl"):
    for line in open("runs/ladder/VFs/llm_trace.jsonl"):
        d = json.loads(line); prov[(d["stage"], d.get("provider"))] += 1
    sol = prov.get(("answer_generation", "codex_llm"), 0)
    free = prov.get(("answer_generation", "nchc_llm"), 0)
    # 旗標沒生效的話這一跑就白費，要立刻看得出來
    print(f"  ✅ per-aspect 確實走 Sol（{sol} 次，免費 {free} 次）" if sol > free
          else f"  ⚠️ per-aspect 仍走免費模型（Sol {sol} / 免費 {free}）—— aspect_writer 沒生效")
PY

banner "VFs 評分"
bash scripts/eval_ladder.sh VFs 2>&1 | tail -10
banner "配對比較"
python3 tools/paired_compare.py V2 VFs 2>&1 | head -7
banner "總表"
python3 eval/collect_table.py 2>&1 | head -12

# 拆句法是獨立的後處理，對 VFs 一樣適用 —— 順手做掉，只多一次評分
banner "對 VFs 套用拆句法"
python3 tools/split_citations.py --run runs/ladder/VFs --out runs/ladder/VFs-split --mode rule 2>&1 | tail -10
bash scripts/eval_ladder.sh VFs-split 2>&1 | tail -8
python3 tools/paired_compare.py VFs VFs-split 2>&1 | head -7

banner "全部結束"
sleep 86400
