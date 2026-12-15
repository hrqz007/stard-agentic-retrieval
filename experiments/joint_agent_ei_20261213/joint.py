"""Build equal-size proposals and the legal action space, without qrels."""
from pathlib import Path
import sys
import json
import hashlib
from collections import Counter

P=Path(__file__).resolve().parent
S=P.parent/"complement_ei_20261213"
sys.path.insert(0,str(S))
assert hashlib.sha256((S/"design.py").read_bytes()).hexdigest()=="1fa3c16eaa9ffa08a8001e4d14d40696f424ab4e10b80f2ac2197ee42370f5bc"
from design import B,D,V,K,old,dataset,checked,seal,pack,prior,digest,sha,source,content_order,payload
SPEC="32010110dad6b900bf9e102c042555fd68a6a68db3df018f9ef9e35987d5b4d0"
PREVIOUS="b69cc9a891c3fad4d52273152101c84455711d956dbf0380eeb200e101a3300b"
OLDMETHODS=("Base","RRF","Text","Dual","Large")
METHODS=("Base","RRF","Text","Dual","Shared","Joint","Agent","Matched","Large")

def previous():
    meta=json.loads(checked(S/"plan.json",PREVIOUS))
    return list(map(json.loads,checked(S/"menus.jsonl",meta["files"]["menus.jsonl"]).splitlines()))

def protect(v,k,n):
    f=set(v["x"]["F"])
    a,b=v["a"],v["b"]
    core=set(a[:k])&set(b[:k])
    keep=f|core
    assert keep<=set(v["candidates"][k])
    left,right=set(a)-set(b),set(b)-set(a)
    lanes=[left,right]
    ranks=[{d:j for j,d in enumerate(seq,1)} for seq in (a,b)]
    free=n-len(f)
    goal=min(free//2,(free+7)//8)
    protected=keep.copy()
    while len(protected)<n:
        choices=[]
        for idx,lane in enumerate(lanes):
            count=len(lane&protected)
            if count>=goal or not lane-protected:
                continue
            doc=min(lane-protected,key=ranks[idx].get)
            choices.append((count,ranks[idx][doc],idx,doc))
        if not choices:
            break
        protected.add(min(choices)[-1])
    unmet=sum(max(0,min(goal,len(lane))-len(protected&lane)) for lane in lanes)
    return keep,protected,goal,unmet

def build(v,t,raw,rev,db):
    i=v["i"]
    base=t["maps"]["Base"]["ds"]
    dual=t["maps"]["Dual"]["ds"]
    big=t["maps"]["Large"]["ds"]
    n=len(base)
    assert big==v["candidates"][50] and base==v["candidates"][t["k"]]
    must,protected,q,missing=protect(v,t["k"],n)
    if big==base:
        order=big
    else:
        sides=[{d:j for j,(d,_) in enumerate(raw[tag][:100],1)} for tag in ("q","r")]
        rr=lambda d:sum(1/(60+s[d]) for s in sides if d in s)
        rrf=sorted(big,key=lambda d:(-rr(d),d))
        bodies={d:db[d][0]+"\n"+old.clip(db[d][1],144) for d in big}
        order=content_order(v,rev,bodies,rrf)
    def fill(keep):
        out=keep|set([d for d in order if d not in keep][:n-len(keep)])
        assert len(out)==n
        return [d for d in big if d in out]
    assert fill(set(v["x"]["F"]))==t["maps"]["Text"]["ds"]
    shared=fill(must)
    joint=fill(protected)
    inside=set(joint)
    outside=(set(base)|set(dual))-inside
    incoming=[d for d in order if d in outside][:3]
    outgoing=[d for d in reversed(order) if d in inside-protected][:3]
    ids=sorted(incoming+outgoing,key=lambda d:sha(f"agent7:{i}:{d}".encode()))
    aliases={d:str(pos) for pos,d in enumerate(ids,11)}
    assert protected<=inside and not set(incoming)&inside
    assert not set(outgoing)&protected and inside<=set(big)
    return dict(i=i,group=t["g"],fold=t["fold"],k=t["k"],n=n,Shared=shared,Joint=joint,
                mandatory=sorted(must),locked=sorted(protected),quota=q,unmet=missing,
                incoming=sorted([aliases[d] for d in incoming]),outgoing=sorted([aliases[d] for d in outgoing]),
                alias={aliases[d]:d for d in ids},active=bool(incoming and outgoing))

def main():
    checked(P/"protocol.md",SPEC)
    raw,rev,_=source()
    cases=dataset()
    db=old.corpus()
    items=[]
    stats=Counter()
    for v,t in zip(cases,previous(),strict=True):
        assert v["i"]==t["i"]
        z=build(v,t,raw[v["i"]],rev[v["i"]],db)
        items.append(z)
        stats["active"]+=z["active"]
        stats["no_incoming"]+=not z["incoming"]
        stats["no_outgoing_only"]+=bool(z["incoming"] and not z["outgoing"])
        stats["different_dual"]+=z["Joint"]!=t["maps"]["Dual"]["ds"]
        stats["different_base"]+=z["Joint"]!=t["maps"]["Base"]["ds"]
        stats["different_shared"]+=z["Joint"]!=z["Shared"]
        stats["quota_unmet_queries"]+=z["unmet"]>0
        stats["quota_unmet_slots"]+=z["unmet"]
        stats["slots"]+=z["n"]
        stats["locked"]+=len(z["locked"])
        stats["core_beyond_f"]+=len(z["mandatory"])-len(v["x"]["F"])
    assert len(items)==1235 and stats["slots"]==62054
    seal(P/"situations.jsonl",b"".join(map(pack,items)))
    data=dict(n=len(items),stats=stats,previous=PREVIOUS,
              files={p:digest(P/p) for p in ("protocol.md","joint.py","situations.jsonl")})
    seal(P/"design.json",pack(data))
    print(data,digest(P/"design.json"))
if __name__=="__main__":
    main()
