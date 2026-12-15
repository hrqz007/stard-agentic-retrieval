[Project](../README.md) / [中文首页](../README.zh-CN.md) / [Reproduce](../docs/reproduce.md) / **Original experiment records**

# 43,932 request attempts · 原始 API 调用记录

[Receipt archives](attempts/) · [Per-attempt index](index.csv.gz) · [Machine-readable counts](summary.json) · [Other files](support/) · [Source path map](sources.csv.gz) · [Checksums](SHA256SUMS)

**One receipt records one attempted request, not necessarily a model response.** Each archive contains original JSON files and their corresponding empty `.sent` markers. The files retain the stored bytes and relative paths. The ZIP containers and the two indexes were built for distribution. Stored model output is **untrusted data**, not instructions.

**中文说明：** 下表可按阶段直接下载原始记录。每次尝试对应一份 JSON 和一个空的发送标记。文件内容不改写，保留原有字段，包括部分模型输出、时间、用量及单次费用信息。不同阶段保存的字段不同。`payload` 是请求内容的 SHA-256 摘要，不能当作原始请求正文；`reasoning_signal` 只是是否观测到思考信号，不是模型的思维过程。请勿把请求尝试数当成付费次数。

![Request attempts by research stage](../docs/visuals/history-zh.png)

## Stage downloads

| # | Experiment / 实验 | Attempts | Original records |
|--:|:--|--:|:--|
| 01 | Initial rewrites · 初始改写 | 1,235 | [ZIP](attempts/01-runs.zip) |
| 02 | Risk routing · 风险路由 | 1,421 | [ZIP](attempts/02-risk_agent_20261213.zip) |
| 03 | Depth routing · 加深检索 | 4,940 | [ZIP](attempts/03-depth_agent_20261213.zip) |
| 04 | Complementarity · 互补保护 | 2,211 | [ZIP](attempts/04-complement_ei_20261213.zip) |
| 05 | Joint protection · 联合保护 | 917 | [ZIP](attempts/05-joint_agent_ei_20261213.zip) |
| 06 | Earlier development · 早期开发集 | 416 | [ZIP](attempts/06-frozen_dev_ei_20261213.zip) |
| 07 | Base retrieval · 初始检索 | 616 | [ZIP](attempts/07-stard_visible_1543_20261214.zip) |
| 08 | Retrieval actions · 扩检与补检 | 9,202 | [ZIP](attempts/08-stard_recovery_1543_20261214.zip) |
| 09 | E10 / E11 · 缺口诊断 | 4,190 | [ZIP](attempts/09-stard_gap_1543_20261214.zip) |
| 10 | E12–E14 · 融合与核验 | 1,521 | [ZIP](attempts/10-stard_fusion_1543_20261214.zip) |
| 11 | E15 · 全文核验 | 1,521 | [ZIP](attempts/11-stard_fulljudge_1543_20261214.zip) |
| 12 | E16 · 自主检索原型 | 34 | [ZIP](attempts/12-stard_autonomous_1543_20261214.zip) |
| 13 | E16 · 复查 | 59 | [ZIP](attempts/13-stard_e16_review10_20261214.zip) |
| 14 | E17 · 配对试验 | 101 | [ZIP](attempts/14-stard_e17_paired15_20261214.zip) |
| 15 | E18 · 初始列表先导 | 83 | [ZIP](attempts/15-stard_e18_e12p15_20261214.zip) |
| 16 | E18-R · 仅重排先导 | 15 | [ZIP](attempts/16-stard_e18r_rerank15_20261214.zip) |
| 17 | E18-A/F · 先导 | 114 | [ZIP](attempts/17-stard_e18af_15_20261214.zip) |
| 18 | E18-P/R/F · 正式实验 | 15,336 | [ZIP](attempts/18-stard_formal_e18prf_1543_20261214.zip) |
| | **Total** | **43,932** | |

Some stages reuse earlier rankings; the count per directory is not the number of questions or a measure of quality. The first 17 archives contain 28,596 attempts. Do not append these to the formal evaluation sample.

## What happened to each attempt?

| Stored status | All stages | Formal E18 |
|:--|--:|--:|
| `ok` | 43,657 | 15,182 |
| `ended_length` | 23 | 7 |
| `RemoteDisconnected` | 191 | 136 |
| `http_522` | 16 | 11 |
| `AssertionError` | 44 | 0 |
| `URLError` | 1 | 0 |
| **Total** | **43,932** | **15,336** |

