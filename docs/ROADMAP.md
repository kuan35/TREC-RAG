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
| M0 | Observability: config parameterization + structured trace | P0 | complete (stubbed + live-API verified; empty-response retry + seed param added 2026-07-23) |
| M1 | Passage selection (replace fixed 300-char snippet) | P0 | complete (BM25, stubbed + live-API verified) |
| M2 | Coverage checklist & retrieval-gap stopping gate | P0 | complete, reworked test-topic-first 2026-07-23 (generated checklist default; two source variants validated at 22-topic scale) |
| M3 | RAGDoll evaluation adapter | P0 (smoke test) | complete: single-topic smoke test + full 22-topic support/nuggetizer run, all live NCHC + real Pyserini |
| M4 | Nemotron controller comparison | P0 | complete 2026-07-22: verdict = keep gpt-oss-120b (2/4 pre-committed criteria); split variant dropped |
| M5 | Retrieval: deep pool + neural rerank + hole-filling + variable-k | P0 (elevated from P1, 2026-07-22) | complete on dev 2026-07-23; addendum 2026-07-24: new champion RRF(BM25, MiniLM-head) 0.7404/0.7415 dual-track (+5pp), variable-k re-swept (τ=0.3 provisional); test-topic run waits for freeze |
| M6 | Tau agent-harness compatibility spike | P2 | not_started |
| M8 | Multi-agent passage workers | P2 (deferred) | not_started |
| Gate | Development/test freeze protocol | Gate | not_started (M2 test-topic gap resolved; manifest draft is the remaining blocker) |

*(M7 — Streamlit trace-replay UI — removed 2026-07-21, not needed right now;
numbering intentionally left as-is rather than renumbering M8.)*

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
**Status**: complete for this round's scope (2026-07-21) — code done, verified
both offline and against one real live-API topic; a larger-scale before/after
citation-verification comparison is a deliberately deferred follow-up (see below)

**Goal**: Stop truncating every document to its first 300 characters
(`_snippet`/`initial_evidence_packet` in `src/rag_tools.py` / `rag_baseline.py`).
A relevant passage later in a document is currently invisible to the agent —
this is a plausible contributor to missed evidence, independent of the
stopping-policy gap M2 addresses.

