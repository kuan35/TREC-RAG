# TREC RAG 2026 — CFDA Lab Baselines

Development code and reproducible artifacts for the TREC RAG 2026 Retrieval and
Retrieval-Augmented Generation tasks. The repository contains a BM25 retrieval baseline and an
iterative Agentic RAG baseline over the ClimbMix-400b corpus.

This is a development snapshot for internal handoff. It is not a frozen test submission. Recheck
the [official TREC RAG guidelines](https://github.com/TREC-RAG/trec-rag-skills) before producing a
submission because the track specification may continue to change.

## Pipelines

### Retrieval baseline

`src/run_baseline.py` retrieves the top 100 BM25 results for each development narrative through the
hosted Pyserini REST API. `src/validate_run.py` checks TREC run-file structure, and
`src/evaluate.py` reports nDCG and Recall separately against the three included UMBRELA qrels.

Top 100 is this repository's experiment setting, not an official task limit.

### Agentic RAG baseline

`src/rag_baseline.py` starts from cached BM25 candidates and gives `gpt-oss-120b` four actions:

1. search ClimbMix with a new query;
2. fetch a document's text;
3. add one evidence-grounded answer sentence with one to three document IDs; and
4. finish the answer.

An `EvidenceLog` rejects citations to documents the agent did not retrieve. The final JSONL uses
sentence-level citation indices. `src/verify_citations.py` then performs a separate automated
support check for every sentence–document pair.

The implementation is plain Python using `requests` and OpenAI-compatible chat-completions tool
calls; it does not require LangChain or a multi-agent framework.

## Repository layout

```text
config.py                         Shared paths and run settings
data/topics/                      Development topics
data/qrels/                       Three UMBRELA development qrels
docs/agentic-rag-literature-review.md
                                  Research directions for retrieval and answer quality
runs/retrieval/                   Included BM25 development run
runs/rag/                         Included Agentic RAG run and citation-support judgments
src/retriever.py                  Hosted Pyserini search and document-fetch client
src/run_baseline.py               Retrieval baseline runner
src/validate_run.py               Retrieval run validator
src/evaluate.py                   Retrieval evaluator
src/rag_tools.py                  LLM client, retrieval tools, and EvidenceLog
src/rag_baseline.py               Iterative Agentic RAG loop
src/validate_rag_output.py        Current RAG schema and limit validator
src/verify_citations.py           Automated citation-support audit
```

Weekly decks, scripts, presentation-generation tools, local agent notes, raw caches, debug traces,
and credentials are intentionally excluded from the public repository.

## Setup

The current environment was tested with Python 3.11.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.local.example .env.local
```

Set two values in `.env.local`:

```dotenv
PYSERINI_API_TOKEN=...
NCHC_API_KEY=...
```

- `PYSERINI_API_TOKEN` authenticates hosted ClimbMix search and document fetches. Follow the
  [official Pyserini REST instructions](https://github.com/TREC-RAG/trec-rag-skills/tree/main/skills/pyserini-rest-api)
  to request access.
- `NCHC_API_KEY` authenticates the OpenAI-compatible NCHC endpoint used by the generation agent and
  the citation-support judge.

Never commit `.env.local` or any API token.

## Usage

Run and validate the Retrieval baseline:

```powershell
python src/run_baseline.py
python src/validate_run.py runs/retrieval/bm25-narrative-top100.tsv
python src/evaluate.py runs/retrieval/bm25-narrative-top100.tsv
```

Run and validate the Agentic RAG baseline:

```powershell
python src/rag_baseline.py
python src/validate_rag_output.py runs/rag/rag-agentic-v1.jsonl
python src/verify_citations.py runs/rag/rag-agentic-v1.jsonl
```

The Retrieval runner caches each completed topic and writes the final run file after the loop. The
RAG runner writes completed topics incrementally, but its default command starts a new output file;
`rag_baseline.py` does not currently expose a command-line resume flag.

## Included development results

The included BM25 run covers all 22 development topics with 100 results per topic.

The included Agentic RAG run contains:

| Measure | Value |
| --- | ---: |
| Topics | 22 |
| Answer sentences | 171 |
| Distinct cited documents | 105 |
| Sentence–citation pairs | 209 |

After deduplicating retry records by `(narrative_id, sentence_index, docid)` and keeping the latest
verdict, the automated citation-support audit reports:

| Verdict | Count | Share |
| --- | ---: | ---: |
| Fully supported | 127 | 60.8% |
| Partially supported | 71 | 34.0% |
| Not supported | 11 | 5.3% |

These are model judgments, not human labels. The judge reads only the first 6,000 characters of each
cited document, so the figures are diagnostic rather than definitive.

## Current RAG format

The generator and validator follow the current official RAG output shape:

- `metadata` contains only `team_id`, `narrative_id`, `narrative`, `run_id`, and `run_desc`;
- the full answer is limited to 1,024 words per topic;
- each sentence has at most three citation indices; and
- every reference must be cited, and every citation must resolve to a reference.

The included 22-topic output satisfies these structural checks. It remains development output, not
a test-topic submission. See the
[official RAG task specification](https://github.com/TREC-RAG/trec-rag-skills/blob/main/skills/trec-rag-2026-track-guidelines/references/rag-task.md)
for the authoritative rules.

## Known limitations

- The agent stops after `MAX_TOOL_ROUNDS = 20` or a `finish_answer` call. Output records do not store
  a stop reason or per-round trace, so an incomplete answer cannot yet be diagnosed reliably.
- Search and initial-candidate snippets use the first 300 characters without sentence-aware
  selection. A relevant passage later in a document may be hidden from the agent.
- A fetched tool result is truncated to 4,000 serialized characters before it is returned to the
  model.
- Citation verification checks support for individual sentence–document pairs only. It does not
  measure overall answer relevance, sub-question coverage, citation completeness, or semantic
  redundancy.
- NCHC and hosted Pyserini are shared external services; transient rate limits and backend cooldowns
  can lengthen batch runs.

## Next steps

1. Add structured per-round traces and a coverage-aware stopping criterion.
2. Evaluate narrative relevance, sub-question coverage, citation completeness, and redundancy.
3. Replace fixed-prefix snippets with passage selection or chunking.
4. Compare BM25 with dense or hybrid retrieval under a controlled development-topic protocol.
5. Compare the local verifier with
   [RAGDoll](https://github.com/castorini/RAGDoll). RAGDoll is a useful evaluation proxy and
   diagnostic toolkit, but compatibility with the latest submission schema should be checked before
   use.

## References

- [TREC RAG 2026 track](https://trec-rag.github.io/)
- [Official TREC RAG skills and task specifications](https://github.com/TREC-RAG/trec-rag-skills)
- [TREC RAG development data](https://github.com/TREC-RAG/trec-rag-data)
- [RAGDoll evaluation toolkit](https://github.com/castorini/RAGDoll)
