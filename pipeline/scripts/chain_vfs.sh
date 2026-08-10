#!/usr/bin/env bash
# 等 s1 結束，接著跑 VFs → VF。
#
# VFs = V2 的 per-aspect 生成 + V4 的檢索 + **per-aspect 句子也交給 Sol 寫**
# VF  = 同上但句子走免費模型（Sol 只做 facet 查詢與潤飾）
#
# 兩版只差一個旗標 aspect_writer，是乾淨的單變因比較 —— 獨立量出 ⑩「寫手」這一階的價值。
#
# ⚠️ VFs 每題約 32 次 Sol（22 題約 700 次，估 7 小時以上）。已知證據顯示 Sol
#    「涵蓋略降、引用大升」，但那是在單次密集寫作上量的，per-aspect 這一格沒人測過。
#    額度撐不住的話中途砍掉不影響已有結果；--resume 會接續，跑過的題不會白做。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
[ -f .token_kuan ] && export PYSERINI_TOKENS="$(cat .token_kuan)"
stamp(){ date '+%m-%d %H:%M:%S'; }
banner(){ echo; echo "════════════════════════════════════════════"; echo "  $1   $(stamp)"; echo "════════════════════════════════════════════"; }
okc(){ grep -l '"completed"' "runs/ladder/$1/topics/"*.status.json 2>/dev/null | wc -l; }

banner "等 s1 結束"
while tmux has-session -t s1 2>/dev/null && ! tmux capture-pane -t s1 -p 2>/dev/null | grep -q "全部結束"; do sleep 90; done
echo "s1 已完成，接手"

for V in VFs VF; do
  banner "$V 開始"
  bash scripts/run_ladder_par.sh "$V" 2 2>&1 | tee -a "runs/ladder/$V.par.log"
  echo "── $V 完成 $(okc "$V")/22 ──"

  CHECK_V="$V" python3 - <<'PY'
import glob, json, os, collections, statistics
V = os.environ["CHECK_V"]
m = collections.Counter(); ws = []
for p in glob.glob(f"runs/ladder/{V}/topics/*.gen_trace.json"):
    m[(json.load(open(p)).get("verify") or {}).get("mode")] += 1
for p in glob.glob(f"runs/ladder/{V}/topics/*.rag-draft.json"):
    ws.append(sum(len(s["text"].split()) for s in json.load(open(p))["answer"]))
if ws:
    print(f"  verify.mode {dict(m)}｜字數中位 {statistics.median(ws):.0f}（V2 是 994）")
tr = f"runs/ladder/{V}/llm_trace.jsonl"
if os.path.exists(tr):
    prov = collections.Counter()
    for line in open(tr):
        d = json.loads(line); prov[(d["stage"], d.get("provider"))] += 1
    print("  呼叫分布", {f"{k[0]}({str(k[1]).replace('_llm','')})": v for k, v in prov.most_common(6)})
    if V == "VFs":
        sol = prov.get(("answer_generation", "codex_llm"), 0)
        free = prov.get(("answer_generation", "nchc_llm"), 0)
        # 旗標沒生效的話這一跑就白費了，要立刻看得出來
        print(f"  ✅ per-aspect 確實走 Sol（{sol} 次）" if sol > free
              else f"  ⚠️ per-aspect 仍走免費模型（Sol {sol} / 免費 {free}）—— aspect_writer 沒生效")
PY

  banner "$V 評分"
  bash scripts/eval_ladder.sh "$V" 2>&1 | tail -10
  banner "$V 配對比較"
  python3 tools/paired_compare.py V2 "$V" 2>&1 | head -7
  [ "$V" = "VF" ] && python3 tools/paired_compare.py VFs VF 2>&1 | head -7
  banner "總表"
  python3 eval/collect_table.py 2>&1 | head -12
done

banner "全部結束"
echo "VFs $(okc VFs)/22｜VF $(okc VF)/22"
sleep 86400
