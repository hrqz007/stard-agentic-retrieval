"""Post-hoc contrasts on frozen predictions, plus a non-network status inventory. No new requests."""
from recover import *
a=read("network_review.json")
net=read("network_done.json")
lookup={(t[-1],i):R/f"{t}1_{i}.json" for i,t,_ in net["new_calls"]}
assert sum(net["states"].values())==net["states"]["ok"]
for i,f,_,_,_ in a["items"]:
    for t in f:
        if (t,i) not in lookup:
            lookup[t,i]=R/f"{t}1_{i}.json"
def get(s,i):
    return json.loads(lookup.get((s,i),source(s,i)).read_bytes())
checks={}
for tag in "MKQEW":
    cur=[get(tag,i) for i in range(N)]
    assert all(x["status"]=="ok" for x in cur)
    checks[tag]=dict(Counter(response(x,tag)[1] if tag in "QEW" else x["status"] for x in cur))
_,orig=prior.rr.inputs()
assert orig["fallback"]==1 and get("R",725)["status"]=="ok"
orig["fallback"]-=1
orig["ok"]+=1
checks["R"]=orig
checks["Wformat"]=[i for i in range(N) if response(get("W",i),"W")[1]=="format"]
for tag in "DTH":
    files={i:get(tag,i) for i in range(N) if (tag,i) in lookup or source(tag,i).is_file()}
    checks[tag]=dict(Counter(x["status"] for x in files.values()))
    checks[tag+"notstop"]=[i for i,x in files.items() if x["status"]!="ok"]
    assert all(x["status"]=="ok" or (tag=="H" and x["status"]=="ended_length") for x in files.values())
checks["routes_changed"]={s:[i for i,(x,y) in enumerate(zip(records(P/"predictions.jsonl"),records(P/"complete.jsonl"))) if x["choices"][s]!=y["choices"][s]] for s in "QE"}
checks["last"]=[(x["i"],x["stage"],len(x["ids"])) for x in read("reretrieval.json")["steps"]]

from assess import intervals,stats,metrics
assert a["unresolved"]==0 and a["affected"]==56 and a["first_failed"]==57
assert read("final_validation.json")["ok"] and read("validation.json")["ok"]
preds=list(records(P/"complete.jsonl"))
assert filehash(P/"complete.jsonl")==net["predictions"]
g,queries=metrics.gold()
summary={}
cols={}
for label,field,codes in (("primary_decode","ids",["TD","EQ"]),("strict_decode","strict",["EQ","TD","TK","DK","HK","ED","ET"])):
    values=summary[label]={}
    baseline=read("final_quality.json")["metrics" if field=="ids" else "strict"]
    for pair in codes:
        values[pair]={}
        for k in (5,10):
            def hits(tag):
                return [set(t["p"][tag][field][:k])&v for t,v in zip(preds,g,strict=True)]
            result,col=stats(hits(pair[1]),hits(pair[0]),g)
            cols[label,pair,k]=col
            values[pair][k]=result
            delta=baseline[pair[0]][str(k)]["recall"]-baseline[pair[1]][str(k)]["recall"]
            assert abs(delta-result["delta"])<1e-12
for (l,s,k),v in intervals(queries,cols).items():
    summary[l][s][k]["ci"]=v
assert json.loads(json.dumps(summary["primary_decode"]["EQ"]))==read("final_effects.json")["contrasts"]["EQ"]
save("posthoc.json",dict(status=checks,comparisons=summary,stamp=now(),check=filehash(Path(__file__)),
    primary=filehash(P/"final_quality.json"),note="Additional diagnostics on fixed lists, after primary analysis."))
print(checks)
print(summary["primary_decode"]["TD"])
