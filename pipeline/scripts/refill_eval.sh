#!/usr/bin/env bash
# 把所有版本沒判到的引用補齊，並修好被 --support 覆寫掉的 summary。
#
#   bash scripts/refill_eval.sh            # 補 tools/audit_eval.py 指出的全部版本
#   bash scripts/refill_eval.sh V0 V2      # 只補指定版本
#
# 為什麼會缺
# ----------
# 判引用要抓原文件，Pyserini 429 就把那一筆記成 label:"error"。
# `summarize_support()` 的分母只算 FS+PS+NS，所以未判的部分是被靜靜丟掉的 ——
# FS_rate 照樣印出漂亮數字。實測有一份 1315 個引用只判到 980 個，FS_rate 仍印 33.6%。
#
# 為什麼要一輪一輪跑
# ------------------
# evaluator 會 resume（只跳過 FS/PS/NS，error 會重判），但一輪不一定補得完 ——
# 補判當下若還有別的東西在打 Pyserini，會再撞一批 429。實測拆句版跑了三輪才滿：
# 1112 → 1189 → 1279 → 1315。所以這裡重複到「補不動為止」。
#
# ⚠️ 不要用 `pgrep -f "ragdoll_evaluate.*<版本>"` 等這支跑完 ——
#    那個 pattern 會比對到呼叫它的 shell 自己的指令列，變成永遠等自己，會死鎖。
#    要等就等這支腳本本身的 PID，或看它最後印出的稽核表。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

JUDGE="${JUDGE:-nchc:gpt-oss-120b}"
JTAG="$(echo "$JUDGE" | tr ':.' '--')"
MAX_PASS="${MAX_PASS:-4}"

judged() {  # 已經有定論的引用數（不含 error）
  python3 -c "
import json,sys
p=sys.argv[1]
try: print(sum(1 for l in open(p) if json.loads(l).get('label') in ('FS','PS','NS')))
except FileNotFoundError: print(0)" "eval/results/$1.$JTAG.support.jsonl"
}

VERSIONS=("$@")
if [ ${#VERSIONS[@]} -eq 0 ]; then
  mapfile -t VERSIONS < <(python3 - <<'PY'
import glob, json, os, collections
out = []
for p in sorted(glob.glob('eval/results/*.summary.json')):
    v = os.path.basename(p).split('.nchc')[0]
    sj = p.replace('.summary.json', '.support.jsonl')
    judged = sum(1 for l in open(sj) if json.loads(l).get('label') in ('FS','PS','NS')) if os.path.exists(sj) else 0
    ans = f'runs/ladder/{v}/rag_output_trec_rag_2026.jsonl'
    want = sum(len(x['citations']) for l in open(ans) for x in json.loads(l)['answer']) if os.path.exists(ans) else 0
    if (want and judged < want) or 'coverage' not in json.load(open(p)):
        out.append(v)
print('\n'.join(out))
PY
)
fi

echo "要補的版本：${VERSIONS[*]:-（無）}"
for V in "${VERSIONS[@]}"; do
  [ -n "$V" ] || continue
  for pass in $(seq 1 "$MAX_PASS"); do
    before=$(judged "$V")
    # 不帶旗標 = coverage + support + refs 全跑。coverage 逐題 resume、refs 離線算，
    # 都不花判官呼叫，順便把被覆寫掉的 summary 欄位補回來。
    bash scripts/eval_ladder.sh "$V" > /dev/null 2>&1
    after=$(judged "$V")
    echo "  $V 第 $pass 輪：$before → $after"
    [ "$after" -le "$before" ] && break
  done
done

echo
echo "=================== 補完稽核 ==================="
python3 tools/audit_eval.py
