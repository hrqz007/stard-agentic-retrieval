"""Second path: exact rational ranks and direct counts from the original case export."""
from pathlib import Path
from fractions import Fraction
from datetime import datetime,timezone,timedelta
from collections import Counter,defaultdict
import json,hashlib,gzip,math
P=Path(__file__).resolve().parent
F=P.parent/"stard_failure_1543_20261214"
V=P.parent/"stard_gap_1543_20261214"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def rows(p):
    return [json.loads(l) for l in p.read_bytes().splitlines()]
def close(a,b):
    assert abs(a-b)<1e-10,(a,b)
assert __debug__
meta=read(P/"evaluation.json")
assert sha(P/"measure.py")==meta["code"] and sha(P/"list_lock.json")==meta["lock"]
assert all(sha(P/(n+".json"))==h for n,h in meta["outputs"].items())
assert sha(P/"lists.jsonl")==read(P/"list_lock.json")["pred"]
assert sha(P/"run_lock.json")==read(P/"list_lock.json")["protocol"]
cfg=read(P/"run_lock.json")["scope"]
assert all(sha(P/n)==h for n,h in cfg["files"].items())
assert all(sha(V/n)==h for n,h in cfg["inputs"].items())
assert sha(F/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
assert sha(F/"cases.jsonl")=={n:h for h,n in [z.split() for z in (F/"BASELINE.sha256").read_text().splitlines()]}["cases.jsonl"]
ref={x["qid"]:set(x["doc_ids"]) for x in rows(F/"cases.jsonl")}
assert set(ref)==set(range(1543)) and sum(map(len,ref.values()))==2717
raw=rows(V/"predictions.jsonl")
run=rows(P/"lists.jsonl")
assert len(run)==len(raw)==1543
metrics=read(P/"metrics.json")
tests=read(P/"tests.json")
benches=defaultdict(Counter)
paired=defaultdict(Counter)
data=[]
detail=Counter()
for i,(u,v) in enumerate(zip(raw,run,strict=True)):
    assert u["i"]==v["i"]==i
    y=ref[i]
    for mode in ("ids","strict"):
        z=v[mode]
        t,d=[u["results"][a][mode] for a in "TD"]
        assert z["T"]==t and z["D"]==d
        unique=set(d)-set(t)
        first=min(unique,key=d.index) if unique else None
        expected=t[:9]+[first] if unique else t
        assert z["L"]==expected
        both=set(d)|set(t)
        def val(key):
            return sum(Fraction(1,l.index(key)+61) for l in [d,t] if key in l)
        ranking=sorted(both,key=lambda k:(-val(k),k))
        assert ranking[:10]==z["R"]
        assert z["tie"]==(len(ranking)>10 and val(ranking[9])==val(ranking[10]))
        positions={}
        for s,ks in metrics[mode].items():
            a=z[s]
            assert len(a)==len(set(a))<=10
            pos=[j for j,r in enumerate(a,1) if r in y]
            positions[s]=pos
            for k in ks:
                matches=[j for j in pos if j<=int(k)]
                n=len(matches)
                discount=lambda seq:sum(1/math.log2(j+1) for j in seq)
                ideal=discount(range(1,min(int(k),len(y))+1))
                benches[mode,s,k].update(n=1,full=int(n==len(y)),hit=int(bool(n)),links=n,recall=n/len(y),
                    ndcg=discount(matches)/ideal,mrr=1/matches[0] if n else 0)
        if mode=="ids":
            a=t[9] if len(t)>9 and unique else None
            detail.update(replaced=int(bool(unique)),removed_shared=int(a in d),removed_shared_hits=int(a in d and a in y))
            data.append([i,len(y),len(unique),d.index(first)+1 if unique else 0,int(a in d),int(z["tie"]),
                         *[positions[s] for s in "TDRL"],len((set(d)-set(t))&y),
                         len((set(t)-set(z["R"]))&y),len((set(z["R"])-set(t))&y)])
        for name in tests:
            if name.startswith("strict")!=(mode=="strict"):
                continue
            left,right,*num=name.removeprefix("strict")
            k=int("".join(num))
            b,a=[set(z[s][:k])&y for s in (left,right)]
            h=len(b)-len(a)
            w=paired[name]
            w["win" if h>0 else "loss" if h<0 else "tie"]+=1
            w.update(delta=h/len(y),plus=len(b-a),minus=len(a-b),lost=int(bool(a) and not b),
                rescue=int(bool(b) and not a),fullup=int(a!=y==b),fulldown=int(a==y!=b))
for (mode,s,k),w in benches.items():
    m=metrics[mode][s][k]
    assert m.keys()==w.keys()
    for n,val in m.items():
        close(val,w[n]/1543 if n in ("recall","ndcg","mrr") else w[n])
for s,w in paired.items():
    close(w.pop("delta")/1543,tests[s]["delta"])
    assert w==Counter(tests[s]["pairs"])
dest=P/"cases.json.gz"
with dest.open("xb") as h:
    h.write(gzip.compress(json.dumps(data,separators=(",",":")).encode(),mtime=0))
dest.chmod(0o400)
result=dict(when=datetime.now(timezone(timedelta(hours=8))).isoformat(),measured=sha(P/"evaluation.json"),
      checked=sha(P/"audit_fusion.py"),n=len(data),m=sum(map(len,ref.values())),cells=len(benches),
      contrasts=len(paired),detail=detail,export=sha(dest),size=dest.stat().st_size)
with (P/"audit.json").open("x") as h:
    print(json.dumps(result,separators=(",",":")),file=h)
(P/"audit.json").chmod(0o400)
print(result)
