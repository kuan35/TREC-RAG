import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    RAG_RUN_DESC,
    RAG_RUN_ID,
    RAG_OUTPUT_PATH,
    RAW_CACHE_DIR,
    TOPICS_PATH,
)
from src.common import load_nchc_key, load_token, load_topics
from src.rag_tools import EvidenceLog, NCHCClient, TOOLS, dispatch_tool_call

TEAM_ID = "cfdalab"
# Selected for the complete development run. Earlier model-selection pilots
# are not treated as reproducible results because their raw logs were not kept.
MODEL = "gpt-oss-120b"
# gpt-oss-120b's research-heavy behavior hit the old cap of 12 before ever
# calling finish_answer (10 rounds of search/fetch before writing a single
# sentence on topic 14) - raised so slower, more thorough models can actually
# finish instead of being cut off mid-research.
MAX_TOOL_ROUNDS = 20
MAX_ANSWER_WORDS = 1024
MAX_CITATIONS_PER_SENTENCE = 3

# Flat, single-purpose tool schemas are used instead of one big nested
# "submit_answer(answer: [{text, cited_docids}])" call: open-model tool-calling
# is noticeably less reliable at filling nested array-of-object parameters than
# at repeated simple flat calls. One add_sentence() call per sentence, then a
# single finish_answer() call, degrades far less often in practice.
ADD_SENTENCE_TOOL = {
    "type": "function",
    "function": {
        "name": "add_sentence",
        "description": (
            "Add one grounded sentence to the final answer. Call this once "
            "per sentence, in order."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "One answer sentence."},
                "cited_docids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": MAX_CITATIONS_PER_SENTENCE,
                    "description": (
                        "One to three ClimbMix docids, strongest support first, "
                        "from search_climbmix or fetch_doc results that support "
                        "this sentence."
                    ),
                },
            },
            "required": ["text", "cited_docids"],
        },
    },
}

