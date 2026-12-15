[Home](../README.md) / [中文](../README.zh-CN.md) / [Reproduce](reproduce.md) / **Results** / [Data](data.md)

# What changes when the agent controls retrieval?

The central comparison is autonomous search **F** minus selective search **P**. The fixed pipeline **E12** is a second point of reference. All comparisons are paired by the original STARD question ID.

## 1. Candidate discovery and ranking are different decisions

<p align="center"><img src="../figures/fig1.png" width="660" alt="Search and selection steps for the three policies"></p>

The eligible set for fixed fusion is the union of the two reranked ten-item lists, not every article seen by their upstream rerankers. For P it is the seed plus retrieved IDs; for F it is the union of the autonomous search results. Deduplicate by corpus ID. The average number of eligible articles is **13.82** for fixed, **40.42** for selective and **117.66** for autonomous search.

## 2. The metric depends on how far the reader looks

<p align="center"><img src="../figures/fig2.png" width="690" alt="F minus P starts below zero at rank one and becomes positive from rank two; F minus fixed stays positive"></p>

Each point shows the difference in macro Recall@k, not the absolute recall of a method. At rank one, F trails P. At rank ten, F leads by 2.87 percentage points. A system optimized to present a single citation would therefore face a different choice. First-hit MRR@10 is 0.7383 for F and 0.7389 for P.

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
- **Ranking loss L** = U − R. This is the share of positives available for selection but absent from the final ten. It does not measure reordering within the top ten.

<p align="center"><img src="../figures/fig3.png" width="720" alt="Increase in attainable recall, negative increase in loss and net difference by reference coverage"></p>

| F versus P | ΔU | ΔL | ΔR = ΔU − ΔL |
|:--|--:|--:|--:|
| All 1,543 questions | +6.11 | +3.24 | **+2.87** |
| Incomplete reference coverage, 521 | +16.93 | +4.95 | **+11.97** |
| Complete reference coverage, 1,022 | +0.59 | +2.36 | **−1.77** |

Numbers are in percentage points and rounded independently. The figure plots **−ΔL** to show its contribution. This is an accounting identity, not a causal estimate of the effect of any particular tool.

## 4. Follow each annotated pair

<p align="center"><img src="../figures/fig4.png" width="720" alt="Three-by-three transition matrices for all 2,717 question-article pairs"></p>

Rows show P on the left and E12 on the right. Columns always show F. **Out** means not retrieved, **Below** means retrieved but omitted from the top ten, and **Hit** means selected. Each matrix sums to 2,717, not 1,543.

| F versus P | Added hits | Lost hits | Net pairs | Contribution to macro R@10 |
|:--|--:|--:|--:|--:|
| Candidate available to only one pipeline | 194 | 74 | +120 | +3.78 pp |
| Candidate available to both pipelines | 17 | 45 | −28 | −0.91 pp |
| Total | 211 | 119 | **+92** | **+2.87 pp** |

The 92 additional pairs do not translate to 92 divided by 2,717. An article on a question with four labels contributes one quarter as much as an article on a single-label question.

### A closer look at 227 questions

F retrieved more annotated candidates than P for 227 questions. Final recall improved on 162, tied on 56 and declined on 9. Of the ties, 31 had no hits under either pipeline, 24 retained the same nonempty set and one exchanged hits without changing the count. For seven of the nine declines, all previous hits were still available to F. One lost a previous hit during search; the last combined search and ranking losses.

These records identify **where** a hit disappeared, not the model's internal reason. [Question-level audit](../paper/RQ2-227/逐题分解-227.csv) · [575 pair histories](../paper/RQ2-227/逐条去向-575.csv)

## 5. How far down the lexical rankings?

<p align="center"><img src="../figures/fig5.png" width="670" alt="Hit rates by best original or rewritten BM25 rank, including articles not returned by either query"></p>

| Best position in either reference list | Labeled pairs | Fixed hits | Selective hits | Autonomous hits |
|:--|--:|--:|--:|--:|
| 1–50 | 1,610 | 1,521 | 1,510 | 1,492 |
| 51–200 | 341 | 239 | 242 | 216 |
| 201 or later | 471 | 101 | 164 | 252 |
| Not retrieved | 295 | 44 | 67 | 115 |

These are **pair counts**. The figure normalizes each row by its label count. The rightmost group records no match for either reference query, not the absence of a legal answer.

The coverage analysis separately groups questions by whether every positive is covered at reference depths 50, 100, 200, 500 and 1,000, including the fixed RRF top ten in the reference set. At 200 the RRF list already lies in the union. The 1,000 threshold is a post-hoc lookup in stored rankings; the agent was not shown 1,000 articles.

## Limits of inference

The systems differ in candidate exposure, prompts and decision rules. These are whole-pipeline comparisons. The coverage groups and the 227-question subset use annotations for retrospective analysis and are not deployable routing rules. The data are pooled, not a fresh holdout. Scores do not establish legal correctness, generalization to another jurisdiction, or future API stability.

[Table and figure provenance](../paper/README.md) · [Robustness outputs](../reproduction/robustness.json) · [Full paired summary](../experiments/stard_paired_analysis_20261214/analysis/summaries.json)

