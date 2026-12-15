# STARD E18 | Offline verification

解压后在本目录执行 `python -B -S verify.py`，建议使用 CPython 3.12。只用标准库，不联网，不调用模型，不修改原表。全部通过时最后一行显示 5 tables and 5 supplemental outputs。主结果在 replay/tables/main.csv，配对差值在 paired.csv。F、P、R 分别表示自主检索、基于初始结果的诊断补检和仅重排。

附加文件 ranking_check.json 核对各截断位的宏召回及二值相关性 nDCG@10，robustness.json 做技术异常敏感性分析。后者每对数字依次为宏 Recall@5、Recall@10。signals.json 仅标记接口未返回可观测思考信号的题号，不能据此断定模型没有思考。模型调用和统计复算是两件事：本包可以复算已封存结果，不承诺重新调用模型输出相同内容。

Run `python -B -S verify.py` from the extracted root to check all hashes and replay the tables plus descriptive analyses. The two entries per method in robustness.json are macro recall at 5 and 10. signals.json lists question IDs without an observable reasoning signal in at least one response, not proof that reasoning was disabled. ranking_check.json includes binary nDCG at 10 normalized over the smaller of 10 and the number of annotated positives. No external calls. See replay/README.md for scope and attribution.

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
