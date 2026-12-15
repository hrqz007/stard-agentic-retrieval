"""Second implementation of receipt checks. Does not make API calls."""
from pathlib import Path
from collections import Counter,defaultdict
import gzip,json,hashlib,math
from run import P,U,B,N,CARRY,now,sha,read,rows,save,pack,f
def digest(x):
    return hashlib.sha256(x).hexdigest()
def near(x,y):
    assert abs(x-y)<1e-10,(x,y)
def journal():
    lock=read(P/"input_lock.json")
    done=read(P/"done.json")
    assert sha(P/"input_lock.json")==done["lock"] and sha(P/"sealed.jsonl")==done["pred"]
    assert sha(P/"choices.jsonl")==lock["mapping"]
    assert sha(U/"FINAL.sha256")==lock["scope"]["upstream"]
    assert all(sha(P/n)==h for n,h in lock["scope"]["code"].items())
    assert sha(B/"data/corpus.jsonl")==lock["scope"]["corpus"]
    files=sorted((P/"calls").glob("*.json"))
    assert not list((P/"calls").glob("*.tmp"))
    assert {p.stem for p in files}=={p.stem for p in (P/"calls").glob("*.sent")}
    assert digest(pack({x.name:sha(x) for x in files}))==done["calls"]
    jobs=defaultdict(list)
    spent=held=0.
    for path in files:
        x=read(path)
        assert path.stem==x["slot"]+"_"+str(x["i"])
        jobs[x["i"]].append(x)
        assert x["charge"]>=0
        if "finish" in x:
            spent+=x["charge"]
        else:
            held+=x["charge"]
    assert len(jobs)==1521
    retry=[]
    end={}
    for i,seq in jobs.items():
        assert [r["slot"] for r in seq]==["J-"+str(t) for t in range(1,len(seq)+1)]
        assert len(set(r["payload"] for r in seq))==1
        assert all(f.transport(r) for r in seq[:-1])
        r=seq[-1]
        assert r["status"] in ("ok","ended_length") and r["model"]=="deepseek-flash"
        end[i]=r
        if len(seq)>1:
            retry.append([i,[t["status"] for t in seq]])
    near(done["bill"]["total"],spent+held+CARRY)
    assert done["bill"]["count"]==len(files) and done["bill"]["total"]<lock["upper"]<200
    return end,dict(count=len(files),unique=len(end),transport_retries=retry,unresolved=0,
            states=Counter(t["status"] for t in end.values()),thinking=sum(x["reasoning_signal"] for x in end.values()),
            spent=spent,reserve=held,prior=CARRY,total=spent+held+CARRY)
def audit_inputs(log):
    db={x["id"]:x for x in rows(B/"data/corpus.jsonl")}
    cfg=read(P/"prompt.json")
    assert cfg["thinking"]=={"type":"enabled"} and cfg["reasoning_effort"]=="high"
    assert not {"temperature","tools"}&cfg.keys()
    src=f.initial()
    order=rows(P/"choices.jsonl")
    out=rows(P/"sealed.jsonl")
    count=Counter()
    errors=[]
    for i,(v,r,y) in enumerate(zip(src,order,out,strict=True)):
        assert i==v["i"]==r["i"]==y["i"]
        orig=v["base"]["T"]["ids"]
        diff=set(v["base"]["D"]["ids"])-set(orig)
        elig=diff|{orig[9]}
        ids=r["order"]
        assert set(ids)==elig and len(elig)==len(ids)
        assert orig[9]==ids[r["original"]-1]
        assert bool(diff)==(i in log)
        if diff:
            fixed=[[db[j]["name"],db[j]["content"]] for j in orig[:9]]
            opts=[{"choice":n,"title":db[j]["name"],"text":db[j]["content"]} for n,j in enumerate(ids,1)]
            txt=json.dumps({"question":v["q"],"fixed":fixed,"options":opts},ensure_ascii=False,separators=(",",":"))
            spec=cfg.copy()
            spec["messages"]=[{"role":"system","content":spec.pop("system")},{"role":"user","content":txt}]
            assert digest(pack(spec))==log[i]["payload"]==r["payload"]
            for k in orig[:9]+ids:
                n=len(db[k]["content"])
                count.update(articles=1,characters=n,long=int(n>144))
        choice=y["choice"]
        if choice:
            x=json.loads(log[i]["raw"])
            assert set(x)=={"choice","anchor","quote"} and type(x["choice"])==int and choice==x["choice"]
            assert 1<=choice<=len(ids) and log[i]["status"]=="ok"
            assert x["anchor"] in v["q"] and len("".join(x["anchor"].split()))>=2
            assert x["quote"] in db[ids[choice-1]]["content"] and len("".join(x["quote"].split()))>=6
            assert x["anchor"]==y["cite"]["anchor"] and x["quote"]==y["cite"]["quote"]
            assert y["why"]==("retain" if choice==r["original"] else "swap")
            last=ids[choice-1]
        else:
            last=orig[-1]
            if diff:
                assert y["why"] not in ("swap","retain","no_choice")
                errors.append([i,y["why"]])
            else:
                assert y["why"]=="no_choice"
        assert y["ids"]==orig[:9]+[last]
        changed=any(v["base"][s]["strict"]!=v["base"][s]["ids"] for s in "TD")
        assert y["strict"]==(v["base"]["T"]["strict"] if changed else y["ids"])
    assert count=={"articles":21109,"characters":2694288,"long":6477}
    return count,errors

