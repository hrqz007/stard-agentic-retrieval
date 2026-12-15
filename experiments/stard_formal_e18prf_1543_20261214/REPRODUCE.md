# E18: a paired study of Chinese statute retrieval

This is a research review copy, not a legal advice system. To verify the six-method paper table, extract the archive to an empty directory and run from its root with CPython 3.12:

```sh
python -B -S replay/replay.py --check-stage --out recalculated
python -B -S supplement.py replay recomputed-extra
```

Use fresh output paths. No keys, calls, network, third-party packages, or model weights are required. The first command checks the published numeric inputs and byte-compares the five regenerated CSV files with replay/tables/. The second reconstructs supplement/groups.json, brief.json and detail.csv. Review the outer CHECKSUMS.sha256 as well as replay/SHA256SUMS. See [the data dictionary](replay/README.md) for the optional original dataset check, model templates and field definitions.

## Study design

All 1,543 originally labeled STARD queries were retained together. E1 uses the original BM25 ranking. E12 and E12P are deterministic fusions of earlier neural rankings E7 and E6. They are not model-free baselines. R and P start from E12P, sharing the initial question-only planning and first evidence check. R can reorder only the original ten. P may add candidates, verify again and select freely. F starts from the question alone and chooses tools up to a fixed limit. The three agent arms used new decisions even for 15 previously seen pilot queries. Scores from these development runs were never substituted for formal outputs. The model alias was deepseek-flash with thinking enabled and high reasoning effort. A new service call is not expected to be deterministic.

## Interpretation

The primary contrast is F minus P on macro Recall@10. Supplemental results are descriptive. The D-ID of a document within a prompt is not its corpus ID; published records use corpus IDs. Origin counts refer to question/document pairs. "seed" in origins means present in E12P; P/F/PF/neither indicates selection in the final lists. F's first search is not equivalent in depth or composition to P's seed. The no-expansion group is selected by the procedure, not a randomized control. Cluster intervals describe variability across sampled question groups, not model-call randomness. Near-duplicate grouping is not a train/test split. Results describe agreement with annotations, not correctness of legal advice.

Do not infer legal facts from or attempt reidentification of public query IDs. The underlying STARD release, citation and copyright notice are described in replay/README.md and replay/STARD-LICENSE. This package intentionally excludes private receipts, billing, free-text consultations, generated queries and reasoning.
