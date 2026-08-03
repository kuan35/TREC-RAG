# Agentic RAG research notes

These notes collect methods relevant to the current baseline's three main gaps: citation support,
answer coverage, and retrieval control. They are implementation leads, not claims that the methods
have already been integrated or reproduced in this repository.

## Citation support and answer quality

- [FActScore](https://arxiv.org/abs/2305.14251) decomposes long-form generations into atomic facts
  and checks each fact against evidence. The current pipeline approximates this idea at sentence
  level; a stronger version should split compound sentences into atomic claims.
- [ALCE](https://arxiv.org/abs/2305.14627) separates citation recall from citation precision. This is
  useful for distinguishing missing support from unnecessary citations.
- [RAGAS](https://arxiv.org/abs/2309.15217) separates faithfulness to retrieved context from answer
  relevance. The current verifier measures only the first category.
- [AutoNuggetizer](https://arxiv.org/abs/2504.15068) represents answer content as weighted nuggets.
  Nugget coverage is a practical way to measure whether all important parts of a narrative were
  answered.
- [ResearchRubrics](https://arxiv.org/abs/2511.07685) motivates rubric-based evaluation of deep
  research answers beyond a single factuality score.

## Retrieval and query formulation

- [HyDE](https://arxiv.org/abs/2212.10496) retrieves from a hypothetical document generated from the
  query.
- [Query2doc](https://arxiv.org/abs/2303.07678) expands the original query with generated text rather
  than replacing it. Both methods should be evaluated on development topics before they are used for
  a frozen test run.

For the Retrieval task, query changes can increase the number of unjudged documents and make offline
qrels-based scores harder to interpret. For the RAG task, broader retrieval is permissible, but the
extra evidence still has to improve answer quality enough to justify its noise and cost.

## Passage/chunk selection (evidence presentation)

The baseline previously showed the agent a fixed first-300-character prefix of each document
(`src/rag_tools.py`, `src/rag_baseline.py`) regardless of where the relevant content actually sits.
`src/passages.py` (added for docs/ROADMAP.md M1) replaces this with query-scored chunk selection:

- Fixed-size chunking with overlap (this repo: ~512 words, ~64-word overlap) is the standard baseline
  chunking strategy in practice (see e.g. [Chunking Strategies to Improve LLM RAG Pipeline
  Performance](https://weaviate.io/blog/chunking-strategies-for-rag) and [A Guide to Chunking
  Strategies for RAG](https://zilliz.com/learn/guide-to-chunking-strategies-for-rag)); more advanced
  semantic/query-adaptive chunking (e.g. [Query-Adaptive Semantic Chunking for
  RAG](https://arxiv.org/pdf/2605.22834)) is a plausible later upgrade, not needed for a first
  increment.
- Chunks are scored against the query with BM25 ([Robertson & Zaragoza, "The Probabilistic Relevance
  Framework: BM25 and Beyond"](https://www.nowpublishers.com/article/Details/INR-019)) — deliberately
  lexical, not neural, to match this increment's scope; IDF is computed within a single document's own
  chunks (choosing among one document's chunks is a different problem from corpus-level retrieval, so
  corpus-wide statistics aren't the right IDF source here).
- Selected passages are ordered highest-scoring first when assembled into a snippet, not left in
  document order, because of the "lost in the middle" effect: LLMs attend less to content in the
  middle of a long context than to content at the start or end ([Liu et al., "Lost in the Middle: How
  Language Models Use Long Contexts"](https://arxiv.org/abs/2307.03172)). A related, more general
  finding is [Dynamic Context Selection for RAG: Mitigating Distractors and Positional
  Bias](https://arxiv.org/pdf/2512.14313), which is a plausible future upgrade over simply
  sorting-by-score if positional effects turn out to matter more once passage selection is evaluated
  end-to-end.
- Hybrid lexical+embedding scoring is commonly recommended as a stronger baseline once an embedding
  model is available (see the BM25/dense comparison literature already cited under BM25's dense/hybrid
  retrieval discussions), but that overlaps with docs/ROADMAP.md M5 (dense/hybrid retrieval) and is out
  of scope for this lexical-only increment.

## Retrieval and stopping control

- [Self-RAG](https://arxiv.org/abs/2310.11511) uses explicit reflection signals to decide when to
  retrieve and whether generated content is supported.
- [Adaptive-RAG](https://arxiv.org/abs/2403.14403) selects retrieval effort based on question
  complexity instead of applying the same strategy to every query.

A practical next step for this repository is a narrative coverage checklist. The agent should track
which requested aspects have evidence and which have already been expressed in the answer. It should
finish only after the checklist is covered or a documented resource limit is reached.

## Evaluation tooling

[RAGDoll](https://github.com/castorini/RAGDoll) provides support assessment, nugget/rubric workflows,
and pairwise arena comparison. It is useful for local diagnostics, but its accepted input format
must be checked against the latest TREC RAG specification before use.
