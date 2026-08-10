#!/usr/bin/env bash
# 重跑一次 V2-d 的設定（→ V2-d2），套 A5 拆句，確認 V2d-split 的 0.4967 不是運氣。
#
# 為什麼要做：V2d-split 0.4967 領先第二名 V2split3 0.4867 只有 0.0100，
# 而**同設定重跑的已知雜訊是 0.0244** —— 領先幅度比雜訊小，
# 所以「V2d-split 是最好的」這個結論目前站不住。
#
# 判讀：V2-d2-split 落在 0.47-0.52 → 0.4967 可信，維持提交決策
#       明顯低於 0.47                → 0.4967 有運氣成分，要重新挑提交版
#
# ⚠️ 等待用「產物是否齊全」，不准用 pgrep（會比對到自己的指令列）。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

for i in $(seq 1 600); do
  ii=$(grep -l completed runs/ladder/V2-i/topics/*.status.json 2>/dev/null | wc -l)
  [ "$ii" -ge 22 ] && break
  [ $((i % 15)) -eq 1 ] && echo "  等 V2-i：$ii/22  $(date '+%H:%M')"
  sleep 60
done

echo "════ 開跑 V2-d2（V2-d 設定重跑，驗證用）$(date '+%m-%d %H:%M') ════"
cp versions/V2-d.ts versions/V2-d2.ts
sed -i 's/V2d-v2-deeper-per-aspect/V2d2-rerun-verification/' versions/V2-d2.ts
bash scripts/run_until_done.sh V2-d2 2 5
PYSERINI_API_TOKEN="${PYSERINI_TOKENS%%,*}" python3 tools/split_citations.py \
  --run runs/ladder/V2-d2 --out runs/ladder/V2-d2-split --mode rule
bash scripts/refill_eval.sh V2-d2 V2-d2-split

echo "════ 判讀 $(date '+%m-%d %H:%M') ════"
python3 - <<'PY'
import json,os
print(f"{'版本':<14}{'V_strict':>10}  說明")
for v,n in [('V2-d','原始（未拆句）'),('V2-d2','重跑（未拆句）'),
            ('V2d-split','原始 + A5 拆句 ← 目前的提交候選'),('V2-d2-split','重跑 + A5 拆句')]:
    p=f'eval/results/{v}.nchc-gpt-oss-120b.summary.json'
    if not os.path.exists(p): print(f"{v:<14}{'（未完成）':>10}"); continue
    s=json.load(open(p)).get('coverage',{}).get('strict_vital_score')
    print(f"{v:<14}{s:>10}  {n}")
a=json.load(open('eval/results/V2d-split.nchc-gpt-oss-120b.summary.json'))['coverage']['strict_vital_score']
p2='eval/results/V2-d2-split.nchc-gpt-oss-120b.summary.json'
if os.path.exists(p2):
    b=json.load(open(p2))['coverage']['strict_vital_score']
    d=abs(a-b)
    print(f"\n兩次同設定的差距 {d:.4f}（已知重跑雜訊 0.0244）")
    print("→ " + ("✅ 在雜訊範圍內，0.4967 可信" if d<=0.0244 else "⚠️ 超出雜訊，0.4967 有運氣成分，要重新挑提交版"))
PY

# ── V2-ce 重跑（修好 REFERENCE_NOT_READ 之後）─────────────────
# 第一次跑 21/22 題掛在 REFERENCE_NOT_READ：CE 重排預抓的文件只寫進 docidText、
# 沒登記到 shared，模型引用了它們，驗證器判定「沒讀過這篇」整題作廢。已修。
echo "════ V2-ce 重跑（修好引用登記）$(date '+%m-%d %H:%M') ════"
bash scripts/run_until_done.sh V2-ce 2 5
bash scripts/refill_eval.sh V2-ce
python3 tools/paired_compare.py V2 V2-ce 2>/dev/null | head -6
