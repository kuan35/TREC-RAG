import os
import sys

import pytrec_eval

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import QRELS_DIR, QRELS_FILES

MEASURES = {"ndcg_cut_10", "ndcg_cut_20", "ndcg_cut_100", "recall_100"}


def load_qrels(path):
    qrels = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            fields = line.split()
            if len(fields) != 4:
                continue
            qid, _, docid, rel = fields
            qrels.setdefault(qid, {})[docid] = int(rel)
    return qrels


def load_run(path):
    run = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            fields = line.split()
            if len(fields) != 6:
                continue
            qid, _, docid, _, score, _ = fields
            run.setdefault(qid, {})[docid] = float(score)
    return run


def evaluate_one(qrels_path, run):
    qrels = load_qrels(qrels_path)
    evaluator = pytrec_eval.RelevanceEvaluator(qrels, MEASURES)
    results = evaluator.evaluate(run)

    n = len(results)
    if n == 0:
        return {m: 0.0 for m in MEASURES}

    totals = {m: 0.0 for m in MEASURES}
    for qid_scores in results.values():
        for m in MEASURES:
            totals[m] += qid_scores[m]

    return {m: totals[m] / n for m in MEASURES}


def main():
    if len(sys.argv) < 2:
        print("usage: python src/evaluate.py <run_file>")
        sys.exit(1)

    run = load_run(sys.argv[1])

    for filename in QRELS_FILES:
        path = os.path.join(QRELS_DIR, filename)
        scores = evaluate_one(path, run)
        print(f"\n{filename}")
        for measure in sorted(MEASURES):
            print(f"  {measure}: {scores[measure]:.4f}")


if __name__ == "__main__":
    main()
