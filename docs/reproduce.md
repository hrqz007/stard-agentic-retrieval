[Home](../README.md) / [中文](../README.zh-CN.md) / **Reproduction** / [Data](data.md) / [Results](results.md)

# Reproducing the study

There are three different questions a replication can answer. **Replay** checks whether the recorded rankings support the reported statistics. **Source verification** checks whether the scoring key can be rebuilt from the pinned STARD release. **Prospective reruns** collect new model decisions and are not expected to be identical.

| Path | Input | Network | Charge |
|:--|:--|:--|:--|
| Replay (recommended) | This checkout | None | None |
| Source verification | Five original STARD files | None with bundled source ZIP | None |
| BM25 and prompt preflight | Pinned data and jieba | Only for setup | None |
| New E18 decisions | Data, released seeds and an API account | Yes | **Paid** |

## 1. Clean checkout

```bash
git clone https://github.com/hrqz007/stard-agentic-retrieval.git
cd stard-agentic-retrieval
git checkout v1.3.0
python --version
python -B -S reproduce.py --quick
```

Use CPython 3.12 (reference) or 3.13. The project has no installation step for replay. `-B` prevents writing bytecode, and `-S` avoids installed packages. Do not enable `-O` or `PYTHONOPTIMIZE`: the archived checks use assertions. Windows users can substitute `py -3.12`. A release ZIP works as well; skip the Git commands.

The quick check verifies the package manifest, reconstructs the fixed lists, scores six rankings for each question, checks agent traces, and verifies five machine-readable tables plus five supplemental outputs. The final line should be:

```text
Macro R@10: E12 75.47% | P 78.20% | F 81.07%
```

## 2. Full numerical reproduction

```bash
python -B -S reproduce.py --out generated
```

The output directory must **not exist**. Omit `--out generated` to verify without exporting. The runner uses temporary copies, so the immutable snapshots remain unchanged.

1. Verify the 34-file offline manifest and regenerated scores.
2. Match 199 server source paths to their archived bytes. Verify the numeric archive and reconstruct the original and rewritten reference rankings from heads and tails. Check the rank of each annotated pair and the top-ten reciprocal rank fusion.
3. Run [analyze.py](../experiments/stard_paired_analysis_20261214/analyze.py) on the sealed ZIP and earlier numerical inputs. Compare `counts.csv` and `summaries.json` byte for byte with their references.
4. Recompute paired intervals, the candidate transitions and figure data. Compare the parsed JSON with the frozen values. Recreate both 227-question case-study CSVs and compare their bytes.
5. Rebuild the [revised results](../paper/README.md) from the rankings, candidate sets and paired analyses. Verify the exact bytes of the six tables in each language, shared-pair records, and all numeric fields in the figure data, text statistics and per-question scores (absolute tolerance 1e-10 for floating-point values). The checked-in [reference outputs](../paper/results/) are for comparison, not inputs to the new calculations.

Expected last line: `PASS: six revised tables in both languages, six figure inputs and article statistics verified.`

The [pointwise interval code](../paper/uncertainty.py) recomputes subgroup membership on stored ranks, not new retrievals. Seed contributions use all questions; conditional means use the selected subgroup on each draw. Output arrays are ordered as estimate, lower, upper. The intervals are exploratory, not simultaneous confidence bands.

The six English CSVs are in `generated/`; the Chinese CSVs are in `generated/zh/`. The five low-level scoring tables, intermediate JSONs and the 227-question audit are not additional manuscript tables. The quick check alone does **not** verify the revision.

## 3. Check all original receipts and source material

```bash
python -B -S scripts/verify_evidence.py
```

This is additional to numerical replay. It compares the original JSON bytes, request markers and the file index; reconstructs the formal trace links and retry numbering; and reads every mapped research file, including deduplicated paths. No API client is used. See [evidence](../evidence/README.md).

## 4. Verify the original STARD judgments

Offline: extract [STARD-source.zip](../evidence/support/STARD-source.zip) to `../stard-pinned` and run the second command below. For an independent download from the upstream revision, start with an empty destination and run both commands.

```bash
python -B -S scripts/fetch_stard.py ../stard-pinned
python -B -S reproduce.py --quick --source ../stard-pinned
```

