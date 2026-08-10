"""Collect every rung's retrieval + answer metrics into one JSON for the deck
and the report. Retrieval is local/free (pytrec_eval, rel>=1, 3 LLM qrels
averaged); answer metrics come from whichever judge summaries exist."""
import json
import os
import sys

sys.path.insert(0, "/tmp2/intern/kuan/TREC-RAG")
os.chdir("/tmp2/intern/kuan/TREC-RAG")

from src.evaluate import evaluate_one, load_run
from config import QRELS_DIR, QRELS_FILES

BASE = "/tmp2/intern/kuan/team-stack-w4"
RUNGS = [
    ("R0", "R0-base"), ("R1", "R1-rerank"), ("R2", "R2-passages"),
    ("R3", "R3-checklist"), ("R4", "R4-verify"), ("R4b", "R4b-weaken"),
    ("R5", "R5-terra"), ("R5b", "R5b-terra-weaken"),
]
KEYS = ["ndcg_cut_10", "ndcg_cut_20", "ndcg_cut_100", "recall_100", "recall_1000"]

out = {}
for tag, rung in RUNGS:
    d = f"{BASE}/runs/ladder/{rung}"
    if not os.path.exists(f"{d}/candidate_pool_top1000.trec"):
        continue
    row = {}
    run = load_run(f"{d}/candidate_pool_top1000.trec")
    per_track = [evaluate_one(os.path.join(QRELS_DIR, f), run) for f in QRELS_FILES]
    for k in KEYS:
        row[k] = round(sum(s[k] for s in per_track) / len(per_track), 4)
        row[k + "_tracks"] = [round(s[k], 4) for s in per_track]
    for judge, suffix in (("oss", "nchc-gpt-oss-120b"), ("j55", "codex-gpt-5-5")):
        p = f"{BASE}/runs/eval/{rung}.{suffix}.summary.json"
        if os.path.exists(p):
            s = json.load(open(p))
            c, sup = s["coverage"], s["support"]
            row[judge] = {
                "vstrict": round(c["strict_vital_score"], 3),
                "a": round(c["all_score"], 3),
                "fs": sup["FS_rate"], "ps": sup["PS_rate"], "ns": sup["NS_rate"],
            }
    vt_dir = f"{d}/topics"
    traces = [json.load(open(f"{vt_dir}/{f}")) for f in os.listdir(vt_dir)
              if f.endswith(".verify_trace.json")] if os.path.exists(vt_dir) else []
    adopted = [t for t in traces if t.get("adopted")]
    if adopted:
        row["verify"] = {
            "topics": len(adopted),
            "sent_before": sum(t.get("sentences_before", 0) for t in adopted),
            "sent_after": sum(t.get("sentences_after", 0) for t in adopted),
            "rewritten": sum(t.get("rewritten", 0) for t in adopted),
            "dropped": sum(t.get("dropped", 0) for t in adopted),
        }
    out[tag] = row

path = f"{BASE}/runs/eval/all_metrics.json"
json.dump(out, open(path, "w"), indent=2)
print(f"{'rung':5s} {'nDCG@10':>8s} {'@20':>7s} {'@100':>7s} {'R@1000':>7s} | "
      f"{'oss V_str':>9s} {'A':>6s} {'FS%':>6s} | {'5.5 V_str':>9s} {'A':>6s} {'FS%':>6s}")
for tag, row in out.items():
    line = (f"{tag:5s} {row['ndcg_cut_10']:8.4f} {row['ndcg_cut_20']:7.4f} "
            f"{row['ndcg_cut_100']:7.4f} {row['recall_1000']:7.4f} | ")
    for j in ("oss", "j55"):
        if j in row:
            line += f"{row[j]['vstrict']:9.3f} {row[j]['a']:6.3f} {row[j]['fs']:6.1f} | "
        else:
            line += f"{'-':>9s} {'-':>6s} {'-':>6s} | "
    print(line)
print("saved", path)
