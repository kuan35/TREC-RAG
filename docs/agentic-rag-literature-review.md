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
