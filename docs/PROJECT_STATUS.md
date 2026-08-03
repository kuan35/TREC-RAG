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

- **M5 deep-pool + neural-rerank + hole-filled evaluation (2026-07-23)** —
  full detail in ROADMAP.md M5; headline: RRF fusion of BM25 with bge-m3
  dense-cosine reranking of the top-500 pool (`runs/retrieval/
  exp-rrf-bm25-dense.tsv`) beats the BM25 top-100 baseline on **all three
  qrels tracks even under the original (displacement-penalizing) qrels**
  (nDCG@10 mean 0.6328 → 0.6893) and, after LLM hole-filling of 829 unjudged
  pooled docs (96.9% of which judged relevant — the definitive confirmation
  that the team's earlier "deeper+rerank looked worse" was the unjudged-holes
  artifact), also wins Recall@100 on all three extended tracks. Extended
  qrels are kept strictly separate (`data/qrels/
  rag25-nchc-gptoss120b-additions.qrels` + merged variants under
  `runs/retrieval/extended_qrels/`), dual-track reported, never mixed; judge
  model (`gpt-oss-120b`) differs from all three official judges — disclosed.
  A variable-per-narrative-k cutoff (calibrated cross-encoder score ≥ 0.1,
  per-topic k 35-97, no padding) satisfies the official submission rule and
  is dev-calibrated, pending the freeze-time test-topic run.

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
- **`runs/rag/rag-agentic-v2-m2gate.jsonl`/`.trace.jsonl` (new, 2026-07-21)**:
  full 22-topic dev-set run with M2's coverage gate enabled
  (`enable_coverage_gate=True`, the new default), generated and evaluated in
  one background pipeline alongside M3's RAGDoll evaluation (see ROADMAP.md
  M2/M3 for full detail). `validate_rag_output.py`: all checks passed.
  Headline result — official sub-narrative coverage (every answer sentence
  scored against the same official per-topic nugget checklists used in both
  runs): **106/218 (48.6%) → 141/218 (64.7%)**, v1 vs. v2, as scored by the
  original keyword-based `CoverageItem` matcher. `stop_reason` distribution
  across the 22 v2 runs: `coverage_complete` ×5, `budget_exhausted_all_covered`
  ×1, `budget_exhausted_with_gaps` ×16.
  **This file is currently tracked in git alongside `rag-agentic-v1.jsonl`
  — a decision made by this session, pending the user's confirmation it
  should stay that way rather than move to a scratch/untracked location.**
- **Coverage matcher rewritten from keyword to semantic-embedding matching
  (2026-07-22)**: the original keyword scorer flagged 2 topics (37, 300) as
  apparent regressions; investigation traced this to a structural limitation
  (heavy vocabulary overlap between thematically-similar official
  sub-narratives defeating any keyword-based score, however margin-checked),
  not an actual quality drop. Fixed per literature (AutoNuggetizer/arXiv
  2504.15068 recommends semantic over keyword nugget assignment) by rewriting
  `src/coverage.py` to match via `fastembed`/`BAAI/bge-small-en-v1.5` sentence
  embeddings, keyword scoring kept as an automatic fallback. **Re-scoring all
  22 topics with the new matcher gives a more complex, honestly-reported
  picture, not a clean "problem solved"**: v1 46.3%, v2 64.7% (same v2 number,
  aggregate v1→v2 gap holds), but only 15/22 topics improved-or-held-steady
  and 7/22 now show an apparent decline (vs. 20/22 and 2/22 under the old
  scorer) — the new scorer is more sensitive in both directions, not just at
  fixing the originally-diagnosed cases. Spot-checking two newly-flagged
  topics (300, 273) confirmed genuine residual matcher misses on conceptually
  adjacent official sub-narratives — a real, literature-backed improvement,
  but not a full fix. See ROADMAP.md M2 for the complete before/after tables
  and both spot-check writeups.
