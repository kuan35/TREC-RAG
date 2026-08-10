#!/usr/bin/env bash
# V2k 跑完 → V2g（強制覆蓋閘）→ V2s（單一來源生成）。
# ⚠️ 等待條件用「產物是否齊全」，**不准用 pgrep**：pgrep -f "<腳本名>" 會比對到
#    呼叫它的 shell 自己的指令列，變成永遠等自己。這個坑一晚踩了三次。
# ⚠️ 也不要在這支腳本執行中編輯它 —— bash 邊讀邊執行，改檔會讓它跑到亂碼。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

for i in $(seq 1 480); do
  n=$(grep -l completed runs/ladder/V2k/topics/*.status.json 2>/dev/null | wc -l)
  [ "$n" -ge 22 ] && break
  [ $((i % 10)) -eq 1 ] && echo "  等 V2k：$n/22  $(date '+%H:%M')"
  sleep 60
done

echo "════ V2k 完成 → V2g（強制覆蓋閘）$(date '+%m-%d %H:%M') ════"
bash scripts/run_until_done.sh V2g 2 5
bash scripts/refill_eval.sh V2g
python3 tools/paired_compare.py V2 V2g

echo "════ V2g 完成 → V2s（單一來源生成）$(date '+%m-%d %H:%M') ════"
bash scripts/run_until_done.sh V2s 2 5
bash scripts/refill_eval.sh V2s
python3 tools/paired_compare.py V2 V2s
python3 tools/paired_compare.py V2d-split V2s

echo "════ 三版總表 $(date '+%m-%d %H:%M') ════"
python3 - <<'PY'
import json,os
print(f"{'版本':<12}{'V_strict':>10}{'A':>8}{'FS':>8}{'NS':>7}")
for v in ['V2','V2d-split','V2k','V2g','V2s']:
    p=f'eval/results/{v}.nchc-gpt-oss-120b.summary.json'
    if not os.path.exists(p): print(f"{v:<12}（未完成）"); continue
    s=json.load(open(p)); c=s.get('coverage',{}); u=s.get('support',{})
    print(f"{v:<12}{c.get('strict_vital_score'):>10}{c.get('all_score'):>8}{str(u.get('FS_rate'))+'%':>8}{str(u.get('NS_rate'))+'%':>7}")
PY
