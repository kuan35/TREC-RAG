# RAG task: full reproduction guide (dev 22 topics)

This document describes exactly how the W5Final RAG run is produced, step by
step, so that another person or agent can reproduce it. It covers the runtime
components, the per-topic control flow, every prompt, the file layout, and the
code changes that were made this week.

Target result of this recipe (dev 22 topics, gpt-oss-120b judge, official dev
nuggets): nugget coverage V_strict 0.414, coverage A 0.483, citation full
support 96.4 percent, citation no-support 0.3 percent, mean answer length 924
words.

---

## 1. System overview

Two processes cooperate.

**Process A - sidecar (Python, port 8765).** A local HTTP service that owns
everything requiring a GPU/CPU model or an external CLI. Source:
`src/sidecar.py` in this repository. Endpoints:

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | readiness probe |
| `POST /rerank` | cross-encoder rerank of a candidate list, fused 1:1 with the BM25 prior |
| `POST /passages` | fetch a document and return only narrative-relevant passages |
| `POST /sentence_evidence` | for each answer sentence, return supporting excerpts from its cited documents plus a support-strength score |
| `POST /llm` | bridge to a CLI-based model (Codex CLI for `gpt-5.6-sol`, Claude Code CLI for `claude-*`) |
| `POST /aspect_coverage` | embedding-based check of which checklist aspects an answer already covers |

**Process B - runner (TypeScript CLI).** The per-topic agentic loop. Source:
`src/trec-rag-2026/agentic-rag/iterative_runner.ts` in the `team-stack-w4`
workspace. It calls the Pyserini REST API for retrieval and the sidecar for
everything else.

Reason for the split: the runner stays a thin, deterministic control loop,
while all model-specific and environment-specific work is isolated behind one
HTTP contract. Any sidecar failure degrades gracefully (fail-open) rather than
aborting a topic.

---

## 2. Prerequisites

1. A Pyserini REST API token for the `climbmix-400b` index, in `.env.local` as
   `PYSERINI_API_TOKEN`. Never commit this file.
2. An NCHC API key (`NCHC_API_KEY`) if using `gpt-oss-120b` as the writer or as
   the evaluation judge.
3. Codex CLI, logged in, for `gpt-5.6-sol` through the subscription quota. The
   sidecar invokes it as a subprocess; no OpenAI API key is spent.
4. The sidecar's Python virtual environment with `sentence-transformers` for
   the reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2`) and `bge-small-en-v1.5`
   for aspect coverage.
5. The topic file `data/topics/rag25-topics-dev.tsv` (22 dev narratives) and the
   qrels in `data/qrels/`.

Start the sidecar first and leave it running:

```
tmux new -d -s sidecar "cd /path/to/TREC-RAG && .venv/bin/python3 -m src.sidecar > runs/sidecar.log 2>&1"
curl -s http://127.0.0.1:8765/health
```

---

## 3. Step 0: generate the coverage checklist (one time, before any run)

The checklist decomposes each narrative into 5-12 sub-aspects. It is generated
once and reused by every subsequent run.

Code: `src/checklist.py`, function `generate_checklist(qid, narrative, client, model)`.

The function takes **only the narrative text** as content input. Official
nuggets, qrels, and reference answers are never passed in. This is deliberate:
the organizers do not release nuggets for the 119 official test narratives, so
the mechanism must work from the narrative alone, and dev runs use the same
generated checklist so dev behavior mirrors test conditions.

Prompt (system):

```
You decompose a research narrative into the distinct sub-aspects a complete
answer must cover. You return strict JSON only - no prose, no markdown fences.
```

Prompt (user):

```
Narrative:
{narrative}

Decompose this narrative into the distinct sub-aspects a complete, well-rounded
answer must cover. Return strict JSON with exactly this shape:

{"sub_aspects": [
  {"title": "<short noun-phrase name of the aspect, 3-8 words>",
   "importance": "vital" | "okay",
   "expected_facts": ["<one-sentence fact a good answer would state>", ...]}
]}

Rules:
- 5 to 12 sub_aspects, mutually distinct (no overlapping or duplicate aspects).
- "vital" = the narrative explicitly asks about it or an answer omitting it
  would clearly be incomplete; "okay" = secondary/supporting aspect.
