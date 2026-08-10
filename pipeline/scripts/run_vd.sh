#!/usr/bin/env bash
# VD：密集寫作 × Sol × 讀 60 篇 × 我們的 5000 深池子。
# ⚠️ 四個旗標必須一起放大 —— kuan 的 W5d24 只開 --max-documents-read，實際讀取量沒變。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# run_dev22.sh 的 topics 路徑是寫死的共用目錄（本機沒有），走 run_until_done → run_ladder_par
# → run_ladder.sh 這條，它會自動搜尋 topics，而且吃同樣這四個環境變數。
export INITIAL_DOCS=12 DOCS_PER_ITER=10 MAX_ITERS=6 MAX_DOCS=60 DENSE_DOCS=60
echo "════ VD 開跑 $(date '+%m-%d %H:%M') ════"
echo "  讀取天花板 12+10×6=72 篇，上限 60｜寫手看 60 篇｜全程 Sol"
bash scripts/run_until_done.sh VD 2 5
echo "════ 側寫檢查（旗標有沒有生效）$(date '+%H:%M') ════"
python3 - <<'PY'
import json,glob,statistics,os
d='runs/ladder/VD'
n=[]
for p in glob.glob(f'{d}/topics/*.iteration_trace.jsonl')+[f'{d}/iteration_trace.jsonl']:
    if not os.path.exists(p): continue
    for l in open(p):
        r=json.loads(l)
        if 'read_docs' in r: n.append(len(r['read_docs']) if isinstance(r['read_docs'],list) else r['read_docs'])
if n: print(f"  實際讀取篇數 中位 {statistics.median(n):.0f}（{min(n)}–{max(n)}）　※ 對照 W5deep 60、我們 V2 是 86")
else: print("  ⚠️ 找不到 iteration_trace，改看 final_read_docs_trace")
s=[];w=[]
p=f'{d}/rag_output_trec_rag_2026.jsonl'
if os.path.exists(p):
    for l in open(p):
        a=json.loads(l)['answer']; s.append(len(a)); w.append(sum(len(x['text'].split()) for x in a))
    print(f"  每題句數 中位 {statistics.median(s):.0f}　每題詞數 中位 {statistics.median(w):.0f}")
    bad=sum(1 for x in w if x<200)
    print(f"  ⚠️ 詞數<200 的題數 {bad}/{len(w)}" + ("　← W5deep2 就是這樣崩的，輸出被截斷" if bad>3 else "　（正常）"))
PY
bash scripts/refill_eval.sh VD
python3 tools/paired_compare.py V2-d2 VD 2>/dev/null | head -6
python3 - <<'PY'
import json,os
p='eval/results/VD.nchc-gpt-oss-120b.summary.json'
if os.path.exists(p):
    s=json.load(open(p)); c=s['coverage']; u=s.get('support',{})
    v,f=c['strict_vital_score'],u.get('FS_rate') or 0
    print(f"\nVD: V_strict={v}  A={c.get('all_score')}  FS={f}%  NS={u.get('NS_rate')}%")
    print("驗收：" + ("✅ 通過（V≥0.45 且 FS≥85%）—— 第一個兩邊都好的版本" if v>=0.45 and f>=85
          else f"❌ 未通過（要 V≥0.45 且 FS≥85%，實得 {v} / {f}%）"))
PY