**Important scoping correction found while implementing**: `initial_evidence_packet`
is only exercised when `cache/raw/<qid>.json` exists (populated by
`run_baseline.py`'s Retrieval task run). This repo's clone has no such cache
(see PROJECT_STATUS.md's Reproducibility Gaps), so in practice
`initial_evidence_packet` currently gets an empty candidate list every time —
its snippet truncation is dormant code in this environment, even though it
would matter in a full deployment with the cache present. The code path that
is actually exercised every real run is `_snippet()`/`run_search_climbmix()` in
`src/rag_tools.py` (used whenever the agent calls the `search_climbmix` tool —
confirmed active in M0's live topic-14 test, which issued 3 real
`search_climbmix` calls). Both paths were implemented and fixed, but
`search_climbmix`'s snippet was the priority given this finding.

**Done (2026-07-21)**:
- `src/passages.py` (new): `chunk_text()` splits text into ~512-word chunks
  with ~64-word overlap (word-count approximates token-count; no tokenizer
  dependency added). `select_passages()` scores chunks against a query with
  BM25 (k1=1.5, b=0.75), IDF computed within the document's own chunks (this
  is a "pick the best chunk(s) of one document" problem, not corpus-level
  retrieval, so corpus-wide IDF isn't the right statistic). Returns up to
  `max_passages` chunks, highest-scoring first — deliberately not document
  order, per the "lost in the middle" effect (see
  docs/agentic-rag-literature-review.md's new "Passage/chunk selection"
  section for full citations). Falls back to document-order chunks if
  nothing matches lexically, so the agent still sees *something*.
- `src/rag_tools.py`: `_snippet()` now takes a `query` and returns
  `(snippet_text, passages)`; when a query is given, the snippet is built
  from `select_passages()`'s top chunks instead of a 300-char prefix.
  `run_search_climbmix()` emits a `passage_selection` trace event per
  document (docid, query, and each selected passage's offset/score/reason).
  `run_fetch_doc()` deliberately left untouched (see below).
- `src/rag_baseline.py`: `initial_evidence_packet()` gained the same
  `query`/`tracer`/`qid` wiring for when a retrieval cache *is* present in a
  future deployment; `run_topic()` passes the topic's `narrative` as the
  query for this path.
- Literature check done before implementing (per user request) — see
  docs/agentic-rag-literature-review.md's new section: fixed-size
  overlapping chunking is standard baseline practice; BM25 is the
  established "simple lexical, not neural" scorer for exactly this problem;
  "lost in the middle" (Liu et al., arXiv 2307.03172) motivates
  highest-score-first ordering; semantic/query-adaptive chunking and
  positional-bias-aware context assembly are noted as plausible future
  upgrades, not needed for this increment.

**Explicitly not touched this round**: `fetch_doc`'s returned text (the model
already gets the full document when it explicitly asks for one — that's a
deliberate design choice, not a truncation bug); the separate 4,000-character
serialized-tool-result cutoff in `rag_baseline.py` (a different, already-documented
limitation, out of M1's scope). This ROADMAP's original
"whether the underlying `fetch_doc` call succeeded" trace field wasn't added
separately — a failed `fetch_doc` already surfaces via the existing M0
`tool_call` event's `error` field, so a duplicate field wasn't needed.

**Verified so far (stubbed, zero-network)**: extended the M0 smoke test with
an offline BM25 sanity check (a synthetic document mixing several topics,
including an "inclusion" passage) — `select_passages` correctly picked only
the chunks that actually discuss inclusion, ignoring unrelated chunks in the
same document. The scripted 5-scenario smoke test now also asserts
`passage_selection` trace events appear with the right shape
(docid/offset/score/reason) whenever `search_climbmix` is called; all
existing assertions (stop_reason correctness, schema validity, tracked-file
isolation) still pass. Full existing validator suite re-run afterward —
identical results to before, no regressions.

**Acceptance criteria**: on a small held-out set of topics, manually confirm
that a document's relevant content past character 300 is now surfaced (spot
check against a known case) and that citation-verification support rate does
not regress vs. today's 60.8%/34.0%/5.3% baseline.

**Live-API result (topic 14, run_id `m1-live-smoke-topic14`, 2026-07-21)**:
confirmed real, non-trivial passage offsets well past character 300 across
the run's 6 `search_climbmix` calls (e.g. offsets 33908, 26116, 20059, 15008,
14600, 9643, 87134 — not just document beginnings; offset 0 still wins
sometimes, which is expected and correct when the lead section genuinely is
the best-matching part). Output passed `validate_rag_output.py` unchanged.
This run is also a live, real-world example of exactly the failure mode M2
targets: it spent 12 of 20 rounds on 6 search→fetch cycles (covering
compensation, inclusion, cultural influence, business, and
equipment/training queries) before writing anything, then wrote 8 sentences
in the remaining 8 rounds — covering compensation, **inclusion** (Olympic/
Paralympic Charter inclusion policies — successfully written this time), and
business, but ran out of rounds (`stop_reason: budget_exhausted_with_gaps`)
before ever writing about equipment/training/cultural
influence/popularity, even though it had just fetched a document on exactly
that topic at round 10–11, right before running out. Same disease as the
documented topic-14/inclusion regression (evidence gathered but not
converted to sentences before the round budget ran out), different specific
symptom — reinforcing that M1 alone doesn't fix the stopping-policy gap; M2
is still needed and this run is a second concrete regression-test fixture
candidate alongside the original.

A full before/after citation-verification regression comparison across
multiple topics has **not** been run this round (would mean re-running and
re-verifying several topics twice against the live API — a larger, slower
evaluation deliberately deferred rather than rushed; noted as a follow-up,
not silently skipped).

**Evidence / test command**: `python src/validate_rag_output.py <output>`
(passing on the live run); manual trace inspection (done, see above);
citation-verification before/after comparison at scale (not yet done — see
above).

**Dependencies**: M0 trace fields (to record passage selection decisions) — done.

**Next smallest action**: proceed to M2 (coverage checklist / retrieval-gap
gate) — the live test above shows M2 is the more urgent gap right now (the
agent found the relevant evidence; it just didn't manage its round budget to
write it all up). Revisit the larger-scale citation-verification comparison
opportunistically once M2 changes the round-usage pattern anyway (re-running
it before M2 would likely need re-running again after M2).

---

## M2 — Coverage checklist & retrieval-gap stopping gate (test-topic-first)

**Tier**: P0
**Status**: complete (2026-07-23) — mechanism validated at 22-topic scale;
checklist source reworked to be test-topic compatible (the original
official-nugget-driven variant was dev-only and is retired as a gate source —
see "Measurement history" below for why and for the honest numbers)

**Goal**: an explicit per-narrative coverage checklist driving two hard
constraints in `run_topic()`: (1) `finish_answer` is REJECTED while any vital
checklist item has evidence found but not yet written into the answer;
(2) once too few rounds remain, `search_climbmix`/`fetch_doc` are removed
from the tool schema entirely (synthesis-only mode). Everything the gate
needs must exist for EVERY topic — including the 119 official test topics,
which ship with narrative text only (no nuggets, no qrels, no rubrics; the
organizers withhold ground truth by design, verified directly against the
official test-data directory).

**Design (current)**:
- `src/checklist.py` — `generate_checklist(qid, narrative, ...)`: one LLM
  call decomposes the narrative into 5-12 sub-aspect items
  (vital/okay importance + a few expected-fact sentences each), emitted in
  the official nugget-file format so `src/coverage.py`'s
  `load_coverage_items()` reads generated checklists and official nuggets
  interchangeably. Methodology mirrors how the official dev nuggets were
  themselves produced — LLM-automated creation (AutoNuggetizer, arXiv
  2411.09607 / 2504.15068, fully-automatic nugget evaluation correlates
  strongly with human assessment).
- `config.CHECKLIST_PATH` (`data/checklists/generated-dev.jsonl`, tracked) is
  the gate's DEFAULT source everywhere — dev runs use the generated
  checklist too, so dev behavior mirrors test-topic conditions instead of
  quietly relying on dev-only ground truth. `config.NUGGETS_PATH` (official
  nuggets) is EVALUATION-ONLY. At freeze time the same generator produces
  `generated-test.jsonl` for the 119 test topics (119 cheap calls).
- **No silent degradation**: if a topic has no checklist entry, `run_topic()`
  prints a WARNING and emits a `coverage_gate_inactive` trace event — the
  previous behavior (gate silently no-ops) is gone.
- `CoverageItem` matching is semantic-first (fastembed
  `BAAI/bge-small-en-v1.5`, cosine + margin), IDF-weighted lexical fallback —
  unchanged from the earlier matcher rework; residual limitation on
  conceptually-adjacent items still applies (see Known Limitations in
  PROJECT_STATUS.md).
- Robustness (added during this rework, applies to every run): one-shot
  retry on an empty (no-tool-call) model response before treating it as
  terminal — this failure mode was observed on BOTH models tried this week
  (Nemotron topic 37, then gpt-oss-120b topic 213: evidence fully found,
  then total silence, zero sentences). The retry demonstrably saved topic
  273 in the v5 validation run (empty response at round 19 → nudged →
  finished with 9 sentences, `budget_exhausted_all_covered`).

**Checklist-source validation (2026-07-23, both variants tested end-to-end
at 22-topic scale against the real API, scored against OFFICIAL nuggets)**:

| gate source | official coverage | notes |
| --- | --- | --- |
| none (v1) | 46.3% | the true test-topic baseline without this milestone |
| official nuggets (v2) | 64.7% | dev-only; impossible on test topics |
| narrative decomposition (v4) | **51.8%** | selected default |
| corpus-mined nuggets via RAGDoll `nuggetizer create` on the M5 fused pool, grouped into sub-aspects (v5) | 51.4% | tested fallback; not adopted |

- **Item-level quality of the generated checklists** (embedding match vs.
  official sub-narratives): narrative decomposition — precision 95.3%,
  recall 74.3% vs. all official aspects, **95.6%** vs. the original
  (non-post-hoc) ones; corpus-mined variant — 91.9% / 72.5% / 77.2%. (27.5%
  of official aspects are "New:"-prefixed post-hoc assessor additions that
  no narrative-only method could predict.)
- **The gate mechanism itself works regardless of source**: v4 covered
  **82.7%** of its own checklist, and 16/22 topics ended with full checklist
  coverage (`coverage_complete` + `budget_exhausted_all_covered`) vs. 6/22
  for v2.

**Measurement history — why the official-nugget gate variant is retired, and
what its 64.7% actually meant**: the original M2 (2026-07-21) gated on
checklists built from the official dev nugget file and scored 64.7% against
those same official items — at the time read as pure gate benefit over v1's
46.3%. The test-topic rework revealed a substantial part of that gap is
**gate/scorer coupling**: when the gate's items ARE the scored items, the
agent is steered directly toward the measurement targets. Two independent,
methodologically different test-topic-compatible sources (narrative
decomposition; corpus-mined nuggets) both land at ~51.5% official coverage
while covering their own checklists far better than v2 covered its — i.e.
the agent obeys whatever checklist it is given; the remaining ~13pp gap to
v2 is the coupling advantage, unreachable without the answer key. **The
honest expectation for the actual submission runs is therefore
"generated-checklist gate ≈ +5pp official-aspect coverage over no gate,"
not v2's coupled +18pp.** The v2 run files remain in `runs/rag/` as the
historical dev-only upper bound.

**Evidence / test command**: `data/checklists/generated-dev.jsonl` (+
`generated-dev-v2.jsonl` for the tested fallback);
`runs/rag/rag-agentic-v4-genchecklist.*` / `rag-agentic-v5-nuggetchecklist.*`;
the 7-scenario stubbed smoke suite (all passing, includes reject→write→accept
gating and both budget-exhaustion labels); `validate_rag_output.py` passes on
every run file named above.

**Dependencies**: M0 (trace), M1 (`select_passages`), the semantic matcher
rework; M5's fused pool (only for the tested v5 fallback variant).

**Next smallest action**: none for the mechanism. At freeze time: run
`generate_checklist` over the 119 official test topics →
`data/checklists/generated-test.jsonl`, record its provenance in the
manifest, and confirm zero `coverage_gate_inactive` events in the submission
run's trace.

---

## M3 — RAGDoll evaluation adapter

**Tier**: P0
**Status**: complete (2026-07-21) - single-topic smoke test, then full
22-topic support + nuggetizer run, both against real NCHC-backed judges and
real Pyserini-resolved passages - see below.

**Goal**: An independent, standard evaluation signal for whether M1/M2 actually
improved answer quality — today's only quality signal is the in-house citation
verifier (60.8%/34.0%/5.3%), which has no external cross-check.

**Finding (2026-07-21)**: RAGDoll is not RAG-task-only. It bundles **two**
capabilities:
1. `umbrela judge` — the same **UMBRELA-style query-passage relevance judging**
   this project's own development qrels were built with (see
   `reference/trec-rag-data/.../rag25-dev-umbrela-qrels/README.md`).
