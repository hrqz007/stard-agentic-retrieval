"""Offline label join and paired diagnostics. Never used by retrieval."""
from collections import defaultdict, Counter
import csv
from pathlib import Path
from statistics import mean, median
from math import log2,ceil
import random
import json
import hashlib

from partition import ROOT as root, N_QUERIES
def rows(name):
    return [json.loads(l) for l in (root/name).read_text().splitlines()]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def key(d):
    return (d["c"],d["L"],d["id"])

plans = rows("proposals.jsonl")
results = {key(row):row for row in rows("actions.jsonl")}
assert len(plans)==len(results)==len({key(r) for r in plans})==4*N_QUERIES
groups = defaultdict(list)
for p in plans:
    groups[(p["c"],p["L"])].append(p)
selected = {x["id"] for x in rows("queries.jsonl")}
assert all(len(g)==N_QUERIES and {p["id"] for p in g}==selected for g in groups.values())
gold = defaultdict(set)
for line in Path("data/qrels.train.tsv").read_text().splitlines():
    q, _, doc, y = map(int,line.split())
    assert 0<=doc<55348 and y==1
    gold[q].add(doc)
assert all(gold[i] for i in selected)
cloud = [json.loads((root/"cloud"/f"q{i}.json").read_text()) for i in sorted(selected)]

def hits(rank,G):
    return G & set(rank)
def ndcg(rank,G):
    dcg = sum(1/log2(i+2) for i,d in enumerate(rank) if d in G)
    return dcg / sum(1/log2(i+2) for i in range(min(len(G),10)))
def avg(xs):
    return round(mean(xs),8) if xs else None
def stats(xs):
    return [round(median(xs),3),round(sorted(xs)[ceil(0.95*len(xs))-1],3)] if xs else []
def ci(diffs):
    rng = random.Random(20261213)
    res = sorted(sum(rng.choices(diffs,k=len(diffs)))/len(diffs) for _ in range(10000))
    return [round(sum(diffs)/len(diffs),8),round(res[249],8),round(res[9749],8)]
def keep_or_swap(p,act):
    if not act:
        return p["F"]
    pair = p["pair"]
    assert pair["u"] not in p["F"] and pair["v"] in p["F"]
    return [pair["u"] if d==pair["v"] else d for d in p["F"]]
