#!/usr/bin/env bash
# V4 → 評分 → V5 → 評分，一條龍。掛在 tmux 裡跑，中途不用顧。
#
#   tmux new-session -d -s v45 "bash scripts/chain_v4_v5.sh"
#   tmux attach -t v45              # 看畫面（離開 Ctrl+b 再 d）
#
# 為什麼要有「跑得夠完整才往下走」的關卡：
#   V5 繼承 V4（facet_queries + splice），V4 要是大量題目失敗（例如 facet 分解
#   失敗率高、Pyserini 429），V5 跑出來的數字也沒有意義，白花 Sol 額度。
#   所以 V4 完成數不到門檻就停在那裡，讓人看過再決定。
#
# 不用 set -e —— 中間一步失敗要繼續走完並留下紀錄，不是整條鏈死掉。
set -uo pipefail

ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"

SHARDS="${SHARDS:-2}"
MIN_OK="${MIN_OK:-18}"          # V4 至少要完成幾題才往下跑 V5
TOKEN_FILE="${TOKEN_FILE:-$ROOT/.token_kuan}"
[ -f "$TOKEN_FILE" ] && export PYSERINI_TOKENS="$(cat "$TOKEN_FILE")"

stamp() { date '+%m-%d %H:%M:%S'; }
ok_count() { grep -l '"completed"' "runs/ladder/$1/topics/"*.status.json 2>/dev/null | wc -l; }
fail_count() { grep -l '"failed"' "runs/ladder/$1/topics/"*.status.json 2>/dev/null | wc -l; }

banner() { echo; echo "════════════════════════════════════════════════"; echo "  $1   $(stamp)"; echo "════════════════════════════════════════════════"; }

run_version() {
  local V=$1
  banner "$V 開始"
  bash scripts/run_ladder_par.sh "$V" "$SHARDS" 2>&1 | tee -a "runs/ladder/$V.par.log"
  echo "── $V 跑完：完成 $(ok_count "$V")/22，失敗 $(fail_count "$V") ──"
}

eval_version() {
  local V=$1
  banner "$V 評分開始"
  bash scripts/eval_ladder.sh "$V" 2>&1 | tail -20
  echo "── $V 評分完成 ──"
}

# facet 是 V4 的核心。分解失敗的題會原封退回 V3 的排序，等於沒測到 ——
# 失敗率高的話數字會被稀釋，先印出來讓人判斷。
facet_report() {
  local V=$1
  python3 - "$V" <<'PY'
import glob, json, sys, os
v = sys.argv[1]
files = glob.glob(f"runs/ladder/{v}/topics/*.facet_queries.json")
if not files:
    print("  （沒有 facet 紀錄）"); raise SystemExit
ok = 0; cores = []
for p in files:
    d = json.load(open(p))
    if d.get("ok"):
        ok += 1
        cores.append(len(d.get("cores") or []))
reasons = {}
for p in files:
    d = json.load(open(p))
    if not d.get("ok"):
        for r in (d.get("failure_reasons") or ["(未記錄)"]):
            reasons[str(r)[:60]] = reasons.get(str(r)[:60], 0) + 1
print(f"  facet 分解成功 {ok}/{len(files)} 題", end="")
if cores:
    cores.sort()
    print(f"｜每題 Core 數 中位 {cores[len(cores)//2]}，範圍 {cores[0]}–{cores[-1]}")
else:
    print()
if reasons:
    print("  失敗原因:", dict(sorted(reasons.items(), key=lambda x: -x[1])[:4]))
PY
}

summary() {
  banner "目前總表"
  python3 eval/collect_table.py 2>&1 | head -14
  echo
  echo "對照基準：V2 = V_strict 0.4729 / FS 18.4% / NS 25.9%（涵蓋最高）"
  echo "          V3+Sol = 0.3719 / FS 75.9% / NS 0.5%（引用最好）"
}

# ── V4 ────────────────────────────────────────────
run_version V4
facet_report V4
eval_version V4
summary

V4OK=$(ok_count V4)
if [ "$V4OK" -lt "$MIN_OK" ]; then
  banner "停在這裡"
  echo "V4 只完成 $V4OK/22（門檻 $MIN_OK）—— 不往下跑 V5，先看是哪裡出問題。"
  echo "查：runs/ladder/V4/.shards/shard_*.log、topics/*.status.json 的 error 欄位"
  echo "修好後可以直接補跑（--resume 會跳過已完成的題）："
  echo "  bash scripts/run_ladder_par.sh V4 $SHARDS"
  sleep 86400
  exit 0
fi

# ── V5 ────────────────────────────────────────────
run_version V5
eval_version V5
summary

banner "全部結束"
echo "V4 完成 $(ok_count V4)/22｜V5 完成 $(ok_count V5)/22"
echo "畫面保留中，隨時可以回來看。"
sleep 86400