2. RAG answer evaluation — `support judge` (citation support), `nuggetizer
   assign` (nugget/coverage), `arena compare-all` (pairwise system comparison).
   This is what M3 is primarily scoped for.
Capability 1 is directly relevant to **M5**'s recurring problem: every
query-rewriting/expansion experiment the team has tried (see
docs/PROJECT_STATUS.md's "Team-Reported Results") loses judged@100 coverage
because newly-retrieved documents aren't in the official qrels pool. RAGDoll's
`umbrela judge` could extend qrels coverage for those new candidates using the
same methodology, rather than only working around the problem via
rerank-only fusion. See M5's note below — this connects back here since it's
the same tool, just a different command.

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

**Done (2026-07-21)**:
- Cloned RAGDoll (`https://github.com/castorini/RAGDoll` @
  `1f0671908ab6dc581a61648463e3566ba413b480`, 2026-07-14) into
  `/tmp2/intern/kuan/RAGDoll`, outside this git repo (its own `.venv-ragdoll`,
  since it needs different deps — `arena-rank`, `pyyaml`, `scipy` — than our
  baseline `.venv`; no `uv` on this host, so used a plain venv + `pip install -e .`).
- **Real blocker found and resolved**: every RAGDoll command that actually
  judges anything (`support judge`, `umbrela judge`, `nuggetizer assign`,
  `arena compare-all`) shells out to an external `pi` agent-CLI binary
  (`config.agent_binary`, default `"pi"`), defaulting to
  `--model openai-codex/gpt-5.5` — a completely separate model/credential
  path from our NCHC setup. Traced this to
  [earendil-works/pi](https://github.com/earendil-works/pi) (the user
  identified the repo) — a real, MIT-licensed, actively-developed open-source
  agent CLI (not a private/unknown binary), which explicitly supports **"Any
  OpenAI-compatible API: Ollama, vLLM, LM Studio, etc."** via a
  `~/.pi/agent/models.json` custom-provider config (loaded independent of the
  extension system, which RAGDoll disables via `--no-extensions`). Cloned +
  built it (`npm install --ignore-scripts && npm run build`, commit
  `9e7582aa03e54f410fa9688197a3b64514e93400`, 2026-07-21) into
  `/tmp2/intern/kuan/pi`. Registered our NCHC endpoint as a custom provider
  (`nchc/gpt-oss-120b`) in `/tmp2/intern/kuan/.pi-agent/models.json` — kept
  inside our own workspace via the `PI_CODING_AGENT_DIR` env var rather than
  the default `~/.pi/agent` (outside our permitted path). `NCHC_API_KEY` is
  referenced as `$NCHC_API_KEY` (resolved from the environment at request
  time), never written into the config file itself.
  `ragdoll doctor --probe --agent-binary <pi> --model nchc/gpt-oss-120b`:
  **PASS** (one transient 120s timeout on first attempt — matches the team's
  previously-documented NCHC "cooldown" flakiness — passed cleanly on retry).
- **Second real mismatch found and fixed**: RAGDoll's `materialize
  trec-answers` reads `qid`/`topic_id`/`topic`/`query` from the **row's top
  level**, not our official schema's nested `metadata.narrative_id`/
  `metadata.narrative` (confirmed in RAGDoll's `src/ragdoll/trec_io.py` —
  likely tuned for an older/different schema version; RAGDoll's own reproduction
  guide targets TREC RAG 2024). Running the built-in materializer directly on
  our output produced empty `qid`/`topic`/`query` fields. Per this milestone's
  own rule ("do not modify this repo's official output to fit RAGDoll's input
  shape"), wrote a small adapter instead:
  `src/ragdoll_adapter.py` (new, in this repo) copies `narrative_id`/
  `narrative` up to top-level `qid`/`topic_id`/`query`/`topic` fields,
  spreading the original record unchanged alongside them — the row still
  passes `src/validate_rag_output.py` unmodified. Confirmed with
  `ragdoll validate` (0 errors after adapting, vs. "missing `qid`/`topic_id`"
  before).
- **Full pipeline run on topic 14** (from the tracked, official
  `runs/rag/rag-agentic-v1.jsonl` — not a live-test artifact this time, since
  the target here is validating the RAGDoll adapter/pipeline itself, not the
  agent): adapter → `ragdoll validate` (pass) → `support resolve-references`
  (real Pyserini/ClimbMix API, same `BASE_URL`/`INDEX_NAME` as
  `config.py`, `--token-env PYSERINI_API_TOKEN`) → `support judge` (real NCHC
  `gpt-oss-120b` via the pi provider above) → `support assemble` →
  `support metrics`. All 6 references resolved to real passage text; 7/7
  sentence–citation pairs judged (1 came back unparseable — the judge's raw
  text response didn't match RAGDoll's expected label format; a known kind of
  LLM-judge parsing gap, not investigated further this round).
  `support metrics` output: `hard_precision`/`hard_recall` = 0.833,
  weighted precision/recall = 0.917, 7 sentences.
- **Comparison against this repo's own `verify_citations.py` for the same
  topic** (the acceptance criterion): 5/7 sentences agree (4× both
  "supported"/"Full Support", 1× both "partial"), 1/7 disagree (our verifier
  said "partially_supported," RAGDoll said "Full Support" — a real,
  documented disagreement between two independent LLM judges, not a bug),
  1/7 RAGDoll couldn't parse (ours said "partially_supported"). This is a
  genuine independent cross-check, exactly this milestone's goal — the two
  judges mostly agree but not entirely, which is itself useful information
  (neither should be treated as ground truth on its own).

**Acceptance criteria**: the one-topic smoke test materializes and produces a
RAGDoll verdict without modifying tracked output files; sentence–citation
judged-pair count from RAGDoll matches this repo's own count. **Met**: 7/7
pairs processed (matching topic 14's own 7 sentences/7 citation pairs), no
tracked file modified (all inputs/outputs kept in scratch directories outside
both this repo and the RAGDoll/pi clones).

**Full 22-topic joint M2+M3 run completed (2026-07-21)**: ran the full
pipeline end to end in one background tmux job (`full22-m2-ragdoll`, ~31
minutes total wall-clock, all real API calls) - M2's 22-topic generation
(`run_id=rag-agentic-v2-m2gate`), then adapt -> validate -> `support
resolve-references` -> `support judge` -> `assemble` -> `metrics` ->
`nuggetizer eval`, all 22 topics, all through the same NCHC-backed `pi`
provider.

- **`support judge`, all 22 topics**: 270 sentence-citation pairs judged -
  43.7% full support, 42.2% partial, 4.8% not supported, 9.3% judge output
  unparseable (consistent with the single-topic smoke test's 1/7
  unparseable rate - a real, recurring LLM-judge parsing gap, not a one-off).
  Aggregate `hard_precision`/`hard_recall` 0.559, weighted
  precision/recall 0.762.
- **`nuggetizer eval`, all 22 topics**: 1,255 individual nuggets judged.
  Aggregate vital-nugget score 0.477, all-nugget score 0.443.
- **Cross-check against this repo's own coverage scoring (M2)**: topic 14's
  RAGDoll nuggetizer score from this run (vital 0.444, all 0.398) matches the
  direction of M2's own 5/9 -> 9/9 checklist improvement for the same topic -
  two independent methodologies agreeing coverage went up.

**Not yet done**: `umbrela judge` (the qrels-extension capability relevant to
M5, see below), `arena compare-all`.

**Evidence / test command**: the full command sequence above (single-topic
version against `rag-agentic-v1.jsonl`, then the 22-topic version against
`rag-agentic-v2-m2gate.jsonl`); RAGDoll/pi's own outputs kept in the
scratchpad dir (not committed - RAGDoll/pi's own output format, not this
repo's tracked artifact convention); the M2-generated
`runs/rag/rag-agentic-v2-m2gate.jsonl`/`.trace.jsonl` are tracked in this
repo (pending user confirmation).

**Dependencies**: M1/M2 - met; this run evaluates the M2-gated output
specifically, giving the first RAGDoll-based signal on whether M1/M2 actually
helped (see M2's cross-validation note above).

**Next smallest action**: `umbrela judge` (the qrels-extension relevant to
M5) is the remaining unexercised RAGDoll capability - otherwise this
milestone is functionally complete for this project's current needs.

---

## M4 — Nemotron controller comparison

**Tier**: P0 (cheap experiment — swapping a model ID behind the existing
`NCHCClient`, no architecture change required)
**Status**: complete for this round's scope (2026-07-22) — full-swap variant
built, smoke-tested, and run against all 22 dev topics with a real API;
**verdict: do not promote, keep `gpt-oss-120b`** (see below)

**Goal**: Check whether `NVIDIA-Nemotron-3-Super-120B-A12B` (NVIDIA positions it
for agent/tool-use/RAG workloads) makes a better controller than `gpt-oss-120b`,
via the existing NCHC OpenAI-compatible API — no local checkpoint download.

**Scope decision (2026-07-22)**: the original "Planned changes" below described
two different designs that this entry itself didn't reconcile — a true
`controller`/`writer` split (Nemotron decides the tool call, `gpt-oss-120b`
writes the actual sentence text, two model calls per round) versus a plain
model-ID swap for the existing single-call-per-round loop. These are not the
same amount of work (the split needs a new two-call round structure; the swap
needs none), so this was flagged back to the project owner rather than guessed
at. **Decision: do the plain full-swap variant first** (Nemotron replaces
`gpt-oss-120b` for every call — deciding the tool AND writing the sentence
text, exactly like `gpt-oss-120b` does today); revisit the real
controller/writer split only if time remains after this result is in.

**Done (2026-07-22)**:
- `NCHC_API_KEY`/`list_models()` confirmed `NVIDIA-Nemotron-3-Super-120B-A12B`
  is actually available on this NCHC deployment (not assumed).
- `run_topic()` already accepted a `model` parameter (from M0's
  parameterization); `main()` did not — added `model=None` to `main()`,
  threaded through to `run_topic()`, same pattern as `candidate_k`/
  `max_tool_rounds`. No other code changes — this is genuinely the "no
  architecture change" variant.
- **Smoke test (topics 14, 31)**: schema valid, tool calls parsed correctly,
  `cited_docids` normalization triggered correctly, no tool errors. Also
  surfaced the first sign of the latency finding below (two individual
  per-round gaps of 66s and 208.6s — see Latency below).
- **Full 22-topic run** (`run_id=rag-agentic-v3-nemotron`,
  `runs/rag/rag-agentic-v3-nemotron.jsonl`/`.trace.jsonl`), same config as the
  `v2` baseline (M1 passage selection + M2 coverage gate both on,
  `candidate_k=20`, `max_tool_rounds=20`, `pause_seconds=8`) — only the model
  differs. `validate_rag_output.py`: all checks passed. 21/22 topics produced
  an answer; topic 37 produced zero sentences (see Failures below).

**Full results — `gpt-oss-120b` (v2 baseline) vs. `Nemotron` (v3)**:

| | `gpt-oss-120b` (v2) | Nemotron (v3) |
| --- | --- | --- |
| Official sub-narrative coverage (fair, all 22 topics, topic 37 counted as 0 for Nemotron) | 141/218 = 64.7% | 140/218 = 64.2% |
| Coverage on topics that actually produced an answer (21/21 vs 21/22) | 64.7% | 140/209 = 67.0% |
| Per-topic: improved / same / declined (21 topics both completed) | — | 10 / 6 / 5 |
| Topics reaching genuine full coverage within budget (`coverage_complete` + `budget_exhausted_all_covered`) | 6/22 = 27.3% | 13/22 = 59.1% |
| `stop_reason` distribution | `coverage_complete`×5, `budget_exhausted_all_covered`×1, `budget_exhausted_with_gaps`×16 | `coverage_complete`×8, `budget_exhausted_all_covered`×5, `budget_exhausted_with_gaps`×8, `no_tool_call`×1 |
| Rounds used (mean, min–max) | 18.9 (18–19) | 17.9 (10–19) |
| Wall-clock per topic, seconds (mean, min–max) | 62.1 (49.7–70.6) | 208.0 (43.7–642.1) |
| Per-round latency, seconds (mean / median / p90 / max) | 3.13 / 2.77 / 4.33 / 6.41 | 11.37 / 4.75 / 27.47 / 128.36 |
| Tool errors | 1× `unknown tool: find_in_text` (model hallucinated a tool name, recovered) | none logged, but see the `no_tool_call` failure below |
| Citation support (`verify_citations.py`, same judge model — `gpt-oss-120b` — for both, so this is a fair same-methodology comparison) | 270 pairs: 38% supported / 46% partial / 16% not supported | 307 pairs: 39% supported / 43% partial / 18% not supported |

**Acceptance criteria checkout** (against the bar this entry set *before* running
anything, so the verdict isn't rationalized after the fact):

| Criterion | Result | Met? |
| --- | --- | --- |
| Coverage improves by ≥5 percentage points | 64.7% → 64.2% (−0.5pp, fair full-set) | **No** |
| Fully-supported citation rate drops by ≤3 points | 38% → 39% (+1pt, no drop at all) | Yes |
| Failure rate does not exceed `gpt-oss-120b`'s | 0/22 → 1/22 (4.5%) | **No** |
| Median latency ≤2× `gpt-oss-120b`'s | 2.77s → 4.75s (1.71×) | Yes (narrowly) |

**2 of 4 criteria met → verdict: do not promote. Keep `gpt-oss-120b` as the
controller.** A bigger/newer model name is not automatically better, and this
was decided against the pre-committed bar, not adjusted after seeing the
numbers.

**Failure investigated — topic 37, zero sentences produced**: trace shows
Nemotron found evidence for **all 9** of topic 37's official checklist items
(`coverage_state: {evidence_found: 9, answered: 0}` at the point it stopped),
then at round 10 returned a response with **no tool call at all** — not a
wrong tool, not a malformed argument, just nothing — which M0's
`no_tool_call` stop condition correctly treats as terminal (the loop cannot
continue without a tool call to act on). This is a different, more complete
failure mode than anything seen from `gpt-oss-120b` this session: `gpt-oss-120b`
has produced *wrong* or *incomplete* answers, but never gone completely silent
after finding all the evidence it needed. Whether this is specific to how
`Nemotron` responds once M2's synthesis-only mode narrows the tool schema (the
exact situation active at round 10 here), or a more general tool-adherence gap
for this model, is not yet known — would need more failing examples to say
which.

**Latency investigated — not an inherent Nemotron slowness, most likely a cold/
less-warm deployment on this shared NCHC endpoint**: the *median* per-round
latency (4.75s) is within the pre-committed 2× bar, but the mean (11.37s) and
tail (max 128.36s in the full run, 208.6s in the smoke test) are not — driven
by large gaps between consecutive tool calls. Checked whether `gpt-oss-120b`'s
run ever shows anything similar: **zero** gaps over 15 seconds across all 416
tool calls in the `v2` 22-topic run (max gap 6.4s) versus multiple such gaps
for Nemotron. `NCHCClient.chat()`'s own retry/backoff logic (`src/rag_tools.py`)
backs off on HTTP 429 with `min(10 * 2**attempt, 90)` seconds — consistent with
what a 429 ("no backend deployment available right now", per this gateway's
known behavior for less-frequently-requested models) retry sequence looks
like. `gpt-oss-120b` is almost certainly kept warm on this shared deployment
from constant use across this whole session; `Nemotron` is a model this
project had never called before today. **Not concluded that Nemotron is
inherently slower** — concluded that, on this specific shared endpoint, it is
currently less reliably available, which is itself an operationally real cost
(unpredictable per-topic wall-clock, harder to budget a submission run around)
even if it isn't a property of the model itself.

**A genuinely encouraging signal, despite the "do not promote" verdict**: when
Nemotron didn't fail outright, it reached full checklist coverage within
budget more than twice as often as `gpt-oss-120b` (59.1% vs. 27.3% of topics).
That's a real, structural difference in agentic behavior, not noise — worth
remembering if the `no_tool_call` failure mode above turns out to be fixable
(e.g., a round-level retry specifically for "empty response with no tool
call," which M0's trace would make easy to detect and count separately from a
genuine `model_error`).

**Dropped (2026-07-22, decided with the project owner)**: the real
`controller`/`writer` two-call split. Not deferred — dropped. Rationale:
(1) the plain swap already failed 2 of 4 pre-committed acceptance criteria,
so there is no evidence a heavier variant of the same model is the right
investment; (2) the two observed failure modes (the `no_tool_call` silence
and backend latency instability) are not things a controller/writer split
addresses — the split *doubles* per-round API calls, increasing exposure to
exactly the latency problem observed; (3) ~2.5 weeks to the deadline is
better spent on the M2 test-topic gap and Retrieval-task compliance.
Revisit only if the empty-response retry added later (see `run_topic()`'s
one-shot retry on a no-tool-call response) changes the `no_tool_call`
conclusion materially.

**Evidence / test command**: `runs/rag/m4_smoke_nemotron.log` (2-topic smoke
test), `runs/rag/rag-agentic-v3-nemotron.jsonl`/`.trace.jsonl` (full 22-topic
run), `runs/rag/rag-agentic-v3-nemotron.verify_results.jsonl` (citation
verification), `validate_rag_output.py` output (all passed).

**Dependencies**: M0 (trace made the comparison table possible without manual
log-scraping) — done; M1/M2 being in place so the comparison reflects the
current pipeline — done.

**Next smallest action**: none required to close out this milestone — the
acceptance bar was checked and the verdict is decided. If time remains later:
investigate whether `no_tool_call` failures are retryable in general (not
Nemotron-specific — would help any future controller swap), or re-test
Nemotron once/if this NCHC deployment shows it staying consistently warm.

---

## M5 — Retrieval: deep pool + neural rerank + judged-hole filling + variable-k

**Tier**: P0 (elevated from P1 on 2026-07-22 by the project owner's explicit
decision: "不想要等隊友了" — this repo now pursues the Retrieval-task
improvements itself rather than waiting for teammates' experiments to land.
Additionally, the official variable-per-narrative-k submission rule makes part
of this milestone a hard compliance requirement, not an optimization.)
**Status**: in progress (2026-07-22) — B0 prerequisites and probes done, deep
pools + rerank scoring running; results appended below as they land

**Goal**: (1) a Retrieval run measurably better than the fixed BM25 top-100
baseline, evaluated honestly despite the judged-pool problem; (2) a
per-narrative variable-k submission pipeline satisfying the official rule
("choose the submitted depth k separately for each narrative... do not pad to
conventional depths"); (3) if the improvement holds, feed the better pool into
the Agentic RAG loop's initial evidence packet.

**Design, and why (each element literature- or probe-validated 2026-07-22)**:
- **Deep BM25 pools** (top-200/500; `hits=500` probe against the Pyserini REST
  endpoint succeeded — contiguous ranks, non-increasing scores, top-1 identical
  to the top-100 run's). Cache collision fixed first: `cache/raw/<qid>-k<hits>.json`
  (legacy un-suffixed names remain valid as the k=100 identity; a shorter
  cached list than requested is refetched rather than silently under-serving).
- **Neural reranking of the pooled candidates** — explicitly NOT full-corpus
  dense retrieval (no dense index over the 553M-doc corpus exists; documents
  BM25 never surfaced can never appear). Two independent signals, both
  live-probed on the NCHC gateway (`src/rerank.py`):
  - Cross-encoder: `POST /rerank`, `BGE-Reranker-V2-M3` (Cohere-style API),
    returns **0-1 calibrated relevance scores** — probe showed excellent
    separation (relevant 0.77 vs. off-topic 0.000016). Calibrated + query-
    conditioned means cross-topic comparable, which raw BM25 magnitudes are
    not — this is what makes a principled variable-k threshold possible.
  - Bi-encoder ("dense" signal): `POST /embeddings`, `bge-m3` (1024-dim),
    cosine vs. the narrative.
  - Both score each document's **best passage** (selected by `src/passages.py`
    against the narrative), not a truncated prefix.
  - Fusion: weighted RRF (`k0=60`), weight sweep; teammates' best dev recipe
    (RRF w=0.5, listwise-LLM signal, nDCG@10 0.6328→0.7062) is the reference
    point ours should at least approach with a much cheaper scorer.
- **Judged-hole filling** (the root-cause fix): 蕭意臻's W3 finding — deeper
  pool + rerank displaced 74.73% of judged candidates and *appeared* worse —
  is the classic unjudged-holes artifact (holes score as non-relevant).
  Established practice is LLM judging of the holes (arXiv 2405.05600 "Can We
  Use LLMs to Fill Relevance Judgment Holes?", arXiv 2405.04727 "LLMs Can
  Patch Up Missing Relevance Judgments"); our dev qrels are themselves UMBRELA
  LLM output, so this extends the existing methodology rather than introducing
  a new one. Implementation: RAGDoll's `umbrela judge` (verified: takes inline
  query+passage JSONL, one judgment 0-3 per candidate, does NOT fetch docs —
  passage text supplied from our local top-500 caches via `select_passages`).
  Scope (project owner's decision): top-100 union of the best 1-2 rerank
  configs plus BM25-500's top-100, minus already-judged — est. 1,500-3,000
  judgments, tmux, hours.
  **Circularity discipline** (the literature's warning — Dietz 2025, LLM-judge
  manipulation concerns): our additions live in a separate, clearly-labeled
  qrels file; every evaluation reports BOTH original-qrels and extended-qrels
  columns; the two are never mixed or averaged; judge model (`gpt-oss-120b`)
  differs from all three official dev judge models, which is disclosed
  wherever the numbers appear.
- **Variable-k submission logic**: per-narrative cutoff on the calibrated
  cross-encoder score (threshold tuned on dev against the extended qrels),
  emitting the official 6-field format (`topic_id Q0 docid rank score run_id`,
  file `r_output_trec_rag_2026.tsv`, k varies per narrative, no padding).
  Test-topic run happens only at freeze time, per the Gate protocol.

**Acceptance criteria (unchanged from the original M5, set before any results)**:
mean Recall@100 improves over BM25-100, and mean nDCG@10 does not regress by
more than 0.02 absolute, reported separately against all three UMBRELA qrels —
now additionally reported against the extended qrels, dual-track.

**Evidence / test command**: `src/evaluate.py <run> [qrels...]` (CLI gained
optional explicit qrels paths, 2026-07-22 — no-arg behavior unchanged,
regression-checked against the documented baseline numbers to 4 decimals);
scored pools in `runs/retrieval/rerank_scores/<qid>.jsonl`; run files
`runs/retrieval/exp-*.tsv`.

**Results (appended as they land)**:
- **Rerank scoring pass done (2026-07-23)**: all 22 topics × top-500 pool,
  both signals, archived to `runs/retrieval/rerank_scores/<qid>.jsonl`
  (docid, bm25_rank/score, ce_score, dense_score) so every downstream step
  is reproducible offline without re-calling the APIs.
- **Fusion sweep vs. the three ORIGINAL qrels** (nDCG@10, codex/qwen/
  ministral; Recall@100 in parens averaged over the three: baseline 0.093):

  | config | codex | qwen | ministral |
  | --- | --- | --- | --- |
  | BM25 top-100 (baseline) | 0.5940 | 0.6205 | 0.6840 |
  | pure cross-encoder rerank | 0.3816 | 0.3855 | 0.4579 |
  | pure dense rerank | 0.4232 | 0.4211 | 0.4772 |
  | RRF BM25+CE (w=.5) | 0.6204 | 0.6675 | 0.7204 |
  | **RRF BM25+dense (w=.5)** | **0.6428** | **0.6803** | **0.7447** |

  Three observations, in order of importance: (1) pure neural rerank
  *appears* catastrophic (-0.2 nDCG) — the textbook unjudged-holes artifact
  (it promotes unjudged docs, which score as non-relevant), exactly the
  effect that motivated the hole-filling stage; (2) the fusions beat the
  baseline on ALL THREE original qrels even under this displacement penalty
  (BM25+dense mean 0.6893 vs. baseline 0.6328, +0.056); (3) our baseline
  mean exactly reproduces the team's reported 0.6328 plain-BM25 number, and
  the cheap-scorer fusion lands within 0.017 of their much costlier
  listwise-LLM RRF result (0.7062) — before hole-filling.
- **Hole-filling pool built**: top-100 union of the two best fusions minus
  all already-judged docids = **829 candidates** across 22 topics (smaller
  than the 1,500-3,000 estimate — the fusions overlap heavily), passage
  text from local caches.
- **Hole-filling round done (2026-07-23)**: `ragdoll umbrela judge` via the
  M3 pi bridge (`nchc/gpt-oss-120b`, concurrency 4) — 829/829 judged, zero
  failures, ~7.5 minutes. **Grade distribution: 0×26, 1×530, 2×259, 3×14 —
  96.9% of the docs the fusion promoted are relevant (grade ≥1), 32.9%
  grade ≥2.** This is the decisive confirmation that the teammates'
  "deeper pool + rerank looked worse" result was the unjudged-holes artifact,
  not actual quality loss. Additions live in
  `data/qrels/rag25-nchc-gptoss120b-additions.qrels` (separate, clearly
  labeled; judge model differs from all three official judges — disclosed);
  merged extended variants in `runs/retrieval/extended_qrels/` (official
  judgment wins wherever both exist).
- **Dual-track evaluation (2026-07-23)** — original → extended qrels:

  | config | track | nDCG@10 | Recall@100 |
  | --- | --- | --- | --- |
  | BM25 top-100 | codex | 0.5940 → 0.5940 | 0.0940 → 0.0906 |
  | BM25 top-100 | qwen | 0.6205 → 0.6205 | 0.0912 → 0.0881 |
  | BM25 top-100 | ministral | 0.6840 → 0.6840 | 0.0935 → 0.0898 |
  | RRF BM25+dense | codex | 0.6428 → 0.6452 | 0.0736 → 0.0940 |
  | RRF BM25+dense | qwen | 0.6803 → 0.6830 | 0.0713 → 0.0905 |
  | RRF BM25+dense | ministral | 0.7447 → 0.7478 | 0.0751 → 0.0969 |

  (Baseline recall *drops* under extended qrels because the denominator now
  includes newly-found relevant docs the baseline never retrieves.) Under
  the fair (extended) track, **RRF BM25+dense beats the baseline on nDCG@10
  and Recall@100 on all three tracks** (nDCG@100 par: -0.006/-0.004/+0.001).
  **M5 acceptance criteria: met on the extended track** (Recall@100 up on
  all three, nDCG@10 up ~+0.06); not met on the original track (recall
  0.073 vs 0.093) — which is precisely the displacement artifact the
  96.9%-relevant evidence above quantifies. Both tracks reported, never
  mixed, per the circularity discipline.
- **Variable-k calibration (2026-07-23)**: per-narrative cutoff = keep docs
  from the fused ranking while their calibrated cross-encoder score ≥ τ
  (never empty; fused order preserved; emitted scores are the fused RRF
  scores so within-narrative non-increasing validation holds). Sweep on the
  ministral extended track:

  | τ | mean k (min-max) | nDCG@10 | P(rel≥2) |
  | --- | --- | --- | --- |
  | 0.02 | 81.6 (58-99) | 0.7540 | 0.774 |
  | **0.1** | **65.7 (35-97)** | **0.7562** | **0.794** |
  | 0.3 | 48.1 (18-97) | 0.7421 | 0.821 |
  | 0.5 | 37.3 (7-94) | 0.7299 | 0.844 |

  **τ=0.1 selected** (dev-calibrated): k genuinely varies per narrative
  (35-97), no padding, best nDCG@10 (the ce-filter also lightly cleans the
  fused top ranks), keep-set precision ~0.8. The test-topic submission
  script applies this frozen τ at freeze time — not before, per the Gate
  protocol.
- **Fused pool fed back into the RAG loop (B5, 2026-07-23) — honest result:
  no measurable coverage gain**: `rag-agentic-v6-fusedpool` = identical
  agent config to `v4` but with the initial evidence packet populated from
  the fused ranking's top-20 (`cache/packet-fused/`, a dedicated directory
  so the BM25 cache identity is never polluted; `packet_dir` parameter on
  `run_topic()`/`main()`). Official coverage 52.8% (22/22 topics, retry
  active) vs. v4's 51.8% — inside the measured noise band (3 topics x 3
  identical-config runs showed per-topic spreads of 1-2 items; e.g. topic
  300 swung 4/6 to 6/6 across identical runs), so reported as parity, not
  improvement. The better packet is kept as the default going forward
  anyway: it can't hurt, gives the agent a real starting pool instead of an
  empty one, and the efficiency question (fewer search rounds needed) is
  answerable from the traces later if it matters.
- **Feeding the better pool into the RAG loop (B5, 2026-07-23): no
  measurable answer-coverage gain.** v6 (identical agent config to v4 but
  with the fused top-20 as the initial evidence packet, via the new
  `packet_dir` parameter and a dedicated `cache/packet-fused/` identity)
  scored 52.8% official coverage vs. v4's 51.8% — inside the measured
  noise band (3 topics × 3 identical-seed runs vary by 1-2 items each).
  The agent's own live searching dominates what it ends up citing; the M5
  gains stand on the Retrieval task, but do not automatically transfer to
  the RAG task through the initial packet. v6 did complete 22/22 topics
  with the empty-response retry active.
- **M5 addendum (2026-07-24) — input representation, new champion**:
  reproducing 蕭意臻's ms-marco-MiniLM-L6-v2 controlled rerank (fastembed
  ONNX, CPU-local) revealed her 0.8257 vs our 0.759 gap is the *input*, not
  the model: same model fed our BM25-best-passage scores mean 0.6940; fed
  the **document head (first 256 words)** it scores 0.7441 ≈ her 0.7460.
  Input construction is a first-class rerank hyperparameter (±5pp).
  Fusion with the new signal over the top-500 pools:
  **RRF(BM25, MiniLM-head) 1:1 is the new champion** — mean nDCG@10
  0.7404 original / 0.7415 extended (per-track original 0.6838/0.7288/
  0.8085) vs the previous champion RRF BM25+dense 0.6893/0.6920. Adding
  dense as a third signal *hurts* (0.6784); MiniLM alone over the deep pool
  collapses (0.4779 — needs the BM25 prior). Weight sweep confirms 1:1.
  Runs in ~2 min on CPU, zero API cost (`runs/retrieval/minilm_head_scores/`,
  `exp-rrf-bm25-minilm-best.tsv`). Variable-k re-sweep on sigmoid(MiniLM) ≥
  τ: plateau τ 0.05–0.3 (~0.734–0.745 both tracks), τ=0.3 balanced (mean
  k=141, range 5–361); NOTE the MiniLM head is uncalibrated (unlike BGE's
  0-1 head), so the τ semantics changed — revisit before freeze, ideally as
  a group decision.

**Dependencies**: M1's `select_passages` (reused for both rerank inputs and
umbrela passage extraction); M3's RAGDoll/pi bridge (reused for `umbrela
judge`).

**Next smallest action**: finish the rerank scoring pass, build/evaluate the
fusion table dual-track, then run the hole-filling round on the winner.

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
- **M2 test-topic checklist generation (gap found 2026-07-22, RESOLVED
  2026-07-23 — see M2)**: the coverage gate now runs on generated checklists
  (`src/checklist.py`), which exist for any topic; an inactive gate prints a
  warning and emits a `coverage_gate_inactive` trace event. Freeze-time
  actions that remain: run `generate_checklist` over the 119 official test
  topics → `data/checklists/generated-test.jsonl`, record its generation
  provenance (model, prompt hash, date) in the manifest, and verify the
  submission run's trace contains zero `coverage_gate_inactive` events.
- **Retrieval variable-k (M5)**: the frozen τ (currently 0.1, dev-calibrated)
  and the fused-ranking recipe must be recorded in the manifest; the
  test-topic retrieval run (`r_output_trec_rag_2026.tsv`) happens only after
  freezing, using the exact recorded recipe.

**Acceptance criteria**: a manifest exists and is committed (without secrets)
before the first official test-topic run; the run that gets submitted matches
exactly what the manifest describes.

**Next smallest action**: draft the manifest schema — the configuration it
describes now exists (M0-M5 all landed): model + seed, checklist file +
generation provenance, passage-selection params, gate thresholds, retrieval
recipe (pool depth, rerank signals, RRF weights, τ), and upstream data SHAs.

## M4 addendum — second controller candidate: GPT-5.6-terra (2026-07-23)

Tested at the project owner's request with their own OpenAI key, same
pre-committed-criteria framework as the Nemotron round, config identical to
`rag-agentic-v6-fusedpool` except the model. Full 22-topic run
(`runs/rag/rag-agentic-v7-terra.jsonl`/`.trace.jsonl`/`.usage.jsonl`):

| Criterion | Result | Met? |
| --- | --- | --- |
| Coverage +>=5pp | 52.8% -> 58.7% (+5.9pp, beyond the ±2-item noise band) | Yes |
| Fully-supported citations drop <=3pp | 38% -> 44% (435 pairs; improved) | Yes |
| Failure rate <= baseline | 0/22 topics failed; 22/22 ended with zero checklist gaps (v6: 18/22) | Yes |
| Median latency <= 2x | faster (mean 13.8 rounds vs 16.4; ~71s/topic observed) | Yes |

**4/4 met — the first candidate to beat gpt-oss-120b on this pipeline.**
Cost (cache-aware, measured): $2.66 for 22 topics (~$0.12/topic; ~92% of
input tokens billed at the cached rate). Estimated $14-15 for the 119
official test topics. The official guidelines contain no restriction on
paid/proprietary APIs (checked). **Adoption is a budget decision, not a
quality one — left to the project owner.** Caveat: one run per model
(nondeterminism noted), and the OpenAI key used has ~$1.8 of $5 remaining.

## M4 addendum update (2026-07-24) — citation re-measurement with the passage-aware judge

`verify_citations.py`'s judge now reads sentence-targeted passages (via
`select_passages`) instead of the document head — measured motivation: 84%
of cited documents exceed the old 6,000-char head window (median 17k chars).
Re-judging showed the old judge was vaguely generous rather than
under-counting (terra FS 43.9%→33.6%, PS 39.8%→50.6%, judge-failure
2.5%→0%). Fair same-config same-judge comparison, replacing the earlier
cross-config cell: **terra FS 33.6% (435 pairs) vs gpt-oss-120b (v6) FS
26.1% (379 pairs), +7.5pp; NS 15.9% vs 20.8%** — terra passes the citation
criterion fairly → 4/4. Old-judge result files kept as
`*.verify_results.headjudge.jsonl` for provenance. A cross-check harness
(RAGDoll's official Support prompt × our passage window, isolating prompt
vs window effects) is scripted and ready but not yet run.