- 2 to 4 expected_facts per aspect, each a single short declarative sentence.
- Titles must be specific to this narrative, not generic ("Economic impact of
  X on Y", not "Impacts").
- JSON only. No text before or after.
```

Model used for the reported result: `gpt-oss-120b` (NCHC, free), temperature 0,
up to 3 parse-failure retries.

Output: `checklist-dev22.jsonl`, one JSON object per topic, in the same format
as the official nugget file so that `src/coverage.py` reads generated
checklists and official nuggets interchangeably.

---

## 4. Step 1: the per-topic loop

Entry point: `src/trec-rag-2026/agentic-rag/run_iterative_entry.ts`, which
parses CLI flags and calls `runIterativeAgenticRag()` in `iterative_runner.ts`.
Topics are processed strictly sequentially, with a 500 ms pause between topics
and 200 ms between document reads. Per-topic state is checkpointed to
`runs/ladder/<RUN_ID>/topics/<qid>.*.json`, so `--resume` skips completed
topics after a crash.

For each topic:

### 4.1 Anchor retrieval

`search()` calls Pyserini REST `search(narrative, hits=1000)` on
`climbmix-400b`. Retries on HTTP 429/500/502/503/504 with exponential backoff
(600 ms x 2^attempt, minimum 1 s, up to 6 attempts). The raw narrative is the
query; no rewriting at this stage.

### 4.2 Weighted RRF fusion

`weightedRrf()` fuses all query runs so far. Policy constants:

```
output_depth = 1000
bm25_anchor_weight = 1.0
followup_query_weight = 0.25
rrf_k = 60
```

On the first iteration there is only the anchor run, so this is a pass-through.

### 4.3 Rerank (layer 1)

`maybeRerank()` posts the top 300 docids to sidecar `/rerank`. The sidecar
scores them with `cross-encoder/ms-marco-MiniLM-L-6-v2` and fuses the
cross-encoder order 1:1 with the incoming BM25/RRF order.

The 1:1 fusion matters. Pure cross-encoder order was measured 7 points of
nDCG@10 *worse* than BM25 alone; the fusion is what produces the gain
(nDCG@10 0.639 to 0.744). Documents not returned by the sidecar keep their
original relative order appended after the reranked ones.

### 4.4 Read documents (layer 2)

`readNew()` reads the first 5 unread documents from the current ranking
(`initial_docs = 5`). Each read goes through `readDocMaybePassages()`, which
posts to sidecar `/passages` with the narrative as query and requests up to 3
narrative-relevant passages from the **full** document. If the sidecar fails
or returns nothing, it falls back to the plain Pyserini document read truncated
to 200 lines.

### 4.5 Judge loop (layer 3)

Up to `max_iterations = 3` iterations. Each iteration calls
`judgeEvidence()`, which asks the model whether the evidence read so far is
sufficient to answer every checklist aspect, and if not, for follow-up queries.
It returns strict JSON:

```
{"enough": bool, "missing_aspects": [...], "followup_queries": [...]}
```

The loop stops when any of these is true:

| Stop reason | Condition |
| --- | --- |
| `enough` | the judge says the evidence is sufficient |
| `max_documents_read` | 12 documents have been read |
| `max_iterations` | 3 iterations completed |
| judge error codes | the judge call failed after retries (fail-open, proceeds to writing) |

If the loop continues, follow-up queries are filtered by
`validateFollowups()`, which rejects queries that are too short or too long
(outside 4-12 tokens), contain punctuation or code fences, use stop-listed
filler words, duplicate a previous query, or overlap the narrative by more than
75 percent of tokens. At most 3 survive. Each surviving query is searched at
depth 1000, added to the fusion with weight 0.25, and 4 new unseen documents
are read (`docs_per_iteration = 4`).

### 4.6 Dense answer generation (the main W5 change)

`answer()` with `style = "dense"` calls `buildDenseAnswerGenerationPrompt()`
with the top 12 read documents, each truncated to 2500 characters, plus the
topic's checklist aspects. `maxTokens = 8192`, temperature 0.

The full prompt template is in
`src/trec-rag-2026/agentic-rag-baseline/prompts.ts`. A rendered example for
topic 14 is included at `docs/dense_answer_prompt_example.txt`. The literal
text is:

```
Prompt version: agentic_rag_baseline_v1-dense
You generate an evidence-grounded TREC RAG answer.
Use only the provided evidence documents. Do not use outside knowledge.

LENGTH: the complete answer MUST total between 900 and 1010 words. Short answers waste the official budget and lose coverage. Keep adding supported factual sentences until you approach 1010 words.

SENTENCE STYLE - every sentence must be:
- atomic: exactly one factual claim per sentence, at most ~35 words;
- concrete: preserve named entities, numbers, dates, organizations, places verbatim from the evidence;
- grounded: cited to the evidence documents that state the fact.
- maximally SPECIFIC: prefer the most specific fact available - named people, organizations, places, causes and their outcomes, findings and their evidence. A precise claim (who did what, why, with what result) scores; a general statement about the same aspect does not.
Do NOT write generic overview sentences that only describe the topic in the abstract (e.g. 'This is an important and dynamic field', 'X is part of culture'). Such sentences are worthless and must be omitted.
Good: 'Persistent gender and racial pay gaps affect athlete compensation, and business interests shape both media-rights deals and team management.'
Bad: 'Athlete compensation is a controversial and important topic.'
No introduction, no conclusion, no hedging, no restating the question - only supported facts.

Organize the answer by these aspects of the topic; write roughly 80-120 words for EACH aspect (a few sentences each), in this order:
1. {checklist aspect 1}
2. {checklist aspect 2}
...

Citations are zero-indexed positions into the references array, not docids.
Each sentence may cite at most three references.
References must be unique ClimbMix docids and every reference must be cited at least once.
Do not include uncited retrieved documents in references.
Return only strict JSON. Do not use Markdown fences, comments, or explanatory prose.

Required JSON shape:
{"references":["shard_00000_00000"],"answer":[{"text":"Supported sentence.","citations":[0]}]}

{topic block: narrative_id, title, narrative}
Evidence documents:
{Document 0: docid + text, Document 1: ..., up to 12}
```

Three parts vary per topic: the checklist aspect list, the narrative, and the
evidence documents. Everything else is fixed.

If the dense call fails validation after 4 retries, the code falls back to a
compact prompt with 5 documents at 800 characters and `maxTokens = 1024`.

### 4.7 Word-cap trim

`trimToWordCap(rag, ..., 1020)` drops trailing sentences until the answer is at
or below 1020 words, then re-normalizes references so that pruned citations stay
consistent. The tail is cut because the checklist puts vital aspects first, so
trailing sentences are the cheapest to lose.

This runs **twice**: once before verification and once after. The second call
was added on 2026-07-30 after the verification step was found capable of
pushing an answer back over the official 1024-word limit.

### 4.8 Verify and revise (layer 4)

`verifyRevise()` with `mode = "weaken"`:

1. For each sentence, collect the docids it cites (at most 2).
2. Post all sentences to sidecar `/sentence_evidence` with
   `budget_chars = 1200`; the sidecar returns targeted excerpts from those
   documents for each sentence.
3. Build `buildVerifyRevisePrompt()` and ask the model, for each sentence:
   keep it, rewrite it into a weaker claim that the evidence does support, or
   drop it.
4. Sentences are processed in batches of 20. Larger batches were found to
   cause JSON parse failures at 70-plus sentences.
5. The revision is adopted only if it passes the same strict validation as the
   original; otherwise the original is kept (fail-open).

The `weaken` mode outperforms the `drop` mode on both coverage and support,
because weakening keeps the fact present for coverage scoring instead of
deleting it.

### 4.9 Citation ordering

`orderCitationsByStrength()` handles the official rule that multiple citations
on one sentence must be ordered strongest support first. It posts the sentences
to `/sentence_evidence` with a small budget, reads the per-excerpt support
score, and sorts each sentence's citation list by that score descending.

### 4.10 Strict validation

`validateRagOutputObjectStrict()` in
`src/trec-rag-2026/agentic-rag-baseline/validation.ts` checks the object shape,
citation ranges, duplicate citations, and reference consistency. A topic that
fails validation is recorded as failed rather than written out.

---

## 5. Running it

Run from the `team-stack-w4` workspace with the sidecar already up:

```
set -a; source .env.local; set +a

npx tsx src/trec-rag-2026/agentic-rag/run_iterative_entry.ts \
  --run-id W5Final \
  --output-dir runs/ladder/W5Final \
  --topics /path/to/TREC-RAG/data/topics/rag25-topics-dev.tsv \
  --qrels-dir /path/to/TREC-RAG/data/qrels \
  --team-id pi-serini \
  --force \
  --sidecar-url http://127.0.0.1:8765 \
  --layer-rerank \
  --layer-passages \
  --layer-checklist checklist-dev22.jsonl \
  --layer-verify \
  --verify-mode weaken \
  --answer-style dense \
  --llm-provider codex_llm \
  --llm-model gpt-5.6-sol
```

Always run this inside `tmux`; a full 22-topic run takes roughly 75 minutes and
must survive an SSH disconnect.

Key flag meanings:

| Flag | Effect |
| --- | --- |
| `--answer-style dense` | selects the dense writing prompt instead of the baseline prompt |
| `--layer-checklist FILE` | supplies the per-topic aspect list to the judge and the writer |
| `--layer-verify --verify-mode weaken` | enables sentence verification with weakening rather than dropping |
| `--layer-rerank` | enables the sidecar cross-encoder rerank |
| `--layer-passages` | enables passage selection instead of head truncation |
| `--llm-provider codex_llm --llm-model gpt-5.6-sol` | routes all model calls through the sidecar to the Codex CLI |

Outputs land in `runs/ladder/W5Final/`:

| File | Contents |
| --- | --- |
| `rag_output_trec_rag_2026.jsonl` | the official RAG submission format, one object per topic |
| `candidate_pool_top1000.trec` | the internal retrieval pool, also the R-task input |
| `config.json` | the exact configuration used |
| `topics/<qid>.*.json` | per-topic traces: iterations, judge decisions, verification, reads |
| `metrics.json`, `per_topic_metrics.json` | retrieval metrics against the qrels |

---

## 6. Evaluating the result

```
bash scripts/eval_rung.sh W5Final nchc:gpt-oss-120b
```

This runs the retrieval metrics locally and then scores answer quality with the
RAGDoll-style evaluator using `gpt-oss-120b` as the judge: nugget coverage
against the official dev nuggets, and per-sentence citation support. Results
are written to `runs/eval/W5Final.nchc-gpt-oss-120b.summary.json`.

Reported metrics:

| Metric | Meaning |
| --- | --- |
| V_strict | strict coverage over vital nuggets only |
| A | coverage over all nuggets |
| FS | percentage of sentence-citation pairs with full support |
| NS | percentage with no support (lower is better) |

The official dev nuggets are used for evaluation only, never as generation
input.

---

## 7. Code changes made this week

All paths below are in the `team-stack-w4` workspace unless noted.

| File | Change |
| --- | --- |
| `agentic-rag-baseline/prompts.ts` | added `buildDenseAnswerGenerationPrompt()`: 900-1010 word target, atomic sentence rules, verbatim entity preservation, specificity rule, anti-filler examples, checklist-organized sections at 80-120 words each |
| `agentic-rag/iterative_runner.ts` | dense answer path with 12 documents at 2500 characters and `maxTokens` 8192; verification batched at 20 sentences; `trimToWordCap` called a second time after verification; `orderCitationsByStrength` for the citation-ordering rule |
| `agentic-rag-baseline/validation.ts` | accept an empty `citations` array, per the 2026-07-29 official update |
| `src/llm/codex_llm.ts` (new) | LLM client that posts to the sidecar `/llm` bridge |
| `src/llm/{types,config,create}.ts` | registered the `codex_llm` provider and its CLI flags |
| `TREC-RAG/src/sidecar.py` | added `/llm` (Codex and Claude CLI bridges with an injection guard), `/aspect_coverage`, and per-excerpt support scores on `/sentence_evidence` |
| `TREC-RAG/src/validate_rag_output.py` | v0.6.0 compliance: extra metadata fields allowed, docid-string citations allowed, uncited references allowed, `run_desc` required; and the 2026-07-29 change allowing an empty `citations` array |

Engineering problems found and fixed along the way:

1. Long JSON answers were truncated at `maxTokens = 4096`. Raised to 8192 after
   probing that a 916-word answer completes cleanly at that limit.
2. Verifying 70-plus sentences in one call caused JSON parse failures. Batched
   at 20.
3. Verification could push an answer back over 1024 words. Fixed by trimming
   again after verification.
4. `validateAnswer` accepted empty answers, which silently disabled the
   fallback chain. Now requires a non-empty answer and references.

---

## 8. Ablation results

All rows use the same evaluation setup: RAGDoll official prompts,
`gpt-oss-120b` judge, official dev nuggets, 22 dev topics.

| Configuration | Words | V_strict | A | FS | NS |
| --- | --- | --- | --- | --- | --- |
| baseline | 245 | 0.262 | 0.320 | 48.3% | 12.5% |
| four-layer stack (previous week) | 217 | 0.232 | 0.287 | 75.2% | 2.5% |
| plus dense writing, gpt-oss writer | 693 | 0.408 | 0.472 | 67.0% | 5.9% |
| plus gap-fill layer | 670 | 0.393 | 0.458 | 66.1% | 7.8% |
| plus deeper evidence (20 reads, set selection) | ~690 | 0.379 | 0.431 | 68.6% | 3.8% |
| dense writing, gpt-5.6-sol writer | 880 | 0.395 | 0.475 | 97.4% | 0.6% |
| **W5Final: plus specificity rule** | **924** | **0.414** | **0.483** | **96.4%** | **0.3%** |

Findings worth carrying forward:

- Dense writing alone is worth 17.6 points of V_strict. The bottleneck was
  answer length and sentence density, not the amount of evidence retrieved.
- The gap-fill layer and the deeper-evidence layer are honest no-ops. Gap-fill
  fired zero times once the writer organizes by checklist.
- Switching the writer to `gpt-5.6-sol` removes the coverage-versus-support
  tradeoff: it drafts closely to the evidence, so verification rewrote only 22
  sentences and dropped none.

---

## 9. Known issue in the current artifact

`runs/ladder/W5Final/rag_output_trec_rag_2026.jsonl` has 2 of 22 topics over
the official 1024-word limit (topic 161 at 1037 words, topic 233 at 1049
words). These predate the second `trimToWordCap` call described in 4.7. The
code fix is in place; the artifact needs those two topics re-run before it can
be submitted.
