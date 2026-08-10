#!/usr/bin/env bash
# 量生成端的重跑雜訊：同一個 V2 設定再跑一次，跟凍結的原版比。
#
# 為什麼需要：檢索端我們有雜訊尺（R@1000 ±0.016，用 V4-ronly 裡 facet 失敗的 11 題量的），
# 生成端沒有。而 V4 vs V3 的 +0.031、V5 的 −0.010 都落在「可能是雜訊」的區間 ——
# 沒有這把尺，之後每個版本的結論都只能說「看起來有差」。
#
# V2 全部走免費的 gpt-oss-120b，不花 Sol 額度。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
[ -f .token_kuan ] && export PYSERINI_TOKENS="$(cat .token_kuan)"

echo "════ V2 重跑開始 $(date '+%m-%d %H:%M:%S') ════"
RUN_ID=V2r OUTPUT_DIR="$ROOT/runs/ladder/V2r" bash scripts/run_ladder_par.sh V2 2 2>&1 | tee -a runs/ladder/V2r.par.log
echo "── 完成 $(grep -l '"completed"' runs/ladder/V2r/topics/*.status.json 2>/dev/null | wc -l)/22 ──"

echo "════ 評分 $(date '+%m-%d %H:%M:%S') ════"
bash scripts/eval_ladder.sh V2r 2>&1 | tail -12

echo "════ 生成端雜訊尺 $(date '+%m-%d %H:%M:%S') ════"
python3 - <<'PY'
import re, statistics, json, os
def load(p):
    t = open(p).read()
    return {m.group(1): (float(m.group(2)), float(m.group(3)))
            for m in re.finditer(r'\[coverage\] \[(\w+)\] V_strict=([0-9.]+) A=([0-9.]+)', t)}
a = load('runs/ladder/V2.eval.log'); b = load('runs/ladder/V2r.eval.log')
ks = sorted(set(a) & set(b))
if not ks:
    print("讀不到可比對的題目"); raise SystemExit
dv = [b[k][0] - a[k][0] for k in ks]
da = [b[k][1] - a[k][1] for k in ks]
print(f"同設定重跑 {len(ks)} 題")
print(f"  V_strict  原版 {statistics.mean(a[k][0] for k in ks):.4f}  重跑 {statistics.mean(b[k][0] for k in ks):.4f}"
      f"   差 {statistics.mean(dv):+.4f}")
print(f"  A         原版 {statistics.mean(a[k][1] for k in ks):.4f}  重跑 {statistics.mean(b[k][1] for k in ks):.4f}"
      f"   差 {statistics.mean(da):+.4f}")
print()
print(f"  逐題 V_strict 差：標準差 {statistics.pstdev(dv):.4f}｜最大絕對差 {max(abs(x) for x in dv):.4f}")
print(f"  22 題平均的標準誤 ≈ {statistics.pstdev(dv)/len(ks)**0.5:.4f}")
print()
se = statistics.pstdev(dv) / len(ks) ** 0.5
print("  → 判讀規則：兩版的 22 題平均差距小於 %.4f（約 2 個標準誤）就是雜訊，不要當成效果。" % (2*se))
print()
for label, d in [("V4 vs V3", 0.4031-0.3719), ("V5 vs V4", 0.3928-0.4031), ("V2 vs V4", 0.4729-0.4031)]:
    print(f"    {label:<10} {d:+.4f}   {'✅ 超過雜訊' if abs(d) > 2*se else '⚠️ 落在雜訊內'}")
PY
echo "════ 結束 $(date '+%m-%d %H:%M:%S') ════"
sleep 86400