def summary(group):
    counts = Counter()
    upper = defaultdict(list)
    met = defaultdict(lambda:defaultdict(list))
    info = []
    for p in group:
        q = p["id"]
        g = gold[q]
        f = hits(p["F"],g)
        o = hits(p["O"],g)
        r = results[key(p)]
        a = p["a"]
        gate = r["gate"]
        pair = p["pair"]
        z = 0
        typ = "none"
        if pair:
            inc,out = pair["u"] in g,pair["v"] in g
            typ = ("both" if out else "good") if inc else ("bad" if out else "neither")
            z = (int(inc)-int(out))/len(g)
            assert gate==(pair["u"] in r["P"] and pair["v"] not in r["P"])
            if a:
                counts["rule_"+typ]+=1
                counts[("pass_" if gate else "veto_")+typ]+=1
                if gate and (r["r_u"] or 201)>p["L"]>=(r["rp_u"] or 201):
                    counts["passes_cross_cutoff"]+=1
            counts["pair_"+typ]+=1
        for k,b in dict(word_missing=p["lost_word"],lost=bool(o-f),gained=bool(f-o),
                        can_recover=bool(set(p["D"])&g),trigger=bool(pair),rule=a,
                        passes=gate,actual=a and gate,
                        single=len(g)==1,morethan10=len(g)>10).items():
            counts[k]+=int(b)
        counts["lost_labels"]+=len(o-f)
        counts["gained_labels"]+=len(f-o)
        u0 = int(bool(o-f))/len(g)
        u1 = int(bool(set(p["D"])&g))/len(g)
        up = max(0,z)
        assert 0<=gate*up<=up<=u1<=u0
        for k,x in dict(U0=u0,U1=u1,U_pair=up,U_pass=gate*up,
                        avoidable=a*max(0,-z),avoided=a*(not gate)*max(0,-z),
                        forgone=a*(not gate)*max(0,z)).items():
            upper[k].append(x)
        methods={k:p[k] for k in ("O","R","F","weighted","concat","guard")}
        methods.update(rule=keep_or_swap(p,a),probe=keep_or_swap(p,a and gate))
        for m,ds in methods.items():
            assert len(ds)==len(set(ds))<=10
            matched=hits(ds,g)
            metrics=met[m]
            metrics["recall"].append(len(matched)/len(g))
            metrics["ndcg"].append(ndcg(ds,g))
            metrics["complete"].append(int(g<=set(ds)))
            metrics["harm"].append(int(bool(f-matched)))
            metrics["hits"].append(len(matched))
            metrics["short"].append(int(len(ds)<10))
        assert abs(met["probe"]["recall"][-1]-met["rule"]["recall"][-1]-a*(gate-1)*z)<1e-9
        info.append(dict(qid=q,c=p["c"],L=p["L"],n=len(g),O=len(o),F=len(f),
                         loss=len(o-f),new=len(f-o),U0=u0,U1=u1,pair=typ,z=z,a=int(a),
                         gate=int(gate),effect=a*(gate-1)*z,**{m+"_r":met[m]["recall"][-1] for m in met}))
    table={m:dict(recall=avg(t["recall"]),ndcg=avg(t["ndcg"]),complete=sum(t["complete"]),
                  harm=sum(t["harm"]),hits=sum(t["hits"]),short=sum(t["short"])) for m,t in met.items()}
    intervals={}
    for s,b in [("probe","rule"),("F","O"),("probe","F"),("concat","F"),("weighted","F")]:
        d=[x-y for x,y in zip(met[s]["recall"],met[b]["recall"])]
        intervals[s+"-"+b] = ci(d)+[sum(x>0 for x in d),sum(x<0 for x in d)]
    metrics = {k:avg(v) for k,v in upper.items()}
    assert abs(intervals["probe-rule"][0]-metrics["avoided"]+metrics["forgone"])<1e-6
    return dict(counts=dict(counts),upper=metrics,methods=table,delta_ci_win_loss=intervals),info

report={}
audit=[]
for (c,L),group in groups.items():
    table,trace=summary(group)
    report[f"{c}-{L}"]=table
    audit.extend(trace)
    print(c,L,table if (c,L)==(60,100) else (table["counts"],table["upper"],table["delta_ci_win_loss"]["probe-rule"]))
ranked=rows("initial.jsonl")
probes=rows("probes.jsonl")
meta=dict(n_queries=len(selected),labels=sum(len(gold[q]) for q in selected),
          models=dict(Counter(x.get("model") for x in cloud)),status=dict(Counter(x["status"] for x in cloud)),
          usage={k:sum(x.get("usage",{}).get(k,0) for x in cloud) for k in
                 ("prompt_tokens","completion_tokens","prompt_cache_hit_tokens","prompt_cache_miss_tokens")},
          cloud_seconds=stats([x["seconds"] for x in cloud]),
          retrieval_ms={k:stats([row[k+"_ms"] for row in ranked]) for k in ("q","r","qr")},
          probe_ms=stats([p["ms"] for p in probes]),n_unique_probes=len(probes),
          audit_hash={p.name:digest(p) for p in [root/"sample.json",root/"proposals.jsonl",root/"actions.jsonl",
                      root/"cloud"/"config.json",Path("data/manifest.json"),*sorted(Path("src").glob("*.py"))]})
print(meta)
(root/"summary.json").write_text(json.dumps(dict(meta=meta,results=report),sort_keys=True,separators=(",",":"))+"\n")
with (root/"per_query.csv").open("w",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=list(audit[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(audit)
