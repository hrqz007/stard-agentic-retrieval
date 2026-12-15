"""Score the two sealed arms on exactly fifteen previously seen issues."""
from verify18 import *
U=B/"stard_fusion_1543_20261214"
D=B/"stard_fulljudge_1543_20261214"

def references():
    assert sha(F/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    assert sha(F/"cases.jsonl")=={n:h for h,n in (s.split() for s in (F/"BASELINE.sha256").read_text().splitlines())}["cases.jsonl"]
    gold={r["qid"]:set(r["doc_ids"]) for r in rows(F/"cases.jsonl") if r["qid"] in IDS}
    assert set(gold)==set(IDS) and all(gold.values())
    assert sha(D/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
    assert sha(U/"FINAL.sha256")==read(D/"input_lock.json")["scope"]["upstream"]
    prev={}
    for name,d,f,m in [("E12P",U,"protected.jsonl","protect_done.json"),("E15",D,"sealed.jsonl","done.json")]:
        assert sha(d/f)==read(d/m)["pred"]
        prev[name]={r["i"]:r["ids"] for r in rows(d/f) if r["i"] in IDS}
        assert set(prev[name])==set(IDS) and all(len(set(z))==len(z)==10 for z in prev[name].values())
    return gold,prev


def positions(ranking,g):
    return [p for p,d in enumerate(ranking,1) if d in g]
def brief(v,g):
    first=set(v["mapping"][:v["initial"]])
    all_ids=set(v["mapping"])
    picked=set(v["ranking"])
    initial=g&first
    found=all_ids&g
    additional=found-first
    checks=v["checks"] or []
    post=v["rechecked"] or []
    def summarize(a):
        return "".join({"direct":"D","weak":"W","missing":"M","external":"X"}[z[0]] for z in a)
    cited=[r for r in checks+(post if v["extra"] else []) if r[1]]
    seed=set(v["initial_rrf"])
    return dict(changes=len(picked-seed),gains=len((picked-seed)&g),losses=len((seed-picked)&g),
        failures=[x["error"] for x in v["log"] if x["error"]],state=v["status"],initial=v["initial"],docs=len(all_ids),extra=len(v["extra"]),
        eligible=len(initial),found=len(found),added=len(additional),used=len(additional&picked),
        lost=len(found-picked),top=len(picked),quotes=len(cited),before=summarize(checks),after=summarize(post),
        attempts=len(v["log"]),corrections=sum(bool(z["error"]) for z in v["log"]))

def evidence(v,p,g,db):
    def fmt(group):
        return [[state,v["mapping"][int(r.split(":")[0][1:])-1] if r else None] for state,r,_,_ in (group or [])]
    def field(d):
        if d not in v["mapping"]:
            return "absent"
        return "initial" if v["mapping"].index(d)<v["initial"] else "extra"
    return dict(qid=v["i"],issues=p["issues"] if p else [],ranking=v["ranking"],base=v["initial_rrf"],
        targets=[dict(id=d,title=db.articles[d][0],where=field(d),position=v["ranking"].index(d)+1 if d in v["ranking"] else None) for d in sorted(g)],
        check=fmt(v["checks"]),recheck=fmt(v["rechecked"]),query_issue=[e["issue"]+1 for e in v["extra"]])

def metrics(vs,name):
    def m(k):
        a=[sum(r<=k for r in x["rank"][name]) for x in vs]
        g=[x["num"] for x in vs]
        return dict(macro=fsum(t/n for t,n in zip(a,g))/len(vs),matched=sum(a),
            hit=sum(t>0 for t in a),complete=sum(t==n for t,n in zip(a,g)))
    return {str(k):m(k) for k in (1,5,10)}
def totals(vs,name):
    info=[v[name] for v in vs]
    sums={k:sum(x[k] for x in info) for k in ("changes","gains","losses","eligible","found","added","used","lost","top","quotes","corrections","extra","attempts")}
    sums.update(swaps=dict(Counter(str(x["changes"]) for x in info if x["state"]=="ok")),
        multi=sum(x["changes"]>1 for x in info),submitted=sum(x["state"]=="ok" for x in info),
        triggered=sum(x["extra"]>0 for x in info),new_cases=sum(x["added"]>0 for x in info),
        successful=sum(x["used"]>0 for x in info),expanded=sum(x["docs"]-x["initial"] for x in info),
        flagged=sum(x["before"].count("M")+x["before"].count("W") for x in info),
        unclear=sum(x["after"].count("M")+x["after"].count("W") for x in info),
        codes=dict(Counter("".join(x["before"] for x in info))),
        resolved=sum(c in "WM" and r=="D" for x in info for c,r in zip(x["before"],x["after"])),
        missed_unflagged=sum(x["state"]=="ok" and x["eligible"]<v["num"] and not x["extra"] for v,x in zip(vs,info)),
        init_macro=fsum(x["eligible"]/v["num"] for v,x in zip(vs,info))/len(vs),
        pool_macro=fsum(x["found"]/v["num"] for v,x in zip(vs,info))/len(vs))
    return sums

def compare(vs,a,b):
    res={"gain":[],"loss":[],"tie":[]}
    for v in vs:
        x=len(v["rank"][a])-len(v["rank"][b])
        res["gain" if x>0 else "loss" if x<0 else "tie"].append(v["qid"])
    return res
def export(file,data):
    if not (ROOT/file).exists():
        save(ROOT/file,data)
    assert read(ROOT/file)==data
    return sha(ROOT/file)


def main():
    db,logs,ledger=verify()
    g,prior=references()
    vs=[]
    proof={n:[] for n in ARMS}
    for i in IDS:
        p=read(PREV/f"P_{i}.json")
        h=read(PREV/f"H_{i}.json")
        assert sha(PREV/f"H_{i}.json")==LAST[f"H_{i}.json"]
        r={n:positions(old[i],g[i]) for n,old in prior.items()}
        r["E17H"]=positions(h["ranking"],g[i])
        v=dict(qid=i,num=len(g[i]),rank=r)
        for name in ARMS:
            y=logs[name,i]
            v[name]=brief(y,g[i])
            r[name]=positions(y["ranking"],g[i])
            if name=="H":
                r["H_rrf"]=positions(y["initial_rrf"],g[i])
            else:
                assert y["initial_rrf"]==prior["E12P"][i]
                assert v[name]["used"]==v[name]["gains"]
                assert len(r[name])-len(r["E12P"])==v[name]["gains"]-v[name]["losses"]
            proof[name].append(evidence(y,p["plan"],g[i],db))
        vs.append(v)
    src={str(f.relative_to(B)):sha(f) for f in (ROOT/"sealed.json",ROOT/"score18.py",ROOT/"verify18.py",
        U/"protected.jsonl",D/"sealed.jsonl",F/"cases.jsonl",PREV/"FINAL.sha256")}
    table={key:metrics(vs,key) for key in vs[0]["rank"]}
    count={k:totals(vs,k) for k in ARMS}
    pairs={a+"-"+b:compare(vs,a,b) for a,b in (("P","H"),("P","E12P"),("H","E12P"),("H","E17H"),("H","H_rrf"))}
    for key in ARMS:
        assert count[key]["eligible"]+count[key]["added"]==count[key]["found"]
        assert count[key]["found"]-count[key]["lost"]==table[key]["10"]["matched"]
        src[key+".json"]=export(key+".json",proof[key])
    doc=dict(src=src,ids=IDS,bill=ledger,labels=sum(map(len,g.values())),metrics=table,totals=count,paired=pairs)
    src["cases.json"]=export("cases.json",vs)
    print(now(),export("summary.json",doc),count)
    for k,met in table.items():
        print(k,met["5"]["macro"],met["10"])
    print(pairs)
if __name__=="__main__":
    main()
