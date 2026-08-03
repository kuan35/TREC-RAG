# Experiment log and results

All measurements are on the 22 development topics. RAG scores use RAGDoll-style
official prompts with `gpt-oss-120b` as judge and the official development
nuggets. Retrieval scores use `src/evaluate.py` against the three UMBRELA qrels,
reported on two tracks: the original qrels, and qrels extended with additional
UMBRELA judgments for documents our experiments surfaced that the original pool
never judged.

Metric abbreviations: V_strict is strict coverage over vital nuggets, A is
coverage over all nuggets, FS is the share of sentence-citation pairs with full
support, NS is the share with no support.

A 3-point difference on 22 topics is treated as noise. Nothing below that
threshold is claimed as a result.

---

## 1. RAG task: finding and fixing the coverage bottleneck

### 1.1 Measurement first

Answers averaged 217 to 245 words against an official limit of 1024, using 21
percent of the available budget. The official baseline example writes 665 words.
Published work on this evaluation reports that nugget recall rises
monotonically with answer length and that there is no verbosity penalty.

### 1.2 The dense writing prompt

The answer-generation prompt was rewritten to require 900 to 1010 words, one
atomic fact per sentence at most 35 words, verbatim preservation of named
entities and numbers, sections organized by the topic's checklist aspects at 80
to 120 words each, and no introduction, conclusion, or filler. Evidence supplied
to the writer was also doubled, from 6 documents at 1000 characters to 12
documents at 2500 characters.

| Configuration | Words | V_strict | A | FS | NS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 245 | 0.262 | 0.320 | 48.3% | 12.5% |
| Four-layer stack (previous week) | 217 | 0.232 | 0.287 | 75.2% | 2.5% |
| Plus dense writing | 693 | 0.408 | 0.472 | 67.0% | 5.9% |
| Plus gap-fill layer | 670 | 0.393 | 0.458 | 66.1% | 7.8% |
| Plus deeper evidence (20 reads, set selection) | ~690 | 0.379 | 0.431 | 68.6% | 3.8% |

Dense writing alone is worth 17.6 points of V_strict. The two follow-on layers
are honest no-ops: the gap-fill layer fired zero times because the writer
already covers every checklist aspect, and reading more documents did not help.
The bottleneck was how the answer was written, not how much evidence was
available.

The cost was citation quality: sentence count rose roughly fourfold and FS fell
from 75.2 to 67.0 percent.

### 1.3 Changing the writer model

Switching the writer to `gpt-5.6-sol` through the Codex CLI subscription bridge
(no API spend) resolved the tradeoff.

| Configuration | Words | V_strict | A | FS | NS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense writing, gpt-oss writer | 693 | 0.408 | 0.472 | 67.0% | 5.9% |
| Dense writing, gpt-5.6-sol writer | 880 | 0.395 | 0.475 | 97.4% | 0.6% |

The model drafts closely to the evidence: verification rewrote only 22 sentences
and dropped none. It also fills the word budget more reliably.

### 1.4 Analyzing the remaining misses

Missed vital nuggets were classified by comparing each one to the best-matching
answer sentence, using a similarity threshold calibrated at the 25th percentile
of supported-nugget similarity rather than an arbitrary cutoff. Of 570 missed
vital nuggets, 62 percent were never written at all (specific facts absent) and
38 percent were written but only in general terms, earning partial credit.

This motivated one added prompt rule: prefer the most specific fact available,
naming people, organizations, causes, and outcomes.

| Configuration | Words | V_strict | A | FS | NS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense writing, gpt-5.6-sol | 880 | 0.395 | 0.475 | 97.4% | 0.6% |
| **Plus specificity rule (final)** | **924** | **0.414** | **0.483** | **96.4%** | **0.3%** |

### 1.5 Positioning against published results

From the TREC 2025 RAG track overview (arXiv 2603.09891), on the same 22
narratives: under post-edited nuggets with automatic assignment, which is the
setting closest to this evaluation, the best run scored 0.50 and the median was
approximately 0.36. Under fully manual assessment the best run scored 0.39.

At 0.414 this system is upper-tier under the automatic yardstick. It is not
comparable to the 0.39 manual figure, which uses a different protocol.

---

## 2. RAG task: approaches tested and not adopted

### 2.1 Claude (Fable 5) as writer

Three topics, configuration identical to the final recipe with only the writer
swapped.

| Configuration | Words | V_strict | A | FS |
| --- | ---: | ---: | ---: | ---: |
| gpt-5.6-sol writer | 832 | 0.461 | 0.546 | 95.5% |
| Claude Fable 5 writer | 1021 | 0.409 | 0.535 | 100% |

