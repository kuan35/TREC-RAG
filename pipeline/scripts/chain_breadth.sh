#!/usr/bin/env bash
# V2-n / V2-w / V2-d 三個廣度 A/B：雙軌平行跑 → 評分 → 對 V2 配對比較 → 總表。
#
#   PYSERINI_TOKENS="$TOK_A,$TOK_B" tmux new-session -d -s breadth 'bash scripts/chain_breadth.sh'
#
# 為什麼是這三個
# --------------
# 量出來決定 V_strict 的是**證據廣度**，不是字數也不是寫手：
#   V2  讀 86 篇 → 0.4729 ／ V4d 讀 12 篇寫 959 字 → 0.2174（跟寫 225 字的 V0 一樣）
# 這三版是唯三還沒被測過、而且直接推廣度的旋鈕：
#   V2-n  nugget_loop     對著主指標的定義做事（預測 nugget → 補沒涵蓋的）
#   V2-w  aspect_max 20   多開查詢（面向數是廣度的正上游）
#   V2-d  aspect_docs 6   同樣查詢挖更深
# V2-w 與 V2-d 是正交的對照組：一起跑才分得出 86 篇是被面向數卡住還是被每面向篇數卡住。
#
# 為什麼是「雙軌平行」而不是全部循序或全部平行
# --------------------------------------------
# Pyserini 限流**綁 token**（實測：同一瞬間 A 被擋、B 仍回 200；亂填 token 是 401）。
# 所以能平行幾軌，取決於有幾個 token，不是取決於機器：
#   一版 2 片 / 一個 token  → VF 實測 22 題 0 失敗，這是安全的負載
#   三版 6 片 / 一個 token  → 每 token 3 片，S1 那種負載實測 8 題掛 2 題
# 有兩個 token 就開兩軌，各自吃自己的 token，per-token 負載跟單獨跑完全一樣。
# 時間從「三版循序 6 小時」變成「兩軌 4 小時」。只給一個 token 就自動退回循序。
#
# ⚠️ 絕對不要用 `pgrep -f "<某支腳本名>"` 等前一個階段跑完再啟動這支。
#    tmux/bash -c 的指令列**本身就含那個字串**，pgrep 會比對到自己，變成永遠等自己。
#    這個坑一個晚上踩了三次，最後一次白等七個半小時（VF 03:42 就跑完，11:04 還在等）。
#    要串接就寫成一支循序腳本（像這支），或用完成度當條件，不要用 pgrep。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

hr() { echo; echo "════════════════════════════════════════════"; echo "  $*   $(date '+%m-%d %H:%M:%S')"; echo "════════════════════════════════════════════"; }

IFS=',' read -r -a TOK <<< "${PYSERINI_TOKENS:-}"
NTOK=${#TOK[@]}

# 軌道分配：token 夠就兩軌平行，不夠就全部塞一軌循序跑。
# V2-n 放第一軌的第一個 —— 它是三個裡最可能贏的，先有結果。
LANE0=(V2-n V2-d)
LANE1=(V2-w)
if [ "$NTOK" -lt 2 ]; then
  LANE0=(V2-n V2-w V2-d); LANE1=()
  echo "⚠️ 只有 $NTOK 個 Pyserini token，退回單軌循序（約 6 小時）。兩個 token 可縮到 4 小時。"
else
  echo "兩個 Pyserini token → 雙軌平行：[${LANE0[*]}] ／ [${LANE1[*]}]"
fi

run_lane() {  # $1=軌道編號  $2..=版本
  local lane=$1; shift
  for V in "$@"; do
    hr "軌道 $lane：$V 開跑"
    PYSERINI_TOKENS="${TOK[$lane]}" bash scripts/run_until_done.sh "$V" 2 5
    hr "軌道 $lane：$V 廣度檢查"
    python3 - "runs/ladder/$V" <<'PY'
import json, glob, statistics, sys
run = sys.argv[1]
n = [json.load(open(p))["documents_read_successful"]
     for p in glob.glob(f"{run}/topics/*.final_read_docs_trace.json")]
rows = [json.loads(l) for l in open(f"{run}/rag_output_trec_rag_2026.jsonl")]
refs = [len(r["references"]) for r in rows]
W = [sum(len(s["text"].split()) for s in r["answer"]) for r in rows]
print(f"  每題讀 {statistics.median(n):.0f} 篇（V2 是 86）｜引用 {statistics.median(refs):.0f} 篇（V2 是 27）"
      f"｜詞數 {statistics.median(W):.0f}（V2 是 994）")
print("  ⚠️ 讀取篇數沒上升就代表旗標沒推動廣度 —— 分數再看都是白看，先查原因")
PY
  done
}

run_lane 0 "${LANE0[@]}" &
P0=$!
if [ ${#LANE1[@]} -gt 0 ]; then run_lane 1 "${LANE1[@]}" & P1=$!; else P1=""; fi
wait "$P0"; [ -n "$P1" ] && wait "$P1"

# 評分不能平行 —— evaluator 的 resume 只在開檔時讀一次，兩個行程同時評會各自 append，
# 實測讓 VFs 的 support.jsonl 變成 1572 行 / 760 個引用。eval_ladder.sh 現在有鎖，但還是循序跑。
for V in V2-n V2-w V2-d; do
  hr "$V 評分"
  bash scripts/refill_eval.sh "$V"
  hr "$V vs V2 配對比較"
  python3 tools/paired_compare.py V2 "$V"
done

hr "三版總結"
python3 tools/audit_eval.py
echo
python3 eval/collect_table.py 2>/dev/null | head -16
