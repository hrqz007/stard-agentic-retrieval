[Home](../README.md) / [Experiment map](../experiments/README.md) / **Server archive**

# Numeric search histories

These files supplement the [formal six-method snapshot](../reproduction/). They include exploratory and pilot runs and therefore **must not be concatenated into the evaluation population**.

- [source-map.json](source-map.json) maps 199 server-side source paths to the same file bytes in this repository. The inventory includes frozen snapshots and generated review copies. There are 161 distinct SHA-256 digests. Duplicate source files can resolve to the same checked-in implementation.
- [rankings.zip](rankings.zip) contains 164 numeric JSON or JSONL entries, including early retrieval pools, shortlist decisions, candidate IDs, ablations and pilot rankings. [index.json](index.json) lists member names, decoded byte counts, line counts and SHA-256 digests.
- `tail-00.jsonl.gz` through `tail-06.jsonl.gz` preserve the remaining original and rewrite BM25 rankings. Read chunks in filename order. Their hashes refer to **decompressed** bytes.

For each tail row `[qid, a, b]`, look up `i == qid` in `stard_failure_1543_20261214/prefix.jsonl` inside the ZIP. Concatenate prefix `a` with tail `a`, and likewise `b`. These are the original and rewritten query rankings. `f` is reciprocal rank fusion of each prefix's first 100 entries, cut to ten. [reproduce.py](../reproduce.py) checks all 2,717 reference positions independently.

**Projection rules.** Numeric and Boolean values were retained under selected keys, free text removed and omitted list elements represented by null. Pilot records use a narrower allowlist. Some original scalar fields and private accounting data were intentionally dropped. Empty objects or nulls are not negative labels. Field names vary across the research stages. For definitions, start with the corresponding writer under [experiments](../experiments/README.md).

This is not a raw disk backup. The archive does not permit reconstruction of private requests or exact future provider responses. The E18 result of record is the released predictions and traces, not a pilot record in this directory.

