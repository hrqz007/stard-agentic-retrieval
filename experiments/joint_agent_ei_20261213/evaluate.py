"""Locked episode scoring with explicit action costs and matched intervention control."""
import csv
import io
import hashlib
from collections import Counter,defaultdict
from math import log2,ceil
from statistics import mean
from joint import (P,B,D,V,S,K,dataset,old,prior,payload,pack,seal,sha,digest,checked,previous,
                   json,METHODS,OLDMETHODS)
from agent import situations,decide,cost
from commit_actions import verify_archive,make_matched
import random
checked(S/"measure.py","12d56c83fdd1afa0410a7d5ab54cb6b2f7c5a7af760e511f87fe4adfa9b9610f")
import sys
sys.path.insert(0,str(S))
from measure import decode,summary,delta,totals
assert sys.modules["measure"].__file__==str(S/"measure.py")
RECEIPTS="913d0fd89677c2c29ff44926989d3d9a5cacaba95e646d06191f99e516c7bd92"

def lock():
    done=json.loads(checked(P/"received.json",RECEIPTS))
    assert done["code"]==digest(P/"rerank.py")
    meta=json.loads(checked(P/"frozen.json",done["freeze"]))
    for n,h in meta["files"].items():
        assert digest(P/n)==h
    jobs=list(map(json.loads,(P/"jobs.jsonl").open()))
    path=P/"rerank_calls"
    raw=[(path/(j["hash"]+".json")).read_bytes() for j in jobs]
    assert sha(b"".join(raw))==done["hash"] and len(raw)==done["n"]==meta["jobs"]
    assert len(list(path.glob("*.sent")))==len(list(path.glob("*.json")))==len(raw)
    return meta,{j["hash"]:json.loads(buf) for j,buf in zip(jobs,raw)}

def evaluate():
    meta,new=lock()
    cases=dataset()
    verify_archive(cases)
    db=old.corpus()
    gold=defaultdict(set)
    qrels=checked(B/"data/qrels.train.tsv","f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9")
    for text in qrels.splitlines():
        i,_,d,score=map(int,text.split())
        assert score==1
        gold[i].add(d)
    assert sum(map(len,gold.values()))==2205 and len(gold)==1235
    routes=list(map(json.loads,(P/"routes.jsonl").open()))
    traces=list(map(json.loads,(P/"traces.jsonl").open()))
    rng=random.Random(meta["seed"])
    tool_calls=[]
    results=[]
    validations=Counter()
    for z,x,v,log in zip(situations(),routes,cases,traces,strict=True):
        i=x["i"]
        assert i==v["i"]==z["i"]==log["i"]
        action,calls=decide(z,v,db)
        assert log==dict(i=i,end=action["end"],trace=action["trace"],calls=len(calls))
        tool_calls.extend(calls)
        g=gold[i]
        f=v["x"]["F"]
        maps=x["links"]
        assert maps["Agent"]["ds"]==action["docs"]
        assert maps["Matched"]["ds"]==make_matched(z,action,v["candidates"][50],rng)
        assert maps["Joint"]["ds"]==z["Joint"] and maps["Shared"]["ds"]==z["Shared"]
        row=dict(i=i,group=z["group"],k=z["k"],fold=z["fold"],labels=g,items={},
                 left=set(v["a"]),right=set(v["b"]),action=action["end"],read=len(calls)==2,
                 trace=log["trace"],active=z["active"],capacity=z["n"],locked=len(z["locked"]),
                 alias=z["alias"],unmet=z["unmet"],call_n=len(calls))
        if calls and action["end"]=="fallback":
            validations[str(calls[-1]["status"])+"/"+str(calls[-1].get("finish",""))]+=1
        for m in METHODS:
            r=maps[m]
            h,src,menu=r["h"],r["src"],r["ds"]
            if src=="new":
                reply=new[h]
            elif src=="six":
                reply=json.loads((S/"receipts"/(h+".json")).read_bytes())
            else:
                reply=json.loads(prior(int(src),i).read_bytes())
            assert reply["i"]==i and reply["payload"]==h==sha(payload(i,v["q"],menu,db))
            ok=reply["status"]=="ok"
            source=reply.get("raw","") if ok else ""
            docs=decode(source,menu,f)
            assert len(docs)==min(len(menu),10)==len(set(docs)) and set(docs)<=set(menu)
            try:
                ids=json.loads(source)["top"]
                valid=(isinstance(ids,list) and len(set(ids))==len(ids)==min(10,len(menu)) and
                       all(type(j)==int and 101<=j<=100+len(menu) for j in ids))
            except (ValueError,KeyError,TypeError):
                valid=False
            hits=g.intersection(docs)
            pool=g.intersection(menu)
            p,c,hits_cache,fee=cost(reply)
            consulted=calls if m in ("Agent","Matched") else []
            tp,tc,thdec,tf=(sum(cost(u)[j] for u in consulted) for j in range(4))
            idcg=sum(1/log2(2+j) for j in range(min(len(g),10)))
            dcg=sum(1/log2(2+j) for j,d in enumerate(docs) if d in g)
            row["items"][m]=dict(menu=set(menu),pool=pool,hits=hits,chosen=docs,
                    recall=len(hits)/len(g),ndcg=dcg/idcg,ceiling=min(len(pool),10)/len(g),
                    exact=int(hits==g),some=int(bool(hits)),first=int(docs[0] in g),empty=int(not pool),
                    invalid=int(not valid),fallback=int(not ok),tokens=p+c+tp+tc,inputs=p+tp,outputs=c+tc,cached=hits_cache+thdec,
                    fee=fee+tf,ms=reply["ms"]+sum(t["ms"] for t in consulted),strict=len(g.intersection(docs if valid else f))/len(g),
                    rerank=p+c,decision=tp+tc,calls=1+len(consulted))
        results.append(row)
    assert sha(b"".join(pack(r) for r in tool_calls))==meta["action_receipts"]
    assert len(tool_calls)==len(list((P/"agent_calls").glob("*.json")))==len(list((P/"agent_calls").glob("*.sent")))
    return results,dict(agent=totals(tool_calls),rerank=totals(new.values()),all=totals(tool_calls+list(new.values())),fallback=validations)

