#!/usr/bin/env bash
# 跑整合階梯的某一個版本。
#
#   bash scripts/run_ladder.sh V0                 # 全 22 題
#   bash scripts/run_ladder.sh V1 --limit-topics 1  # 單題 smoke
#   R_ONLY=1 bash scripts/run_ladder.sh V1        # 只跑檢索，跳過生成
#
# 每個版本一支程式：src/trec-rag-2026/agentic-rag/versions/<版本>.ts
# 輸出凍結在 runs/ladder/<版本>/，跑完不要回頭改。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${1:-}"
[ -n "$VERSION" ] || { echo "用法: bash scripts/run_ladder.sh <V0|V1|V2> [extra args]" >&2; exit 1; }
shift || true

ENTRY="versions/${VERSION}.ts"
[ -f "$ENTRY" ] || { echo "找不到版本程式: $ENTRY" >&2;
  echo "現有版本: $(ls versions/*.ts 2>/dev/null | xargs -n1 basename | sed 's/.ts//' | tr '\n' ' ')" >&2; exit 1; }

if [[ -f .env.local ]]; then
  set -a; source .env.local; set +a
else
  echo "缺少 .env.local（需 NCHC_API_KEY，Pyserini 若要 token 則加 PYSERINI_API_TOKEN）" >&2; exit 1
fi
: "${NCHC_API_KEY:?NCHC_API_KEY is required in .env.local}"
export NCHC_BASE_URL="${NCHC_BASE_URL:-https://portal.genai.nchc.org.tw/api/v1}"
export PYSERINI_INDEX="${PYSERINI_INDEX:-climbmix-400b}"

# 開發資料：優先用共用伺服器的路徑，找不到就退回 team-copies 內的副本。
SHARED_DEV=/tmp2/trec-rag26/trec-rag-data/trec-rag-2026/development-data
# 退路：往上逐層找 team-copies/kuan/TREC-RAG/data（本資料夾可能被放在任何深度）
COPY_DEV=""; _d="$ROOT_DIR"
for _ in 1 2 3 4 5 6; do
  [ -d "$_d/kuan/TREC-RAG/data" ] && { COPY_DEV="$_d/kuan/TREC-RAG/data"; break; }
  _p="$(dirname "$_d")"; [ "$_p" = "$_d" ] && break; _d="$_p"
done
if [ -z "${TOPICS_PATH:-}" ]; then
  if   [ -f "$SHARED_DEV/topics/rag25-topics-dev.tsv" ]; then TOPICS_PATH="$SHARED_DEV/topics/rag25-topics-dev.tsv"
  elif [ -f "$COPY_DEV/topics/rag25-topics-dev.tsv" ];   then TOPICS_PATH="$COPY_DEV/topics/rag25-topics-dev.tsv"
  fi
fi
if [ -z "${QRELS_DIR:-}" ]; then
  if   [ -d "$SHARED_DEV/rag25-dev-umbrela-qrels" ]; then QRELS_DIR="$SHARED_DEV/rag25-dev-umbrela-qrels"
  elif [ -d "$COPY_DEV/qrels" ];                    then QRELS_DIR="$COPY_DEV/qrels"
  fi
fi
TOPICS_PATH="${TOPICS_PATH:-}"; QRELS_DIR="${QRELS_DIR:-}"
[ -f "$TOPICS_PATH" ] || { echo "找不到 topics: $TOPICS_PATH（用 TOPICS_PATH 覆寫）" >&2; exit 1; }
[ -d "$QRELS_DIR" ]  || { echo "找不到 qrels: $QRELS_DIR（用 QRELS_DIR 覆寫）" >&2; exit 1; }

# 模型角色分配（見 specs/README.md）：
#   LLM_MODEL        judge / 面向分解 / nugget 等高頻角色（預設 gpt-oss-120b，免費）
#   LLM_WRITER_MODEL 答案生成與改寫    —— V3 起建議 codex:gpt-5.6-sol（訂閱額度，API $0）
#   LLM_QUERY_MODEL  Query2Doc / facet 查詢生成 —— 同上（kuan 實測 R@1000 0.309 vs 0.296）
# 格式：codex:<model> = 本機 sidecar｜openai:<model> = 走 API｜不加前綴 = NCHC
LLM_MODEL="${LLM_MODEL:-gpt-oss-120b}"
WRITER_ARGS=(); [ -n "${LLM_WRITER_MODEL:-}" ] && WRITER_ARGS=(--llm-writer-model "$LLM_WRITER_MODEL")
QUERY_ARGS=();  [ -n "${LLM_QUERY_MODEL:-}"  ] && QUERY_ARGS=(--llm-query-model  "$LLM_QUERY_MODEL")
OUTPUT_DIR="${OUTPUT_DIR:-$ROOT_DIR/runs/ladder/$VERSION}"
RUN_ID="${RUN_ID:-$VERSION}"

echo "VERSION=$VERSION"
echo "RUN_ID=$RUN_ID"
echo "OUTPUT_DIR=$OUTPUT_DIR"
echo "LLM_MODEL=$LLM_MODEL"
echo "LLM_WRITER_MODEL=${LLM_WRITER_MODEL:-（同 LLM_MODEL）}"
echo "LLM_QUERY_MODEL=${LLM_QUERY_MODEL:-（同 LLM_MODEL）}"
# RESUME=1 -> 跳過已完成的題目（斷線/被 kill 之後接著跑）；預設 --force 重頭來。
# runner 是逐題寫 topics/<qid>.status.json 的，所以 resume 是安全的。
MODE="--force"; [ "${RESUME:-0}" = "1" ] && MODE="--resume"
echo "MODE=$MODE"
echo "R_ONLY=${R_ONLY:-0}"

npx tsx "$ENTRY" \
  --run-id "$RUN_ID" \
  --team-id "${TEAM_ID:-pi-serini}" \
  --output-dir "$OUTPUT_DIR" \
  --topics "$TOPICS_PATH" \
  --qrels-dir "$QRELS_DIR" \
  --initial-docs "${INITIAL_DOCS:-5}" \
  --docs-per-iteration "${DOCS_PER_ITER:-4}" \
  --max-documents-read "${MAX_DOCS:-12}" \
  --max-iterations "${MAX_ITERS:-3}" \
  --document-read-limit "${DOC_READ_LIMIT:-200}" \
  --pyserini-index "$PYSERINI_INDEX" \
  --llm-model "$LLM_MODEL" \
  "${WRITER_ARGS[@]}" "${QUERY_ARGS[@]}" \
  "$MODE" "$@"
