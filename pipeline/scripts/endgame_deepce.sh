#!/usr/bin/env bash
# 無人值守收官：等深度 CE 出爐 → 切兩版（截斷/鬆綁）→ 官方終檢 → upload 資料夾
# → 生成表單填法 README。全程冪等，log 在 runs/ladder/endgame.log。
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
PY=/home/intern/miniconda3/bin/python
TOPICS=/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv
RUN=runs/ladder/VFs-official119
POOL="$RUN/candidate_pool_top5000.trec"
RR="$RUN/deepce/candidate_pool_top5000.trec"
UP=submission_official/upload
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }

log "endgame 啟動，等待深度 CE（chain 的 R_FINISH_DONE）…"
until grep -q "R_FINISH_DONE" runs/ladder/chain.log 2>/dev/null; do sleep 300; done

if [ ! -s "$RR" ]; then
  log "ENDGAME_SKIPPED —— 深度 CE 無產出（chain 已用保底檔頂上），不出 deep 版本"
  exit 0
fi
log "深度 CE 產出確認（$(awk '{print $1}' "$RR" | sort -u | wc -l) 題），切兩版…"

mkdir -p "$UP/cfda-vfs-deep" "$UP/cfda-vfs-unc-deep"
$PY tools/apply_deep_cut.py "$POOL" "$RR" \
  --out "$UP/cfda-vfs-deep/r_output_trec_rag_2026.tsv" --tag cfda-vfs-deep 2>&1 | tail -1
$PY tools/apply_deep_cut.py "$POOL" "$RR" --max 5000 \
  --out "$UP/cfda-vfs-unc-deep/r_output_trec_rag_2026.tsv" --tag cfda-vfs-unc-deep 2>&1 | tail -1

FAIL=0
for d in cfda-vfs-deep cfda-vfs-unc-deep; do
  F="$UP/$d/r_output_trec_rag_2026.tsv"
  nq=$(awk '{print $1}' "$F" | sort -u | wc -l)
  [ "$nq" -eq 119 ] || { log "✗ $d 題數 $nq ≠ 119"; FAIL=1; }
  $PY tools/official_format_check.py "$F" /dev/null "$TOPICS" 2>/dev/null | tail -2
done
[ "$FAIL" -eq 0 ] || { log "ENDGAME_FAIL —— 檢查未過，勿上傳 deep 版本"; exit 1; }

$PY - <<'EOF'
from collections import Counter
import hashlib, io

def stats(p):
    c = Counter(l.split()[0] for l in open(p))
    ks = sorted(c.values())
    md5 = hashlib.md5(open(p, "rb").read()).hexdigest()
    return ks[0], ks[-1], ks[len(ks)//2], len(set(ks)), md5

rows = []
for tag, path, mx in [
    ("cfda-vfs-deep", "submission_official/upload/cfda-vfs-deep/r_output_trec_rag_2026.tsv", 1000),
    ("cfda-vfs-unc-deep", "submission_official/upload/cfda-vfs-unc-deep/r_output_trec_rag_2026.tsv", 5000),
]:
    kmin, kmax, kmed, kdist, md5 = stats(path)
    rows.append((tag, path, mx, kmin, kmax, kmed, kdist, md5))

desc = ("An automatic hybrid, iterative-agentic retrieval run over ClimbMix-400b using the Pyserini REST API. "
"It combines BM25 retrieval from the original narrative, Query2Doc expansions, Core Facet queries, and iterative "
"follow-up queries using weighted RRF. The leading candidates are reranked and fused using BM25, BGE-M3 dense "
"embeddings, and an ms-marco-MiniLM-L-6-v2 cross-encoder. In addition, the top-3000 candidates per topic were "
"re-scored with the same cross-encoder over FULL document texts fetched via the Pyserini API, and the deep scores "
"were fused with the original ranking (RRF 1:1). OpenAI GPT-5.6-sol was used for query generation and the "
"open-weight gpt-oss-120b for evidence assessment and follow-up generation. A development-set-selected relative "
"score threshold determined a variable k for each topic.")

with open("submission_official/DEEP_CE_README.md", "w") as f:
    f.write("# 深度 CE 兩版 —— 上傳指南（自動生成）\n\n")
    f.write("兩個 run 都用 Retrieval task 表單。除下列欄位外，其他選項照 cfda-vfs-unc 那次填（automatic / real run / agents Yes / Pyserini REST API / hybrid / iterative agentic / neural Yes / proprietary Yes / open-weight Yes）。\n\n")
    prio = {"cfda-vfs-deep": 3, "cfda-vfs-unc-deep": 2}
    for tag, path, mx, kmin, kmax, kmed, kdist, md5 in rows:
        f.write(f"## {tag}\n\n")
        f.write(f"- Submission file: `{path}`（MD5 `{md5}`）\n")
        f.write(f"- Runtag: `{tag}`\n")
        f.write(f"- Priority: {prio[tag]}\n")
        f.write(f"- k 選擇說明（表單 how you selected k 欄）：\n\n")
        f.write(f"> We used a variable-depth, topic-relative cutoff rather than a fixed k. For each topic, we retained the highest-ranked documents whose original fusion score was at least 20% of that topic's rank-1 score: k = clamp(|{{d : score(d) >= 0.20 x score(rank 1)}}|, 4, {mx}). The 0.20 threshold was selected before the official run by sweeping relative-score thresholds from 0.10 to 0.50 on the 22 development topics; no official test relevance judgments were used. This produced k values ranging from {kmin} to {kmax} in the submitted run, with a median of {kmed}. We did not pad any topic to a conventional fixed cutoff. The scores written in the final TREC file are monotonically decreasing rank-based values used only to preserve the selected ordering; k was determined from the original fusion scores.\n\n")
        f.write(f"- 描述欄（short description）：\n\n> {desc}\n\n")
print("README 已生成：submission_official/DEEP_CE_README.md")
for tag, path, mx, kmin, kmax, kmed, kdist, md5 in rows:
    print(f"{tag}: k {kmin}-{kmax} 中位 {kmed} 相異 {kdist} 種  MD5 {md5}")
EOF

log "ENDGAME_DONE —— deep 兩版可上傳，指南在 submission_official/DEEP_CE_README.md"
