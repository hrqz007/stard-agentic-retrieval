"""Score outcome paths only after predictions, routes and matching are fixed."""
from collections import Counter,defaultdict
from statistics import mean, median
import csv
import io
import json
import math
from depth import B,P,K,checked,pack,seal,digest,dataset

FIXED=["Fixed"+str(k) for k in K]
POLICIES=["F",*FIXED,"Rule","Random","Agent","BestObserved"]
LOCK="ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94"

def load():
    frozen=json.loads(checked(P/"frozen.json",LOCK))
    for f,h in frozen.items():
        assert digest(P/f)==h,f
    qrels=checked(B/"data/qrels.train.tsv","f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9")
    gold=defaultdict(set)
    for record in qrels.splitlines():
        i,_,doc,label=map(int,record.split())
        assert label==1 and doc not in gold[i]
        gold[i].add(doc)
    cases=dataset()
    assert set(gold)=={v["i"] for v in cases} and sum(map(len,gold.values()))==2205
    routes=list(map(json.loads,(P/"routes.jsonl").open()))
    data={k:{r["i"]:r for r in map(json.loads,(P/f"rank{k}.jsonl").open())} for k in K}
    for v,route in zip(cases,routes,strict=True):
        i=v["i"]
        assert i==route["i"]
        v["gold"]=gold[i]
        v["records"]={k:data[k][i] for k in K}
        v["rank"]={0:v["x"]["F"],**{k:data[k][i]["ds"] for k in K}}
        v["hit"]={k:gold[i].intersection(ids) for k,ids in v["rank"].items()}
        oracle=max(K,key=lambda k:len(v["hit"][k]))
        v["depth"]={"F":0,**dict(zip(FIXED,K)),"Agent":route["agent"],"Rule":route["rule"],
                    "Random":route["random"],"BestObserved":oracle}
        v["oracle"]={k:min(10,len(gold[i].intersection(v["candidates"][k]))) for k in K}
    return cases

def stats(v,m):
    k=v["depth"][m]
    h=v["hit"][k]
    g=v["gold"]
    f=v["hit"][0]
    raw=v["hit"][10]
    norm=sum(1/math.log2(2+j) for j in range(min(len(g),10)))
    dcg=sum(1/math.log2(2+j) for j,d in enumerate(v["rank"][k]) if d in g)
    path=[n for n in K if n<=k] if m in ("Agent","Random") else [k] if k else []
    rows=[v["records"][j] for j in path]
    p,c,hit,fee=[sum(r["usage"][col] for r in rows) for col in range(4)]
    assert len(h)<=v["oracle"].get(k,len(g))
    return dict(recall=len(h)/len(g),ndcg=dcg/norm,hits=len(h),complete=int(g<=h),
                gain_F=len(h-f),loss_F=len(f-h),harm_F=int(bool(f-h)),
                gain_10=len(h-raw),loss_10=len(raw-h),harm_10=int(bool(raw-h)),
                depth=k,calls=len(rows),tokens=p+c,inputs=p,outputs=c,cached=hit,cny=fee,
                ms=sum(r["ms"] for r in rows),invalid=sum(r["state"]!="ok" for r in rows),
                final_fallback=int(bool(rows) and rows[-1]["state"] not in ("ok","signal")))

def aggregate(rows):
    out={}
    for k in rows[0]:
        vals=[r[k] for r in rows]
        if k in ("recall","ndcg","ms","depth"):
            out[k]=round(mean(vals),9)
        elif k=="cny":
            out[k]=round(sum(vals),7)
        else:
            out[k]=sum(vals)
    out["p95_ms"]=round(sorted(r["ms"] for r in rows)[math.ceil(.95*len(rows))-1],2)
    return out

