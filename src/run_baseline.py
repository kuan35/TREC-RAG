import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import HITS, RAW_CACHE_DIR, RUN_ID, RUN_OUTPUT_PATH, TOPICS_PATH
from src.common import format_run_line, load_token, load_topics, write_run_file
from src.retriever import AuthError, RetrieverError, search_climbmix


def cache_path(qid):
    return os.path.join(RAW_CACHE_DIR, f"{qid}.json")


def get_candidates(qid, query_text, token):
    path = cache_path(qid)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    candidates = search_climbmix(query_text, HITS, token)

    os.makedirs(RAW_CACHE_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(candidates, f)

    return candidates


def main():
    token = load_token()
    topics = load_topics(TOPICS_PATH)

    if not topics:
        print("No topics loaded, aborting.")
        return

    smoke_qid, smoke_text = topics[0]
    print(f"Smoke test on topic {smoke_qid}...")
    try:
        candidates = get_candidates(smoke_qid, smoke_text, token)
        print(f"Smoke test OK: got {len(candidates)} candidates for topic {smoke_qid}.")
    except AuthError as e:
        print(f"Smoke test failed with auth error: {e}")
        print("Check PYSERINI_API_TOKEN in .env.local before continuing.")
        return
    except RetrieverError as e:
        print(f"Smoke test failed: {e}")
        return

    all_lines = []
    failed_qids = []

    for qid, text in topics:
        try:
            candidates = get_candidates(qid, text, token)
        except AuthError as e:
            print(f"Aborting: auth error on topic {qid}: {e}")
            return
        except RetrieverError as e:
            print(f"Topic {qid} failed: {e}")
            failed_qids.append(qid)
            continue

        for c in candidates:
            all_lines.append(
                format_run_line(qid, c["docid"], c["rank"], c["score"], RUN_ID)
            )

    os.makedirs(os.path.dirname(RUN_OUTPUT_PATH), exist_ok=True)
    write_run_file(RUN_OUTPUT_PATH, all_lines)

    print(f"Wrote {len(all_lines)} lines to {RUN_OUTPUT_PATH}")
    print(f"Topics succeeded: {len(topics) - len(failed_qids)} / {len(topics)}")
    if failed_qids:
        print(f"Topics failed: {failed_qids}")


if __name__ == "__main__":
    main()
