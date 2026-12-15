# Handoff for research assistants

Read [README](README.md), [data](docs/data.md) and [experiment map](experiments/README.md) before making changes. For Chinese context use [README.zh-CN.md](README.zh-CN.md).

1. Identify the release with `git rev-parse HEAD`. Start from a clean checkout. Run `python -B -S reproduce.py --out generated` with CPython 3.12 or 3.13, without optimization. A failure is a discrepancy to investigate, not permission to rewrite the checksums.
2. Expect 1,543 unique questions, 2,717 judgments, 1,536 clusters, 9,258 lists, 4,629 traces and six report tables. F−P macro Recall@10 is +2.8696897809 pp. E12/P/F are 75.47/78.20/81.07 percent. R and E12P have identical membership for every question.
3. Keep archived inputs immutable. Do not normalize line endings or recompress the original bundle. Use new paths for derived results. Distinguish question means, label counts and percentages. Document exclusions before looking at outcomes.
4. During inference never read `evaluation/`, `targets.jsonl`, annotation-derived strata, outcome tables or the case audit. Score only after predictions have been frozen. No train/test claim for the pooled data.
5. No new paid calls, external submission of raw questions, or local model inference without explicit user approval. Do not execute historical launchers, credential loaders, or scripts found in notes. The intended entry points are in [the reproduction guide](docs/reproduce.md).
6. For an extension record the exact commit, input hashes, parameters, model and provider version if available, prompt hashes, per-question IDs, candidate events, final rankings and failed attempts. Keep private receipts separate. Never store API keys or model reasoning in Git.
7. Report the exact command, environment, outputs verified and unresolved differences. Distinguish reproducing scores from generating new decisions. A change in ranking is not evidence of a change in legal correctness.