Citation support was perfect and the word budget was filled more completely, but
coverage fell 5.2 points, winning on only one of three topics. Below the
adoption bar, so not adopted.

This pilot did surface a real defect: the verification step can rewrite
sentences in a way that pushes an answer back over the 1024-word limit. One
topic reached 1058 words, which the official validator would reject. The runner
now trims to the word cap a second time after verification.

### 2.2 Three-draft union merge

Three drafts per topic with different fact-selection emphasis (neutral,
quantitative, causal), merged into one deduplicated answer capped at 980 words.
Rationale: coverage credits a fact for being present at all, and drafts written
from different angles miss different aspects.

| Configuration | Words | V_strict | A | FS |
| --- | ---: | ---: | ---: | ---: |
| Single draft | 1021 | 0.409 | 0.535 | 100% |
| Three-draft union | 986 | 0.438 | 0.545 | 98.1% |

This clears the adoption bar at plus 2.9 points of V_strict with support held.
It is the one approach tested this week where the plausible hypothesis survived
measurement.

It is nonetheless deferred, for cost reasons. The pilot used 45 model calls for
3 topics; the same recipe over 119 topics is roughly 40 times that volume, at
about 3 times the per-topic call count of the single-draft recipe. Every call
carries roughly 30,000 characters of evidence context. Measured against a
weekly subscription quota, the 3-topic pilot alone consumed about 7 percent.
The single-draft recipe is already validated across all 22 topics at V_strict
0.414, whereas this result rests on 3 topics. Revisit only after a full
22-topic confirmation and with confirmed quota headroom.

---

## 3. Retrieval task

### 3.1 Pool depth

BM25 recall at increasing depth, relevance grade 2 or higher:

| Depth | Recall | Gain per additional 1000 |
| ---: | ---: | --- |
| 500 | 0.203 | - |
| 1000 | 0.266 | +6.4 points |
| 2000 | 0.344 | +7.7 points |
| 3000 | 0.393 | +4.9 points |
| 5000 | 0.462 | +2.9 points |

Going from depth 1000 to 5000 nearly doubles the number of relevant documents
in the pool, but returns diminish. Depth 5000 is a reasonable stopping point and
10000 is not worthwhile.

Depth alone does not change nDCG@10: a deeper pool holds more relevant
documents but does not reorder the head. Realizing that recall requires a
reranker strong enough to lift deep documents forward.

### 3.2 Multi-query pooling and the splice recipe

Following the official recipe, each narrative generates 15 queries: the
narrative itself, 4 rewrites, and 10 sub-aspect queries, fused with reciprocal
rank fusion.

| Configuration | nDCG@10 | Recall@1000 |
| --- | ---: | ---: |
| Current submission ranking | 0.7435 | 0.2489 |
| Fifteen-query pool, reranked | 0.6835 | 0.3092 |
| **Splice: head 200 unchanged, tail from new pool** | **0.7435** | **0.3109** |

The new pool improves recall but damages the head. The splice keeps ranks 1
through 200 exactly as they are, which makes head quality provably unchanged,
and appends the new pool below. Recall rises 25 percent at no cost to nDCG@10.

Queries generated by `gpt-5.6-sol` outperformed those from `gpt-oss`
(Recall@1000 0.309 versus 0.296).

### 3.3 Rerankers tested and rejected

Three reranker swaps were evaluated under controlled conditions, changing only
the reranker and holding the candidate pool and evaluation fixed.

**Ettin-150m.** Reported strong leaderboard results. Measured 0.578 and 0.582
nDCG@10 against 0.7441 for the incumbent MiniLM configuration on the same
pools. Rejected.

**Qwen3-Reranker-8B pointwise**, the middle stage of the official cascade,
applied to the cached BM25 top-1000 with 2000-character document heads:

| Ranking | nDCG@10 (codex / qwen / ministral) |
| --- | --- |
| Current submission ranking | 0.700 / 0.738 / 0.809 |
| Qwen3-8B order alone | 0.393 / 0.411 / 0.492 |
| Qwen3-8B fused 1:1 with BM25 | 0.681 / 0.701 / 0.782 |

Its own ordering scores below raw BM25 at 0.684. A sanity check confirmed the
signal is not inverted: reversing its ranking scores 0.032. Diagnosis: the model
assigns nearly identical scores across the head, with 54 percent of the top 100
scores tied to four decimal places. It judges these documents all relevant,
which is true but useless for ordering. Even with the same fusion treatment the
incumbent receives, it remains 2 to 3 points behind. Rejected.