The downloader reads five data files, never upstream code. It checks SHA-256 before writing and will not overwrite a different file. An existing checkout of the exact [revision](https://github.com/oneal2000/STARD/tree/bae10e1f358685446c3af4b15e7b94724f83bc9e) also works for `--source` in replay. The optional retrieval runner below requires the **flat** layout produced by the downloader. Keep the files outside the public tree.

On success the verifier prints `formal: 1543 queries, 9258 rankings, 4629 traces, 5 tables verified`. The check uses the original split-specific qrel formats, positive judgments and duplicate grouping. It does not ask a model to judge the labels.

## 5. Redraw figures

After step 2, use a separate CPython 3.12 or 3.13 environment. From the repository root, with new output directories:

```bash
python -m pip install -r requirements-figures.txt
python -B -X utf8 paper/plots.py --data generated/figure_data.json --out generated/figures
python -B -X utf8 paper/plots.py --lang zh --data generated/figure_data.json --out generated/figures-zh
```

Each run produces six PNGs and six SVGs. Figure 1 is a schematic. Figures 2–6 use the numerical export; omitting `--data` instead renders the checked-in values. The reference fonts are Times New Roman and SimSun. English can use DejaVu Serif; Chinese needs a supported CJK font such as Noto Sans CJK SC. Font files and rendering libraries can change pixels without changing the data. The [English](../figures/) and [Chinese](../figures/zh/) reference PNGs match the original DOCX images. The separate README illustrations are made by `scripts/readme_figures.py`, not by the manuscript plot script.

**Optional DOCX verification.** For an unmodified linked Word file, replace the corresponding path below. The files are not part of this public archive. No Word installation, network or third-party packages are required.

```bash
python -B -S paper/check_docx.py /path/to/English.docx --results generated
python -B -S paper/check_docx.py /path/to/Chinese.docx --lang zh --results generated
```

For a blinded English DOCX, add `--anonymous` to the first command. This tests for direct repository identifiers and local links in XML rather than requiring the public URL. It is not a guarantee against indirect identification or a check of the binary .doc file.

This compares each table body with the export, each embedded PNG byte for byte with the matching reference PNG, and the link target with the release URL. It does not check prose or infer values from PDF pixels. Word recompression or copyediting can change files. To audit statistics reported in prose, see the [field index](../paper/README.md#text-and-row-level-evidence).

## Prospective rerun

**Use only when collecting a new experimental run.** The following preflight is offline after installation and source download:

```bash
python -m pip install -r requirements-retrieval.txt
python -B -X utf8 scripts/rerun.py --source ../stard-pinned --start 0 --count 3
```

This builds BM25 over all 55,348 articles, checks the first requests for P and F, and compares the original-query top ten against the recorded E1 list. The E18 question sanitizer can affect individual searches. Preflight does not perform a new neural rerank.

The prospective runner starts at **frozen E6 and E7**. It recomputes E12 and E12P, then uses the archived policy functions and record validator to generate P, R and F. It does not pretend to re-create the private historical rewrites or the E6/E7 API calls. The frozen scripts in [experiments](../experiments/README.md) document those upstream decisions. The portable code drops pilot-only disk prerequisites. The provider transport is new.

<details>
<summary>Paid mode: data transfer, credentials and explicit command</summary>

Use only with authorization to submit STARD text to the provider. Query masking does not guarantee anonymity. Configure a provider-side spending limit first. Set `DEEPSEEK_API_KEY` in the process environment using a private credential manager. Do not put keys in a file in the repository, command arguments, logs or issue reports.

```bash
python -B -X utf8 scripts/rerun.py --source ../stard-pinned --live --private-dir ../private-new-run --start 0 --count 1
```

This sends real questions and article text to the DeepSeek service. The unit is one question, **not** one API call. The maximum range is `--start 0 --count 1543`. Each completed question creates one validated record under `records/` and private receipts under `calls/`. Do not publish the latter. A pending request blocks blind retries; reconcile with the provider before resuming. Use a new directory for a new service version or configuration. Never overwrite the reference release.

The study used the alias `deepseek-flash`, thinking enabled, high reasoning effort for the E18 decisions. The study team identifies the historical version as DeepSeek-V4.1-Flash-1017. The machine record proves the alias and parameters, not immutable provider weights. A retired or changed alias may prevent a faithful rerun. Never silently substitute a model or label new outputs as the historical snapshot.

</details>

## Troubleshooting

| Symptom | What to do |
|:--|:--|
| Existing output directory | Choose a new name. Do not overwrite the evidence. |
| Hash or line-ending mismatch | Extract a clean release. Do not resave JSONL, CSV or ZIP inputs in an editor. |
| `ModuleNotFoundError` for plotting or retrieval | Install only the corresponding optional requirements. Do not use `-S` for optional modules. |
| Windows encoding error | Run `python -B -S -X utf8 reproduce.py`; use a short checkout path. |
| Provider error or interrupted paid call | Keep the private directory, review debit status, and do not delete pending markers to force retries. |

**中文提示：** 复算原论文只需要前两步。第三步核对全部回执与补充材料；第四步核对原始答案；第五步重绘插图。只有主动加上 `--live` 并配置凭据才会在新入口调用收费模型。历史研究目录中的旧脚本不具备这一统一保护，请勿批量运行。

