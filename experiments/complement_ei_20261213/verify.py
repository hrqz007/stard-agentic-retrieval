"""Offline second implementation from first-stage ids and recovered raw replies."""
from pathlib import Path
import hashlib
import json
import math
from collections import Counter,defaultdict
import unicodedata
import re

here=Path(__file__).resolve().parent
base=here.parent
prev=base/"depth_agent_20261213"
five=base/"onepass_agent_20261213"

def obj(p):
    return json.loads(p.read_bytes())
def lines(p):
    return list(map(json.loads,p.open()))
def sh(s):
    return hashlib.sha256(s.encode()).hexdigest()

def rank_and_protect(first,k):
    a,b=([d for d,_ in first[key][:100]] for key in ("q","r"))
    score=Counter()
    for side in (a,b):
        for j,d in enumerate(side,1):
            score[d]+=1/(60+j)
    ordered=sorted(score,key=lambda d:(-score[d],d))
    f=ordered[:10]
    u=set(a[:50]+b[:50]+f)
    small=set(a[:k]+b[:k]+f)
    m=len(small)
    rrf=[d for d in ordered if d in u]
    l=[d for d in a[:50] if d not in b[:50]]
    r=[d for d in b[:50] if d not in a[:50]]
    slots=m-len(f)
    q=min((slots+7)//8,slots//2)
    core=set(f)
    for stream in [l,r]:
        for d in stream:
            if len(core&set(stream))>=q:
                break
            core.add(d)
    quota=core.copy()
    for d in rrf:
        if len(quota)==m:
            break
        quota.add(d)
    return f,u,small,set(rrf[:m]),quota,core

def run():
    gold=defaultdict(set)
    for row in (base/"data/qrels.train.tsv").read_text().splitlines():
        i,_,d,y=map(int,row.split())
        assert y==1
        gold[i].add(d)
    initial={v["id"]:v for batch in ("pilot100","rest1135") for v in lines(base/"runs"/batch/"initial.jsonl")}
    depth={r["i"]:(10,20,30,50)[r["Full"]] for r in lines(five/"decisions.jsonl")}
    jobs={j["hash"]:j for j in lines(here/"jobs.jsonl")}
    saved=obj(here/"metrics.json")
    track=defaultdict(Counter)
    rows=lines(here/"menus.jsonl")
    seen=set()
    used=set()
    gains=losses=0
    failed=[]
    excluded=set()
    failed_sum=Counter()
    invalid_records=Counter()
    broken=set()
    dropped=Counter()
    for v in rows:
        i=v["i"]
        assert v["k"]==depth[i] and i not in seen
        seen.add(i)
        f,u,small,rf,quota,core=rank_and_protect(initial[i],depth[i])
        g=gold[i]
        planned=v["maps"]
        assert set(planned)==set(saved)
        assert set(planned["Base"]["ds"])==small
        assert set(planned["Large"]["ds"])==u
        assert set(planned["RRF"]["ds"])==rf
        assert set(planned["Quota"]["ds"])==quota
        assert core<=set(planned["Dual"]["ds"])
        rank=sorted(u,key=lambda d:sh(f"depth:20261213:{i}:{d}"))
        hit={}
        for m,meta in planned.items():
            ds=meta["ds"]
            pool=set(ds)
            assert set(f)<=pool<=u
            assert len(ds)==len(pool)==(len(u) if m=="Large" else len(small))
            assert ds==[d for d in rank if d in pool]
            ident=meta["h"]
            if meta["k"] is None:
                used.add(ident)
                job=jobs[ident]
                assert (job["ds"],job["i"])==(ds,i)
                file=here/"receipts"/(ident+".json")
                assert file.with_suffix(".sent").exists()
            else:
                file=prev/"receipts"/("k%d_%d.json"%(meta["k"],i))
            r=obj(file)
            assert r["payload"]==ident and r["i"]==i
            if r["status"]=="ok":
                assert r["model"]=="deepseek-flash"
                t=json.loads(r["raw"])["top"]
                assert all(type(x)==int for x in t)
                if len(t)!=min(10,len(ds)):
                    failed.append(dict(i=i,method=m,status="length_"+str(len(t))))
                    broken.add(i)
                    t=[]
            else:
                t=[]
                failed.append(dict(i=i,method=m,status=r["status"]))
                excluded.add(i)
                broken.add(i)
            if meta["k"] is None:
                reason="ok"
                if not t:
                    reason="length" if r["status"]=="ok" else "http"
                elif len(set(t))!=len(t):
                    reason="duplicate"
                elif any(not 101<=item<101+len(ds) for item in t):
                    reason="range"
                invalid_records[ident]=reason
            copies=dict(enumerate(ds,101))
            selected=[]
            for item in [copies[x] for x in t if x in copies]+f:
                if item not in selected and len(selected)<10:
                    selected.append(item)
            h=g.intersection(selected)
            hit[m]=h
            usage=r.get("usage",{"prompt_tokens":0,"completion_tokens":0})
            c=track[m]
            c["invalid"]+=not (t and len(t)==len(set(t)) and set(t)<=copies.keys())
            c["recall"]+=len(h)/len(g)
            c["ceiling"]+=min(10,len(g&pool))/len(g)
            c["pool"]+=len(g&pool)
            c["ndcg"]+=sum(1/math.log2(2+selected.index(d)) for d in h)/sum(1/math.log2(2+j) for j in range(min(10,len(g))))
            c["hits"]+=len(h)
            c["first"]+=selected[0] in g
            c["exact"]+=g<=h
            c["some"]+=bool(h)
            c["tokens"]+=usage["prompt_tokens"]+usage["completion_tokens"]
        gains+=len(hit["Dual"]-hit["Base"])
        losses+=len(hit["Base"]-hit["Dual"])
        for m,h in hit.items():
            if i in broken:
                dropped[m]+=len(h)/len(g)
            if i in excluded:
                failed_sum[m]+=len(h)/len(g)
            track[m]["drop_zero"]+=int(bool(hit["Large"]) and not h)
    assert used==set(jobs) and len(used)==2211
    assert len(seen)==len(gold)==1235
    for m,c in track.items():
        for name,val in c.items():
            if name in ("recall","ceiling","ndcg"):
                val/=len(seen)
            assert abs(val-saved[m][name])<1e-8,(m,name,val,saved[m][name])
    changes=obj(here/"changes.json")["Base"]
    assert (gains,losses)==(changes["hits_plus"],changes["hits_minus"])
    den=len(seen)-len(excluded)
    effect_no_failed={m:(tot["recall"]-failed_sum[m])/den for m,tot in track.items()}
    report=dict(n=len(seen),new=len(used),methods=len(track),menus=len(seen)*len(track),
                same_size_checks=6*len(seen),failed=failed,excluding_failed_n=den,
                without_failed=effect_no_failed,unique_new_outcomes=dict(Counter(invalid_records.values())),
                excluding_both_n=len(seen)-len(broken),without_both={m:(a["recall"]-dropped[m])/(len(seen)-len(broken)) for m,a in track.items()})
    output=(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n").encode()
    print(report)
    file=here/"audit.json"
    if file.exists():
        assert file.read_bytes()==output
    else:
        file.write_bytes(output)
if __name__=="__main__":
    run()