def diag(cases):
    flow={}
    for k in K:
        stay=Counter()
        total=Counter()
        for v in cases:
            r=v["records"][k]
            st=r["state"]
            pool=v["oracle"][k]
            size=len(v["gold"])
            current=len(v["hit"][k])
            total["ideal"]+=pool/size
            total["room"]+=(pool-current)/size
            total["pool_empty"]+=int(not pool)
            total["within_pool"]+=pool
            total["size"]+=len(v["candidates"][k])
            total["invalid"]+=int(st!="ok")
            if st not in ("ok","signal"):
                total["invalid_room"]+=(pool-current)/size
                total["invalid_miss"]+=pool-current
            if v["depth"]["Agent"]<k:
                continue
            stay["reached"]+=1
            stay[r["flag"]]+=1
            if k==50:
                stay["stopped"]+=1
                continue
            next_k=K[K.index(k)+1]
            future=len(v["hit"][next_k])
            possible=max(len(v["hit"][j]) for j in K if j>k)
            stopped=v["depth"]["Agent"]==k
            if stopped:
                assert r["flag"]=="FULL"
                stay["stopped"]+=1
                stay["miss_next"]+=int(future>current)
                stay["miss_later"]+=int(possible>current)
            else:
                assert r["flag"]!="FULL"
                stay["expanded"]+=1
                change="gain" if future>current else "loss" if future<current else "flat"
                stay[change]+=1
                stay["by_"+r["flag"]+"_"+change]+=1
        for tag in ("ideal","room","invalid_room","size"):
            total[tag]=round(total[tag]/len(cases),9)
        flow[k]=dict(pool=dict(total),policy=dict(stay))
    return flow

def main():
    cases=load()
    rows={m:[stats(v,m) for v in cases] for m in POLICIES}
    report={m:aggregate(obs) for m,obs in rows.items()}
    # The hindsight winner isn't an executable policy; do not report a fictitious price.
    for k in ("calls","tokens","inputs","outputs","cached","cny","ms","p95_ms","invalid","final_fallback"):
        report["BestObserved"].pop(k)
    route=json.loads((P/"routing.json").read_bytes())
    assert report["Agent"]["tokens"]==route["agent_tokens"]
    assert report["Random"]["tokens"]==route["matched_tokens"]
    assert report["F"]["hits"]==894 and report["F"]["complete"]==473
    slices={}
    for group in ("pilot100","rest1135","single","multi"):
        sel=[j for j,v in enumerate(cases) if group==v["batch"] or group==("single" if len(v["gold"])==1 else "multi")]
        slices[group]=dict(n=len(sel),results={m:round(mean(obs[j]["recall"] for j in sel),9) for m,obs in rows.items()})
    qlog=io.StringIO()
    writer=csv.writer(qlog,lineterminator="\n")
    writer.writerow(["qid","n_labels","agent_k","rule_k","random_k","agent_calls","agent_tokens",
                     *[f"signal{k}" for k in K],*[f"hits{k}" for k in K],"hits_agent","hits_random","hits_rule","hits_f","hit_delta10"])
    for j,v in enumerate(cases):
        a=rows["Agent"][j]
        writer.writerow([v["i"],len(v["gold"]),a["depth"],rows["Rule"][j]["depth"],rows["Random"][j]["depth"],
                         a["calls"],a["tokens"],*[v["records"][k]["flag"] for k in K],*[len(v["hit"][k]) for k in K],
                         a["hits"],rows["Random"][j]["hits"],rows["Rule"][j]["hits"],rows["F"][j]["hits"],
                         a["hits"]-len(v["hit"][10])])
    seal(P/"per_query.csv",qlog.getvalue().encode())
    diagnostic=diag(cases)
    for m,d in report.items():
        print(m,*(d[k] for k in ("recall","ndcg","hits","complete","gain_10","loss_10","depth")),d.get("calls"),d.get("tokens"),d.get("cny"))
    print("flows",diagnostic)
    seal(P/"metrics.json",pack(report))
    seal(P/"slices.json",pack(slices))
    seal(P/"diagnostic.json",pack(diagnostic))

if __name__=="__main__":
    main()
