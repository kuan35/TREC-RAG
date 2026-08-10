#!/usr/bin/env bash
# 反覆跑分片直到 22 題全完成 —— 專治 Pyserini 429 造成的零星掉題。
#
#   PYSERINI_TOKENS="$TOK" bash scripts/run_until_done.sh S1 2 [最多幾輪]
#
# 為什麼需要這支
# --------------
# 限流是綁 token 的,而 S1 這種每題要搜幾十次的版本,一個 token 撐兩片就會飽和。
# client 端已經退避到約 150 秒(見 iterative_runner.ts 的 retryDelay),但飽和
# 持續超過那個長度時還是會掉題 —— 掉題不會毀掉整跑,status.json 記成 failed,
# 下一輪 --resume 會自動只補沒完成的,而且此時同時在跑的題變少、壓力自然下降。
#
# 所以正確的用法不是「把單次跑調到永不失敗」,而是「讓它收斂」:每一輪剩下的題
# 越來越少,幾輪之內一定清空。最後一輪跑完 run_ladder_par.sh 自己會做彙整那趟。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

V="${1:?用法: bash scripts/run_until_done.sh <版本> [片數] [最多輪數]}"
SHARDS="${2:-2}"
MAX_PASS="${3:-5}"
DIR="runs/ladder/$V"

done_count() { grep -l completed "$DIR"/topics/*.status.json 2>/dev/null | wc -l; }
total_count() { grep -c '' "${TOPICS_PATH:-runs/ladder/topics.tsv}" 2>/dev/null || echo 22; }

TOTAL=$(total_count)
for pass in $(seq 1 "$MAX_PASS"); do
  D=$(done_count)
  if [ "$D" -ge "$TOTAL" ]; then
    echo "[第 $pass 輪] $V 已全數完成（$D/$TOTAL）"
    break
  fi
  echo "════ 第 $pass/$MAX_PASS 輪：$V 已完成 $D/$TOTAL，補跑剩下的 ════"
  bash scripts/run_ladder_par.sh "$V" "$SHARDS"
  A=$(done_count)
  echo "════ 第 $pass 輪結束：$D → $A（$TOTAL 題）════"
  # 這一輪一題都沒補到就別再空轉 —— 那代表問題不是限流,看 log
  if [ "$A" -le "$D" ]; then
    echo "⚠️ 這一輪沒有任何進展，停止。失敗原因看 $DIR/topics/*.status.json"
    break
  fi
done

F=$(grep -l '"failed"' "$DIR"/topics/*.status.json 2>/dev/null | wc -l)
echo "最終：完成 $(done_count)/$TOTAL，仍失敗 $F 題"
[ "$F" -eq 0 ] || grep -h '"error"' "$DIR"/topics/*.status.json 2>/dev/null | sort | uniq -c | sort -rn | head
