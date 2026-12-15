# Chinese statute retrieval: table replay

Check manifest.json before use. A bundle marked **synthetic** is a software test with invented cases; it is not evidence about STARD or a paper result. A formal bundle must contain 1,543 distinct questions, six rows per question and three agent traces per question. No credentials, downloads or model inference are needed for replay.

## Verify and reproduce

Use CPython 3.12 (reference build in manifest.json) and its standard library. From a clean checkout:

```sh
python -B replay.py --out ../recomputed
```

Omit --out to check in memory. A new output directory is required. Only for a synthetic example, use `python -B replay.py --allow-fixture`. For an independent check in a formal bundle, point `--source` at a local checkout containing the five original files with the byte hashes in protocol.json. Do not convert line endings. SHA256SUMS detects differences, not authorship; compare it with the separately released digest. The prediction seal is a commitment to the private archive, not a way to reconstruct private text.

## Files

* protocol.json records the pinned dataset, settings and method identifiers. prompts/ in the formal release contains unfilled templates only. The model name is an API alias; identical future model responses are not guaranteed.
* baselines.jsonl gives the original BM25 top list, E6 (deeper) and E7 (additional terms), plus their strict-parser alternatives. These are stored inputs, not regenerated model outputs. E12 fuses E7 and E6 using reciprocal ranks with offset 60, ties by ascending document ID. E12P retains E7's first five and fills from E12 without repeats.
* predictions.jsonl: qid, method, status, ordered_doc_ids. E1 is raw BM25. R reranks E12P with first-check evidence. P expands and reviews the seed before reranking. F starts with the question only. Short historical lists are not padded. A terminal invalid submission is an empty list, not a dropped question.
* traces.jsonl: one row per R/P/F decision. R and P start from E12P; R shares P's first check and is charged no separate check. F starts empty. Events are chronological. Retrieval ids are in retrieval order, including earlier hits. Deduplicate by first occurrence across turns. link is a zero-based issue index for supplement, a one-based previous turn for deepen, or [document ID, one-based sentence] for related. Evidence rows give [state, document ID, sentence], with nulls if unavailable. Calls give [stage, submission rounds, transport attempts, syntax fixes]. Stop values: fixed, autonomous, limit, invalid. No raw consultations, generated search strings, credentials, bill or chain of thought are included.
* evaluation/index.jsonl is a separate post-seal scoring key containing query IDs, positive document IDs and near-duplicate cluster IDs. Numeric identifiers can be linked to the public source. Neither use these data as prompts nor infer legal accuracy from agreement with annotated document IDs.

## Evaluation

main.csv reports per-question means except matches5/10, which are counts of matched pairs. top1, hit10 and complete10 are rates; mrr10 uses the first annotated hit. recallK is the fraction of each question's positives in its first K, averaged across questions. Scores range from 0 to 1. The primary contrast is F minus P on macro recall10. The strict rows change stored fusion inputs only, not downstream agent calls. without_pilot omits the 15 development IDs for a sensitivity check, not a new holdout.

paired.csv gives left minus right, wins, ties, losses and percentile intervals by paired question cluster (10,000 draws, seed 20261214; 100 for fixtures only). The clustering uses normalized character bigrams and Jaccard >= 0.8. These intervals do not model variation across repeated external calls. per_query.csv provides the six scores per query. origins.csv separates unseen from seen-but-not-ranked and tracks newly selected vs promoted items. For F, "first" means its own first search, whereas "vs_seed" always uses E12P. behavior.csv totals these counts by method. Provenance does not isolate a causal contribution of a single agent action.

## Attribution

Source: [STARD, pinned revision](https://github.com/oneal2000/STARD/tree/bae10e1f358685446c3af4b15e7b94724f83bc9e), [Su et al., Findings of EMNLP 2024](https://aclanthology.org/2024.findings-emnlp.625/). Upstream material: Copyright (c) 2024 THUIR, MIT, see STARD-LICENSE. This notice does not assign an upstream license to the authors' new code.