- **M4 — Nemotron controller experiment (2026-07-22), verdict: not promoted**:
  `runs/rag/rag-agentic-v3-nemotron.jsonl`/`.trace.jsonl`, full 22-topic run
  with `NVIDIA-Nemotron-3-Super-120B-A12B` swapped in for `gpt-oss-120b` as
  the sole controller+writer model, otherwise identical config to `v2`
  (M1+M2 both on). `validate_rag_output.py`: all checks passed. Checked
  against 4 criteria set *before* running: coverage improvement (64.7% →
  64.2%, fair full-22-topic comparison — **not met**), fully-supported
  citation rate (38% → 39%, **met**, no drop), failure rate (0/22 → 1/22
  topics produced zero sentences — **not met**), median latency (2.77s →
  4.75s, 1.71× — **met**, narrowly). **2 of 4 met → kept `gpt-oss-120b`.**
  Notable nuance, not just a "worse model" result: on topics Nemotron didn't
  fail outright, it reached full checklist coverage within budget far more
  often (59.1% vs. 27.3% of topics) — a real completion-rate advantage
  undermined by (a) one topic where it found all evidence then stopped
  calling tools entirely (`stop_reason=no_tool_call`, a failure mode never
  seen from `gpt-oss-120b`) and (b) inconsistent latency (multiple
  60–200+ second gaps between tool calls, vs. zero such gaps anywhere in
  `gpt-oss-120b`'s 416-tool-call run) most likely reflecting this specific
  shared NCHC deployment having Nemotron less "warmed up" than the
  constantly-used `gpt-oss-120b`, not necessarily an inherent model property.
  See ROADMAP.md M4 for the full comparison table and both investigations.
  **Update (2026-07-23)**: the `no_tool_call` failure mode has since been
  observed from `gpt-oss-120b` itself (topic 213 in the v4 validation run,
  identical signature: all evidence found, then total silence) — it is a
  general shared-endpoint failure mode, not Nemotron-specific, which softens
  criterion (3) of the verdict above. A one-shot empty-response retry now
  guards every run (`run_topic()`), and demonstrably saved topic 273 in the
  v5 run. The overall "keep `gpt-oss-120b`" verdict stands (coverage and
  latency criteria unaffected).
- **M2 test-topic rework (2026-07-23) — coverage gate no longer depends on
  dev-only ground truth**: the gate's checklist now comes from LLM narrative
  decomposition (`src/checklist.py` → `data/checklists/generated-dev.jsonl`,
  `config.CHECKLIST_PATH`, the new default), which can be generated for ANY
  topic — including the 119 official test topics, which have no official
  nuggets. Official nuggets are evaluation-only now. Both test-topic-
  compatible checklist sources were validated end-to-end at 22-topic scale
  (`rag-agentic-v4-genchecklist` 51.8%, selected; `rag-agentic-v5-
  nuggetchecklist` — RAGDoll `nuggetizer create` on the M5 fused pool —
  51.4%), against v1's 46.3% (no gate) and v2's 64.7% (official-nugget gate,
  impossible on test topics). **Key structural finding: much of v2's +18pp
  was gate/scorer coupling** (gating on the very items being scored);
  the honest test-topic expectation is ~+5pp over no gate. The gate
  mechanism itself works under any checklist (v4 covered 82.7% of its own
  checklist; 16/22 topics ended fully covered vs. v2's 6/22). An inactive
  gate now prints a warning and emits a `coverage_gate_inactive` trace event
  instead of silently no-opping. See ROADMAP.md M2 for the full writeup.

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
  to today's values so nothing changes unless a caller opts in.
  `run_topic()` already accepted `model`; `main()` gained the same parameter
  2026-07-22 (for M4's controller comparison) so a full 22-topic run can swap
  models without editing code. Verified via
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
- **Passage selection (M1, added 2026-07-21, confirmed against a real
  live-API run)**: `src/passages.py` chunks a document into ~512-word
  overlapping chunks and scores them against the query with BM25, replacing
  the old fixed-300-character prefix in `_snippet()`/`run_search_climbmix()`
  (`src/rag_tools.py`, the path actually exercised every run) and
  `initial_evidence_packet()` (`src/rag_baseline.py`, exercised only when a
  Retrieval-task cache is present — not the case in this clone). Selected
  passages are ordered highest-BM25-score first, not document order.
  `search_climbmix` tool calls now emit a `passage_selection` trace event per
  document (offset/score/reason). Verified via an offline synthetic-document
  check, the stubbed smoke test, and one real live-API run (topic 14, run_id
  `m1-live-smoke-topic14`) that surfaced real passage offsets well past
  character 300 (e.g. 33908, 87134) and still passed
  `validate_rag_output.py`. That same live run is also a real example of the
  M2 failure mode: it gathered evidence across 6 search/fetch cycles, then
  ran out of its round budget partway through writing
  (`stop_reason=budget_exhausted_with_gaps`) without ever writing about a
  topic (equipment/training) it had just fetched a document for — see
  ROADMAP.md M1/M2. **Not done**: a larger-scale before/after
  citation-verification regression comparison (deferred, see ROADMAP.md M1);
  `fetch_doc`'s full-text return and the separate 4,000-character tool-result
  truncation are unchanged (out of M1's scope, see Known Limitations below).
- **Coverage checklist + retrieval-gap gate (M2, added 2026-07-21, confirmed
  against a real live-API run)**: `src/coverage.py` builds a `CoverageItem`
  checklist per topic directly from the official nugget file
  (`data/nuggets/rag25-dev-nuggets.jsonl`, vendored from `trec-rag-data`) —
  one item per official `mapped_sub_narrative`, `vital`/`okay` importance from
  the nuggets themselves. Matching new evidence/sentences to an item is now
  (2026-07-22) primarily **semantic**: `fastembed`/`BAAI/bge-small-en-v1.5`
  sentence embeddings, cosine similarity with a minimum score and minimum
  lead over the runner-up, replacing the original IDF-weighted lexical
  scoring (kept as an automatic fallback if the embedding model fails to
  load) — see the "Coverage matcher rewritten" entry under Verified Baselines
  above and ROADMAP.md M2 for why and the full before/after analysis.
  `run_topic()`
  now: (1) removes `search_climbmix`/`fetch_doc` from the tool schema
  entirely once too few rounds remain to both search and write up what's
  already found (a hard API-level constraint, not a prompt suggestion), and
  (2) **rejects `finish_answer`** while any vital item still has evidence
  sitting unwritten, only allowing the run to end once every vital item is
  answered or explicitly marked `blocked` (never searched successfully).
  `enable_coverage_gate=True` is now the default (the one exception to
  M0/M1's "defaults unchanged" pattern, since changing behavior is the
  point) — `enable_coverage_gate=False` remains available for comparison.
  **Live-API result (topic 14, same topic run with the gate off vs. on)**:
  official sub-narrative coverage went from 5/9 to 9/9 (including
  "Inclusion in sports" — the exact aspect dropped in the original
  documented regression), at the cost of more sentences (8→11) and
  references (3→5), using the same 20-round budget in both runs. A new
  finding from this same run — full coverage reached at round 19 of 20, but
  `finish_answer` never actually called before the budget ran out — led to
  a new, more precise `stop_reason` (`budget_exhausted_all_covered`,
  `src/trace.py`) distinguishing "ran out of time but nothing left unanswered"
  from genuine unanswered gaps. **Not done**: the full 22-topic dev-set run
  with the gate on (this round tested topic 14 only); a formal
  `ControllerDecision`/`RETRIEVAL_GAP`/`COVERAGE_GAP` enum (the three states
  actually needed were implemented directly rather than as a separate
  abstraction — see ROADMAP.md M2).
- **RAGDoll evaluation adapter (M3, single-topic smoke test, 2026-07-21)**:
  [RAGDoll](https://github.com/castorini/RAGDoll) (pinned
  `1f0671908ab6dc581a61648463e3566ba413b480`) cloned into an independent
  environment outside this repo (`/tmp2/intern/kuan/RAGDoll`, its own
  `.venv-ragdoll`). RAGDoll's judge commands shell out to an external `pi`
  agent CLI ([earendil-works/pi](https://github.com/earendil-works/pi),
  pinned `9e7582aa03e54f410fa9688197a3b64514e93400`, cloned to
  `/tmp2/intern/kuan/pi`), defaulting to `openai-codex/gpt-5.5` — a separate
  model path from our NCHC setup. Registered our NCHC `gpt-oss-120b` endpoint
  as a custom OpenAI-compatible provider (`nchc/gpt-oss-120b`) via
  `~/.pi/agent/models.json`-equivalent config, kept inside our own workspace
  via `PI_CODING_AGENT_DIR=/tmp2/intern/kuan/.pi-agent` rather than the
  default (outside our permitted path). `ragdoll doctor --probe`: confirmed
  working end-to-end. `src/ragdoll_adapter.py` (new, in this repo) bridges a
  real schema mismatch — RAGDoll's answer reader expects top-level
  `qid`/`topic_id`/`query`/`topic`, not our schema's nested
  `metadata.narrative_id`/`metadata.narrative` — by copying those fields up
  without altering anything else, so the row still passes
  `validate_rag_output.py` unchanged. Full pipeline run on topic 14 from the
  tracked `runs/rag/rag-agentic-v1.jsonl`: `resolve-references` (real
  Pyserini/ClimbMix API) → `support judge` (real NCHC-backed judge) →
  `assemble` → `metrics` (`hard_precision`/`hard_recall` 0.833, weighted
  precision/recall 0.917). Compared against this repo's own
  `verify_citations.py` verdicts for the same topic: 5/7 sentences agree,
  1/7 disagree, 1/7 RAGDoll judge output was unparseable. **Not done**:
  `umbrela judge`/`nuggetizer assign`/`arena compare-all`; the 22-topic
  rollout (deferred, to run jointly with M2's full dev-set pass).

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
  (now a `candidate_k` parameter, not a hardcoded constant). Its snippets, and
  every live `search_climbmix` call's snippets, are now BM25-scored passages
  rather than a fixed 300-character prefix (M1, see Current Architecture
  above) — the fixed-300-char fallback still applies only when no query is
  given, or the document produced no chunks to score.
- Any tool result returned to the model (search results or fetched document) is
  serialized and truncated to the first **4,000 characters** before being appended
  to the conversation (`rag_baseline.py`) — unchanged by M0.
- `MAX_TOOL_ROUNDS = 20` (now a `max_tool_rounds` parameter, default unchanged) is
  still a hard cap, not a validated stopping policy, but M2 (see Current
  Architecture above) now acts on it: search/fetch are removed from the tool
  schema once too few rounds remain, and `finish_answer` is rejected while
  vital coverage items are unwritten. `stop_reason=coverage_complete` is
  consequently now a real guarantee (every vital item answered or explicitly
  blocked), not just a proxy for "the agent called `finish_answer`" like it
  was after M0 alone. This has only been confirmed on one topic (14) with the
  gate on, not the full 22-topic dev set.
- `CoverageItem` matching (`src/coverage.py`), even after the 2026-07-22
  semantic-embedding rewrite, still under-counts on topics whose official
  sub-narratives are conceptually close to each other (confirmed on topics
  300 and 273 — see ROADMAP.md M2's "Spot-checked two of the newly-flagged
  decline topics"). This is a structural limitation of fast/local/non-LLM
  matching, not a bug; RAGDoll's LLM-judged nuggetizer (M3) is more accurate
  for topic-by-topic precision but too slow/costly to run in the live
  generation loop.
- No dense/hybrid retrieval, no Tau integration, and no UI exist in the
  tracked code. `docs/agentic-rag-literature-review.md` discusses these as
  future directions only. (RAGDoll evaluation *is* now integrated — M3, see
  Current Architecture above — this bullet is about generation/retrieval
  methods, not evaluation tooling.)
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
