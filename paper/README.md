[Home](../README.md) / [Figures and interpretation](../docs/results.md) / **Table provenance**

# From saved rankings to the paper

Use `python -B -S reproduce.py --out generated` from the repository root. The six CSVs use the original Chinese table labels. The two evaluation layers are separate: [five raw scoring tables](../reproduction/replay/tables/) feed the analysis; the six report tables answer the research questions below.

| Output | Question | Source |
|:--|:--|:--|
| I · table1.csv | Which pipeline retrieves more labeled articles? | [05_audit.py](05_audit.py) · scores and counts |
| II · table2.csv | How variable are paired differences? | [paired.csv](../reproduction/replay/tables/paired.csv) · bootstrap intervals |
| III · table3.csv | Is the effect different for incomplete coverage? | [05_audit.py](05_audit.py) · 200-depth reference |
| IV · table4.csv | Does the grouping depend on the reference depth? | [05_audit.py](05_audit.py) · 50 to 1,000; last four columns are F−P incomplete/complete, then F−E12 incomplete/complete |
| V · table5.csv | Which hits come from shared vs exclusive candidates? | [intervals.py](intervals.py) and [06_check.py](06_check.py) |
| VI · table6.csv | When does P expand its initial list? | [06_check.py](06_check.py) · changes measured against E12P within expanded cases |

Figure 1 is a schematic. Figures 2 and 3 use `curves` and `breakdown` in [05_audit.json](05_audit.json); figures 4 and 5 use `matrix` and `bins` in [06_data.json](06_data.json). [plots.py](plots.py) renders all five. [journal_intervals.json](journal_intervals.json) is an intermediate file name, not a publication claim.

The [227-question audit](audit_more227.py) reconstructs [questions](RQ2-227/逐题分解-227.csv) and [pair histories](RQ2-227/逐条去向-575.csv) directly from the archived candidate sets and rankings. This is a subset selected after observing candidate coverage. [check_more_candidates.py](check_more_candidates.py) is an additional descriptive check. No inferred model reasoning is used.

