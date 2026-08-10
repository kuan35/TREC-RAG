#!/usr/bin/env bash
# 收尾 V4d 的評分，然後跑 S1（尾段重選）。跳過 V4c —— 見下。
#
# 為什麼跳過 V4c：
#   V4d 的結果已經把因果講清楚了 —— 決定分數的是「證據廣度」不是字數。
#     V4d  12 篇證據 → 引用 10 篇 → V_strict 0.2174（跟只讀 12 篇的 V0 同水準）
#     V2   86 篇證據 → 引用 27 篇 → V_strict 0.4729
#   V4c 是「密集寫作 + 40 篇」，方向上只是往 V2 靠近，超過的機率低，
#   而它要花 2 小時 + 110 次 Sol。改把資源投在檢索端。
#
# 為什麼是 S1：
#   生成端已經連測三次都輸（V3/V4d/V5），V2 定案。剩下的空間在檢索，而且
#   R 任務是獨立計分的，不必管傳導效應。S1 攻的是管線最大的單點損失：
#     內部池 R@5000 ≈ 0.475  →  官方提交 R@1000 ≈ 0.30   掉 0.175
#   現在 rank 201–1000 只是 RRF 分數排序，沒有任何模型看過 1001–5000 那 4800 篇。
#
# ⚠️ S1 的成本沒量過：每題要用 CE 掃 4800 篇，22 題約 10 萬次評分，
#    而 sidecar 的 /rerank 有真序列化的鎖。可能比估的久很多。
#    卡太久就砍掉，不影響前面已經拿到的結果。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
[ -f .token_kuan ] && export PYSERINI_TOKENS="$(cat .token_kuan)"
stamp(){ date '+%m-%d %H:%M:%S'; }
banner(){ echo; echo "════════════════════════════════════════════"; echo "  $1   $(stamp)"; echo "════════════════════════════════════════════"; }

banner "補完 V4d 評分（可續跑，已評過的會跳過）"
bash scripts/eval_ladder.sh V4d 2>&1 | tail -10

banner "S1 開始"
bash scripts/run_ladder_par.sh S1 2 2>&1 | tee -a runs/ladder/S1.par.log
echo "── S1 完成 $(grep -l '"completed"' runs/ladder/S1/topics/*.status.json 2>/dev/null | wc -l)/22 ──"

banner "S1 尾段重選有沒有生效"
python3 - <<'PY'
import glob, json, statistics
f = glob.glob("runs/ladder/S1/topics/*.tail_reselect.json")
if not f:
    print("  ⚠️ 沒有 tail_reselect 紀錄 —— 旗標可能沒生效，數字要打折看")
else:
    d = [json.load(open(p)) for p in f]
    hk = [x for x in d if x.get("head_unchanged") is False]
    print(f"  生效 {len(d)}/22 題")
    print(f"  ⚠️ 前 200 名被動到的題：{len(hk)}（硬性條件：必須是 0）" if hk
          else "  ✅ 前 200 名逐題未變（硬性驗收通過）")
    for k in ("rescored", "filled", "new_in_top1000"):
        v = [x[k] for x in d if k in x]
        if v: print(f"  {k} 中位 {statistics.median(v):.0f}")
PY

banner "S1 評分"
bash scripts/eval_ladder.sh S1 2>&1 | tail -10

banner "檢索端對照（S1 的主戰場）"
python3 - <<'PY'
import json, os
def g(v):
    p = f"runs/ladder/{v}/metrics.json"
    return json.load(open(p))["arithmetic_mean_across_qrels"] if os.path.exists(p) else None
vs = [v for v in ("V2", "V4", "S1") if g(v)]
ks = ["ndcg_10", "ndcg_100", "recall_500", "recall_1000", "map"]
print(f'{"指標":<13}' + "".join(f"{v:>10}" for v in vs))
for k in ks:
    print(f"{k:<13}" + "".join(f"{g(v)[k]:>10.4f}" if k in g(v) else f'{"-":>10}' for v in vs))
print()
print("判讀：nDCG@10 應該幾乎不變（前 200 凍結）；R@1000 要明顯高於 V4 的 0.3005。")
print("      檢索的重跑雜訊是 R@1000 ±0.016，所以增益要 > 0.03 才算數。")
PY

banner "生成端配對比較"
python3 tools/paired_compare.py V2 S1 2>&1 | head -7
python3 tools/paired_compare.py V4 S1 2>&1 | head -7

banner "總表"
python3 eval/collect_table.py 2>&1 | head -12
banner "全部結束"
sleep 86400