FINISH_ANSWER_TOOL = {
    "type": "function",
    "function": {
        "name": "finish_answer",
        "description": (
            "Call this exactly once, after you have added every answer "
            "sentence with add_sentence, to signal the answer is complete."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}

ALL_TOOLS = TOOLS + [ADD_SENTENCE_TOOL, FINISH_ANSWER_TOOL]

SYSTEM_PROMPT = (
    "You are a research assistant answering a user's information need using "
    "only retrieved ClimbMix documents as evidence. Do not use outside "
    "knowledge. If the retrieved candidates are insufficient, call "
    "search_climbmix for more, or fetch_doc for a candidate's full text. "
    "Once you have enough evidence, write the answer sentence by sentence: "
    "call add_sentence(text, cited_docids) once per sentence, where "
    "cited_docids lists one to three docids from actual search_climbmix or "
    "fetch_doc results that support that sentence, ordered strongest first. "
    "A sentence with no supporting docid should not be added. Keep the full "
    "answer at or below 1024 words. When every sentence has been added, call "
    "finish_answer() exactly once with no arguments."
)


def load_cached_candidates(qid):
    path = os.path.join(RAW_CACHE_DIR, f"{qid}.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _extract_text(doc):
    # cache/raw/*.json was written with parse=false (raw JSON string); handle
    # both that shape and an already-parsed dict defensively.
    if isinstance(doc, dict):
        return doc.get("text", "")
    if isinstance(doc, str):
        try:
            parsed = json.loads(doc)
            return parsed.get("text", doc) if isinstance(parsed, dict) else doc
        except (json.JSONDecodeError, TypeError):
            return doc
    return ""


def initial_evidence_packet(candidates, evidence_log, max_docs=20, snippet_chars=300):
    packet = []
    for c in candidates[:max_docs]:
        docid = c["docid"]
        snippet = _extract_text(c.get("doc")).strip().replace("\n", " ")[:snippet_chars]
        evidence_log.add(docid, snippet)
        packet.append({"docid": docid, "rank": c["rank"], "snippet": snippet})
    return packet


def build_references_and_citations(raw_answer, evidence_log):
    references = []
    seen = {}
    sentences = []
    dropped = 0
    answer_word_count = 0

    if not isinstance(raw_answer, list):
        return references, sentences, 1

    for item_index, item in enumerate(raw_answer):
        if not isinstance(item, dict):
            # model deviated from the {text, cited_docids} schema (e.g. returned
            # a bare string). No citation info survives, so it cannot be grounded.
            dropped += 1
            continue
        text = (item.get("text") or "").strip()
        if not text:
            continue
        sentence_word_count = len(text.split())
        if answer_word_count + sentence_word_count > MAX_ANSWER_WORDS:
            dropped += len(raw_answer) - item_index
            break
        raw_docids = item.get("cited_docids", [])
        if isinstance(raw_docids, str):
            # some models (e.g. Llama-3.1-405B-Instruct-FP8) return array-typed
            # tool arguments as a JSON-encoded string instead of a native JSON
            # array - same class of quirk as the "hits" string/int mismatch in
            # rag_tools.dispatch_tool_call. Recover it rather than dropping an
            # otherwise validly-grounded sentence.
            try:
                raw_docids = json.loads(raw_docids)
            except json.JSONDecodeError:
                raw_docids = []
        if not isinstance(raw_docids, list):
            raw_docids = []
        valid_docids = []
        for docid in raw_docids:
            if (
                isinstance(docid, str)
                and evidence_log.contains(docid)
                and docid not in valid_docids
            ):
                valid_docids.append(docid)
            if len(valid_docids) == MAX_CITATIONS_PER_SENTENCE:
                break
        if not valid_docids:
            dropped += 1
            continue
        indices = []
        for docid in valid_docids:
            if docid not in seen:
                seen[docid] = len(references)
                references.append(docid)
            idx = seen[docid]
            if idx not in indices:
                indices.append(idx)
        sentences.append({"text": text, "citations": indices})
        answer_word_count += sentence_word_count

    return references, sentences, dropped


def run_topic(qid, narrative, pyserini_token, nchc_client, model=None,
              temperature=0.0, reasoning_effort=None):
    model = model or MODEL
    evidence_log = EvidenceLog()
    candidates = load_cached_candidates(qid)
    packet = initial_evidence_packet(candidates, evidence_log)

    user_prompt = (
        f"Topic narrative:\n{narrative}\n\n"
        f"Initial candidate evidence (top {len(packet)} BM25 results, "
        "docid + snippet):\n" + json.dumps(packet, ensure_ascii=False, indent=2)
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    collected_sentences = []
    finished = False
    for round_num in range(MAX_TOOL_ROUNDS):
        if round_num > 0:
            time.sleep(2)  # be gentle on the shared NCHC rate limit, within a topic too
        result = nchc_client.chat(
            model=model, messages=messages, tools=ALL_TOOLS,
            temperature=temperature, reasoning_effort=reasoning_effort,
        )
        message = result["choices"][0]["message"]
        tool_calls = message.get("tool_calls")

        if not tool_calls:
            break

        messages.append(message)

        for tc in tool_calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}

            if name == "finish_answer":
                finished = True
                tool_result = {"status": "answer finalized"}
            elif name == "add_sentence":
                if isinstance(args, dict) and args.get("text"):
                    collected_sentences.append(
                        {
                            "text": args.get("text"),
                            "cited_docids": args.get("cited_docids", []),
                        }
                    )
                    tool_result = {
                        "status": "added",
                        "sentence_index": len(collected_sentences) - 1,
                    }
                else:
                    tool_result = {"status": "error", "message": "missing 'text'"}
            else:
                try:
                    tool_result = dispatch_tool_call(
                        name, args, pyserini_token, evidence_log
                    )
                except Exception as e:
                    tool_result = {"error": str(e)}

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(tool_result, ensure_ascii=False)[:4000],
                }
            )

        if finished:
            break

    if not collected_sentences:
        return None
    final_answer = collected_sentences

    references, sentences, dropped = build_references_and_citations(
        final_answer, evidence_log
    )
    if dropped:
        print(f"  topic {qid}: dropped {dropped} sentence(s) with no grounded citation")

    return {
        "metadata": {
            "team_id": TEAM_ID,
            "narrative_id": qid,
            "narrative": narrative,
            "run_id": RAG_RUN_ID,
            "run_desc": RAG_RUN_DESC,
        },
        "references": references,
        "answer": sentences,
    }


def main(topic_ids=None, pause_seconds=8, resume=False):
    pyserini_token = load_token()
    nchc_key = load_nchc_key()
    nchc_client = NCHCClient(api_key=nchc_key)

    all_topics = dict(load_topics(TOPICS_PATH))
    if topic_ids is None:
        topic_ids = list(all_topics.keys())

    if resume and os.path.exists(RAG_OUTPUT_PATH):
        with open(RAG_OUTPUT_PATH, encoding="utf-8") as f:
            already_done = {json.loads(line)["metadata"]["narrative_id"] for line in f if line.strip()}
        topic_ids = [q for q in topic_ids if q not in already_done]
        print(f"Resuming: {len(already_done)} topic(s) already done, {len(topic_ids)} remaining")

    os.makedirs(os.path.dirname(RAG_OUTPUT_PATH), exist_ok=True)
    # write incrementally (not all at the end) so a mid-run failure - e.g. a
    # shared-API rate limit - does not lose topics already completed.
    written = 0
    with open(RAG_OUTPUT_PATH, "a" if resume else "w", encoding="utf-8") as f:
        for qid in topic_ids:
            if qid not in all_topics:
                print(f"topic {qid} not found in dev topics, skipping")
                continue
            print(f"Running topic {qid}...")
            record = run_topic(qid, all_topics[qid], pyserini_token, nchc_client)
            if record is None:
                print(f"  topic {qid}: no grounded sentences produced, skipping")
                continue
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            written += 1
            print(
                f"  topic {qid}: {len(record['answer'])} sentences, "
                f"{len(record['references'])} references"
            )
            time.sleep(pause_seconds)  # be gentle on the shared NCHC rate limit

    print(f"Wrote {written} RAG records to {RAG_OUTPUT_PATH}")


if __name__ == "__main__":
    main()