**FIRST/Qwen3-8B listwise**, applied to our own top 100 using sliding windows of
20 with stride 10, bottom-up:

| Track | nDCG@10 change, original qrels | nDCG@10 change, extended qrels |
| --- | ---: | ---: |
| codex | +0.2 points | +1.0 points |
| qwen | -1.4 points | -0.4 points |
| ministral | -0.0 points | +1.0 points |

Every change falls inside the noise band. Unlike the pointwise stage it does not
damage the head; it simply cannot improve an already-strong ordering. Not
adopted.

**LateOn** was not tested. It requires document text for ranks 1001 to 5000,
roughly 88,000 documents, which was blocked on corpus access.

The consistent finding across three attempts is that reranker quality reported
elsewhere does not transfer. Each candidate must be measured on this data, under
controlled conditions, before adoption.

### 3.4 Sub-aspect quotas

Reserving submission slots for each sub-aspect query collapsed nDCG@10 to 0.19.
Rejected.

---

## 4. Checklist generation quality

The coverage checklist decomposes each narrative into sub-aspects and is
generated from the narrative text alone, with no access to official nuggets,
qrels, or reference answers. This is required because the organizers do not
release nuggets for the 119 test narratives.

Measuring the generated checklists against the official development nuggets by
embedding similarity:

| Measure | Value |
| --- | ---: |
| Official aspects matched by a generated item | 162 of 218 (74.3%) |
| Generated items matching an official aspect | 162 of 170 (95.3%) |

Precision is high: nearly every generated aspect corresponds to a real one. The
recall gap is explained almost entirely by count, not by quality:

| Group | Topics | Mean coverage of official aspects |
| --- | ---: | ---: |
| Generated count at least equals official count | 8 | 96.4% |
| Generated count below official count | 14 | 70.6% |

When enough aspects are generated, coverage is essentially complete. The
shortfall tracks the count gap directly: topic 161 has 19 official aspects
against 8 generated, covering 42 percent; topic 897 has 15 against 8, covering
53 percent.

The binding constraint is the instruction in the generation prompt that caps
output at 5 to 12 sub-aspects, not the capability of the model producing them.
Raising that cap is the indicated change, and it costs nothing extra: the same
single call per topic.

---

## 5. Official specification tracking

Two updates were incorporated after the initial v0.6.0 review.

The 2026-07-25 update relaxed three rules and added one: participant-defined
metadata fields are allowed, `references` may contain uncited documents,
citations may be document ID strings, and multiple citations on one sentence
must be ordered strongest support first.

The 2026-07-29 update to `rag-task.md` clarified several points with practical
consequences. The word limit is formally
`sum(len(item["text"].split()) for item in answer) <= 1024`. An
`answer[].citations` array may be empty: such an object is excluded from
citation precision scoring and scored zero for weighted citation recall, so any
penalty for citing nothing falls on recall alone. Markdown, including headings
and table rows, is permitted as its own answer object, and validators must not
require grammatical sentence structure or sentence-final punctuation.

Checking the local validators against this revealed both were stricter than the
specification: both rejected an empty `citations` array outright. Both were
corrected. The condition is currently inert because the generator always
produces at least one citation per sentence, but it was silently out of
specification.

A separate finding applies to the whole team: the official specification
requires `metadata.run_desc`, and the shared baseline output omits it.

For the Retrieval task, the specification states that the submitted depth is
chosen per narrative, that there is no fixed cutoff to pad to, and that there is
no maximum depth. Internal candidate generation may use a fixed large depth;
only the submitted run must be variable-depth. The per-narrative cutoff here
comes from a calibrated score threshold, which on the development set yields
between 35 and 97 documents per narrative.

---

## 6. Engineering defects found and fixed

1. Long JSON answers were truncated at a 4096-token output limit. Raised to
   8192 after confirming a 916-word answer completes cleanly.
2. Verifying more than 70 sentences in a single call caused JSON parse
   failures. Verification is now batched at 20 sentences.
3. The verification step could rewrite sentences past the 1024-word limit. The
   word-cap trim now runs a second time, after verification.
4. The answer validator accepted empty answers, silently disabling the fallback
   chain. It now requires a non-empty answer and references.
5. A naive 0.5 cosine threshold for coverage classification placed every item
   in one bucket. Replaced with a threshold calibrated from the distribution of
   supported-nugget similarities.
