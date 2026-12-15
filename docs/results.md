[Home](../README.md) / [中文](../README.zh-CN.md) / [Reproduce](reproduce.md) / **Results** / [Data](data.md)

# What changes when the agent controls retrieval?

The central comparison is autonomous search **F** minus selective search **P**. The fixed pipeline **E12** is a second point of reference. All comparisons are paired by the original STARD question ID.

## 1. Candidate discovery and ranking are different decisions

<p align="center"><img src="../figures/fig1.png" width="660" alt="Search and selection steps for the three policies"></p>

The eligible set for fixed fusion is the union of the two reranked ten-item lists, not every article seen by their upstream rerankers. For P it is the seed plus retrieved IDs; for F it is the union of the autonomous search results. Deduplicate by corpus ID. The average number of eligible articles is **13.82** for fixed, **40.42** for selective and **117.66** for autonomous search.

## 2. The metric depends on how far the reader looks

<p align="center"><img src="../figures/fig2.png" width="690" alt="F minus P starts below zero at rank one and becomes positive from rank two; F minus fixed stays positive"></p>

Each point shows the difference in macro Recall@k, not the absolute recall of a method. At rank one the estimate is −0.50 pp (95% CI [−1.76, 0.77]); neither agent has a clear advantage. At rank ten, F leads by 2.87 percentage points. nDCG@10 increases from 0.7045 to 0.7174 (paired Δ +0.0129, 95% CI [0.0028, 0.0229]). First-hit MRR@10 is 0.7383 for F and 0.7389 for P.

| Comparison | Change in R@10 (pp) | 95% paired interval | Better | Equal | Worse |
|:--|--:|:--:|--:|--:|--:|
| F − P | +2.87 | [1.50, 4.26] | 175 | 1,265 | 103 |
| F − E12 | +5.60 | [4.10, 7.15] | 237 | 1,208 | 98 |
| P − E12 | +2.73 | [1.85, 3.63] | 101 | 1,414 | 28 |
| P − E12P | +2.76 | [1.88, 3.67] | 102 | 1,413 | 28 |

Intervals use 10,000 paired cluster-bootstrap resamples, seed 20261214. A cluster joins queries connected by character-bigram Jaccard similarity of at least 0.8 after normalization. Resampling preserves each question's cross-method pairing. The 1,536 clusters account for close duplicates, not variation across model calls. [Grouping code](../reproduction/replay/boot_groups.py) · [Scoring code](../reproduction/replay/metrics.py)

## 3. Why a larger candidate set is not enough

For question *q*, let *G* be its annotated articles, *C* the eligible candidates and *T* the ten selected articles. All ten must come from *C*. The following quantities are averaged **over questions**, with the same weight for each question.

- **Attainable recall U** = min(10, |G ∩ C|) / |G|. This is the best result a perfect selector could produce from this set. No observed eligible set contains more than ten positives.
- **Observed recall R** = |G ∩ T| / |G|.
- **Ranking shortfall S** = U − R. This is the share of positives available for selection but absent from the final ten. It does not measure reordering within the top ten.

<p align="center"><img src="../figures/fig3.png" width="720" alt="Increase in attainable recall, negative increase in loss and net difference by reference coverage"></p>

| F versus P | ΔU | ΔS | ΔR = ΔU − ΔS |
|:--|--:|--:|--:|
| All 1,543 questions | +6.11 | +3.24 | **+2.87** |
| Incomplete reference coverage, 521 | +16.93 | +4.95 | **+11.97** |
| Complete reference coverage, 1,022 | +0.59 | +2.36 | **−1.77** |

Numbers are in percentage points and rounded independently. The figure plots **−ΔS** to show its contribution. This is an accounting identity, not a causal estimate of the effect of any particular tool.

## 4. Follow each annotated pair

<p align="center"><img src="../figures/fig4.png" width="720" alt="Three-by-three transition matrices for all 2,717 question-article pairs"></p>

Rows show P on the left and E12 on the right. Columns always show F. **Out** means not retrieved, **Omitted** means retrieved but omitted from the top ten, and **Hit** means selected. Each matrix sums to 2,717, not 1,543.

| F versus P | Added hits | Lost hits | Net pairs | Contribution to macro R@10 |
|:--|--:|--:|--:|--:|
| Candidate available to only one pipeline | 194 | 74 | +120 | +3.78 pp |
| Candidate available to both pipelines | 17 | 45 | −28 | −0.91 pp |
| Total | 211 | 119 | **+92** | **+2.87 pp** |

The 92 additional pairs do not translate to 92 divided by 2,717. An article on a question with four labels contributes one quarter as much as an article on a single-label question.

