#!/usr/bin/env bash
# R 收尾（RAG 已在跑，本腳本完全不碰它）：
#   重建 119 題完整池 → 重做保底檔 → 抓全文(token B) → 深度 CE → 主檔 → 驗證
# 前情：單題救援跑的 assemble 用單題清單覆蓋了池檔（只剩 1 題）——
# per-topic runfile 全完好，池只是彙整產物，重建即可。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
PY=/home/intern/miniconda3/bin/python
TOPICS=/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv
QRELS=/tmp2/intern/kuan/TREC-RAG/data/qrels
RUN=runs/ladder/VFs-official119
POOL="$RUN/candidate_pool_top5000.trec"
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }

# ── 1. 重建完整池：全題清單＋resume（119 題全 completed → 全 skip，只重做 assemble）──
log "重建 119 題池…"
FACET_SPAN_AUTOFIX=1 R_ONLY=1 POOL_QUALITY_GATE=1 RESUME=1 \
TOPICS_PATH="$TOPICS" QRELS_DIR="$QRELS" OUTPUT_DIR="$RUN" RUN_ID=VFs-official119 \
LLM_QUERY_MODEL=openai:gpt-5.6-sol LLM_WRITER_MODEL=openai:gpt-5.6-sol \
bash scripts/run_ladder.sh VFs > runs/ladder/assemble119.log 2>&1
nq=$(awk '{print $1}' "$POOL" | sort -u | wc -l)
nl=$(wc -l < "$POOL")
log "池重建：$nq 題 $nl 列"
[ "$nq" -eq 119 ] || { log "✗ 池題數 $nq ≠ 119 —— 停"; exit 1; }

# ── 2. 重做保底切點檔 ──
mkdir -p submission_official
$PY tools/apply_deep_cut.py "$POOL" "$POOL" \
  --out submission_official/r_output_cut_only.tsv --tag cfda-vfs-cut 2>&1 | tail -1
nq2=$(awk '{print $1}' submission_official/r_output_cut_only.tsv | sort -u | wc -l)
log "保底檔重建：$nq2 題"
[ "$nq2" -eq 119 ] || { log "✗ 保底檔題數 $nq2 ≠ 119 —— 停"; exit 1; }
log "★ R 保底檔可交"

# ── 3. 抓全文：只用 token B（A 完全讓給 RAG —— 15:17 實測 warm 在 A 上會把
#    RAG 打成連環 429）。B 忙就每 10 分鐘再試，直到抓完為止。──
set -a; source .env.local; set +a
BASE="${PYSERINI_BASE_URL:-http://api.castorini.uwaterloo.ca}"
while true; do
  # RAG 收工後 token A 就自由了 —— 用 A 全速抓，不再看 B 臉色
  if grep -q "DONE_RAG" runs/ladder/W5c-official119.tmux.log 2>/dev/null; then
    log "RAG 已收工 —— 改用 token A 全速抓（conc 6）"
    npx tsx tools/warm_pool_depth.ts "$RUN" --depth 3000 --conc 6 >> runs/ladder/warm119.log 2>&1 && break
    log "A-warm 中斷 —— 5 分鐘後續抓"
    sleep 300; continue
  fi
  # 候選 token 依序試：C（同學 8/8 晚提供、健檢 2/2 過）優先，B（時好時壞）備援
  GOT=""
  for TF in .token_c .token_kuan; do
    [ -f "$TF" ] || continue
    TOK="$(cat "$TF")"
    code=$(curl -s -m 15 -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $TOK" \
      "$BASE/v1/climbmix-400b/search?query=hb&hits=1" || echo 000)
    [ "$code" = "200" ] && { GOT="$TOK"; log "token $TF 可用 —— 抓全文（conc 6）"; break; }
    log "token $TF 忙（$code）"
  done
  if [ -n "$GOT" ]; then
    PYSERINI_API_TOKEN="$GOT" npx tsx tools/warm_pool_depth.ts "$RUN" --depth 3000 --conc 6 >> runs/ladder/warm119.log 2>&1 && break
    log "warm 中斷 —— 10 分鐘後續抓"
  fi
  sleep 600
done
log "抓全文完成"

# ── 4. 深度 CE（指定 dev 驗證過的變體，不碰 qrels）──
log "深度 CE 重排…"
$PY tools/deep_ce_rerank.py "$RUN" --depth 3000 --variant "RRF 1:1" --out "$RUN/deepce" >> runs/ladder/deepce119.log 2>&1
RR="$RUN/deepce/candidate_pool_top5000.trec"
if [ -s "$RR" ]; then
  $PY tools/apply_deep_cut.py "$POOL" "$RR" \
    --out submission_official/r_output_trec_rag_2026.tsv --tag cfda-vfs-deep 2>&1 | tail -1
  log "★ R 主檔完成（深度 CE 版）"
else
  log "⚠️ 深度 CE 無產出 —— 保底檔頂上"
  cp submission_official/r_output_cut_only.tsv submission_official/r_output_trec_rag_2026.tsv
fi
$PY tools/official_format_check.py submission_official/r_output_trec_rag_2026.tsv /dev/null "$TOPICS" 2>/dev/null | head -3 || true
log "R_FINISH_DONE"
