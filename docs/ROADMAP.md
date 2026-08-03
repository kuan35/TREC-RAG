# TREC RAG 2026 Roadmap

## How to read this document

- **Deadline context**: official test topics were released 2026-07-06/07;
  submission deadline is **2026-08-08** (per the team's W2 deck). As of this
  update (2026-07-21), ~18 days remain. Every milestone below carries a
  **priority tier** decided with the project owner on 2026-07-21, given that time
  budget:
  - **P0** — push on these before the deadline, in order. All directly improve
    *answer quality* (the Agentic RAG output), which is this repo's unique scope.
  - **P1** — attempt only if P0 finishes with time to spare.
  - **P2** — explicitly deferred past 2026-08-08.
  - **Gate** — not a priority tier; a mandatory checklist that must run immediately
    before any official test-topic submission, regardless of which other
    milestones are finished.
- **Why retrieval-depth experiments (BM25 100/200/500, dense, hybrid, SPLADE,
  Query2doc) are P1, not P0**: teammates (Hsiang Wei, 蕭意臻, 吳少華, 謝佩茹, and this
  user's own earlier W2 work) are already independently running exactly these
  experiments on the Retrieval task — see their W2/W3 weekly reports. Duplicating
  that here would waste the scarce time before 8/8. This repo's distinct
  contribution is the **Agentic RAG / answer-generation** side (tracing, passage
  selection, coverage, controller comparison), which nobody else on the team is
  currently working on — so that is where this roadmap concentrates near-term
  effort. If/when a teammate's retrieval improvement (e.g. the rerank-only fusion
  result, see docs/PROJECT_STATUS.md) stabilizes, this repo's job is to adopt it,
  not to re-derive it.
- Each milestone lists `Status`: `not_started` / `in_progress` / `blocked` /
  `completed`. **Only mark `completed` once the Evidence/test command has actually
  been run and passed** — do not mark a milestone completed based on a plan alone.

## Priority tier summary

| # | Milestone | Tier | Status |
| --- | --- | --- | --- |
| M0 | Observability: config parameterization + structured trace | P0 | complete (stubbed + live-API verified) |
| M1 | Passage selection (replace fixed 300-char snippet) | P0 | not_started |
| M2 | Coverage checklist & retrieval-gap stopping gate | P0 | not_started |
| M3 | RAGDoll evaluation adapter | P0 (smoke test) | not_started |
| M4 | Nemotron controller comparison | P0 | not_started |
| M5 | BM25 depth / dense / hybrid retrieval experiments | P1 | not_started |
| M6 | Tau agent-harness compatibility spike | P2 | not_started |
| M7 | Streamlit trace-replay UI | P2 | not_started |
| M8 | Multi-agent passage workers | P2 (deferred) | not_started |
| Gate | Development/test freeze protocol | Gate | not_started |

---

## M0 — Observability: config parameterization + structured trace

**Tier**: P0 (do first — everything else needs this to be measurable/debuggable)
**Status**: complete for this round's scope (2026-07-21) — confirmed against
both a stubbed smoke test and one real live-API topic; two sub-items
explicitly deferred (see below)

**Goal**: Turn today's fixed constants into parameters, and add a structured,
append-only trace so a run's behavior (and why it stopped) can be inspected
after the fact instead of only seeing the final answer.

**Done (2026-07-21)**:
- `candidate_k`, `max_tool_rounds`, `default_search_hits` are real parameters
  on `run_topic()`/`main()` (`src/rag_baseline.py`) and `dispatch_tool_call()`
  (`src/rag_tools.py`), all defaulting to their previous hardcoded values
  (20/20/20) — confirmed behavior-preserving.
- `run_id` (and `run_desc`) are real parameters on `run_topic()`/`main()`.
  Output path and trace path are both derived from `run_id`
  (`runs/rag/<run_id>.jsonl` / `runs/rag/<run_id>.trace.jsonl`), so two
  different configurations can no longer silently overwrite each other's RAG
  output — this fixes the collision risk for the Agentic RAG side specifically
  (the Retrieval-side `cache/raw/<qid>.json` collision is separate, lower
  priority, and still open — see PROJECT_STATUS.md).
- `src/trace.py`: `TraceWriter` (append-only JSONL, one file per run) /
  `NullTracer` (no-op default). `run_topic()` now emits `tool_call`,
  `model_response`/`model_error`, and exactly one terminal `run_end` event per
  topic, each with `run_id`/`narrative_id`/`seq`/`round`/`event_type`/
  `timestamp`, plus `action`/`query`/`docids`/`latency`/`error` where
  applicable. `stop_reason` on `run_end` is one of `coverage_complete`,
  `budget_exhausted_with_gaps`, `no_tool_call`, `model_error`, `cancelled`.
  A single topic's model error (or any unexpected exception) now writes a
  terminal trace event and returns `None` instead of crashing the rest of the
  batch — previously an uncaught `NCHCError` deep in one topic would have
  taken down the entire 22-topic run.
- Never stores chain-of-thought/headers/secrets — only structural fields
  above.
- **Verified via a stubbed, zero-network smoke test** (no real API/credential
  touched): 5 scenarios (`coverage_complete`, `budget_exhausted_with_gaps`,
  `no_tool_call`, `model_error`, and a custom `run_id`) each produced a
  parseable trace file with exactly one correctly-labeled `run_end` event; the
  `coverage_complete` scenario's output additionally passed
  `validate_rag_output.py` unchanged; the custom-`run_id` scenario confirmed
  the real tracked `runs/rag/rag-agentic-v1.jsonl` was never touched (mtime
  unchanged) and no default trace file was created. Full existing validator
  suite (`compileall`, `validate_run.py`, `evaluate.py`,
  `validate_rag_output.py`) re-run afterward with identical results to before.

**Explicitly deferred (not attempted this round)**:
- `controller_model`/`writer_model` split: today's loop is a single model
  doing search/fetch/write/finish decisions together — there is no separate
  "writer" call yet to give its own model parameter. Splitting the loop is an
  architecture change, not a parameterization change; it belongs to M4
  (Nemotron), which already plans exactly this split.
- `retry_count` is always `None` in trace events — `retriever.py`'s and
  `NCHCClient.chat()`'s retry loops are internal and don't currently expose an
  attempt count to the caller. Exposing it would mean changing their return
  contracts, which other callers (`run_baseline.py`) also depend on — judged
  too invasive to do as a drive-by change here. Left as a known gap.
- `coverage_state`/`reason_code` are always `None` on trace events — nothing
  to populate them with until M2's coverage checklist exists.

**Planned changes**: (superseded by Done/Deferred above — kept for the
original acceptance criteria below)

**Acceptance criteria**: a run on ≥1 topic produces both the unchanged official
JSONL output (still passes `validate_rag_output.py`) and a parseable trace file
with a terminal event; `stop_reason` is populated and matches what actually
happened. **Met, twice over**: the stubbed smoke test (5 scenarios), and one
real live-API run on topic 14 (`gpt-oss-120b` via NCHC, real Pyserini
`search_climbmix`/`fetch_doc` calls, run under a `m0-live-smoke-topic14`
run_id so the tracked `runs/rag/rag-agentic-v1.jsonl` was never touched).
The live run: 18 rounds, 20 trace events, exactly one `run_end` with
`stop_reason=coverage_complete`, 9 answer sentences / 6 references, passed
`validate_rag_output.py` unchanged. Real per-round latencies were captured
(search ≈2–3s, fetch ≈0.5–0.7s, add_sentence/finish_answer ≈0 — no network
call). Test artifacts were moved out of the repo into the scratchpad dir
after inspection (not committed, not gitignored by pattern, so kept out of
the tracked tree entirely rather than relying on `.gitignore`).

**Evidence / test command**: `python src/validate_rag_output.py <output>`
(passing on both the stubbed and live outputs); the stubbed smoke test script
and the live-run wrapper script (see AGENTS.md session log — neither is part
of the repo, since there's no test framework here yet to hang them off of).

**Dependencies**: none — this is the foundation for M1/M2/M4.

**Next smallest action**: start M1 (passage selection) — M0's foundation is
now validated against real model behavior, not just synthetic scenarios.

---

## M1 — Passage selection (replace fixed 300-char snippet)

**Tier**: P0
**Status**: not_started

**Goal**: Stop truncating every document to its first 300 characters
(`_snippet`/`initial_evidence_packet` in `src/rag_tools.py` / `rag_baseline.py`).
A relevant passage later in a document is currently invisible to the agent —
this is a plausible contributor to missed evidence, independent of the
stopping-policy gap M2 addresses.

**Planned changes** (pipeline): document full text → split into ~512-token
chunks with ~64-token overlap → score chunks against the query/narrative →
select the top 1–3 passages per document → show the agent only the selected
passages, not a fixed character prefix.
**Trace fields to add** (feeds into M0's trace): `docid`, `passage_offset`,
`passage_score`, `selection_reason`, whether the underlying `fetch_doc` call
succeeded.

**Acceptance criteria**: on a small held-out set of topics, manually confirm
that a document's relevant content past character 300 is now surfaced (spot
check against a known case) and that citation-verification support rate does
not regress vs. today's 60.8%/34.0%/5.3% baseline.

**Evidence / test command**: re-run citation verification on the same topics
before/after and compare verdict distributions; manual inspection of selected
passages for 2–3 topics.

**Dependencies**: M0 trace fields (to record passage selection decisions).

**Next smallest action**: implement the chunker + a simple lexical (not neural)
passage scorer first, wire it into `initial_evidence_packet` only (leave
`fetch_doc`'s full-text return alone initially), and compare snippet quality
manually on topic 14 before touching the rest of the pipeline.

---

## M2 — Coverage checklist & retrieval-gap stopping gate

**Tier**: P0
**Status**: not_started

**Goal**: Replace "search/read/write improvised round by round, stop at 20 or
`finish_answer`" with an explicit per-narrative checklist, so the agent
prioritizes writing already-found evidence over endless searching, and a
documented regression case (below) becomes a real automated test.

**Update (2026-07-21)**: the official upstream `trec-rag-data` repo has
`development-data/rag25-dev-nuggets/rag25-dev-nuggets.jsonl` — one entry per
RAG25 dev topic (22 total), each already broken into nuggets grouped by
`mapped_sub_narrative` with an `importance` rating (`vital`/`okay`). **Use this
as the primary source for `CoverageItem`s instead of inventing our own
narrative-decomposition heuristic** — it's official, human-curated ground
truth, not a guess. Pinned local copy:
`/tmp2/intern/kuan/reference/trec-rag-data` @ `1de1b22ac7f9936be7e42c9e70d576cc9cb83770`.

**Planned changes**:
- Before the agent starts, build `CoverageItem` entries directly from that
  topic's official nuggets: one `CoverageItem` per distinct
  `mapped_sub_narrative`, `importance` taken from the nuggets' own
  `vital`/`okay` rating (a sub-narrative is `vital` if any of its nuggets are),
  plus `id`, `question` (the sub-narrative text), `status` (`unsearched` /
  `evidence_found` / `answered` / `blocked`), `supporting_docids`. Fall back to
  narrative-text decomposition only for any future topic without official
  nugget coverage.
- `ControllerDecision`: `action`, `target_item_id`, `query`, `docid`,
  `reason_code`, `confidence`.
- Classify each open item as `RETRIEVAL_GAP` (no evidence yet — search/fetch
  allowed), `COVERAGE_GAP` (evidence found, not yet written — writing is
  prioritized over further search), or `ANSWER_COMPLETE`.
- Only call `finish_answer` once every vital item is `answered`.
- When remaining rounds ≤ (unwritten evidenced items + 1), force
  synthesis-only mode: write from existing evidence, no further search/fetch.
- Leave genuinely unfindable items `blocked` with an explicit reason rather than
  looping forever.

**Regression test — topic 14 "inclusion"**, now confirmed from two independent
sources: (a) this user's own W3 report / `runs/rag/trace_topic14_gptoss.txt`
(round-by-round trace, not currently in this repo), and (b) **the official
upstream nugget file**, which lists topic 14's 9 official sub-narratives:
"Societal impact of sports," "Athlete compensation issues," **"Inclusion in
sports"** (14 nuggets, all `vital`: racial/gender/disability/sexuality/class
inclusion, Title IX, adaptive sports, LGBTQ+/trans participation policies),
"Sports and cultural influence," "Advancements in sports equipment," "How
equipment affects sport popularity," "Innovations in athlete training," "Role
of athlete mindset changes," "Business influences in sports." In the traced
run, the agent searched `"diversity equity inclusion"` at round 15 and read a
full document at round 16 — evidence was found — but then wrote sentences for
two *different* aspects (business at R17, popularity at R19) before the
round-20 cap, and never converted the inclusion evidence into an
`add_sentence` call. Inclusion — an official `vital` sub-narrative — was
silently missing from the final answer. This is explicitly **not** a retrieval
failure (evidence was found and read) — it is exactly the coverage/
stopping-policy gap this milestone targets. Once M0's trace format exists,
this trace should be regenerated and kept as a fixture; the acceptance
criterion is that a coverage-checklist-equipped agent run on topic 14 answers
every `vital` official sub-narrative (or explicitly marks a genuinely-
unfindable one `blocked`, never silently drops it).

**Evidence / test command**: re-run topic 14 (and the full 22-topic dev set)
with the checklist enabled; check every narrative aspect ends `answered` or
`blocked` (never silently missing), via the trace.

**Dependencies**: M0 (trace/stop_reason fields to record `CoverageItem` state
transitions).

**Next smallest action**: write a small script that parses topic 14's entry
from `reference/trec-rag-data/.../rag25-dev-nuggets/rag25-dev-nuggets.jsonl`
into a `CoverageItem` list fixture — this is now a direct parse of official
data, not manual reconstruction, and turns the regression case into a
concrete, checkable test input.

---

## M3 — RAGDoll evaluation adapter

**Tier**: P0 for a single-topic smoke test; full 22-topic rollout may spill
into P1 depending on remaining time.
**Status**: not_started (one teammate's report already lists this as pending)

**Goal**: An independent, standard evaluation signal for whether M1/M2 actually
improved answer quality — today's only quality signal is the in-house citation
verifier (60.8%/34.0%/5.3%), which has no external cross-check.

**Planned changes**:
- Use an independent environment with a pinned [RAGDoll](https://github.com/castorini/RAGDoll)
  commit; do not modify this repo's official output to fit RAGDoll's input shape.
- Build an adapter that materializes RAGDoll's required input from the existing
  `runs/rag/rag-agentic-v1.jsonl`.
- Order: (1) one-topic materialize/support smoke test, (2) all 22 dev topics,
  (3) compare RAGDoll's support verdicts against this repo's own
  `verify_citations.py` verdicts, (4) add nugget/coverage evaluation using the
  **official** `rag25-dev-nuggets.jsonl` (see M2 update above) as the fixed
  rubric/nugget source reused across every system/version compared — do not
  generate a separate ad-hoc rubric per system.
- Final submission format is still governed by
  [trec-rag-skills](https://github.com/TREC-RAG/trec-rag-skills), not RAGDoll.

**Acceptance criteria**: the one-topic smoke test materializes and produces a
RAGDoll verdict without modifying tracked output files; sentence–citation
judged-pair count from RAGDoll matches this repo's own count (209, currently).

**Evidence / test command**: RAGDoll's own CLI/output on the smoke-test topic,
committed nowhere but recorded in AGENTS.md.

**Dependencies**: none technically, but most useful once M1/M2 land so there is
a "before/after" to compare.

**Next smallest action**: clone RAGDoll into an independent environment, pin its
commit, and read its expected input schema — no adapter code yet.

---

## M4 — Nemotron controller comparison

**Tier**: P0 (cheap experiment — swapping a model ID behind the existing
`NCHCClient`, no architecture change required)
**Status**: not_started

**Goal**: Check whether `NVIDIA-Nemotron-3-Super-120B-A12B` (NVIDIA positions it
for agent/tool-use/RAG workloads) makes a better controller than `gpt-oss-120b`,
via the existing NCHC OpenAI-compatible API — no local checkpoint download.

**Planned changes**:
- Split model roles: `controller` (candidate: Nemotron), `writer` (stays
  `gpt-oss-120b` for this first pass), `coverage_judge`, `citation_judge` (stay
  fixed).
- Smoke test on topics 14 and 31 only first: model availability, chat, tool
  call, JSON argument parsing, `cited_docids` array/string normalization
  (already implemented — verify it still triggers correctly), latency/retry
  behavior.
- Only after the smoke test passes, run all 22 dev topics.
- Report: structural validity (`validate_rag_output.py`), coverage, citation
  support rate, finish rate, rounds used, tool errors, latency, retries.

**Acceptance criteria (promotion)**: coverage improves by ≥5 percentage points;
fully-supported citation rate drops by ≤3 points; failure rate does not exceed
`gpt-oss-120b`'s; median latency ≤2× `gpt-oss-120b`'s. If not met, keep
`gpt-oss-120b` — a larger/newer model name is not automatically better.
Do not assume `NCHC_API_KEY`/a second key already work for this model; check
availability via the smoke test before committing time to the full run.

**Evidence / test command**: the 2-topic smoke test log, then the full 22-topic
comparison table (coverage/support/finish/rounds/errors/latency) for
`gpt-oss-120b` vs. Nemotron.

**Dependencies**: M0 (trace makes the comparison table possible without manual
log-scraping); benefits from M1/M2 being in place so the comparison reflects
the improved pipeline, but can start independently if time is short.

**Next smallest action**: call NCHC's `/models` (only once the user has
confirmed the real key in `.env.local` is meant to be used for live calls) to
confirm `NVIDIA-Nemotron-3-Super-120B-A12B` is actually available before
planning further.

---

## M5 — BM25 depth / dense / hybrid retrieval experiments

**Tier**: P1 (teammates are already actively running these experiments on the
Retrieval task — see docs/PROJECT_STATUS.md's "Team-Reported Results" section;
avoid duplicating their work before 8/8)
**Status**: not_started

**Goal**: If time remains after P0, or once a teammate's retrieval improvement
stabilizes, evaluate deeper/denser candidate pools for this repo's own BM25
baseline and, if useful, feed a better candidate pool into the Agentic RAG loop.

**Known risk to design around** (from 蕭意臻's W3 report): retrieving a deeper
BM25 pool (top-500) and reranking down to a new top-100 displaced 74.73% of the
original top-100's relevant-candidate occurrences and made scores worse — depth
alone is not a safe win; candidate displacement must be controlled for (e.g. via
retention-constrained promotion, or keeping the original pool and only
appending/reranking rather than replacing it).

**Planned changes**:
- BM25 `k` ∈ {100, 200, 500}, each with its own cache identity (backend, index,
  query hash, `k`, model revision), run id, and output directory — fixes the
  collision risk noted in PROJECT_STATUS.md's Known Limitations.
- If the official API exposes a full-corpus dense endpoint: test independent
  dense retrieval at the same `k` values.
- Otherwise: BM25 candidate pool + `BAAI/bge-reranker-v2-m3` neural reranking —
  documented explicitly as **neural reranking**, never as full-corpus dense
  retrieval.
- Hybrid: BM25 ∪ dense, docid dedupe, RRF `k0=60`, truncate to final top 100.
- Development topics only.

**Acceptance criteria (promotion)**: mean Recall@100 improves over BM25-100, and
mean nDCG@10 does not regress by more than 0.02 absolute, reported separately
against all three UMBRELA qrels.

**Evidence / test command**: `src/evaluate.py` against each qrels file, for each
candidate configuration.

**Dependencies**: none for this repo's own re-run, but check in with the team
first (吳少華/謝佩茹/蕭意臻/Hsiang Wei) to avoid re-deriving a result they've
already produced.

**Next smallest action**: read the team's rerank/fusion numbers already in
PROJECT_STATUS.md and decide, with the team, which specific gap (if any) this
repo should independently fill rather than re-testing what's already been tried.

---

## M6 — Tau agent-harness compatibility spike

**Tier**: P2 (deferred past 2026-08-08)
**Status**: not_started

**Goal**: Evaluate whether Tau (a general coding-agent harness, not a RAG
framework) is worth adopting for event-first design ideas.

**Planned changes**: independent `.venv-tau` (Python 3.12+, never touching the
baseline `.venv`); spike scope limited to topics 14 and 31; wrap
`search_climbmix`/`fetch_doc`/`add_sentence`/`finish_answer` as typed tools;
evaluate `AgentHarness`, event stream, durable JSONL session, custom
OpenAI-compatible provider; map Tau events onto this repo's `TraceEvent` shape
from M0. Do not rewrite the main pipeline to depend on Tau. If official output
shape, `EvidenceLog` guarantees, trace completeness, or tool safety can't be
preserved under Tau, adopt only the event-first design ideas, not the runtime.

**Acceptance criteria**: a working 2-topic spike that still passes
`validate_rag_output.py`, with a clear yes/no recommendation.

**Evidence / test command**: spike output validated the same way as the main
pipeline.

**Dependencies**: M0 (trace shape to map onto).

**Next smallest action**: none planned before 2026-08-08.

---

## M7 — Streamlit trace-replay UI

**Tier**: P2 (deferred past 2026-08-08)
**Status**: not_started

**Goal**: A read-only UI for replaying M0's trace files, for debugging and
demoing — not a live agent control panel.

**Planned changes**: v1 only reads completed JSONL traces (no live agent
launch); displays experiment/topic selector, coverage checklist, tool timeline,
retrieval query, docid/rank/score/passage, EvidenceLog, public decision reason
codes, final answer/citations, stop reason, RAGDoll metrics, v1/v2 comparison;
never displays private chain-of-thought or secrets; binds only to
`127.0.0.1:8501` (never `0.0.0.0`), reached via SSH port forwarding; tolerates
interrupted/truncated traces.

**Acceptance criteria**: replays a real trace end-to-end without crashing on a
truncated file.

**Evidence / test command**: manual UI walkthrough on one complete + one
truncated trace file.

**Dependencies**: M0 (needs trace files to replay).

**Next smallest action**: none planned before 2026-08-08.

---

## M8 — Multi-agent passage workers

**Tier**: P2 — **explicitly deferred, listed as an option only, not to be
implemented before the deadline**
**Status**: not_started

**Goal (future option, not a current plan)**: a Router (checks whether a gap is
really `RETRIEVAL_GAP`) → Passage workers (each reads a small number of
passages, returns evidence + docid) → Orchestrator (merges evidence across
sub-questions) → Evaluator (coverage checker + RAGDoll) → Optimizer (rewrites
unsupported/missing content) pipeline, per general agentic-RAG survey patterns
(reflection, planning, tool use, routing, orchestrator-worker,
evaluator-optimizer).

**Explicit caution**: do not jump straight to 100–200 parallel agents each
reading one document. If this is ever picked up, first shrink candidates to
~10–20 passages via M1's passage selection, then evaluate whether parallel
workers measurably improve coverage over the single-agent loop before investing
further.

**Dependencies**: M1 (passage selection), M2 (coverage checklist), M3 (RAGDoll,
to actually measure whether it helped).

**Next smallest action**: none — do not start before 2026-08-08.

---

## Gate — Development/test freeze protocol

**Not a priority tier — a mandatory checklist before any official test-topic
run**, regardless of which of M0–M8 above are finished by 2026-08-08.

**Rules**:
- All parameter/prompt/retrieval/controller comparisons use development topics
  only, never the official test topics, until frozen.
- Once a configuration is selected, produce a machine-readable run manifest:
  Git SHA, dependency versions, model IDs, prompt hashes,
  retrieval/index/cache revision, thresholds, seed, upstream commits used. The
  manifest must never contain keys/secrets.
- Only after freezing does the official test-topic run happen.
- Test-topic results must never be used to retune parameters afterward.
- Preserve the frozen config and full provenance alongside the test-topic
  output once it's produced.
- **⚠️ Retrieval-task compliance requirement discovered 2026-07-21** (upstream
  `retrieval-task.md`, updated 2026-07-18 — see docs/PROJECT_STATUS.md
  Snapshot): the official final Retrieval submission must use a **variable
  per-narrative `k`**, not a fixed depth, and must not pad to conventional
  depths like 100. This repo's `bm25-narrative-top100.tsv` (and, per the team's
  W2/W3 decks, everyone else's fixed-top-100 experiments) is fine for
  development-time tuning against the dev qrels, but **cannot be submitted
  as-is** — a per-narrative depth-selection step (e.g. a relevance-score
  cutoff or confidence threshold deciding how many of the ranked candidates to
  keep per topic) must be added before the official test-topic run. This
  applies regardless of which retrieval method (BM25/rerank/dense/hybrid)
  ends up being used, and regardless of who on the team owns the final
  Retrieval submission — flag it to them if it isn't already known.
- Test topics themselves must come only from the official `trec-rag-data` repo
  (119 narratives, `rag2026-0`..`rag2026-118`), used verbatim, never reordered.

**Acceptance criteria**: a manifest exists and is committed (without secrets)
before the first official test-topic run; the run that gets submitted matches
exactly what the manifest describes.

**Next smallest action**: draft the manifest schema once M0–M4 (or whatever
subset is actually done) stabilizes — this cannot be finalized today since the
configuration it should describe doesn't exist yet.
