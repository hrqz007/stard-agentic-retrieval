"""Phase 1: deterministic training rankings only. Never read labels."""
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent/"runs"
INPUTS = {
    "pilot100": (100,"571e628a8d31c251fa2e87a2402537464f1d9a8a5a329f53a5ada412d9fad159"),
    "rest1135": (1135,"05bf057d4df8c5c9455c7c7f8e79c3af5d522994c6969e83f589f381634a1dbe"),
}
SETTINGS = ((60,100),(60,50),(60,200),(20,100))
K=10

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write_once(path,data):
    if path.exists():
        if path.read_bytes()!=data:
            raise ValueError("frozen output changed: "+str(path))
    else:
        with path.open("xb") as f:
            f.write(data)

def encode(record):
    return (json.dumps(record,sort_keys=True,separators=(",",":"))+"\n").encode()

def rr(first,second):
    seen=set()
    out=[]
    cursors=[iter(first),iter(second)]
    while len(out)<K and cursors:
        cursor=cursors.pop(0)
        d=next((t for t in cursor if t not in seen),None)
        if d is not None:
            out.append(d)
            seen.add(d)
            cursors.append(cursor)
    return out

def channel(source,c,L):
    items=source[:L]
    if not items:
        return [],{},{},{}
    first,last=items[0][1],items[-1][1]
    ranks={d:i for i,(d,s) in enumerate(items,1)}
    norm={d:((s-last)/(first-last) if first>last else 1.0) for d,s in items}
    return list(ranks),ranks,norm,{d:1/(c+i) for d,i in ranks.items()}

def policies(left,right,c,L):
    A,ra,na,sa=channel(left,c,L)
    B,rb,nb,sb=channel(right,c,L)
    fused={d:sa.get(d,0)+sb.get(d,0) for d in sa.keys()|sb.keys()}
    f=sorted(fused,key=lambda d:(-fused[d],d))[:K]
    o,r=A[:K],B[:K]
    pool=set(o+r+f)
    peak={d:max(na.get(d,0),nb.get(d,0)) for d in pool}
    total={d:na.get(d,0)+nb.get(d,0) for d in pool}
    def reorder(scores):
        return sorted(pool,key=lambda d:(-scores[d],-fused[d],d))[:K]
    out=dict(O=o,R=r,F=f,RR_O=rr(A,B),RR_R=rr(B,A),Max=reorder(peak),Sum=reorder(total))

    def protect(depth,mode="D",fill=False):
        lock=set(o[:depth]+r[:depth])
        allowed=set(o[:depth]) if mode=="O" else set(r[:depth]) if mode=="R" else lock
        def priority(d):
            return min(ra.get(d,L+1),rb.get(d,L+1)),-fused[d],d
        need=sorted(allowed-set(f),key=priority)
        remove=[d for d in reversed(f) if d not in lock]
        pairs=list(zip(need,remove))
        if not fill:
            pairs=pairs[:1]
        result=list(f)
        for u,v in pairs:
            result[result.index(v)]=u
        return result,pairs

    for k in (1,3,5):
        out[f"D{k}"],pairs=protect(k)
        if k==3:
            proposal=pairs[0] if pairs else None
    out["O3"]=protect(3,"O")[0]
    out["R3"]=protect(3,"R")[0]
    out["All3"]=protect(3,fill=True)[0]
    out["Free3"]=out["Margin3"]=f
    trace=None
    if proposal:
        u,v=proposal
        if peak[u]>peak[v]:
            out["Margin3"]=out["D3"]
        if v not in set(o+r):
            out["Free3"]=out["D3"]
        trace=dict(u=u,v=v,ru=[ra.get(u),rb.get(u)],rv=[ra.get(v),rb.get(v)],
                   peak=[peak[u],peak[v]],slot=f.index(v)+1,
                   route="O" if u in o[:3] else "R")
    return out,trace

def test():
    def rank(docs):
        return [[d,1000-i] for i,d in enumerate(docs)]
    a=rank([100]+list(range(1,20)))
    b=rank([200]+list(range(1,20)))
    x,t=policies(a,b,60,100)
    assert set(x["F"])==set(range(1,11))
    assert t["u"]==100 and t["v"]==10 and t["slot"]==10
    assert {100,200}<=set(x["All3"]) and x["D3"]==x["Margin3"]
    assert x["RR_O"][:4]==[100,200,1,2]
    for left,right in (([],[]), (a,[]), (a,a), ([[1,3],[2,3]],[[2,1]])):
        x,t=policies(left,right,60,100)
        assert t is None and x["F"]==x["D3"]
    print("fixtures ok")

def main():
    test()
    dest=HERE/"predictions.jsonl"
    metadata=dict(protocol=sha(HERE/"protocol.md"),code=sha(Path(__file__)),inputs={})
    seen=set()
    payload=bytearray()
    for subset,(size,expected) in INPUTS.items():
        source=RUNS/subset/"initial.jsonl"
        assert sha(source)==expected
        metadata["inputs"][subset]=expected
        count=0
        with source.open() as stream:
            for line in stream:
                record=json.loads(line)
                i=record["id"]
                assert i not in seen
                seen.add(i)
                count+=1
                a,b=record["q"],record["r"]
                for route in (a,b):
                    assert all(math.isfinite(s) and s>0 for d,s in route)
                    assert len(set(d for d,s in route))==len(route)<=200
                    assert sorted(route,key=lambda x:(-x[1],x[0]))==route
                for c,L in SETTINGS:
                    x,t=policies(a,b,c,L)
                    rev,_=policies(b,a,c,L)
                    for method,other in (("O3","R3"),("RR_O","RR_R"),("O","R")):
                        rev[method],rev[other]=rev[other],rev[method]
                    assert x==rev
                    F=set(x["F"])
                    lock=set(x["O"][:3]+x["R"][:3])
                    assert lock<=set(x["All3"])
                    for name,ds in x.items():
                        assert len(ds)==len(set(ds))<=K
                        if name not in ("O","R"):
                            assert len(ds)==len(F)
                        if name in ("O3","R3","D3","Free3","Margin3"):
                            assert F&lock<=set(ds) and len(set(ds)-F)<=1
                        if name in ("Free3","Margin3"):
                            assert ds in (x["F"],x["D3"])
                    payload.extend(encode(dict(i=i,set=subset,c=c,L=L,x=x,t=t)))
        assert count==size
        print(subset,count,"cache OK",flush=True)
    write_once(dest,payload)
    metadata.update(predictions=sha(dest),records=len(seen)*len(SETTINGS))
    write_once(HERE/"frozen.json",encode(metadata))
    print(len(seen),"unique queries,",metadata["records"],"rankings groups; symmetry verified")
    print("frozen",sha(HERE/"frozen.json"),metadata["predictions"])

if __name__=="__main__":
    main()
