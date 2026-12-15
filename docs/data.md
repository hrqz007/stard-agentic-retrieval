[Home](../README.md) / [中文](../README.zh-CN.md) / [Reproduce](reproduce.md) / [Results](results.md) / **Data**

# Dataset, identifiers and evidence

## What constitutes an observation?

The population is the union of STARD's labeled training and development questions. A question must have at least one positive article ID in the upstream judgments. We keep **all** the supplied positives, not just one answer. We do not revise the annotations, train a model or report an independent test score.

| Quantity | Count | Unit |
|:--|--:|:--|
| Corpus | 55,348 | Article IDs |
| Labeled questions | 1,543 | 843 with a single positive; 700 with multiple positives |
| Relevant pairs | 2,717 | Question × article |
| Distinct relevant articles | 1,445 | Article IDs |
| Bootstrap clusters | 1,536 | Connected components of similar questions |
| Formal rankings | 9,258 | Six ranked lists per question; three original BM25 lists have fewer than ten positive-score articles |
| Agent traces | 4,629 | Three decision histories per question |

The full run includes 15 pilot IDs. Rows marked `without_pilot` remove those questions without changing any predictions. This sensitivity check does not create a genuinely held-out benchmark.

## Files used by replay

All paths below are relative to [reproduction/replay](../reproduction/replay/). JSONL means one UTF-8 JSON object per line. Always join by ID; never rely on line order.

| File | Key | What it represents |
|:--|:--|:--|
| [baselines.jsonl](../reproduction/replay/baselines.jsonl) | `qid` | Original BM25, E6 and E7 ranks, plus strict alternatives. No labels. |
| [predictions.jsonl](../reproduction/replay/predictions.jsonl) | `qid, method` | `ordered_doc_ids` in final order and run status |
| [traces.jsonl](../reproduction/replay/traces.jsonl) | `qid, method` | Tool events, evidence references, call counts and stop codes |
| [evaluation/index.jsonl](../reproduction/replay/evaluation/index.jsonl) | `qid` | `positive_ids` and `group`. **Evaluation only.** |
| [protocol.json](../reproduction/replay/protocol.json) | Release | Version, data digests, policies, model alias and limits |
| [prompts/](../reproduction/replay/prompts/) | Stage | Unfilled planning, evidence and autonomous-action templates |
| [tables/](../reproduction/replay/tables/) | Varies | Five frozen CSVs for checks and further analysis |

`qid` and document IDs are zero-based STARD identifiers. A document's **position** in a list starts at one. Prompt-local references such as `D1` name an item in that prompt's mapping, not corpus article 1. For P include the seed before adding extra retrieval results; for F start empty. New events may repeat earlier IDs.

## Inspect one question

Run from the repository root with Python. This example prints numeric IDs only. It does not read labels or query a provider.

```python
import json
from pathlib import Path

root = Path("reproduction/replay")
def rows(name):
    with (root / name).open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)

qid = 0
ranks = {r["method"]: r["ordered_doc_ids"] for r in rows("predictions.jsonl")
         if r["qid"] == qid}
for row in rows("traces.jsonl"):
    if row["qid"] != qid:
        continue
    method = row["method"]
    seen = set() if method == "F" else set(ranks["E12P"])
    for event in row["trace"]["events"]:
        seen.update(event.get("ids", []))
    assert set(ranks[method]) <= seen
    print(method, len(seen), ranks[method])
```

For precise event, evidence and repair semantics, see the [original schema documentation](../reproduction/replay/README.md) and [validator](../reproduction/replay/schema.py).

## Provenance and publication boundary

The upstream [STARD release](https://github.com/oneal2000/STARD/tree/bae10e1f358685446c3af4b15e7b94724f83bc9e) is pinned by Git revision and by the five SHA-256 values in the protocol. [Fetch](../scripts/fetch_stard.py) retrieves corpus.jsonl, train.query.txt, dev.query.txt, qrels.train.tsv and qrels.dev.tsv. The [reference builder](../reproduction/replay/reference.py) handles the two different qrel layouts. Version 1.1 also includes the [original five source files with their license](../evidence/support/STARD-source.zip). For an offline source check, extract this archive into a private directory outside the checkout, then point `--source` at that directory.

The [request archive](../evidence/README.md) is separate from numerical replay. It retains 43,932 original JSON records, including error responses, generated text and fields that can be linked to the benchmark. It contains neither HTTP credentials nor a copy of the provider’s internal reasoning. A payload digest is a commitment to the request, not the request itself.

The [historical archive](../archive/README.md) is a **numeric projection**. Its records are a supplement, not a second copy of the formal sample. Private receipts, consultation text, generated search strings, provider reasoning, account details and internal logs are not required for rescoring. No public identifier should be treated as a guarantee of anonymity. Keep fetched data and new private runs outside Git. Do not use the evaluation key as input to the retrieval agent.

STARD: © 2024 THUIR, [MIT notice](../reproduction/replay/STARD-LICENSE) · [Su et al., Findings of EMNLP 2024](https://aclanthology.org/2024.findings-emnlp.625/).

