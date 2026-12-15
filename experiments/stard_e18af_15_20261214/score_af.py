"""Score sealed rankings only, including the four previously frozen comparators."""
from verify_af import *
from statistics import median
NAMES=("E12P","R","H","P","A","F")
POOL=("H","P","A","F")

def positions(ids,ref):
    return [j for j,d in enumerate(ids,1) if d in ref]
def delta(a,b,ref,k):
    x,y=set(a[:k])&ref,set(b[:k])&ref
    return [sorted(y-x),sorted(x-y)]
def metrics(data,method):
    m={}
    for k in (1,3,5,10):
        n=[sum(j<=k for j in x["pos"][method]) for x in data]
        m[str(k)]=dict(matched=sum(n),hits=sum(c>0 for c in n),
            complete=sum(c==x["num"] for c,x in zip(n,data)),
            macro=fsum(c/x["num"] for c,x in zip(n,data))/len(data))
    m["mrr10"]=fsum(1/x["pos"][method][0] if x["pos"][method] else 0 for x in data)/len(data)
    return m
def compare(data,a,b,k):
    out=dict(gain=[],loss=[],tie=[])
    for v in data:
        l,r=[sum(j<=k for j in v["pos"][t]) for t in (a,b)]
        out["gain" if l>r else "loss" if l<r else "tie"].append(v["qid"])
    return out
def export(name,d):
    p=ROOT/name
    if not p.exists():
        save(p,d)
    assert read(p)==d
    return sha(p)


def history():
    h={}
    for folder,lock,methods in [(E18,E18HASH,("H","P")),(PREV,LAST,("R",)),(e.PREV,e.LAST,("A",))]:
        assert sha(folder/"sealed.json")==lock["sealed.json"]
        entries=read(folder/"sealed.json")["outcomes"]
        for arm in methods:
            for i in IDS:
                name=f"{arm}_{i}.json"
                assert sha(folder/name)==entries[name]==lock[name]
                h[("oldA" if arm=="A" else arm),i]=read(folder/name)
    return h

def coverage(y,g):
    first=set(y["mapping"][:y["initial"]])
    all_ids=set(y["mapping"])
    hit=set(y["ranking"])&g
    assert hit<=all_ids
    new=g&(all_ids-first)
    return [len(first),len(all_ids),len(g&first),len(g&all_ids),len(new),len(new&hit),len((all_ids&g)-hit)]

def aggregate(data,k):
    a=[r["pool"][k] for r in data]
    n=[r["num"] for r in data]
    return dict(docs=sum(t[1] for t in a),median=median(t[1] for t in a),initial=sum(t[2] for t in a),
        pool=sum(t[3] for t in a),new=sum(t[4] for t in a),used=sum(t[5] for t in a),missed=sum(t[6] for t in a),
        initial_macro=fsum(t[2]/g for t,g in zip(a,n))/len(a),pool_macro=fsum(t[3]/g for t,g in zip(a,n))/len(a))
def flow(y):
    if y["arm"]=="A":
        return dict(state=y["status"],paths=len(y["extra"]),audits=int(bool(y["checks"]))+
                  int(bool(y["extra"] and y["rechecked"])),queries=2+len(y["extra"]))
    seq=[[s["tool"],s.get("depth",0),s.get("new",0)] for s in y["history"]]
    return dict(state=y["status"],stop=y["stop"],sequence=seq,audits=len(y["audits"]),queries=y["search_count"])

def main():
    db,fresh,bill=verify()
    old=history()
    assert sha(e.U/"protected.jsonl")==e.UPSTREAM["protected.jsonl"]
    seeds={v["i"]:v["ids"] for v in rows(e.U/"protected.jsonl") if v["i"] in IDS}
    ref=e.F/"cases.jsonl"
    assert sha(ref)==base.RANK["cases.jsonl"]
    gold={v["qid"]:set(v["doc_ids"]) for v in rows(ref) if v["qid"] in IDS}
    assert len(gold)==15 and sum(map(len,gold.values()))==28
    detail=[]
    orders=[]
    flows=[]
    traces={}
    for i in IDS:
        g=gold[i]
        y={k:(fresh if k in ARMS else old)[k,i] for k in POOL}
        assert y["P"]["initial_rrf"]==seeds[i]==old["R",i]["seed"]
        ranks={k:y[k]["ranking"] for k in POOL}
        ranks.update(E12P=seeds[i],R=old["R",i]["ranking"],oldA=old["oldA",i]["ranking"])
        assert all(len(r)==len(set(r))<=10 for r in ranks.values())
        orders.append(dict(qid=i,labels=sorted(g),**ranks))
        record=dict(qid=i,num=len(g),pos={k:positions(v,g) for k,v in ranks.items()},
            pool={k:coverage(y[k],g) for k in POOL})
        detail.append(record)
        flows.append(dict(qid=i,A=flow(y["A"]),F=flow(y["F"])))
        for k in ARMS:
            v=y[k]
            groups=v["audits"] if k=="F" else [v["checks"]]+([v["rechecked"]] if v["extra"] else [])
            spans=sum(bool(row[1]) for a in groups for row in a or [])
            traces.setdefault(k,[]).append([v["status"],len(v["log"]),sum(bool(x["error"]) for x in v["log"]),spans])
    metrics_all={k:metrics(detail,k) for k in (*NAMES,"oldA")}
    pool={k:aggregate(detail,k) for k in POOL}
    for k in POOL:
        assert pool[k]["pool"]-pool[k]["missed"]==metrics_all[k]["10"]["matched"]
    pairs={f"{a}-{b}@{k}":compare(detail,a,b,k) for a,b in
            (("A","H"),("F","H"),("F","A"),("F","P"),("P","R"),("P","E12P"),("A","oldA"),("A","P"),("F","E12P")) for k in (5,10)}
    run={k:dict(states=Counter(r[0] for r in traces[k]),calls=sum(r[1] for r in traces[k]),
                rejected=sum(r[2] for r in traces[k]),anchors=sum(r[3] for r in traces[k]),
                searches=sum(r[k]["queries"] for r in flows),audits=sum(r[k]["audits"] for r in flows)) for k in ARMS}
    assert sum(x["calls"] for x in run.values())==sum(bill["states"].get(k,0) for k in ("ok","ended_length"))
    tools=Counter(step[0] for row in flows for step in row["F"]["sequence"])
    result=dict(cases=export("cases.json",detail),orders=export("orders.json",orders),flows=export("flows.json",flows),
        prior=[PIN,sha(E18/"FINAL.sha256"),sha(e.PREV/"FINAL.sha256")],score=sha(ROOT/"score_af.py"),verify=sha(ROOT/"verify_af.py"),
        sealed=sha(ROOT/"sealed.json"),reference=sha(ref),billing=bill,metrics=metrics_all,pool=pool,pairs=pairs,
        tools=tools,stops=Counter(t["F"]["stop"] for t in flows),run=run)
    print(now(),export("summary.json",result),tools,result["stops"],run)
    for k,v in metrics_all.items():
        print(k,v["1"]["hits"],v["5"]["macro"],v["10"],"mrr",v["mrr10"])
    print(pool,pairs["F-A@10"])
if __name__=="__main__":
    main()
