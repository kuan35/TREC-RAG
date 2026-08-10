#!/usr/bin/env bash
# 接在 V2-v / V2-r2 之後的後續佇列：跑 V2-ce → 對贏家套 A5 → 評分 → 總表。
#
#   tmux new-session -d -s queue 'PYSERINI_TOKENS=... bash scripts/queue_next.sh'
#
# ⚠️ 等前一階段用「產物是否齊全」判斷，**不准用 pgrep**。
#    `pgrep -f "<腳本名>"` 會比對到呼叫它的 shell 自己的指令列，變成永遠等自己。
#    這個坑一個晚上踩了三次，最後一次白等七個半小時。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

JTAG="nchc-gpt-oss-120b"
hr(){ echo; echo "════════════════════════════════════"; echo "  $*  $(date '+%m-%d %H:%M')"; echo "════════════════════════════════════"; }

done_topics(){ grep -l completed "runs/ladder/$1"/topics/*.status.json 2>/dev/null | wc -l; }
scored(){ [ -f "eval/results/$1.$JTAG.summary.json" ]; }

# ── 等 V2-v / V2-r2 跑完並評完 ───────────────────────────────
hr "等 V2-v / V2-r2"
for i in $(seq 1 360); do            # 最多等 6 小時
  a=$(done_topics V2-v); b=$(done_topics V2-r2)
  if [ "$a" -ge 22 ] && [ "$b" -ge 22 ] && scored V2-v && scored V2-r2; then break; fi
  [ $((i % 10)) -eq 1 ] && echo "  V2-v $a/22$(scored V2-v && echo ' 已評')　V2-r2 $b/22$(scored V2-r2 && echo ' 已評')"
  sleep 60
done

hr "A4 三種模式對照"
python3 - <<'PY'
import json, os
print(f"{'版本':<10}{'模式':<14}{'V_strict':>9}{'A':>8}{'FS':>7}{'NS':>7}")
for v, m in [('V2','（無驗證）'),('V3','weaken'),('V2-v','drop'),('V2-r2','reattribute')]:
    p=f'eval/results/{v}.nchc-gpt-oss-120b.summary.json'
    if not os.path.exists(p): print(f"{v:<10}{m:<14}（未完成）"); continue
    s=json.load(open(p)); c,u=s.get('coverage',{}),s.get('support',{})
    print(f"{v:<10}{m:<14}{c.get('strict_vital_score',0):>9}{c.get('all_score',0):>8}"
          f"{u.get('FS_rate',0):>6}%{u.get('NS_rate',0):>6}%")
PY
python3 tools/paired_compare.py V2 V2-v 2>/dev/null | head -6
python3 tools/paired_compare.py V2 V2-r2 2>/dev/null | head -6

# ── V2-ce：每個面向的證據先用 CrossEncoder 重排 ───────────────
hr "V2-ce 開跑（CFDA 2025 的 per-sub-query CE 選證據）"
bash scripts/run_until_done.sh V2-ce 2 5

hr "V2-ce 廣度檢查"
python3 - <<'PY'
import json, glob, statistics
run="runs/ladder/V2-ce"
n=[json.load(open(p))["documents_read_successful"] for p in glob.glob(f"{run}/topics/*.final_read_docs_trace.json")]
rows=[json.loads(l) for l in open(f"{run}/rag_output_trec_rag_2026.jsonl")]
print(f"  每題讀 {statistics.median(n):.0f} 篇（V2 是 86）｜引用 {statistics.median([len(r['references']) for r in rows]):.0f} 篇（V2 是 27）"
      f"｜詞數 {statistics.median([sum(len(s['text'].split()) for s in r['answer']) for r in rows]):.0f}")
print("  CE 有效的話：讀的篇數會上升（要先抓 20 篇餵 CE），但**引用比例**該上升 —— 讀進來的更常被用上")
PY

hr "V2-ce 評分"
bash scripts/refill_eval.sh V2-ce
python3 tools/paired_compare.py V2 V2-ce 2>/dev/null | head -6

# ── V2-i：第二層引用（CFDA 2025 的 answer integration）──────────
hr "V2-i 開跑（第二層引用：整合各面向子答案，每句標記取自哪些面向）"
bash scripts/run_until_done.sh V2-i 2 5
echo "  整合縮水而退回的題數：$(grep -c 'integration 縮水' runs/ladder/V2-i/.shards/shard_*.log 2>/dev/null | paste -sd+ | bc 2>/dev/null || echo '?')"
hr "V2-i 評分"
bash scripts/refill_eval.sh V2-i
python3 tools/paired_compare.py V2 V2-i 2>/dev/null | head -6

# ── 對表現最好的基底套 A5 後處理 ───────────────────────────────
hr "挑出最佳基底，套 A5（拆句 + 跨全池重新歸屬）"
BEST=$(python3 - <<'PY'
import json, os
best, bv = None, -1
for v in ['V2','V2-d','V2-v','V2-r2','V2-ce','V2-i']:
    p=f'eval/results/{v}.nchc-gpt-oss-120b.summary.json'
    if not os.path.exists(p): continue
    s=json.load(open(p)).get('coverage',{}).get('strict_vital_score')
    # 已經套過 A5 的不重複套
    if s and s>bv and not os.path.exists(f'runs/ladder/{v}-split/rag_output_trec_rag_2026.jsonl'):
        best, bv = v, s
print(best or "")
PY
)
if [ -n "$BEST" ]; then
  echo "  最佳基底：$BEST"
  python3 tools/split_citations.py --run "runs/ladder/$BEST" --out "runs/ladder/$BEST-split" --mode rule --reattribute
  bash scripts/refill_eval.sh "$BEST-split"
  python3 tools/paired_compare.py "$BEST" "$BEST-split" 2>/dev/null | head -6
else
  echo "  沒有需要套 A5 的版本"
fi

hr "定案總表"
python3 tools/audit_eval.py
echo
python3 eval/collect_table.py 2>/dev/null | head -26
