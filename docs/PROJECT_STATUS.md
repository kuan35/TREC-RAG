# TREC RAG 2026 Project Status

## Snapshot

- Updated: 2026-07-21
- Git SHA: `aeb29b519e66d360ae7c62754adda4cd7c3a0b6c` (`main`, matches `origin/main`)
- Python: tested this session with 3.13.5 (venv). The repository's documented baseline
  environment is Python 3.11; no 3.11 or 3.12 interpreter was available on this
  host, so this is a **different interpreter version than the original baseline test
  environment**. All offline validation below passed under 3.13.5, but generation
  (`rag_baseline.py`) has not been re-run under this interpreter.
- Upstream/official rules: [TREC RAG 2026 track](https://trec-rag.github.io/),
  [trec-rag-skills](https://github.com/TREC-RAG/trec-rag-skills), and
  [trec-rag-data](https://github.com/TREC-RAG/trec-rag-data).
  **Checked directly this session (2026-07-21)**, including a local pinned
  reference clone (see below) taken *after* the most recent upstream update:
  - RAG task output schema still matches `src/validate_rag_output.py` (metadata
    field set, 1,024-word limit, ≤3 citations/sentence, every reference cited).
  - **⚠️ Retrieval task rule change (merged upstream 2026-07-18, PR #13,
    "Update Retrieval guidelines + add test topic details")**: official
    guidance now explicitly says the final submission must use a **variable,
    per-narrative `k`**, not one fixed depth across the run, and must not "pad
    to conventional depths like 10 or 100." This directly conflicts with this
    repo's (and, per the W2/W3 decks, the whole team's) current fixed
    `HITS = 100` approach for every topic. Top-100 remains fine as an internal
    experimentation/tuning setting (comparing against the dev qrels), but the
    **actual official Retrieval submission cannot simply be this repo's
    `bm25-narrative-top100.tsv` as-is** — a per-narrative depth-selection step
    is needed before submission. Flagged to the wider team, since this affects
    everyone's retrieval work, not just this repo.
  - Official test topics confirmed: **119 narratives**, `rag2026-0` through
    `rag2026-118`, in `test-data/trec_rag_2026_queries.tsv`, must be sourced
    only from the official `trec-rag-data` repo, must not be reordered/renumbered.
  - This repo's tracked `data/topics/rag25-topics-dev.tsv` and all three tracked
    `data/qrels/*.qrels` files were **byte-diffed against the official
    `trec-rag-data` repo and are identical** — no drift.
  - **New official dev evaluation data not yet used in this repo**:
    `development-data/rag25-dev-nuggets/rag25-dev-nuggets.jsonl` — 22 lines (one
    per RAG25 dev topic), each an official, human-curated list of nuggets
    (atomic facts) grouped by `mapped_sub_narrative` with an `importance`
    rating (`vital`/`okay`). Confirmed for topic 14: 9 official sub-narratives
    including **"Inclusion in sports"** (14 nuggets, all rated `vital`) — this
    is authoritative, upstream confirmation of the topic-14 regression case in
    docs/ROADMAP.md's M2, and a ready-made ground truth for building
    `CoverageItem`s rather than inventing our own narrative decomposition. See
    ROADMAP.md M2/M3 for how this changes those plans.
  - A separate `researchrubrics-dev-rubrics/` dataset (30 general deep-research
    prompts with weighted rubrics) also exists upstream but covers **different,
    unrelated topics** (not the 22 RAG25 topics) — noted for awareness, not
    directly usable for judging this repo's answers without adaptation.
- **Local pinned reference clones** (2026-07-21, read-only, for offline rule
  lookups — not vendored into this git repo): `/tmp2/intern/kuan/reference/trec-rag-skills`
  @ `6fe3f2a3c370ec6046af47907c06db208c925e05` (2026-07-18) and
  `/tmp2/intern/kuan/reference/trec-rag-data` @ `1de1b22ac7f9936be7e42c9e70d576cc9cb83770`
  (2026-07-06).
- **Competition timeline — confirmed directly from `trec-rag-overview.md`
  upstream (2026-07-21)**: official 2026 test topics released **2026-07-06**;
  submission deadline **2026-08-08**. As of this update, roughly 18 days remain.
  The 22-topic set this repo works with is a **development** set, distinct from
  the 119 official test topics — nothing here has been run against the official
  test topics.
- Corpus: ClimbMix-400b, reported as **553 million documents** (W2 team deck;
  not independently re-verified against an upstream doc this session).
- No server IP, internal path, account, or credential is recorded in this document.

## Reporting Discipline

These distinctions come up repeatedly across the team's own weekly reports and are
easy to blur when summarizing results — worth stating explicitly so this document
(and anything derived from it) doesn't overclaim:

- The 22 topics used throughout this repo are **development** topics, not the
  official test topics.
- The three qrels files are **development qrels from LLM judge models** (Codex,
  Qwen, Ministral), not official human gold labels.
- `HITS = 100` / "top 100" is this repo's own experimental setting, not an official
  submission cap.
- Reranking a fixed candidate pool can improve nDCG without changing Recall@100,
  because it only reorders documents already in the pool — it cannot find documents
  that were never retrieved.
- Simply requesting more hits from BM25 does not by itself improve Recall@100 if the
  final pool is still truncated back to the same size; only a genuinely different
  retrieval/reranking signal (or a larger final pool) can do that.
- Any "best result so far" number is a development-set number obtained by trying
  multiple configurations and keeping the best — it should be reported as "best
  current development result," not treated as a proven, significant improvement
  (22 topics is a small sample; no significance test has been run).

## Related Work (Out of Scope for This Document)

- Two RAs (吳少華, 謝佩茹) are independently building a separate agentic retrieval
  system internally called "Pi," controlled by a locally-run Llama-3.1-8B-Instruct
  model (via llama.cpp) rather than this repo's `gpt-oss-120b`/NCHC baseline. Per the
  project owner's decision (2026-07-21), it is intentionally not tracked in detail
  here — see the team's W2/W3 weekly reports for that system's design and results.

## Verified Baselines

All numbers below were independently recomputed from the tracked run/output files in
this session (not merely copied from README.md).

### Retrieval

- `runs/retrieval/bm25-narrative-top100.tsv`: 22 development topics × 100 rows = 2,200 rows.
- `src/validate_run.py`: all checks passed (structure, rank contiguity, no duplicate
  docids, non-increasing scores).
- `src/evaluate.py` against the three included UMBRELA qrels:

  | Qrels | ndcg@10 | ndcg@20 | ndcg@100 | recall@100 |
  | --- | ---: | ---: | ---: | ---: |
  | codex-gpt5.5-medium-reasoning-v1 | 0.5940 | 0.5881 | 0.5792 | 0.0940 |
  | qwen3.5-9b-v2 | 0.6205 | 0.6286 | 0.6508 | 0.0912 |
  | ministral-3-14b-instruct-2512-v2 | 0.6840 | 0.6720 | 0.6696 | 0.0935 |

### Agentic RAG

- `runs/rag/rag-agentic-v1.jsonl`: 22 topics, 171 answer sentences, 105 distinct
  cited documents, 209 sentence–citation pairs. `src/validate_rag_output.py`: all
  checks passed (schema, 1,024-word limit, ≤3 citations/sentence, every reference
  cited, every citation resolves).
- `runs/rag/rag-agentic-v1.verify_results.jsonl`, deduped by
  `(narrative_id, sentence_index, docid)` keeping the latest verdict (matching
  `verify_citations.py`'s own dedup logic): 209 pairs total —
  fully supported 127 (60.8%), partially supported 71 (34.0%), not supported 11 (5.3%).
  **These are model judgments from a separate LLM-based verifier, not human gold
  labels**, and the judge only reads the first 6,000 characters of each cited
  document.

## Team-Reported Results (Not Yet in This Repo)

The following come from the team's W2/W3 weekly-report decks (`/tmp2/intern/kuan/W2/`,
`/tmp2/intern/kuan/W3/`, outside this repo), not from tracked code or tracked run
files. They are useful context but **not verified in this repository** — no reranker
or fusion code exists in `src/` today.

- Best reported retrieval improvement so far: reranking the fixed BM25 top-100 using
  a locally-run `qwen3.6:35b` (via Ollama) as an auxiliary ranking signal, fused with
  the original BM25 ranking via weighted Reciprocal Rank Fusion (b0-weight 0.50,
  k=60), improved mean nDCG@10 from 0.6328 (plain BM25) to 0.7062, with judged@100
  and Recall@100 unchanged (rerank-only never removes or adds candidates).
- A cautionary finding directly relevant to this repo's planned BM25-depth
  experiments: retrieving a deeper BM25 pool (top-500) and reranking it down to a new
  top-100 displaced 74.73% of the original top-100's relevant-candidate occurrences
  and made scores worse — expanding the candidate pool is not a safe way to raise
  Recall@100 without also controlling for candidate displacement.
- Three independent query-rewriting/decomposition experiments (LLM sub-query
  decomposition, rule-based sentence splitting, LLM query expansion used for direct
  re-retrieval rather than reranking) all regressed scores by shrinking judged@100
  coverage — reinforcing why this repo's own agent avoids query rewriting for the
  Retrieval task.

## Current Architecture

(Confirmed by reading `config.py`, `src/common.py`, `src/retriever.py`,
`src/run_baseline.py`, `src/rag_tools.py`, `src/rag_baseline.py`,
`src/validate_rag_output.py`, `src/verify_citations.py` — not assumed from README.)

- **Retrieval**: BM25 over `climbmix-400b` via a hosted Pyserini REST API
  (`config.BASE_URL`), fixed `HITS = 100` in `config.py`. `src/run_baseline.py`
  caches raw candidates per-topic under `cache/raw/<qid>.json` and writes one fixed
  run file (`RUN_ID = "bm25-narrative-top100"`).
- **Agent loop**: plain Python + `requests`, OpenAI-compatible chat-completions
  tool calling (`src/rag_tools.NCHCClient`). No LangChain or other agent framework.
  Four tools: `search_climbmix`, `fetch_doc`, `add_sentence`, `finish_answer`.
- **Model roles**: a single model (`MODEL = "gpt-oss-120b"` in `rag_baseline.py`)
  performs search/fetch decisions, sentence writing, and the finish decision in one
  loop — there is no separate controller/writer/coverage-judge split. The citation
  verifier (`verify_citations.py`, `VERIFY_MODEL = "gpt-oss-120b"`) is a separate
  script and separate pass, but currently the same underlying model and the same
  `NCHCClient` class.
- **EvidenceLog** (`src/rag_tools.py`): tracks every docid actually returned by a
  `search_climbmix`/`fetch_doc` call within a topic; `build_references_and_citations`
  in `rag_baseline.py` drops any cited docid not present in the log.
- **cited_docids normalization**: already implemented — if a model returns
  `cited_docids` as a JSON-encoded string instead of a native array,
  `build_references_and_citations` attempts `json.loads` before falling back to an
  empty list (`rag_baseline.py`, "some models ... return array-typed tool arguments
  as a JSON-encoded string" comment).
- **Validators**: `src/validate_run.py` (retrieval TREC-run structure) and
  `src/validate_rag_output.py` (official RAG output schema: `metadata` with exactly
  `team_id`/`narrative_id`/`narrative`/`run_id`/`run_desc`, 1,024-word limit, ≤3
  citations/sentence, full reference/citation coverage).
- **Citation verifier**: `src/verify_citations.py`, a second offline-from-the-main-loop
  pass; per-sentence per-citation verdict (`supported`/`partially_supported`/
  `not_supported`) with resume support keyed by `(narrative_id, sentence_index, docid)`.
- **Tracing (M0, added 2026-07-21, confirmed against a real live-API run)**:
  `src/trace.py`'s `TraceWriter` writes an append-only JSONL trace
  (`runs/rag/<run_id>.trace.jsonl`) alongside the official output. Each
  `run_topic()` call now emits `tool_call`/`model_error`/`model_response`
  events plus exactly one terminal `run_end` event with a `stop_reason` ∈
  `coverage_complete` / `budget_exhausted_with_gaps` / `no_tool_call` /
  `model_error` / `cancelled`. `candidate_k`, `max_tool_rounds`,
  `default_search_hits`, and `run_id` (which also changes the output/trace
  file paths) are now real parameters on `run_topic()`/`main()`, defaulting
  to today's values so nothing changes unless a caller opts in. Verified via
  (1) a stubbed, zero-network smoke test exercising all 5 stop-reason paths,
  and (2) one real live-API run (topic 14, `gpt-oss-120b`/NCHC + real
  Pyserini calls, under a separate `run_id` so the tracked output was never
  touched) — 18 rounds, 20 trace events, `stop_reason=coverage_complete`,
  output passed `validate_rag_output.py`. See AGENTS.md session log.
  **Not yet done**: `controller_model`/`writer_model`
  separation (there's no separate writer call to parameterize yet in this
  single-loop architecture — deferred to M4, see ROADMAP.md), `retry_count`
  is always `None` (retriever.py/NCHCClient's retry loops aren't yet
  instrumented), and `coverage_state`/`reason_code` are always `None`
  (need M2's coverage checklist to populate). The Retrieval-side
  `cache/raw/<qid>.json` collision (owned by `run_baseline.py`, a different,
  lower-priority pipeline) is still unaddressed.

## Known Limitations

(Confirmed against code, matching README.md's "Known limitations" section.)

- `config.HITS = 100` is still fixed for the Retrieval task (`run_baseline.py`),
  and its `cache/raw/<qid>.json` cache path still has no top-k/config component in
  the name — re-running Retrieval with a different k still silently collides. The
  Agentic RAG side (`rag_baseline.py`) no longer has this problem: `run_id` (and
  therefore output path + trace path) is now a real parameter (see Current
  Architecture's Tracing entry above), defaulting to today's fixed value.
- The agent's initial evidence packet (`initial_evidence_packet` in
  `rag_baseline.py`) shows the first **20** cached BM25 candidates by default
  (now a `candidate_k` parameter, not a hardcoded constant), each with only a
  **300-character** snippet (`snippet_chars=300` default, also `_snippet`'s
  `max_chars=300` in `rag_tools.py`) — still no sentence-aware or passage-aware
  selection (that's M1).
- Any tool result returned to the model (search results or fetched document) is
  serialized and truncated to the first **4,000 characters** before being appended
  to the conversation (`rag_baseline.py`) — unchanged by M0.
- `MAX_TOOL_ROUNDS = 20` (now a `max_tool_rounds` parameter, default unchanged) is
  still a hard cap, not a validated stopping policy — M0 added a trace and a
  `stop_reason` field (see Current Architecture above) that record *why* a run
  stopped, but nothing yet acts on that information to stop earlier/smarter; there
  is still no coverage checklist (that's M2). `stop_reason=coverage_complete` today
  is only a proxy for "the agent called `finish_answer`," not a real guarantee
  every narrative aspect was covered.
- No dense/hybrid retrieval, no RAGDoll integration, no Tau integration, and no UI
  exist in the tracked code. `docs/agentic-rag-literature-review.md` discusses these
  as future directions only.
- Controller/writer/coverage-judge/citation-judge are not separated; see Current
  Architecture above.

## Reproducibility Gaps

- `cache/raw/*.json` (per-topic raw BM25 candidates) is `.gitignore`d and was not
  present after this clone — the Agentic RAG baseline's exact initial evidence
  packet per topic cannot be reconstructed offline from this repository alone.
- `.env.local` now exists at the repo root (added 2026-07-21, gitignored via
  `.env.*`, confirmed via `git check-ignore`). Its content was not read or displayed
  by any assistant session. This means `run_baseline.py` / `rag_baseline.py` /
  `verify_citations.py` are now *technically* able to authenticate, but none of them
  have been run this session — they call shared external services (Pyserini, NCHC)
  and `rag_baseline.py` overwrites `runs/rag/rag-agentic-v1.jsonl` by default, so
  running them should be an explicit, separately-confirmed decision, not something
  done automatically just because credentials now exist.
- Reproducible offline, without any credential or network call: `python -m
  compileall`, `src/validate_run.py`, `src/evaluate.py`, `src/validate_rag_output.py`,
  and independent recomputation of counts directly from the tracked JSONL/TSV files
  (all done this session; see Verified Baselines above).
- Requires network + credentials, not attempted this session:
  `src/run_baseline.py` (Pyserini), `src/rag_baseline.py` (Pyserini + NCHC, and
  overwrites `runs/rag/rag-agentic-v1.jsonl` by default unless `resume=True` is
  passed programmatically — no CLI resume flag exists), and `src/verify_citations.py`
  (NCHC, appends to `runs/rag/rag-agentic-v1.verify_results.jsonl`).
- The W3 topic-14 "inclusion evidence found but not written" trace referenced in
  project handoff notes is **not** in this public repository (no raw cache, no
  per-round trace format exists yet) and cannot currently be reproduced from this
  clone. It should be treated as a regression case to be freshly captured once
  Milestone 0 tracing exists, not as an already-reproducible artifact.