[Table V](../paper/results/table5.csv) splits the shared row into 1,838 pairs inside the selective seed and 140 outside. The F-only/P-only counts are 8/36 inside and 9/9 outside. After weighting, the contributions are −1.04 and +0.12 pp, respectively (−0.91 before rounding the parts). The two subrows are not additional hits. For 15 of the 36 P-only pairs, P never expands the seed, so retention is automatic. Across all questions, the no-search and expanded contributions are −0.54 and −0.50 pp. The former is 51.84% of the in-seed contribution before rounding. It does not estimate the effect of forcing expansion.

This table partitions the **net gain**, not the **increase in shortfall**. Of the latter 3.24 pp, 71.72% comes from differences in omissions on exclusive pairs and 28.28% from shared pairs. These percentages use unrounded values and are not per-article miss rates.

F leaves out 102 of 296 exclusive pairs (34.46%) and 97 of 1,978 shared pairs (4.90%). These conditional rates refer to different sets of pairs; they do not compare ranking instructions on identical inputs.

### A closer look at 227 questions

F retrieved more annotated candidates than P for 227 questions. Final recall improved on 162, tied on 56 and declined on 9. Of the ties, 31 had no hits under either pipeline, 24 retained the same nonempty set and one exchanged hits without changing the count. For seven of the nine declines, all previous hits were still available to F. One lost a previous hit during search; the last combined search and selection failures. Among the 65 ties and declines, only one of 81 annotated pairs exclusive to the F pool reached its final ten.

These records identify **where** a hit disappeared, not the model's internal reason. [Question-level audit](../paper/RQ2-227/逐题分解-227.csv) · [575 pair histories](../paper/RQ2-227/逐条去向-575.csv)

## 5. Does shortfall vary with the observed pool size?

<p align="center"><img src="../figures/fig5.png" width="640" alt="Ranking shortfall and net gain by observed F pool size"></p>

| F candidates | Questions | F shortfall (pp) | P shortfall (pp) | F − P R@10 (pp) |
|:--|--:|--:|--:|--:|
| 1–50 | 114 | 1.84 | 0.58 | −1.13 |
| 51–100 | 554 | 4.34 | 1.93 | +0.31 |
| 101–150 | 473 | 5.91 | 2.61 | +4.72 |
| 151–200 | 402 | 8.36 | 3.50 | +5.35 |

The paired intervals in row order are [−3.22, 0.73], [−1.32, 1.94], [2.00, 7.42] and [2.04, 8.78] pp. The incomplete shares are 5.26%, 18.41%, 39.53% and 56.22%. Both agents are evaluated on the same questions in each row. Groups use the observed F pool size, not an assigned search depth or P's own pool size. Larger shortfalls coexist with larger recall gains across groups. This is not a controlled intervention. [Question-level data](../paper/results/questions.csv)

## 6. How far down the lexical rankings?

<p align="center"><img src="../figures/fig6.png" width="670" alt="Hit rates by best original or rewritten BM25 rank, including articles not returned by either query"></p>

| Best position in either reference list | Labeled pairs | Fixed hits | Selective hits | Autonomous hits |
|:--|--:|--:|--:|--:|
| 1–50 | 1,610 | 1,521 | 1,510 | 1,492 |
| 51–200 | 341 | 239 | 242 | 216 |
| 201 or later | 471 | 101 | 164 | 252 |
| Not retrieved | 295 | 44 | 67 | 115 |

These are **pair counts**. The figure normalizes each row by its label count. The rightmost group records no match for either reference query, not the absence of a legal answer.

The coverage analysis separately groups questions by whether every positive is covered at reference depths 50, 100, 200, 500 and 1,000, including the fixed RRF top ten in the reference set. At 200 the RRF list already lies in the union. The 1,000 threshold is a post-hoc lookup in stored rankings; the agent was not shown 1,000 articles.

[Table IV](../paper/results/table4.csv) reports F−P pointwise intervals at each depth. All five exclude zero for incomplete coverage. For full coverage the estimates are consistently negative, but only depth 200 excludes zero. Depth 200 also feeds a branch of the selective seed. These exploratory intervals are not adjusted for multiple comparisons.

## Limits of inference

The systems differ in candidate exposure, prompts and decision rules. These are whole-pipeline comparisons. The coverage groups and the 227-question subset use annotations for retrospective analysis and are not deployable routing rules. The data are pooled, not a fresh holdout. Scores do not establish legal correctness, generalization to another jurisdiction, or future API stability.

[Table and figure provenance](../paper/README.md) · [Robustness outputs](../reproduction/robustness.json) · [Full paired summary](../experiments/stard_paired_analysis_20261214/analysis/summaries.json)

