#!/usr/bin/env bash
# R 完成後的自動接力（掛在 tmux `chain` 跑）：
#   等 DONE_R → 救援輪補題 → 保底切點檔 → RAG 4 片重啟 → 抓全文(限速) → 深度 CE → 主檔切點
#
# 優先序的理由：RAG 沒有保底方案所以先拿資源；深度 CE 有保底（切點檔第 3 步就產出），
# 抓全文用 --conc 2 限速讓 RAG 吃大部分 Pyserini 額度。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
PY=/home/intern/miniconda3/bin/python
TOPICS=/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv
QRELS=/tmp2/intern/kuan/TREC-RAG/data/qrels
RUN=runs/ladder/VFs-official119
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }

log "chain 啟動，等待 DONE_R…"
until grep -q "DONE_R" "$RUN.tmux.log" 2>/dev/null; do sleep 60; done
log "R 主流程結束"

# ── 救援輪：failed／被隔離的題補到齊（每輪都含彙整）──
for i in 1 2 3 4; do
  n=$(grep -l '"completed"' "$RUN"/topics/*.status.json 2>/dev/null | wc -l)
  log "救援輪 $i 之前：完成 $n/119"
  [ "$n" -ge 119 ] && break
  POOL_QUALITY_GATE=1 FACET_SPAN_AUTOFIX=1 R_ONLY=1 RUN_ID=VFs-official119 \
  TOPICS_PATH="$TOPICS" QRELS_DIR="$QRELS" \
  LLM_QUERY_MODEL=openai:gpt-5.6-sol LLM_WRITER_MODEL=openai:gpt-5.6-sol \
  bash scripts/run_ladder_par.sh VFs 2 >> "$RUN.rescue.log" 2>&1
done
n=$(grep -l '"completed"' "$RUN"/topics/*.status.json 2>/dev/null | wc -l)
if [ "$n" -lt 119 ]; then
  log "⚠️ 救援 4 輪後仍只有 $n/119 —— 需要人工介入，chain 停在這裡"
  exit 1
fi
log "119 題全部完成"

POOL="$RUN/candidate_pool_top5000.trec"
[ -s "$POOL" ] || { log "✗ 彙整池不存在：$POOL"; exit 1; }
mkdir -p submission_official

# ── 保底：純切點檔（不含深度 CE），R 從此刻起隨時可交 ──
$PY tools/apply_deep_cut.py "$POOL" "$POOL" \
  --out submission_official/r_output_cut_only.tsv --tag cfda-vfs-cut 2>&1 | tail -2
log "保底切點檔完成（cfda-vfs-cut）"

# ── RAG 4 片重啟：當下健檢兩個 token，健康的都輪著用 ──
set -a; source .env.local; set +a
BASE="${PYSERINI_BASE_URL:-http://api.castorini.uwaterloo.ca}"
TOKS="$PYSERINI_API_TOKEN"
TOKB="$(cat .token_kuan 2>/dev/null || true)"
if [ -n "$TOKB" ]; then
  code=$(curl -s -m 15 -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $TOKB"     "$BASE/v1/climbmix-400b/search?query=healthcheck&hits=1" || echo 000)
  [ "$code" = "200" ] && WARM_TOKEN="$TOKB" && log "token B 健康 —— 留給抓全文用" || log "token B 狀態 $code"
fi
WARM_TOKEN="${WARM_TOKEN:-}"
tmux kill-session -t rag119 2>/dev/null || true
sleep 2
# chain 自己在 tmux 裡，$TMUX 有值時 new-session 會被拒絕（實測證實）—— 清掉強制允許
TMUX= tmux new-session -d -s rag119 -c "$ROOT" \
  "PYSERINI_TOKENS=\"$TOKS\" bash .w5fork/scripts/w5c_official119.sh 6 2>&1 | tee -a runs/ladder/W5c-official119.tmux.log; echo DONE_RAG >> runs/ladder/W5c-official119.tmux.log; sleep infinity"
sleep 5
tmux has-session -t rag119 2>/dev/null || { log "✗ rag119 session 沒建起來！人工介入"; exit 1; }
log "RAG 已以 6 片重啟（token 輪替）"

# ── 抓全文（rank 101–3000，限速 conc 2）──
if [ -n "$WARM_TOKEN" ]; then
  log "開始抓全文（token B, depth 3000, conc 6 ≈ 3.8h）…"
  PYSERINI_API_TOKEN="$WARM_TOKEN" npx tsx tools/warm_pool_depth.ts "$RUN" --depth 3000 --conc 6 >> runs/ladder/warm119.log 2>&1
else
  log "開始抓全文（token A 共用, depth 3000, conc 2 —— 慢速模式）…"
  npx tsx tools/warm_pool_depth.ts "$RUN" --depth 3000 --conc 2 >> runs/ladder/warm119.log 2>&1
fi
log "抓全文完成（log: runs/ladder/warm119.log）"

# ── 深度 CE 重排（CPU）──
log "開始深度 CE 重排…"
$PY tools/deep_ce_rerank.py "$RUN" --depth 3000 --variant "RRF 1:1" --out "$RUN/deepce" >> runs/ladder/deepce119.log 2>&1
RR="$RUN/deepce/candidate_pool_top5000.trec"
if [ -s "$RR" ]; then
  $PY tools/apply_deep_cut.py "$POOL" "$RR" \
    --out submission_official/r_output_trec_rag_2026.tsv --tag cfda-vfs-deep 2>&1 | tail -2
  log "★ R 主檔完成：submission_official/r_output_trec_rag_2026.tsv"
else
  log "⚠️ 深度 CE 沒有產出（看 runs/ladder/deepce119.log）—— 用保底檔頂上"
  cp submission_official/r_output_cut_only.tsv submission_official/r_output_trec_rag_2026.tsv
fi

# ── 格式驗證（R 單邊；RAG 好了之後由 finalize 一起驗）──
$PY tools/official_format_check.py submission_official/r_output_trec_rag_2026.tsv \
  /dev/null "$TOPICS" 2>/dev/null | head -4 || true
log "CHAIN_DONE"
