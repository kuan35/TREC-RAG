#!/usr/bin/env bash
# 哨兵（掛 tmux `sentinel`，不依賴 Claude session）：
# 每 3 分鐘檢查編排器活著沒 —— chain / chainrag 的 tmux session 消失就自動重啟它們。
# 兩支 chain 腳本都是冪等的（靠 DONE 標記與檔案存在判斷進度），重啟不會重做已完成的事。
# 這是對「編排器本身死掉」的結構性保險 —— 即使監控者（Claude）也死了，它仍在。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> runs/ladder/sentinel.log; }
log "哨兵啟動"
while true; do
  # 全部完備（FINALIZE_DONE）就功成身退
  grep -q "FINALIZE_DONE" runs/ladder/chainrag.log 2>/dev/null && { log "FINALIZE_DONE —— 哨兵退役"; exit 0; }

  if ! tmux has-session -t chain 2>/dev/null; then
    # R 主檔還沒出就不該死
    if [ ! -s submission_official/r_output_trec_rag_2026.tsv ]; then
      log "chain 消失 —— 自動重啟（收尾版，不碰 RAG）"
      TMUX= tmux new-session -d -s chain -c "$ROOT" \
        "bash scripts/chain_finish_r.sh 2>&1 | tee -a runs/ladder/chain.log; sleep infinity"
    fi
  fi
  if ! tmux has-session -t chainrag 2>/dev/null; then
    log "chainrag 消失 —— 自動重啟"
    TMUX= tmux new-session -d -s chainrag -c "$ROOT" \
      "bash scripts/chain_after_rag.sh 2>&1 | tee -a runs/ladder/chainrag.log; sleep infinity"
  fi
  sleep 180
done
