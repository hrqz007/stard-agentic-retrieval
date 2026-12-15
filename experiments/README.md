[Home](../README.md) / [中文](../README.zh-CN.md) / [Reproduction](../docs/reproduce.md) / **Experiment map**

# From lexical retrieval to agentic search

Directory names preserve the historical experiment IDs used in notebooks, logs and analysis code. **Read this archive as a record of development, not as an execution queue.** Some scripts call paid services, use private checkpoints, or require a particular server layout. Use the [portable runner](../scripts/rerun.py) for new E18 runs and [reproduce.py](../reproduce.py) for the paper.

## The dependency chain

| Stage | What was changed or measured | Implementation |
|:--|:--|:--|
| Input | Preserve original STARD IDs and all positive judgments. Keep the inference input separate from the scoring key. | [Judgment preparation](judgment-preparation/) · [Unified dataset](stard_all_gold_v3_20261213/) |
| E1–E3 | Original query BM25, fixed rewrite BM25, reciprocal rank fusion. Store lexical positions for later coverage analysis. | [BM25](src/rank.py) · [Reference rankings](stard_failure_1543_20261214/) |
| E4 | Rerank the combined pool. Depth 20 is an additional early control; the principal base pool uses depth 50 per query. | [Pool generation](stard_visible_1543_20261214/) |
| E5–E9 | Compare changes in reasoning, search depth, query vocabulary and routing. E6 expands each list to 200; E7 adds up to 20 keyword results to the depth-50 union. | [Action design](stard_recovery_1543_20261214/protocol_v12.md) · [Results](stard_recovery_1543_20261214/final_quality.json) |
| E10–E11 | Test evidence-gap diagnosis as a trigger for additional retrieval. | [Gap study](stard_gap_1543_20261214/) |
| E12 and E12P | Fuse the E7 and E6 top tens. E12P starts with E7's first five and fills from the deduplicated E12 list. | [Fusion](stard_fusion_1543_20261214/) · [Exact tie handling](../reproduction/replay/schema.py) |
| E13–E15 | Restrict replacement to the last rank, comparing an unconditional rule and model decisions. E15 uses full article text. This restriction **does not** apply to the final P or F agent. | [Rule and verification](stard_fusion_1543_20261214/) · [Full-text control](stard_fulljudge_1543_20261214/) |
| E16–E17 | Prototype autonomous actions, evidence checks and paired retrieval. The small samples informed development. | [Tools](stard_autonomous_1543_20261214/) · [Review](stard_e16_review10_20261214/) · [Paired pilot](stard_e17_paired15_20261214/) |
| E18 pilots | Develop the seed agent, isolate reranking and refine a question-only starting state. Pilot A is not a full-sample result. | [P](stard_e18_e12p15_20261214/) · [R](stard_e18r_rerank15_20261214/) · [A and F](stard_e18af_15_20261214/) |
| Formal E18 | Freeze settings, record P/R/F actions, validate outputs and export the six scoring rows per question. | [Freeze](stard_e18pf_frozen_v1_20261214/frozen.json) · [I/O](stard_paper_io_v1_20261214/) · [Run](stard_formal_e18prf_1543_20261214/) |
| Analysis | Compare saved outputs, decompose changes and calculate paired intervals. | [19 per-question variants and 20 summary rows](stard_paired_analysis_20261214/analysis/) · [Paper](../paper/README.md) |

The [December 13 exploratory programs](src/) also include [dual protection](dual_guard_20261213/), [complementarity](complement_ei_20261213/), [joint protection](joint_agent_ei_20261213/), [depth](depth_agent_20261213/), [single-pass routing](onepass_agent_20261213/), [risk routing](risk_agent_20261213/) and an [earlier development split](frozen_dev_ei_20261213/). Those selections do not define the pooled 1,543-question reporting population.

## Exact decisions in the final study

**BM25.** Normalize title, text and queries with Unicode NFKC and lowercase Latin letters. Tokenize with jieba 0.42.1 and HMM disabled, apply the archived stop list and deduplicate query terms. Use k1 = 1.2 and b = 0.75. Ties are broken by ascending corpus ID. The positive-score tails are retained for analysis.

**Two different fusions.** E3 scores the first 100 lexical results per query. E12 scores only the two ten-item lists produced by the E6 and E7 rerankers. In both cases add 1/(60 + rank) per occurrence, with ranks starting at one. An article missing from one list receives no contribution from that list.

**R versus P.** Both start from E12P and share the question-only issue plan and initial evidence check. R only reorders the seed. P can query up to three missing issues, each to depth 30, in one additional round. A second check may follow expansion. The final selection can replace multiple seed items.

**F.** The first request contains the original question only. Permitted search depths are 10, 20, 30, 50, 100 and 200. Up to five searches and two audits can occur, with a global limit of 200 unique articles. The code enforces identifiers, admissible actions and limits. The language model chooses the actions and final order. P, R and F use high-effort thinking; that setting must not be generalized to all pilot and fixed rerankers.

## Reading the archive safely

- [source-map.json](../archive/source-map.json) identifies exact copies and duplicates of the server programs. The original stage manifests can refer to private or omitted inputs; they are historical references rather than a runnable installation manifest.
- The [formal offline ZIP](stard_formal_e18prf_1543_20261214/STARD-E18-1543-offline.zip) is preserved byte for byte because the paired analysis checks its SHA-256. Its expanded files are under [reproduction](../reproduction/).
- [Synthetic fixtures](stard_paper_io_v1_20261214/synthetic/) exercise the file format. They are not observations. Do not append them to the formal tables.
- Research notes describe **the experiment at that point in time**. Earlier hypotheses and pilot decisions are not the primary contrast of the final analysis. Private execution and accounting fields have been omitted from selected summaries.

