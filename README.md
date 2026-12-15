<div align="center">

# Analyzing Recall Gains and Ranking Losses Across Fixed and Agentic Pipelines for Chinese Statute Retrieval

**STARD · 1,543 questions · 55,348 statutory articles · 2,717 annotated pairs**

[中文介绍](README.zh-CN.md) &nbsp; / &nbsp; [Reproduce](docs/reproduce.md) &nbsp; / &nbsp; [Results](docs/results.md) &nbsp; / &nbsp; [Data](docs/data.md) &nbsp; / &nbsp; [Experiments](experiments/README.md) &nbsp; / &nbsp; [MIT](LICENSE)

</div>

A person describing a dispute rarely uses the exact wording of the relevant statute. A retrieval system can search deeper, try different terms, or let an agent decide what to look for next. **When a search finds more relevant articles, how many actually make it into the ten results a reader sees?**

We compare three pipelines on the same labeled Chinese consultations. Autonomous search improves macro Recall@10 over selective search by **2.87 percentage points**. Its candidate sets offer a **6.11-point** increase in attainable recall, but **3.24 points** are lost in the final ranking. The difference is largest on questions where the original and rewritten queries fail to cover all annotated articles.

> **Research artifact, not a legal advice service.** Results measure agreement with STARD annotations. This repository provides code, numeric records and analyses, not a peer-review or acceptance claim.

## Reproduce the results

```bash
git clone https://github.com/hrqz007/stard-agentic-retrieval.git
cd stard-agentic-retrieval
python -B -S reproduce.py --out generated
```

Use CPython 3.12 or 3.13. After cloning, replay runs **offline** using only the standard library. No API key, model weights, GPU or package installation is needed. Use a new output directory, or omit `--out` for an in-memory check with temporary files.

| Goal | Entry point |
|:--|:--|
| Check the headline numbers | `python -B -S reproduce.py --quick` |
| Rebuild all six manuscript tables | [Full replay and source verification](docs/reproduce.md) |
| Read a single question's retrieval history | [Trace format and a working example](docs/data.md#inspect-one-question) |
| Run a new search policy | [Original experiments](experiments/README.md) · [Prospective rerun](docs/reproduce.md#prospective-rerun) |
| Continue this work with a coding agent | [Handoff and verification rules](AGENTS.md) |

## Three ways to retrieve ten articles

<p align="center"><img src="figures/fig1.png" width="680" alt="Fixed retrieval fuses two ranked lists. Selective search can expand a ten-article seed. Autonomous search decides its queries, depths and stopping point."></p>

**Fixed (E12).** Two branches address different failure modes: one reads deeper into the original and rewritten BM25 rankings; the other adds a keyword query. Each produces ten reranked articles. Reciprocal rank fusion combines the lists. The schedule is fixed, but the rerankers use a language model.

**Selective (P).** Starting from a ten-article seed, the agent identifies legal issues and checks the available text. It can run one supplementary round of up to three searches before ranking the final ten. No seed position is locked.

**Autonomous (F).** The agent starts with the question alone. It chooses queries, retrieval depths and when to stop, with at most five searches, two evidence checks and 200 distinct articles. Its final answer is an ordered list of ten article IDs.

See the [frozen protocol](reproduction/replay/protocol.json), [prompt templates](reproduction/replay/prompts) and [method lineage](experiments/README.md).

## Results at a glance

All rows use the same 1,543 questions. Recall is averaged over questions. Matched pairs count individual annotations; complete questions have **all** annotated articles in the top ten.

| Pipeline | R@5 | R@10 | Matched pairs | Complete questions |
|:--|--:|--:|--:|--:|
| Original query · BM25 | 38.88% | 45.30% | 1,062 | 558 |
| Fixed · E12 | 66.59% | 75.47% | 1,905 | 1,004 |
| Protected seed · E12P | 67.70% | 75.43% | 1,904 | 1,003 |
| Rerank seed only · R | 70.54% | 75.43% | 1,904 | 1,003 |
| Selective · P | 72.57% | 78.20% | 1,983 | 1,051 |
| Autonomous · F | **74.40%** | **81.07%** | **2,075** | **1,112** |

[Machine-readable results](reproduction/replay/tables/main.csv) · [Paired intervals](reproduction/replay/tables/paired.csv) · [Per-question scores](reproduction/replay/tables/per_query.csv)

### Where does the gain come from?

<p align="center"><img src="figures/fig3.png" width="740" alt="Changes in attainable recall, ranking loss and final recall, comparing autonomous search with selective and fixed retrieval."></p>

Compared with selective search, autonomous retrieval improves Recall@10 on **175** questions, ties on **1,265** and declines on **103**. The paired 95% bootstrap interval for the mean gain is **[1.50, 4.26] points**. The aggregate hides two different outcomes:

| Coverage of the reference retrieval | Questions | Selective | Autonomous | Change |
|:--|--:|--:|--:|--:|
| Incomplete | 521 | 48.49% | 60.46% | **+11.97 pp** |
| Complete | 1,022 | 93.34% | 91.57% | **−1.77 pp** |

Coverage is assigned **after retrieval**, using the annotations and the two reference BM25 lists at depth 200. It is not an input to the agent. Searching more broadly also does not guarantee a better first result: P ranks an annotated article first for 1,017 questions, F for 1,006.

[Explore the five figures, loss decomposition and robustness checks →](docs/results.md)

## Repository guide

| Directory | What it contains |
|:--|:--|
| [reproduction/](reproduction/) | Original offline release, scoring code, checksums, predictions and traces |
| [paper/](paper/) | Rebuild scripts for the six tables, paired intervals and plots |
| [figures/](figures/) | Five high-resolution research figures, in reading order |
| [experiments/](experiments/) | Historical implementations, protocols, controls and numeric results |
| [archive/](archive/) | Numeric histories recovered from the experiment server and a source hash map |
| [scripts/](scripts/) | Pinned source fetcher and optional prospective E18 runner |
| [docs/](docs/) | [Reproduction guide](docs/reproduce.md), [result analysis](docs/results.md) and [data dictionary](docs/data.md) |

## Scope and attribution

This is a paired analysis on the **pooled labeled train and development questions**, not a held-out test result. The same benchmark informed development. No model was trained here. Original prompt templates are available, but private API receipts, generated search text and raw consultations are not redistributed. Public IDs remain linkable to the upstream data.

New code and original contributions are released under the [MIT License](LICENSE). STARD is a separate work by Su et al., © 2024 THUIR, distributed under its [original MIT notice](reproduction/replay/STARD-LICENSE). See the [STARD paper](https://aclanthology.org/2024.findings-emnlp.625/) and [exact dataset revision](https://github.com/oneal2000/STARD/tree/bae10e1f358685446c3af4b15e7b94724f83bc9e).

To cite the software, use [CITATION.cff](CITATION.cff) or the release tag and Git commit. Please cite STARD separately when using the benchmark.

