#!/usr/bin/env bash
# 最後收尾：等所有版本跑完 → 對勝出的基底套 A5 拆句 → 產出完整總表。
# ⚠️ 等待一律用「產物是否齊全」，**不准用 pgrep**（會比對到自己的指令列，白等過七個半小時）。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
J=nchc-gpt-oss-120b
scored(){ [ -f "eval/results/$1.$J.summary.json" ]; }

echo "════ 等所有版本評分完成 $(date '+%m-%d %H:%M') ════"
for i in $(seq 1 900); do          # 最多等 15 小時
  miss=""
  for v in V2k V2g V2s V2-ce V2-i V2-d2-split V2dsplit-lg; do scored "$v" || miss="$miss $v"; done
  [ -z "$miss" ] && break
  [ $((i % 20)) -eq 1 ] && echo "  還缺：$miss  $(date '+%H:%M')"
  sleep 60
done
echo "  等待結束，還缺的視為失敗，不影響總表"

# ── 對「還沒套過 A5」的最佳基底套拆句 ────────────────────────
echo "════ 挑最佳基底套 A5 拆句 $(date '+%m-%d %H:%M') ════"
BEST=$(python3 - <<'PY'
import json,os
best,bv=None,-1
for v in ['V2','V2-d','V2k','V2g','V2s','V2-ce','V2-i']:
    p=f'eval/results/{v}.nchc-gpt-oss-120b.summary.json'
    if not os.path.exists(p): continue
    s=json.load(open(p)).get('coverage',{}).get('strict_vital_score')
    # ⚠️ 必須跑滿 22 題才算數：V2-ce 只跑完 1 題就被評出 0.8125，
    # 那是單題分數不是版本分數，不擋掉會被選成「最佳基底」。
    import glob as _g
    done=len([1 for f in _g.glob(f'runs/ladder/{v}/topics/*.status.json') if 'completed' in open(f).read()])
    if done<22: continue
    if s and s>bv and not os.path.exists(f'runs/ladder/{v}-split/rag_output_trec_rag_2026.jsonl'):
        best,bv=v,s
print(best or "")
PY
)
if [ -n "$BEST" ]; then
  echo "  最佳基底：$BEST"
  PYSERINI_API_TOKEN="${PYSERINI_TOKENS%%,*}" python3 tools/split_citations.py \
    --run "runs/ladder/$BEST" --out "runs/ladder/$BEST-split" --mode rule || true
  bash scripts/refill_eval.sh "$BEST-split" || true
  python3 tools/paired_compare.py "$BEST" "$BEST-split" 2>/dev/null | head -6
else
  echo "  沒有需要套 A5 的版本"
fi

# ── 完整總表 ───────────────────────────────────────────────
echo
echo "════════════════════ 完整總表 $(date '+%m-%d %H:%M') ════════════════════"
python3 - <<'PY'
import json,os,glob,statistics,sys,math,collections
sys.argv=['x']; sys.path.insert(0,'tools')
try:
    import sweep_depth as S
    qrels=S.load_qrels(S.find_qrels())
except Exception:
    qrels=None

def rmetrics(run_dir):
    if not qrels: return None
    for name in ("submission_variable_k_max5000.trec","submission_variable_k.trec"):
        p=os.path.join(run_dir,name)
        if os.path.exists(p): break
    else: return None
    run=S.load_run(p); N=[]
    for rel in qrels.values():
        v=[]
        for q,docs in run.items():
            if q not in rel: continue
            gold={d for d,x in rel[q].items() if x>=2}
            if not gold: continue
            top=docs[:10]
            dcg=sum((1.0 if d in gold else 0)/math.log2(i+2) for i,d in enumerate(top))
            idcg=sum(1.0/math.log2(i+2) for i in range(min(len(gold),len(top))))
            v.append(dcg/idcg if idcg else 0)
        if v: N.append(statistics.mean(v))
    return statistics.mean(N) if N else None

rows=[]
for p in sorted(glob.glob('eval/results/*.nchc-gpt-oss-120b.summary.json')):
    v=os.path.basename(p).split('.')[0]
    try: s=json.load(open(p))
    except Exception: continue
    c,u=s.get('coverage',{}),s.get('support',{})
    if c.get('strict_vital_score') is None: continue
    rd=f'runs/ladder/{v}'
    n=len([1 for f in glob.glob(f'{rd}/topics/*.status.json') if 'completed' in open(f).read()])
    rows.append((v,n,c.get('strict_vital_score'),c.get('all_score'),
                 u.get('FS_rate'),u.get('PS_rate'),u.get('NS_rate'),
                 rmetrics(rd) if os.path.isdir(rd) else None))
rows.sort(key=lambda r:-(r[2] or 0))
print(f"{'版本':<16}{'題':>4}{'V_strict':>10}{'A':>8}{'FS':>8}{'PS':>8}{'NS':>7}{'nDCG@10':>10}")
print("-"*74)
for r in rows:
    nd=f"{r[7]:.4f}" if r[7] else "—"
    print(f"{r[0]:<16}{r[1]:>4}{r[2]:>10}{r[3]:>8}{str(r[4])+'%':>8}{str(r[5])+'%':>8}{str(r[6])+'%':>7}{nd:>10}")
print()
print("V_strict = 主要指標（vital nugget，只算完整支持）｜A = 全部 nugget，部分支持算 0.5")
print("同設定重跑的已知雜訊：V_strict 0.0244 —— 差距小於這個數字不能算贏")
PY
echo "════════════════════ 收尾完成 $(date '+%m-%d %H:%M') ════════════════════"