PAIRS=(("Joint","Dual"),("Joint","RRF"),("Joint","Shared"),("Shared","Text"),("Joint","Base"),
       ("Agent","Joint"),("Agent","Matched"),("Agent","Dual"),("Joint","Large"),("Agent","Large"))
def main():
    rows,usage=evaluate()
    output={m:summary(rows,m) for m in METHODS}
    baseline=json.loads(checked(S/"metrics.json","b127b9330513921370b43b7ab69bfb9351e5a7c34cb34be846ac968e96e7b8e2"))
    for m in OLDMETHODS:
        assert baseline[m]==output[m],m
    for m in METHODS:
        vals=output[m]
        for tag in ("rerank","decision","calls"):
            vals[tag]=sum(v["items"][m][tag] for v in rows)
        assert vals["tokens"]==vals["rerank"]+vals["decision"]
        vals["saving"]=1-vals["tokens"]/output["Large"]["tokens"]
        print(m,vals["recall"],vals["hits"],vals["drop_zero"],vals["tokens"],round(vals["saving"],5))
    pairs={a+"_"+b:delta(rows,a,b) for a,b in PAIRS}
    sub={}
    for name in ("shallow","active","exchange","read","single","multi","unmet","locked","unlocked"):
        sel=[r for r in rows if name in (
            "shallow" if r["k"]<50 else "", "active" if r["active"] else "",
            "exchange" if r["action"]=="exchange" else "", "read" if r["read"] else "",
            "single" if len(r["labels"])==1 else "multi", "unmet" if r["unmet"] else "",
            "locked" if r["locked"]==r["capacity"] else "unlocked")]
        if not sel:
            continue
        sub[name]=dict(n=len(sel),scores={m:mean(r["items"][m]["recall"] for r in sel)
                              for m in ("Base","Dual","Shared","Joint","Agent","Matched","Large")})
    changes=Counter()
    readout=Counter()
    table=io.StringIO()
    w=csv.writer(table,lineterminator="\n")
    w.writerow(["qid","fold","k","slots","locked","read","action","in_doc","out_doc","gold_n","joint_hits","agent_hits","matched_hits","agent_tokens"])
    for z in sorted(rows,key=lambda z:z["i"]):
        r=z["items"]
        b,d=r["Base"]["hits"],r["Dual"]["hits"]
        for m in ("Shared","Joint","Agent"):
            h=r[m]["hits"]
            for tag,relation in (("recovered",b-d),("preserved",d-b)):
                changes[m+"_"+tag]+=len(h&relation)
            changes[m+"_novel"]+=len(h-(b|d))
            changes[m+"_common_loss"]+=len((b&d)-h)
        if z["active"]:
            readout[("read_" if z["read"] else "direct_")+z["action"]]+=1
            args=z["trace"][-1]["args"]
            ids=[z["alias"].get(args.get(n),"") for n in ("add","remove")]
            w.writerow([z["i"],z["fold"],z["k"],z["capacity"],z["locked"],int(z["read"]),z["action"],*ids,
                        len(z["labels"]),*[len(r[m]["hits"]) for m in ("Joint","Agent","Matched")],r["Agent"]["decision"]])
    for m in ("Shared","Joint","Agent"):
        assert output[m]["hits"]==output["Base"]["hits"]-18+changes[m+"_recovered"]+changes[m+"_preserved"]+changes[m+"_novel"]-changes[m+"_common_loss"]
    print(pairs["Joint_Dual"],pairs["Agent_Joint"],dict(changes),dict(readout),usage)
    seal(P/"actions.csv",table.getvalue().encode())
    seal(P/"metrics.json",pack(output))
    seal(P/"effects.json",pack(pairs))
    seal(P/"groups.json",pack(sub))
    seal(P/"usage.json",pack(dict(usage=usage,history=changes,flows=readout)))
if __name__=="__main__":
    main()
