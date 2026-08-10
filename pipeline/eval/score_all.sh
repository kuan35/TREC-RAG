#!/usr/bin/env bash
# 統一口徑重評驅動腳本。
#
# 依 manifest.tsv 的順序，用同一套 RAGDoll harness + 同一個判官，
# 把各人的答案檔重新評一次，讓分數彼此可比。
#
# 用法:
#   bash eval/score_all.sh                      # 跑完 manifest 全部
#   bash eval/score_all.sh wei-B2 wei-B3        # 只跑指定 label
#   JUDGE=nchc:gpt-oss-120b bash eval/score_all.sh
#
# 中斷可直接重跑 —— evaluator 會讀既有的 .coverage.jsonl / .support.jsonl 續評。
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEAM="$(cd "$HERE/.." && pwd)"
# manifest 的路徑相對於 team-copies；eval/ 若被放進子資料夾就往上找。
while [ ! -d "$TEAM/kuan/TREC-RAG" ] && [ "$TEAM" != "/" ]; do TEAM="$(dirname "$TEAM")"; done
JUDGE="${JUDGE:-nchc:gpt-oss-120b}"
PY="${PY:-$TEAM/kuan/TREC-RAG/.venv/bin/python3}"
OUT_DIR="$HERE/results"
JTAG="$(echo "$JUDGE" | tr ':.' '--')"

[ -x "$PY" ] || { echo "找不到 python: $PY" >&2; exit 1; }
mkdir -p "$OUT_DIR"

WANT=("$@")
want() {
  [ ${#WANT[@]} -eq 0 ] && return 0
  for w in "${WANT[@]}"; do [ "$w" = "$1" ] && return 0; done
  return 1
}

while IFS=$'\t' read -r label owner path note; do
  case "$label" in ''|\#*) continue ;; esac
  want "$label" || continue

  abs="$TEAM/$path"
  if [ ! -f "$abs" ]; then
    echo "!! [$label] 答案檔不存在，跳過: $path" >&2
    continue
  fi

  prefix="$OUT_DIR/$label.$JTAG"
  if [ -f "$prefix.summary.json" ]; then
    echo "== [$label] 已有 summary，跳過（要重跑先刪 $prefix.*）"
    continue
  fi

  echo "== [$label] ($owner) judge=$JUDGE"
  echo "   $path"
  # evaluator 在 import 時會 chdir 到 TREC-RAG，所以路徑一律用絕對路徑
  "$PY" -u "$HERE/ragdoll_evaluate.py" "$abs" --out "$prefix" --judge "$JUDGE" \
    2>&1 | tee "$OUT_DIR/$label.$JTAG.log" | grep -E "^\[(coverage|support)\]|SUMMARY|DONE" | tail -5
  echo "   -> $prefix.summary.json"
done < "$HERE/manifest.tsv"

echo "SCORE_ALL_DONE"
