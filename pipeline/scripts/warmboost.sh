#!/usr/bin/env bash
# token B 升級哨：B 連續兩次健康就把抓全文從 A 慢速遷到 B conc6（快取增量，遷移零損失）
set -uo pipefail
cd /tmp2/intern/wei/team-copies/integrated-pipeline
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> runs/ladder/warmboost.log; }
set -a; source .env.local; set +a
BASE="${PYSERINI_BASE_URL:-http://api.castorini.uwaterloo.ca}"
TOKB="$(cat .token_kuan)"
ok=0
log "升級哨啟動"
while true; do
  # 深度 CE 已開始（抓全文結束）就退役
  grep -q "深度 CE 重排…" runs/ladder/chain.log && { log "抓全文已結束 —— 退役"; exit 0; }
  code=$(curl -s -m 15 -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $TOKB" \
    "$BASE/v1/climbmix-400b/search?query=hb&hits=1" || echo 000)
  if [ "$code" = "200" ]; then ok=$((ok+1)); else ok=0; fi
  if [ "$ok" -ge 2 ]; then
    log "token B 連續健康 —— B 上並行加開第二個 warm（不殺 A 的，warm 會跳過已快取檔，
    #  兩者透過快取自然分工；A 的那個因為越來越多檔已被 B 抓好而自然加速收尾）"
    PYSERINI_API_TOKEN="$TOKB" nohup npx tsx tools/warm_pool_depth.ts runs/ladder/VFs-official119 --depth 3000 --conc 6 >> runs/ladder/warm119b.log 2>&1 &
    log "B-warm 已啟動（pid $!）"
    exit 0
  fi
  sleep 600
done
