#!/usr/bin/env bash
# 等 noise（V2 重跑量雜訊尺）結束，接著跑 V4c → 評分 → S1 → 評分。
#
# 為什麼要等：兩件事會搶同一批資源（NCHC 判官、Pyserini、CE 的 encoder lock），
# 同時跑會互相拖慢，而且 V2r 的評分結果是後面判讀的基準，先拿到比較安全。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
[ -f .token_kuan ] && export PYSERINI_TOKENS="$(cat .token_kuan)"

stamp(){ date '+%m-%d %H:%M:%S'; }
banner(){ echo; echo "════════════════════════════════════════════"; echo "  $1   $(stamp)"; echo "════════════════════════════════════════════"; }
okc(){ grep -l '"completed"' "runs/ladder/$1/topics/"*.status.json 2>/dev/null | wc -l; }

banner "等 noise 結束"
while tmux has-session -t noise 2>/dev/null && ! tmux capture-pane -t noise -p 2>/dev/null | grep -q "判讀規則"; do sleep 60; done
echo "noise 已完成，開始接手"
tmux capture-pane -t noise -p 2>/dev/null | grep -A12 "生成端雜訊尺" | head -18

# 順序刻意這樣排：先低風險（複製已驗證的配置），再高風險（新假設），最後最貴的（S1 要 CE 掃 4800 篇/題）。
# 前面的結果會影響後面值不值得跑 —— 例如 V4d 若明顯贏 V4，⑧ 就定案了，V4c 的假設也跟著有解。
for V in V4d V4c S1; do
  banner "$V 開始"
  bash scripts/run_ladder_par.sh "$V" 2 2>&1 | tee -a "runs/ladder/$V.par.log"
  echo "── $V 完成 $(okc "$V")/22 ──"

  # V4c 的關鍵是「證據真的收到 ~88 篇」，沒收到就不是在測我們要測的東西
  if [ "$V" = "V4c" ] || [ "$V" = "V4d" ]; then
    CHECK_V="$V" python3 - <<'PY'
import glob, json, statistics
import os, sys
V = os.environ.get("CHECK_V", "V4c")
d = [json.load(open(p)).get("per_aspect") or {} for p in glob.glob(f"runs/ladder/{V}/topics/*.gen_trace.json")]
af = [x.get("docs_after") for x in d if isinstance(x, dict) and x.get("docs_after")]
bf = [x.get("docs_before") for x in d if isinstance(x, dict) and x.get("docs_before")]
if af:
    print(f"  證據收集：每題 {statistics.median(bf):.0f} 篇 → {statistics.median(af):.0f} 篇（V4c 目標 ~88）")
elif V == "V4c":
    print("  ⚠️ 沒有 docs_after 紀錄 —— dense_after_aspect 可能沒生效，數字要打折看")
ws = []
for p in glob.glob(f"runs/ladder/{V}/topics/*.rag-draft.json"):
    a = json.load(open(p))["answer"]
    ws.append(sum(len(s["text"].split()) for s in a))
if ws:
    print(f"  答案字數中位 {statistics.median(ws):.0f}（目標 900–1010；W5Final 是 924、V2 994、V4 841）")
PY
  fi

  banner "$V 評分"
  bash scripts/eval_ladder.sh "$V" 2>&1 | tail -12
  banner "目前總表"
  python3 eval/collect_table.py 2>&1 | head -12
done

banner "全部結束"
echo "V4d $(okc V4d)/22｜V4c $(okc V4c)/22｜S1 $(okc S1)/22"
sleep 86400
