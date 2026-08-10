# TREC RAG 2026 - CFDA Lab

Development code, experiments, and results for the TREC RAG 2026 Retrieval (R)
and Retrieval-Augmented Generation (RAG) tasks over the ClimbMix-400b corpus.

This top-level tree is the individual development history behind this: baseline
code, prompt experiments, and the 22-topic development results below. The
final, team-merged pipeline that produced the official 119-topic submission
(R + RAG) lives in [pipeline/](pipeline/); start there for the system that was
actually submitted, including the submitted run files in
[pipeline/submission_official/](pipeline/submission_official/).

Official test scores are organizer-run and not yet available. Recheck the
[official guidelines](https://github.com/TREC-RAG/trec-rag-skills) before
producing any further submission.

## Final adopted configuration (22-topic dev set)

These are the numbers for the exact configuration that produced the official
119-topic submission. R is `versions/VFs.ts`'s retrieval policy (run with
`R_ONLY=1`, inherited unchanged from `VF`) plus deep-tail cross-encoder
reranking; RAG is the `W5c` bounded agentic loop, whose code lives in
[pipeline/.w5fork/](pipeline/.w5fork/) and is launched via
`.w5fork/scripts/w5c_official119.sh`. Full derivation and the selection
rationale against every alternative tried are in
[pipeline/VERSIONS.md](pipeline/VERSIONS.md) (RAG: §3.6; R: §2.5–2.6). The
same numbers are reported in
[decks/2026-08-10_R3_TREC-RAG_final.pdf](decks/2026-08-10_R3_TREC-RAG_final.pdf).

### RAG task — W5c

| V_strict | A | FS (our judge) | FS (official convention) | NS | LLM calls/topic |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.4656 | 0.5298 | 97.0% | 98.1% | 0.1% | ~9.5 |

W5c reads 12 documents initially, up to 10 more unseen documents per round
(6 rounds max, 60 documents max), writes with source-bound dense generation,
then verifies and reorders citations by strength. It ties the deeper,
60-document `W5deep` configuration on coverage (paired delta +0.0002, not
significant) while costing 31% less and scoring higher on citation support —
see `pipeline/VERSIONS.md` §3.6 for the full comparison against every
configuration tried.

### Retrieval task — VFs + deep-tail CE

| nDCG@10 | Recall@k | MAP | MRR | Mean k | Depth range |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.7456 | 0.2343 | 0.1432 | 0.9848 | 601 | 100-1000 (18 distinct depths) |

Submitted depth `k` is chosen per narrative (relative-score threshold
τ = 0.20 against the top-ranked document for that narrative), then ranks
101 and below are reordered by a cross-encoder fused 1:1 with the BM25 pool
order, scored against the full document text rather than a passage window.

## Earlier experiments in this development line

The tables below are from earlier points in this individual line of
development. They predate both the W5c/VFs selection above and the team
merge, and are kept only as a record of what was tried along the way — they
are not the final numbers.

### RAG task (superseded)

| Configuration | Words | V_strict | A | FS | NS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 245 | 0.262 | 0.320 | 48.3% | 12.5% |
| Four-layer stack | 217 | 0.232 | 0.287 | 75.2% | 2.5% |
| Dense writing, gpt-oss writer | 693 | 0.408 | 0.472 | 67.0% | 5.9% |
| Dense writing, gpt-5.6-sol writer | 880 | 0.395 | 0.475 | 97.4% | 0.6% |
| Dense writing plus specificity rule | 924 | 0.414 | 0.483 | 96.4% | 0.3% |

V_strict is strict coverage over vital nuggets, A is coverage over all nuggets,
FS is the share of sentence-citation pairs with full support, NS is the share
with no support (lower is better).

The single largest gain came from rewriting the answer-generation prompt.
Answers were using only 21 percent of the official 1024-word budget; the dense
writing prompt targets 900 to 1010 words with one atomic fact per sentence,
organized by the topic's sub-aspects. This alone moved V_strict from 0.232 to
0.408. Switching the writer to `gpt-5.6-sol` then removed the usual
coverage-versus-support tradeoff. The line continued past this point (see
`pipeline/VERSIONS.md`) to the W5c configuration reported above.

