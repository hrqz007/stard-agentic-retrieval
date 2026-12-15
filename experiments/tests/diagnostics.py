"""Pooled exploratory contrasts from label-only CSVs; no additional LLM runs."""
import csv
import json
import random
from pathlib import Path
from collections import Counter
from statistics import mean

base=Path("runs")
rows=[]
for name in ["pilot100","rest1135"]:
    with (base/name/"per_query.csv").open() as f:
        rows.extend(r for r in csv.DictReader(f) if r["c"]=="60" and r["L"]=="100")
assert len({r["qid"] for r in rows})==len(rows)==1235
scores={}
for a,b in (("F","O"),("F","R"),("R","O"),("probe","rule"),("probe","F")):
    delta=[float(r[a+"_r"])-float(r[b+"_r"]) for r in rows]
    rng=random.Random(20261213)
    boots=sorted(sum(rng.choices(delta,k=len(delta)))/len(delta) for _ in range(10000))
    scores[a+"-"+b]=[round(mean(delta),8),round(boots[249],8),round(boots[9749],8),
                     sum(d>0 for d in delta),sum(d<0 for d in delta)]
flow=Counter((r["pair"],r["a"],r["gate"]) for r in rows)
diagnosis=dict(delta_ci_win_loss=scores,
               flow={"|".join(k):v for k,v in sorted(flow.items())},
               affected=[[int(r["qid"]),r["pair"],int(r["a"]),int(r["gate"]),int(r["n"])]
                         for r in rows if r["pair"] in ("both","good","bad")],
               label_loss=sum(int(r["loss"]) for r in rows),label_gain=sum(int(r["new"]) for r in rows))
print(diagnosis)
(base/"contrasts.json").write_text(json.dumps(diagnosis,sort_keys=True,separators=(",",":"))+"\n")
