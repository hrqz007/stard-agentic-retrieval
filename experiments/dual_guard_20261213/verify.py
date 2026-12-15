"""Independent check from raw rank positions, without importing decision/scoring code."""
import csv
import hashlib
import json
import math
from collections import Counter,defaultdict
from pathlib import Path

P=Path(__file__).resolve().parent
meta=json.loads((P/"frozen.json").read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(P/"predictions.jsonl")==meta["predictions"]
G=defaultdict(set)
for line in (P.parent/"data/qrels.train.tsv").read_text().splitlines():
    i,_,d,positive=map(int,line.split())
    assert positive==1 and d not in G[i]
    G[i].add(d)
raw={}
for sub,saved in meta["inputs"].items():
    path=P.parent/"runs"/sub/"initial.jsonl"
    assert sha(path)==saved
    for line in path.open():
        row=json.loads(line)
        assert row["id"] not in raw
        raw[row["id"]]=[[d for d,s in row[k]] for k in ("q","r")]
assert raw.keys()==G.keys() and len(raw)==1235

def independent(a,b,c,L):
    ranks=[{d:j for j,d in enumerate(lst[:L],1)} for lst in (a,b)]
    points={d:sum(1/(c+r[d]) for r in ranks if d in r) for d in ranks[0].keys()|ranks[1].keys()}
    base=sorted(points,key=lambda d:(-points[d],d))[:10]
    safe=set(a[:3]+b[:3])
    proposal=None
    for j in range(3):
        new={lst[j] for lst in (a,b) if len(lst)>j and lst[j] not in base}
        if new:
            proposal=min(new,key=lambda d:(-points[d],d))
            break
    protected=base.copy()
    for slot in range(len(base)-1,-1,-1):
        if proposal is not None and base[slot] not in safe:
            protected[slot]=proposal
            break
    return base,protected

def alternating(first,second):
    output=[]
    for i in range(10):
        fst,snd=(first,second) if i%2==0 else (second,first)
        d=next((item for item in fst+snd if item not in output),None)
        if d is None:
            break
        output.append(d)
    return output

def add_stats(box,ds,g,base):
    good=set(ds)&g
    lost=(set(base)-set(ds))&g
    box["recall"]+=len(good)/len(g)
    box["hits"]+=len(good)
    box["complete"]+=int(good==g)
    box["ndcg"]+=sum(1/math.log2(2+ds.index(d)) for d in good)/sum(1/math.log2(2+j) for j in range(min(len(g),10)))
    box["plus"]+=len(good-set(base))
    box["minus"]+=len(lost)
    box["changed"]+=int(set(ds)!=set(base))

rows=defaultdict(set)
stats=defaultdict(lambda:defaultdict(Counter))
diff=Counter()
changes={}
contributors=[]
for v in map(json.loads,(P/"predictions.jsonl").open()):
    i,c,L=v["i"],v["c"],v["L"]
    cfg=f"{c}_{L}"
    assert i not in rows[cfg]
    rows[cfg].add(i)
    o,r=raw[i]
    F,D=independent(o,r,c,L)
    g=G[i]
    assert F==v["x"]["F"] and D==v["x"]["D3"]
    rr=alternating(r,o)
    assert rr==v["x"]["RR_R"]
    for m,ds in (("F",F),("D3",D),("RR_R",rr)):
        add_stats(stats[cfg][m],ds,g,F)
    if cfg!="60_100":
        continue
    same=F[:]
    if D!=F:
        inc=(set(D)-set(F)).pop()
        out=(set(F)-set(D)).pop()
        changes[i]=(inc,out,int(inc in g),int(out in g))
        diff["active"]+=1
        arrive=[d for d in rr if d not in F]
        leave=[d for d in F if d not in rr]
        if arrive:
            same[F.index(leave[-1])]=arrive[0]
            diff["same_in"]+=int(inc==arrive[0])
            diff["same_out"]+=int(out==leave[-1])
            diff["same_pair"]+=int(same==D)
        if len(g.intersection(D))!=len(g.intersection(same)):
            contributors.append([i,len(g),len(g.intersection(D)),len(g.intersection(same))])
    add_stats(stats[cfg]["RR_R1_match"],same,g,F)
assert len(rows)==4 and all(s==set(G) for s in rows.values())
assert len(changes)==297
csv_rows={int(r["qid"]):tuple(int(r[k]) for k in ("add_id","remove_id","plus","minus"))
          for r in csv.DictReader((P/"changes.csv").open())}
assert changes==csv_rows
for cfg in stats:
    target=json.loads((P/f"metrics_{cfg}.json").read_text())
    if cfg=="60_100":
        target["RR_R1_match"]=json.loads((P/"restricted.json").read_text())["metrics"]["RR_R1_match"]
    for m,box in stats[cfg].items():
        for col,value in box.items():
            if col in ("recall","ndcg"):
                value/=len(G)
            assert abs(target[m][col]-value)<1e-8,(cfg,m,col,value)
print("independent OK",len(G),sum(len(s) for s in rows.values()),len(changes),dict(diff),contributors)
report=dict(n=len(G),matched=dict(diff),different_net=contributors,hash_predictions=meta["predictions"],
            flow=json.loads((P/"flow.json").read_text()),frozen=meta,
            sensitivity={cfg:json.loads((P/f"metrics_{cfg}.json").read_text())["D3"] for cfg in stats})
buf=(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n").encode()
path=P/"audit.json"
if path.exists():
    assert path.read_bytes()==buf
else:
    path.write_bytes(buf)
