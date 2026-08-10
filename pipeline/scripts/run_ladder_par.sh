#!/usr/bin/env bash
# 分片並行跑某一個版本 —— runner 本身是一題一題跑的，22 題約 2 小時。
# 把題目切成 N 片同時跑，牆鐘時間大約除以 N。
#
#   bash scripts/run_ladder_par.sh V3 4          # 4 片
#   SHARDS=6 bash scripts/run_ladder_par.sh V4   # 同上，用環境變數
#
# 為什麼安全（不是把 runner 改成並行，是跑多個 runner）：
#   * 每題的產物都寫在 topics/<qid>.* ——  不同題不會互相覆蓋
#   * 用 --resume（RESUME=1）而不是 --force —— --force 會 rmSync 整個輸出目錄
#   * assemble() 是逐題讀 topics/<qid>.runfile.trec 的，所以最後補跑一次
#     「完整題目清單 + --resume」，它會全部 skip 掉、只重做彙整，產出完整的
#     candidate_pool / submission / rag_output
#   * 已經完成的題（status.json = completed）自動排除，中斷後重跑不會白做
#
# ⚠️ Pyserini 的速率限制是「每個 token」的，片數開太多會 429。
#    實測（2026-08-02，直接打 API 量的）：
#      * 限流視窗只有 1 秒，伺服器會回 `retry-after: 1` —— 不是配額用完
#      * 綁 token 不綁 IP：同一瞬間 token A 被擋、token B 仍回 200
#      * 亂填 token 是 401，所以它確實有在認 token
#    429 有兩種，對策相反，iterative_runner.ts 的 retryDelay() 同時處理：
#      偶發撞車 → 隨機抖動錯開（舊版退避是決定性的，兩片同步睡同步醒再撞一次）
#      持續飽和 → 指數退避把總容忍撐到約 150 秒（S1 每題搜幾十次，一個 token 撐
#                 兩片就是不夠；實測只照 retry-after 等會把容忍縮到 24 秒，失敗率
#                 從 8 題掛 2 題惡化到 8 題掛 4 題）
#    對策：用 PYSERINI_TOKENS 給每片不同的 token（逗號分隔），片數不要超過 token 數。
#    token 不夠時改用 scripts/run_until_done.sh，一輪一輪補到全完成。
#      PYSERINI_TOKENS="$TOK_A,$TOK_B" bash scripts/run_ladder_par.sh V4 2
#    沒設就全部沿用 .env.local 的單一 token，此時建議片數 ≤ 2。
#    失敗的題不會毀掉整跑 —— status.json 記成 failed，重跑這支腳本會自動補。
#
# 會變慢的地方（不會壞，只是排隊）：
#   * sidecar 的 /rerank 有 _encoder_lock，是真序列化
#   * NCHC 的 rate limit 是共用的
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${1:-}"
[ -n "$VERSION" ] || { echo "用法: bash scripts/run_ladder_par.sh <版本> [片數]" >&2; exit 1; }
SHARDS="${2:-${SHARDS:-4}}"

RUN_ID="${RUN_ID:-$VERSION}"
OUTPUT_DIR="${OUTPUT_DIR:-$ROOT_DIR/runs/ladder/$RUN_ID}"

# topics 的解析與 run_ladder.sh 同一套邏輯，這裡只需要拿到路徑來切片。
if [ -z "${TOPICS_PATH:-}" ]; then
  SHARED_DEV=/tmp2/trec-rag26/trec-rag-data/trec-rag-2026/development-data
  if [ -f "$SHARED_DEV/topics/rag25-topics-dev.tsv" ]; then
    TOPICS_PATH="$SHARED_DEV/topics/rag25-topics-dev.tsv"
  else
    _d="$ROOT_DIR"
    for _ in 1 2 3 4 5 6; do
      [ -f "$_d/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv" ] && {
        TOPICS_PATH="$_d/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv"; break; }
      _p="$(dirname "$_d")"; [ "$_p" = "$_d" ] && break; _d="$_p"
    done
  fi
fi
[ -f "${TOPICS_PATH:-}" ] || { echo "找不到 topics（用 TOPICS_PATH 覆寫）" >&2; exit 1; }

SHARD_DIR="$OUTPUT_DIR/.shards"
mkdir -p "$OUTPUT_DIR/topics" "$SHARD_DIR"
rm -f "$SHARD_DIR"/shard_*.tsv

