"""Lock the proposed changes, let the model request extended text, then seal policies."""
from collections import Counter
from pathlib import Path
import json
import sys
from evidence import P,sha,pack,seal,make,receipt,inputs,corpus,validated

def read(stage,v,db):
    path=receipt(stage,v["i"])
    assert path.with_suffix(".sent").exists() and path.is_file()
    row=json.loads(path.read_text())
    assert row["i"]==v["i"] and row["stage"]==stage
    assert row["payload"]==sha(pack(make(stage,v,db)))
    if row["status"]!="ok":
        return None
    assert row["result"]==validated(stage,v,row["raw"])
    return row["result"]

def propose(f,reference):
    u=next((d for d in reference if d not in f),None)
    v=next((d for d in reversed(f) if d not in reference),None)
    assert (u is None)==(v is None)
    return None if u is None else (u,v)

def swap(f,pair,allow):
    if pair is None or not allow:
        return list(f)
    u,v=pair
    assert u not in f and v in f
    return [u if d==v else d for d in f]

def committee(result,blind,u):
    if not result:
        return False,False
    better=result["best"]
    winning=blind["AB".index(better)]==u
    return winning,winning and result["support"]==better

def save_queue(stage,entries):
    payload=pack(entries)
    seal(P/f"{stage}_queue.json",payload)
    seal(P/f"{stage}_queue.sha256",(sha(payload)+"\n").encode())

def main():
    target=sys.argv[1]
    assert target in ("pair","read","finish") and __debug__
    spec=json.loads((P/"inputs.json").read_text())
    assert sha((P/"evidence.py").read_bytes())==spec["code"]
    assert sha((P/"invoke.py").read_bytes())==(P/"invoke.sha256").read_text().strip()
    seal(P/"route.sha256",(sha(Path(__file__).read_bytes())+"\n").encode())
    items=inputs()
    db=corpus()
    assert sha(b"".join(pack(v) for v in items.values()))==spec["inputs"]
    q1,q2=[],[]
    frozen=[]
    logs=[]
    counts=Counter()
    for i,item in items.items():
        x=item["x"]
        f=x["F"]
        conflict=len(item["pool"])>10
        direct=list(f)
        if conflict:
            response=read("rank",item,db)
            if response:
                direct=[item["pool"][k-1] for k in response["top"]]
            else:
                counts["rank_fail"]+=1
        pair=propose(f,direct)
        risk=bool(pair and pair[1] in set(x["O"]+x["R"]))
        steps=[]
        if conflict:
            steps.append("RANK")
        if pair:
            counts["proposal"]+=1
        blind=None
        short=last=None
        requested=extended=False
        if risk:
            counts["review"]+=1
            blind=list(pair)
            if int(sha(f"pair-v3:20261213:{i}".encode()),16)%2:
                blind.reverse()
            q1.append([i,blind])
            item["blind"]=blind
        frozen.append(dict(i=i,pair=pair,risk=risk,blind=blind,direct=direct))
        if target=="pair":
            continue
        if risk:
            steps.append("REVIEW")
            short=last=read("pair",item,db)
            if not short:
                counts["review_fail"]+=1
            else:
                requested=short["read"]
                extended=requested and any(len(db[d][1])>144 for d in blind)
                counts["requested"]+=int(requested)
                if extended:
                    q2.append([i,blind])
        if target=="read":
            continue
        if extended:
            steps.append("READ")
            last=read("read",item,db)
            if not last:
                counts["read_fail"]+=1
        strong=loose=early=bool(pair)
        if risk:
            loose,strong=committee(last,blind,pair[0])
            early=committee(short,blind,pair[0])[1]
        if strong:
            steps.append("SWAP")
        else:
            steps.append("KEEP")
        fixed={m:x[m] for m in ("O","R","F","D3","Free3","RR_R")}
        fixed.update(RR1=swap(f,propose(f,x["RR_R"]),True),Direct=direct,
                     One=swap(f,pair,True),Free=swap(f,pair,not risk),
                     Pair=swap(f,pair,loose),Short=swap(f,pair,early),Agent=swap(f,pair,strong))
        assert all(len(ds)==len(set(ds))<=10 for ds in fixed.values())
        assert all(fixed[m] in (f,fixed["One"]) for m in ("Free","Pair","Short","Agent"))
        if fixed["Agent"]!=f:
            assert fixed["Pair"]==fixed["Agent"]
        logs.append(dict(i=i,batch=item["batch"],policy=fixed,conflict=conflict,
                         pair=pair,blind=blind,risk=risk,short=short,last=last,
                         requested=requested,extended=extended,steps=steps))
    assert len(frozen)==1235
    seal(P/"proposals.jsonl",b"".join(pack(rec) for rec in frozen))
    save_queue("pair",q1)
    if target!="pair":
        save_queue("read",q2)
    print("route",target,dict(counts),"pair queue",len(q1),"read queue",len(q2))
    if target=="finish":
        assert len(logs)==1235
        seal(P/"decisions.jsonl",b"".join(pack(rec) for rec in logs))
        hashes={f:sha((P/f).read_bytes()) for f in ("inputs.json","protocol.md","invoke.py","evidence.py",
                "route.py","proposals.jsonl","pair_queue.json","read_queue.json","decisions.jsonl")}
        hashes["receipts"]=sha(b"".join(p.read_bytes() for p in sorted((P/"receipts").glob("*.json"))))
        seal(P/"frozen.json",pack(hashes))
        print("frozen",sha((P/"frozen.json").read_bytes()),"agent swaps",sum(r["steps"][-1]=="SWAP" for r in logs))
if __name__=="__main__":
    main()
