"""Independent rank-sensitive checks. Read a sealed replay tree, never a model."""
import csv
import json
import sys
from math import fsum, log2
from pathlib import Path

root = Path(sys.argv[1])
methods = ("E1", "E12", "E12P", "R", "P", "F")
def rows(name):
    for line in (root/name).read_bytes().splitlines():
        yield json.loads(line)

gold = {x["qid"]: set(x["positive_ids"]) for x in rows("evaluation/index.jsonl")}
ranks = {(x["method"],x["qid"]): x["ordered_doc_ids"] for x in rows("predictions.jsonl")}
assert __debug__ and len(gold) == 1543 and sum(map(len, gold.values())) == 2717
assert len(ranks) == len(gold)*len(methods)
with (root/"tables/main.csv").open(encoding="utf-8", newline="") as f:
    ref = {v["method"]: v for v in csv.DictReader(f) if v["scope"] == "all"}

weights = [1/log2(i+2) for i in range(10)]
scores = {}
for m in methods:
    sample = []
    for i, g in sorted(gold.items()):
        ranking = ranks[m,i][:10]
        assert len(ranking) == len(set(ranking)) and g
        positions = [j for j,d in enumerate(ranking) if d in g]
        metrics = {"recall"+str(k): sum(j < k for j in positions)/len(g) for k in (1,3,5,10)}
        metrics["top1"] = int(0 in positions)
        metrics["mrr10"] = 1/(positions[0]+1) if positions else 0
        metrics["ndcg10"] = fsum(weights[j] for j in positions)/fsum(weights[:len(g)])
        sample.append(metrics)
    scores[m] = {k: fsum(r[k] for r in sample)/len(sample) for k in sample[0]}
    for k in ("top1","mrr10","recall5","recall10"):
        assert abs(scores[m][k] - float(ref[m][k])) < 1e-11, (m,k)

changes = {"new": 0, "lost": 0, "equal_count_different_docs": 0}
for i,g in gold.items():
    left, right = (g.intersection(ranks[m,i][:10]) for m in ("F","P"))
    changes["new"] += len(left-right)
    changes["lost"] += len(right-left)
    changes["equal_count_different_docs"] += int(len(left)==len(right) and left != right)
out = {"scores":scores, "F_vs_P":changes}
with Path(sys.argv[2]).open("xb") as f:
    f.write((json.dumps(out,sort_keys=True,separators=(",",":"))+"\n").encode())
print("24 checks match", {m:round(scores[m]["ndcg10"],4) for m in methods}, changes)