def audits():
    journal_result,net=journal()
    checked,errors=audit_inputs(journal_result)
    F=B/"stard_failure_1543_20261214"
    assert sha(F/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    assert sha(F/"cases.jsonl")=={n:h for h,n in (x.split() for x in (F/"BASELINE.sha256").read_text().splitlines())}["cases.jsonl"]
    gold={x["qid"]:set(x["doc_ids"]) for x in rows(F/"cases.jsonl")}
    assert set(gold)==set(range(N)) and sum(map(len,gold.values()))==2717
    ev=read(P/"evaluation.json")
    assert ev["source"]==sha(P/"done.json") and ev["score"]==sha(P/"evaluate15.py")
    assert all(sha(P/(n+".json"))==h for n,h in ev["artifacts"].items())
    table=read(P/"metrics.json")
    pts=read(P/"pairs.json")
    sums=defaultdict(Counter)
    paired=defaultdict(Counter)
    zipped=[]
    discrepancy=Counter()
    files=[U/"lists.jsonl",U/"protected.jsonl",U/"actions.jsonl",P/"choices.jsonl",P/"sealed.jsonl"]
    data=[rows(p) for p in files]
    assert all(len(v)==N for v in data)
    for i,(ls,h,a,opts,j) in enumerate(zip(*data)):
        assert i==ls["i"]==h["i"]==a["i"]==opts["i"]==j["i"]
        y=gold[i]
        for mode in ("ids","strict"):
            rank=dict(ls[mode],H=h[mode],A=a[mode],J=j[mode])
            pos={s:[k for k,d in enumerate(rank[s],1) if d in y] for s in "DTRLHAJ"}
            for s,levels in table[mode].items():
                for cut in levels:
                    at=[k for k in pos[s] if k<=int(cut)]
                    dcg=lambda ns:sum(1/math.log2(o+1) for o in ns)
                    sums[mode,s,cut].update(n=1,hit=int(bool(at)),full=int(len(at)==len(y)),links=len(at),
                        recall=len(at)/len(y),ndcg=dcg(at)/dcg(range(1,1+min(len(y),int(cut)))),mrr=1/at[0] if at else 0)
            for s in "ALTHR":
                for k in (5,10):
                    w=paired[mode+"_"+s+str(k)]
                    new=y.intersection(rank["J"][:k])
                    old=y.intersection(rank[s][:k])
                    dt=len(new)-len(old)
                    w["win" if dt>0 else "loss" if dt<0 else "tie"]+=1
                    w.update(delta=dt/len(y),rescue=int(bool(new) and not old),lost=int(not new and bool(old)),
                        fullup=int(new==y!=old),fulldown=int(new!=y==old),plus=len(new-old),minus=len(old-new))
            if mode=="ids":
                t,x,l,r=[y.intersection(rank[s]) for s in "TDAJ"]
                z=set(rank["A"])==set(rank["J"])
                why=j["why"]
                if j["choice"]:
                    discrepancy["valid"]+=1
                    discrepancy["same_14"]+=z
                zipped.append([i,len(y),len(opts["order"])-1,a["reason"],why,opts["original"],j["choice"],
                              int(z),len(x-t),len(r-t),len(t-r),len(r-l),len(l-r),*[pos[s] for s in "DTRLHAJ"]])
    for (mode,s,k),v in sums.items():
        tgt=table[mode][s][k]
        assert v.keys()==tgt.keys()
        for key,b in tgt.items():
            near(b,v[key]/N if key in ("recall","ndcg","mrr") else v[key])
    for name,v in paired.items():
        near(v.pop("delta")/N,pts[name]["delta"])
        assert v==Counter(pts[name]["pairs"])
    assert set(pts)==set(paired)
    dest=P/"review.json.gz"
    with dest.open("xb") as out:
        out.write(gzip.compress(pack(zipped),mtime=0))
    dest.chmod(0o400)
    result=dict(at=now(),n=N,m=2717,network=net,failures=errors,inputs=checked,
        main=sha(P/"evaluation.json"),code=sha(P/"audit15.py"),cells=len(sums),contrasts=len(paired),
        valid=discrepancy,export=sha(dest),size=dest.stat().st_size)
    save("audit.json",result)
    print(result)
if __name__=="__main__":
    audits()
