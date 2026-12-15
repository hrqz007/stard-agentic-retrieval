"""Reconcile transport failure IDs, first restored responses and dependent updates."""
from recover import *

def main():
    bootstrap()
    z=read("network_done.json")
    assert z["predictions"]==filehash(P/"complete.jsonl") and z["n"]==N
    original=list(records(P/"predictions.jsonl"))
    final=list(records(P/"complete.jsonl"))
    raw=read("lineage.json")
    affected=set(raw["affected"])
    failed=set(map(tuple,raw["failed"]))
    assert failed==badkeys()
    assert {i for i,s in failed}==affected
    assert len(failed)==z["restored"] and z["targets"]==len(affected)
    rest={}
    for f in sorted(R.glob("*.json")):
        x=json.loads(f.read_bytes())
        tag=x["slot"][:-1]
        rest.setdefault((x["i"],tag),[]).append(x)
        assert f.with_suffix(".sent").exists()
    propagated={(i,s):h for i,s,h in raw["propagated"]}
    assert set(rest)==failed|set(propagated)
    for key,chain in rest.items():
        assert all(network(x) for x in chain[:-1]) and chain[-1]["status"]=="ok"
        assert all(x["slot"]==key[1]+str(n) for n,x in enumerate(chain,1))
        assert len({x["payload"] for x in chain})==1
        if key in failed:
            origin=json.loads(source(key[1],key[0]).read_bytes())
            assert origin["payload"]==chain[-1]["payload"]
        else:
            assert key[0] in affected and key[1].startswith("new") and propagated[key]==chain[-1]["payload"]
    table=[]
    for i,p in enumerate(final):
        if i not in affected:
            assert original[i]==p
            continue
        recovered={}
        extra={}
        for (j,s),runs in sorted(rest.items()):
            if j!=i:
                continue
            if (j,s) in failed:
                status=json.loads(source(s,j).read_bytes())["status"]
                recovered[s]=[status,len(runs)]
            else:
                extra[s[3:]]=len(runs)
        flags={k:v["flag"] for k,v in p["p"].items() if v["flag"]!="ok"}
        assert all(not network(dict(status=v["why"])) for v in p["p"].values())
        assert all(not network(dict(status=p["choices"][s+"_status"])) for s in "EQ")
        delta=[s for s in "KTDHQE" if original[i]["p"][s]["ids"]!=p["p"][s]["ids"]]
        table.append([i,recovered,extra,delta,flags])
    assert all(x["q"] for x in read("reretrieval.json")["steps"] if x["stage"]=="R")
    before,by,states=ledger()
    assert abs(z["ledger"]-before-billing())<1e-5
    assert z["ledger"]<LIMIT
    assert len(rest)==z["states"]["ok"]
    assert len(table)==len(affected)
    final_summary=dict(verified=now(),unresolved=0,check=filehash(P/"network_check.py"),
        affected=len(table),first_failed=len(failed),dependent=len(propagated),
        retry_calls=sum(map(len,rest.values())),calls=len(list(api.CACHE.glob("*.json")))+sum(map(len,rest.values())),
        ledger=z["ledger"],items=table)
    save("network_review.json",final_summary)
    print({k:v for k,v in final_summary.items() if k!="items"})
if __name__=="__main__":
    main()
