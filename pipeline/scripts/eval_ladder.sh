#!/usr/bin/env bash
# 對指定版本跑統一評分器，產出生成端指標（涵蓋 V_strict / A、引用 FS / PS / NS）。
#
#   bash scripts/eval_ladder.sh V0 V1 V2
#
# 判官固定 nchc:gpt-oss-120b（免費）—— 這是硬性約定，換判官等於整個階梯失去可比性
# （同一份答案換判官差 3pp、換分數定義差 8.6pp，見 README「兩條硬性規則」）。
#
# 可中斷續跑：evaluator 會讀既有的 .coverage.jsonl / .support.jsonl 跳過已評過的部分。
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

JUDGE="${JUDGE:-nchc:gpt-oss-120b}"
JTAG="$(echo "$JUDGE" | tr ':.' '--')"
OUT_DIR="$ROOT_DIR/eval/results"
LOG="runs/ladder/eval.log"
mkdir -p "$OUT_DIR" runs/ladder

# 找 kuan 的 venv（ragdoll_evaluate 需要 RAGDoll 的 prompts 與 pytrec_eval）
PY="${PY:-}"
if [ -z "$PY" ]; then
  _d="$ROOT_DIR"
  for _ in 1 2 3 4 5 6; do
    [ -x "$_d/kuan/TREC-RAG/.venv/bin/python3" ] && { PY="$_d/kuan/TREC-RAG/.venv/bin/python3"; break; }
    _p="$(dirname "$_d")"; [ "$_p" = "$_d" ] && break; _d="$_p"
  done
fi
[ -x "$PY" ] || { echo "找不到 python（用 PY= 指定）" >&2; exit 1; }

say() { echo "[$(date -u +%H:%M:%SZ)] $*" | tee -a "$LOG"; }

say "eval start: $* (judge=$JUDGE)"
for V in "$@"; do
  ANS="runs/ladder/$V/rag_output_trec_rag_2026.jsonl"
  if [ ! -f "$ANS" ]; then say "!! $V 沒有答案檔，跳過"; continue; fi
  N=$(wc -l < "$ANS")
  # ⚠️ 同一版本不可以有兩個評分行程同時跑。evaluator 的 resume 是「開檔時讀一次」，
  #    兩個行程都會看到同一份舊進度，然後各自 append —— 實測 VFs 的 coverage.jsonl
  #    因此變成 42 行（22 題判了兩次），其中 12 題兩次分數還不一樣（判官非決定性），
  #    平均值直接被重複計數污染，而且從 summary 完全看不出來。
  LOCK="$OUT_DIR/.$V.$JTAG.lock"
  if ! mkdir "$LOCK" 2>/dev/null; then
    say "!! $V 已有另一個評分行程在跑（$LOCK），跳過。確定沒有的話 rmdir 它"
    continue
  fi
  trap 'rmdir "$LOCK" 2>/dev/null' EXIT
  say "=== $V 開始（$N 題）==="
  START=$(date +%s)
  "$PY" -u eval/ragdoll_evaluate.py "$ROOT_DIR/$ANS" \
    --out "$OUT_DIR/$V.$JTAG" --judge "$JUDGE" \
    > "runs/ladder/$V.eval.log" 2>&1
  if [ -f "$OUT_DIR/$V.$JTAG.summary.json" ]; then
    say "=== $V 完成（$(( ($(date +%s)-START)/60 )) 分鐘）==="
    python3 - "$OUT_DIR/$V.$JTAG.summary.json" <<'PY' | tee -a "$LOG"
import json,sys
s=json.load(open(sys.argv[1])); c=s.get("coverage",{}); u=s.get("support",{})
print(f"  V_strict={c.get('strict_vital_score')}  A={c.get('all_score')}  "
      f"FS={u.get('FS_rate')}%  PS={u.get('PS_rate')}%  NS={u.get('NS_rate')}%  "
      f"({c.get('n_topics')} 題, {u.get('FS',0)+u.get('PS',0)+u.get('NS',0)} 個引用對)")
PY
  else
    say "=== $V 失敗（見 runs/ladder/$V.eval.log）==="
  fi
  rmdir "$LOCK" 2>/dev/null; trap - EXIT
done
say "eval done"

echo | tee -a "$LOG"
say "=== 統一口徑比較表 ==="
python3 eval/collect_table.py 2>&1 | tee -a "$LOG"