# 已完成的題不重跑；其餘用輪流分配切片（比連續切片更平均 —— 每題耗時差很多）。
TOTAL=0; TODO=0
while IFS= read -r line; do
  [ -z "$line" ] && continue
  qid="${line%%$'\t'*}"
  TOTAL=$((TOTAL+1))
  st="$OUTPUT_DIR/topics/${qid}.status.json"
  if [ -f "$st" ] && grep -q '"completed"' "$st" 2>/dev/null; then continue; fi
  printf '%s\n' "$line" >> "$SHARD_DIR/shard_$((TODO % SHARDS)).tsv"
  TODO=$((TODO+1))
done < "$TOPICS_PATH"

echo "版本 $VERSION｜輸出 $OUTPUT_DIR"
echo "題目 $TOTAL 題，已完成 $((TOTAL-TODO)) 題，要跑 $TODO 題，分 $SHARDS 片"

# 每片一個 Pyserini token（速率限制是 per-token 的）。沒給就全部共用 .env.local 那個，
# 並在片數多於 token 數時提醒 —— 這正是實測 429 失敗的成因。
# ⚠️ 不能直接用 PYSERINI_API_TOKEN 覆寫 —— run_ladder.sh 會 `source .env.local`
# 把它蓋回共用的那個。要用自己的 token 就設 PYSERINI_TOKENS（逗號分隔，一個也行），
# 這裡會匯出成各片專屬的變數名，再用 runner 的 --pyserini-token-env 指過去。
TOKENS=()
if [ -n "${PYSERINI_TOKENS:-}" ]; then IFS=',' read -r -a TOKENS <<< "$PYSERINI_TOKENS"; fi
NTOK=${#TOKENS[@]}
if [ "$NTOK" -eq 0 ]; then
  echo "  Pyserini token：沿用 .env.local 的共用 token$([ "$SHARDS" -gt 2 ] && echo '  ⚠️ 片數 > 2 容易 429，建議 SHARDS=2 或設 PYSERINI_TOKENS')"
  echo "                  （要用自己的：PYSERINI_TOKENS=\"<你的 token>\" bash scripts/run_ladder_par.sh ...）"
elif [ "$NTOK" -eq 1 ]; then
  echo "  Pyserini token：自備 1 個（所有片共用它，不碰 .env.local）"
else
  echo "  Pyserini token：自備 $NTOK 個，逐片輪流分配"
  [ "$SHARDS" -gt "$NTOK" ] && echo "  ⚠️ 片數 $SHARDS > token 數 $NTOK，會有片共用 token"
fi

if [ "$TODO" -gt 0 ]; then
  PIDS=()
  for i in $(seq 0 $((SHARDS-1))); do
    f="$SHARD_DIR/shard_$i.tsv"
    [ -f "$f" ] || continue
    n=$(grep -c '' "$f")
    echo "  片 $i：$n 題 → $OUTPUT_DIR/.shards/shard_$i.log"
    # 不能直接傳 PYSERINI_API_TOKEN —— run_ladder.sh 會 `source .env.local` 把它蓋回去。
    # 改成各片一個獨立變數名，再用 runner 本來就有的 --pyserini-token-env 指過去。
    tok_args=()
    if [ "$NTOK" -ge 1 ]; then
      export "PYSERINI_TOKEN_S$i"="${TOKENS[$((i % NTOK))]}"
      tok_args=(--pyserini-token-env "PYSERINI_TOKEN_S$i")
    fi
    RESUME=1 TOPICS_PATH="$f" OUTPUT_DIR="$OUTPUT_DIR" RUN_ID="$RUN_ID" \
      bash scripts/run_ladder.sh "$VERSION" "${tok_args[@]}" > "$SHARD_DIR/shard_$i.log" 2>&1 &
    PIDS+=($!)
  done

  fail=0
  for p in "${PIDS[@]}"; do wait "$p" || fail=$((fail+1)); done
  [ "$fail" -eq 0 ] || echo "⚠️  有 $fail 片非正常結束，看 $SHARD_DIR/shard_*.log"
fi

# 彙整：完整題目清單 + --resume。所有題都已完成 → 全部 skip，只重做 assemble
# 與 submission，產出涵蓋全部題目的檔案。
echo "=== 彙整全部題目 ==="
RESUME=1 TOPICS_PATH="$TOPICS_PATH" OUTPUT_DIR="$OUTPUT_DIR" RUN_ID="$RUN_ID" \
  bash scripts/run_ladder.sh "$VERSION" 2>&1 | tail -12
