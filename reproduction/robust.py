"""Descriptive stability checks using documented technical flags. No rescoring decisions."""
from pathlib import Path
from math import fsum
import json,sys
from collections import Counter
root=Path(sys.argv[1])
flags=json.loads(Path(sys.argv[2]).read_bytes())
def lines(name):
    return [json.loads(v) for v in (root/name).read_bytes().splitlines()]
traces=lines("traces.jsonl")
masks={k:set() for k in ("missing_signal","transmission","correction","no_expansion")}
for ids in flags.values():
    masks["missing_signal"].update(ids)
for x in traces:
    calls=x["trace"]["calls"]
    i=x["qid"]
    if any(a>r for _,r,a,_ in calls):
        masks["transmission"].add(i)
    if any(r>1 for _,r,_,_ in calls):
        masks["correction"].add(i)
    if x["method"]=="P" and len(x["trace"]["events"])==1:
        masks["no_expansion"].add(i)
masks["any_technical"]=set().union(*(masks[k] for k in ("missing_signal","transmission","correction")))
gold={x["qid"]:set(x["positive_ids"]) for x in lines("evaluation/index.jsonl")}
r={(x["method"],x["qid"]):x["ordered_doc_ids"] for x in lines("predictions.jsonl")}
assert __debug__ and len(gold)==1543 and len(r)==9258
def estimate(ids):
    def metric(m,k):
        return fsum(len(gold[i]&set(r[m,i][:k]))/len(gold[i]) for i in ids)/len(ids)
    return dict(n=len(ids),**{m:[metric(m,k) for k in (5,10)] for m in ("E12P","P","R","F")})
out={"omit_"+k:estimate(sorted(gold.keys()-s)) for k,s in masks.items() if k!="no_expansion"}
out["no_expansion"]=estimate(sorted(masks["no_expansion"]))
out["all"]=estimate(sorted(gold))
out["P_vs_R"]=dict()
for group,qids in [("expanded",gold.keys()-masks["no_expansion"]),("seed_only",masks["no_expansion"])]:
    c=Counter()
    for i in qids:
        p,u,s=r["P",i],r["R",i],r["E12P",i]
        c.update(rows=1,changed_order=int(p!=u),changed_top5=int(set(p[:5])!=set(u[:5])))
        for d in gold[i]:
            ph=d in p[:5]
            rh=d in u[:5]
            c.update(plus_seed=int(ph and not rh and d in s),plus_new=int(ph and not rh and d not in s),
                     minus=int(rh and not ph))
    out["P_vs_R"][group]=c
blob=(json.dumps(out,sort_keys=True,separators=(",",":"))+"\n").encode()
with Path(sys.argv[3]).open("xb") as f:f.write(blob)
print("descriptive checks",len(blob))
