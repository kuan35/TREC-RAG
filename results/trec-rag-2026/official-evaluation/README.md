# TREC RAG 2026 — Official evaluation results

Evaluation for CFDA submissions:

- Retrieval run: `cfda-vfs-deep`
- RAG run: `cfda-w5c`

## Retrieval (all narratives)

| Metric | Our score | Across-run median |
|---|---:|---:|
| Document precision (`set_P`) | 0.1240 | 0.3499 |
| Document recall (`set_recall`) | 0.5123 | 0.1002 |
| Retrieved documents (`num_ret`) | 1754.9 | 100 |
| Automatic nugget gain | 0.9150 | 0.6268 |
| Manual nugget gain | 0.9819 | 0.8965 |
| Nugget retrieval effort | 1919.3 | 100 |

## RAG (all narratives)

| Metric | Our score | Across-run median |
|---|---:|---:|
| Batch 1 Bradley–Terry score | 913.3 | 1048.7 |
| Batch 2 Bradley–Terry score | 949.2 | 1024.8 |
| Batch 1 human rubric (`all_strict`) | 0.7594 | 0.7325 |
| Batch 2 manual nugget (`all_strict`) | 0.6194 | 0.5556 |
| Batch 2 automatic nugget (`all_strict`) | 0.2048 | 0.1280 |

Additional details:

- Batch 1 BT confidence interval: [864.6, 962.0]
- Batch 2 BT confidence interval: [905.3, 993.1]
- Batch 1 side-by-side comparisons: 50 wins, 31 ties, 97 losses
- Batch 2 side-by-side comparisons: 95 wins, 24 ties, 119 losses
- Batch 1 human rubric `vital_strict`: 0.7657
- Batch 2 manual nugget `vital_strict`: 0.6049
- Batch 2 automatic nugget `vital_strict`: 0.2392

## Notes

These figures are taken from the `all` rows of the provided TSV evaluation reports. The across-run medians are not rankings. Document-level `num_ret` and nugget-level `effort` are different fields. Batch 1 and Batch 2 report different evaluation components.

Raw source files consist of 10 TSV exports (three retrieval and seven RAG reports). The overview above is only a summary and does not substitute for the per-narrative raw records.