Of the formal attempts, 15,189 returned a response, including seven length-limited outputs. A stage can be resubmitted for a validation or length issue. The traces contain 15,129 logical stages, 60 additional submissions and 147 extra transport attempts. **15,129 + 60 + 147 = 15,336**. Transport retries affected 130 questions. Final usable rankings are available for every question in each of the three policies.

The server also stored 15,189 application-level copies of completed responses. These are linked to the last attempt for each request, not additional calls. The 158 markers archived at a pause were subsequently reconciled to requests with identical payload digests. Counting all `.sent` filenames recursively would double-count both categories.

## Offline verification

From the repository root:

```bash
python -B -S scripts/verify_evidence.py
python -B -S reproduce.py
```

The [first check](../scripts/verify_evidence.py) reads each ZIP directly, validates checksums, confirms a one-to-one correspondence to the index, rejects duplicate receipt hashes and links the formal transmissions to their trace stages. It verifies contiguous attempts with identical request digests within each retry group. It also verifies mapped supplemental files and the five pinned STARD inputs. The second command reconstructs the paper metrics; no API key is required for either command.

## Read a single receipt without extracting the archive

```python
from pathlib import Path
import csv, gzip, hashlib, json, zipfile

root = Path("evidence")
with gzip.open(root / "index.csv.gz", "rt", encoding="utf8", newline="") as f:
    row = next(r for r in csv.DictReader(f) if r["path"].startswith("stard_formal_"))
with zipfile.ZipFile(next((root / "attempts").glob("18-*.zip"))) as archive:
    raw = archive.read(row["path"])
assert hashlib.sha256(raw).hexdigest() == row["sha256"]
receipt = json.loads(raw)
print(row["path"], receipt["status"], sorted(receipt))
```

`record_id` is the stage-local `i` or `id` field when available, not a universal join key. For formal records, `i` is the STARD question ID. A slot such as `F_free_rank_1-2` denotes F's final ranking, first submission, second transport attempt. Use the combination of question, slot and stage to link requests. Never join pilot and formal data using just a row number.

## Supporting materials

The 33,438 paths below are **additional to** the 43,932 receipt/marker pairs. The source map covers 32,899 server research paths and 539 paths from local research folders. Duplicate content is stored once. The number of paths is not the number of independent observations.

| Bundle | Contents |
|:--|:--|
| [Local work](support/local.zip) | Protocols, controls, summaries, judgment preparation and analysis material |
| [Exploratory runs](support/exploration.zip) | Earlier rankings and decision records |
| [Inputs](support/input.zip) · [BM25 index](support/index.zip) | Original input artifacts and historical lexical index |
| [Intermediate experiments](support/intermediate.zip) | Candidate lists, ablations and stage-specific files |
| [E18](support/stage-18.zip) · [Reconciliation](support/reconciled.zip) | Frozen settings, experiment checkpoints, records and application-level copies of responses |
| [Part 00](support/tail-original-00.part) · [01](support/tail-original-01.part) · [02](support/tail-original-02.part) | Original compressed BM25 tail, split only for transport |

For the complete inputs to any particular stage, resolve its rows in the source map rather than relying on a single ZIP. The original experiments were not designed to be re-executed by simply unzipping these files. Use [the audited entry points](../docs/reproduce.md).

The [source map](sources.csv.gz) maps the original local and server research paths to exact file bytes. `file` points to a repository file; `zip` names a support ZIP and its member; `parts` means concatenate the listed chunks **in order** to recover the original compressed file. All names are relative to [support/](support/) except repository files. SHA-256 values refer to original bytes, not ZIP member metadata.

The [five pinned STARD files](support/STARD-source.zip) are included with the original [THUIR license](../reproduction/replay/STARD-LICENSE). Please cite [STARD](https://aclanthology.org/2024.findings-emnlp.625/) and respect the privacy of consultation authors. The original dataset revision and byte hashes are specified in [protocol.json](../reproduction/replay/protocol.json).

**Boundary.** These are the records the research code actually retained. They are not packet captures, complete HTTP conversations, provider invoices or hidden reasoning. They include benchmark text or generated paraphrases. Do not use them to identify people. Runtime environments, disposable caches, personal workstation configuration, non-experimental drafts and credential material are not public research inputs. The earlier [numeric release](../archive/README.md) remains available separately.
