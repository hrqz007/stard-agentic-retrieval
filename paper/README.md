[Home](../README.md) / [中文](../README.zh-CN.md) / [Run instructions](../docs/reproduce.md) / **Reviewer index · v1.3.0**

# From archived rankings to the revised paper

Run `python -B -S reproduce.py --out generated` from the repository root (CPython 3.12 or 3.13, no optimization). The release reproduces **measurements of the archived outputs**, not a new sample from an external model. [Redraw the figures and optionally check an author's DOCX](../docs/reproduce.md#5-redraw-figures). No paper file is required to reproduce the results.

The runner verifies the [replay](../reproduction/replay/), [archived rankings](../archive/README.md) and [paired analysis](../experiments/stard_paired_analysis_20261214/analyze.py). It reruns [intervals](intervals.py), [score and coverage checks](05_audit.py) and [candidate checks](06_check.py) before [revision.py](revision.py) assembles the revised outputs. The **tables inside 05_audit.json and 06_data.json are historical intermediates**; use the CSVs below. The [reference directory](results/) mirrors the new export. The [earlier version](https://github.com/hrqz007/stard-agentic-retrieval/tree/v1.2.0) retains the prior analysis.

## Tables

| Paper | English / 中文 | Quantity and denominator |
|:--|:--|:--|
| I | [CSV](results/table1.csv) / [中文](results/zh/table1.csv) | Six pipelines. Macro R@1/5/10 in percent; binary nDCG@10 uses log₂(rank+1) discounts and an ideal list of up to ten labels. Hits are pairs; Full counts questions. |
| II | [CSV](results/table2.csv) / [中文](results/zh/table2.csv) | Paired R@10 differences and intervals in percentage points (pp), plus wins/ties/losses over 1,543 questions. |
| III | [CSV](results/table3.csv) / [中文](results/zh/table3.csv) | Reference coverage at depth 200, not seed coverage. Group-specific R@10 and F−P intervals. |
| IV | [CSV](results/table4.csv) / [中文](results/zh/table4.csv) | Reference depths 50–1,000, from archived BM25 ranks. F−P estimates and pointwise intervals for incomplete and full coverage. Two Word header rows are flattened. F−E12 estimates remain in the JSON. |
| V | [CSV](results/table5.csv) / [中文](results/zh/table5.csv) | Changes in top-ten hits. In/out of the selective seed subdivides the shared F/P row; No search and Expanded further split In seed only. Do not sum parent and children. |
| VI | [CSV](results/table6.csv) / [中文](results/zh/table6.csv) | Selective expansion by seed completeness. Up/Same/Down compare P to E12P on expanded questions only. |

## Figures

[plots.py](plots.py) reads [figure_data.json](results/figure_data.json). Use the output of your own replay via `--data generated/figure_data.json`.

| Figure | English / 中文 | Data |
|:--|:--|:--|
| 1 | [PNG](../figures/fig1.png) / [中文](../figures/zh/fig1.png) | Method schematic, drawn from the [protocol](../reproduction/replay/protocol.json); no estimated values. |
| 2 | [PNG](../figures/fig2.png) / [中文](../figures/zh/fig2.png) | `curves` and `curve_ci`: F minus P and F minus E12 at cutoffs 1–10, with pointwise paired 95% intervals. |
| 3 | [PNG](../figures/fig3.png) / [中文](../figures/zh/fig3.png) | `breakdown`: ΔU, ΔS, ΔR, lower and upper 95% limits; the second bar plots −ΔS. |
| 4 | [PNG](../figures/fig4.png) / [中文](../figures/zh/fig4.png) | `matrix`: rows = comparator, columns = F, states = absent, available but missed, hit. Each matrix sums to 2,717. |
| 5 | [PNG](../figures/fig5.png) / [中文](../figures/zh/fig5.png) | `pool_size`: observed F candidate counts define both agents’ groups. The upper panel shows both shortfalls; the lower shows F−P with pointwise intervals. Counts: 114, 554, 473, 402. |
| 6 | [PNG](../figures/fig6.png) / [中文](../figures/zh/fig6.png) | `bins`: total pairs and E12/P/F hits by better BM25 rank. Normalize by each band's pair count. |

## Text and row-level evidence

[article_analysis.json](results/article_analysis.json) contains the unrounded statistics. Recall, first hits and average discounts differ: a hit at rank one contributes 1 divided by the number of annotations to R@1, but always counts once in `first_hits`.

| Topic | JSON fields or drill-down |
|:--|:--|
| Data, fixed stages and cutoffs | `dataset`, `fixed_stage_recall_pct` (R@5, R@10), `scores` (including MRR, ceilings and mean pool sizes), `intervals` |
| Coverage, annotation counts and robustness | `strata_CI_pp`, `multi_pct`, `weighted_contribution_pp`, `moved_200_to_1000` |
| Where the extra shortfall arises | `shortfall`: exclusive and shared contributions to the **change in shortfall**, not to net recall |
| More annotated candidates | `more_available`; [227 questions](RQ2-227/逐题分解-227.csv) and [575 pair histories](RQ2-227/逐条去向-575.csv) from [audit_more227.py](audit_more227.py) |
| Seed membership and retention | `shared`, `shared_seed_by_expansion` and [1,978 shared annotated pairs](results/shared_pairs.csv). Each row is a question–article pair. Flags indicate seed membership, P expansion and selection by each agent. |
| Search actions | `P_extra_mean`, `supplement`, `F_retrievals_mean`, `F_original_first`, `F_audit_questions`, `outside_reference_*`, `inside_reference_delta` |

In [questions.csv](results/questions.csv), `S_F`, `S_P`, `R10_F`, `R10_P` are fractions. The final five `full_*` columns are reference coverage flags at each depth. `in_seed`, `outside_seed`, `ndcg10` and `r1_pp` are **paired contributions**, not flags. For each shared subset, take 100 × (F hits − P hits) / number of annotations on the question, including zero for questions without such hits. Average over **all 1,543** questions. This gives −1.04 pp inside and +0.12 pp outside (joint −0.91 pp using unrounded values). The other two columns are raw ΔnDCG@10 and ΔR@1 in pp.

[uncertainty.py](uncertainty.py) uses the same ordered cluster draws for all depth, cutoff, pool-size and seed contrasts. `diagnostics.reference_depth` carries F−P and F−E12 estimates separately. `diagnostics.seed_no_search` and `diagnostics.seed_expanded` sum in their point estimates only. `no_search_share_pct` divides the former by the total contribution inside the seed, before rounding. `omitted_F` uses pair counts rather than question weights. `without_pilot` excludes the 15 pilot questions; it is not a held-out evaluation. `short_BM25` lists the three raw rankings with fewer than ten articles.

The four `intervals` entries are [mean, lower, upper] using [paired cluster bootstrap](../reproduction/replay/metrics.py), seed 20261214, 10,000 draws, 1,536 clusters. Numeric comparisons use unrounded values; table cells are formatted separately. The agent runs were not repeated to estimate model variance.