### Retrieval task (superseded)

| Configuration | nDCG@10 | Recall@1000 |
| --- | ---: | ---: |
| Current submission ranking | 0.7435 | 0.2489 |
| Fifteen-query pool, reranked | 0.6835 | 0.3092 |
| Splice: head 200 unchanged, tail from new pool | 0.7435 | 0.3109 |

The splice recipe keeps the first 200 ranks exactly as they are, so head
quality is provably unchanged, and appends the multi-query pool below that to
recover recall. Recall@1000 here is measured at a fixed depth of 1000 and is
not comparable to Recall@k above, which is measured at each topic's actual
variable submitted depth.

## Documentation

| Document | Contents |
| --- | --- |
| [pipeline/README.md](pipeline/README.md) | The final, team-merged pipeline: eight integrated versions, quick start, directory map |
| [pipeline/docs/ARCHITECTURE.md](pipeline/docs/ARCHITECTURE.md) | Architecture of the merged system |
| [pipeline/VERSIONS.md](pipeline/VERSIONS.md) | Version-by-version development log for the merged pipeline |
| [docs/RAG_REPRODUCTION.md](docs/RAG_REPRODUCTION.md) | Step-by-step reproduction of the RAG pipeline, including every prompt and all configuration |
| [docs/RESULTS.md](docs/RESULTS.md) | Full experiment log: what was tried, what worked, what did not, with measurements |
| [docs/dense_answer_prompt_example.txt](docs/dense_answer_prompt_example.txt) | The dense answer prompt as actually rendered for one topic |
| [docs/agentic-rag-literature-review.md](docs/agentic-rag-literature-review.md) | Literature review of retrieval and answer-quality directions |
| [docs/ROADMAP.md](docs/ROADMAP.md), [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | Milestone planning and status |

## Architecture

Two cooperating processes.

**Sidecar** (`src/sidecar.py`, Python, port 8765) owns everything that needs a
local model or an external CLI:

| Endpoint | Purpose |
| --- | --- |
| `/rerank` | cross-encoder rerank fused 1:1 with the BM25 prior |
| `/passages` | narrative-relevant passage selection from a full document |
| `/sentence_evidence` | supporting excerpts and support-strength scores per answer sentence |
| `/llm` | bridge to a CLI-hosted model (Codex CLI or Claude Code CLI) with an injection guard |
| `/aspect_coverage` | embedding check of which checklist aspects an answer covers |

**Runner** (TypeScript, in [pipeline/](pipeline/) for the merged system) is the per-topic agentic loop:
anchor BM25 search, weighted RRF fusion, rerank, iterative document reading with
an LLM sufficiency judge, dense answer generation, per-sentence verification,
and citation ordering. Full details in
[docs/RAG_REPRODUCTION.md](docs/RAG_REPRODUCTION.md).

The split keeps the control loop thin and deterministic while isolating all
model-specific work behind one HTTP contract. Any sidecar failure degrades
gracefully rather than aborting a topic.

## Repository layout

```text
pipeline/                        Final team-merged pipeline; produced the official 119-topic submission
config.py                        Shared paths and run settings
data/topics/                     Development topics
data/qrels/                      Three UMBRELA development qrels
docs/                            Reproduction guide, results, literature review, planning
runs/retrieval/                  BM25 development run and experiment evaluations
runs/rag/                        Agentic RAG run and citation-support judgments
decks/                           Weekly progress report
src/sidecar.py                   Local service for rerank, passages, evidence, LLM bridge
src/retriever.py                 Hosted Pyserini search and document-fetch client
src/run_baseline.py              Retrieval baseline runner
src/validate_run.py              Retrieval run validator
src/evaluate.py                  Retrieval evaluator
src/checklist.py                 Narrative to coverage-checklist decomposition
src/coverage.py                  Coverage matching against checklists or official nuggets
src/rag_tools.py                 LLM client, retrieval tools, and EvidenceLog
src/rag_baseline.py              Early Python agentic RAG loop
src/validate_rag_output.py       RAG schema and limit validator
src/verify_citations.py          Automated citation-support audit
```

Raw caches, debug traces, credentials, and local agent state are excluded.

## Setup

Tested with Python 3.11.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.local.example .env.local
```

Set two values in `.env.local`:

```dotenv
PYSERINI_API_TOKEN=...
NCHC_API_KEY=...
```

`PYSERINI_API_TOKEN` authenticates hosted ClimbMix search and document fetches;
follow the
[official Pyserini REST instructions](https://github.com/TREC-RAG/trec-rag-skills/tree/main/skills/pyserini-rest-api)
to request access. `NCHC_API_KEY` authenticates the OpenAI-compatible NCHC
endpoint used by the generator and the judge.

Never commit `.env.local` or any API token.

## Usage

Retrieval baseline:

```bash
.venv/bin/python src/run_baseline.py
.venv/bin/python src/validate_run.py runs/retrieval/bm25-narrative-top100.tsv
.venv/bin/python src/evaluate.py runs/retrieval/bm25-narrative-top100.tsv
```

Sidecar, required by the current RAG pipeline:

```bash
tmux new -d -s sidecar ".venv/bin/python -m src.sidecar > runs/sidecar.log 2>&1"
curl -s http://127.0.0.1:8765/health
```

The `/llm` bridge shells out to a CLI-hosted model. Point it at your own
installation with these optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `SIDECAR_CODEX_BIN` | `codex` | path to the Codex CLI, used for `gpt-5.6-sol` |
| `SIDECAR_CLAUDE_BIN` | `claude` | path to the Claude Code CLI, used for `claude-*` models |
| `SIDECAR_CLI_HOME` | unset | overrides `$HOME` for the CLI subprocess, needed when a `tmux` server inherits a different login's home directory |

Validate a RAG output file:

```bash
.venv/bin/python src/validate_rag_output.py <output>.jsonl
```

The full RAG run command is documented in
[docs/RAG_REPRODUCTION.md](docs/RAG_REPRODUCTION.md). Long runs should always be
started inside `tmux`; a 22-topic run takes roughly 75 minutes.

## Compliance with the official specification

The validator tracks the official skills repository, including the 2026-07-25
(v0.6.0) and 2026-07-29 updates:

- `metadata` may carry participant-defined fields, and `metadata.run_desc` is
  required.
- `references` may include documents that the answer does not cite.
- A citation may be a zero-based index into `references` or a ClimbMix document
  ID string.
- Multiple citations on one sentence must be ordered strongest support first.
- An `answer[].citations` array may be empty. Such an object is excluded from
  citation precision and scored zero for weighted citation recall.
- The word limit is `sum(len(item["text"].split()) for item in answer) <= 1024`.

For the Retrieval task, the submitted depth `k` is chosen per narrative. There
is no fixed cutoff to pad to and no maximum depth. Internal candidate pools may
use a fixed depth; only the submitted run must be variable-depth.

## Known limitations

- All reported scores are self-evaluated with an LLM judge on 22 development
  topics. Differences smaller than about 3 points should not be treated as
  real. Official scoring is organizer-run and not directly comparable.
- Citation support is checked per sentence-document pair. It does not measure
  overall answer relevance or redundancy.
- NCHC and hosted Pyserini are shared services; transient rate limits can
  lengthen batch runs.
- This line's own `runs/ladder/W5Final` artifact had two topics above the
  1024-word limit; that issue is superseded by the merged pipeline, whose
  submitted run in
  [pipeline/submission_official/](pipeline/submission_official/) has been
  checked against every word-limit and schema rule in the official spec with
  zero warnings.

## References

- [TREC RAG 2026 track](https://trec-rag.github.io/)
- [Official TREC RAG skills and task specifications](https://github.com/TREC-RAG/trec-rag-skills)
- [TREC RAG development data](https://github.com/TREC-RAG/trec-rag-data)
- [RAGDoll evaluation toolkit](https://github.com/castorini/RAGDoll)
