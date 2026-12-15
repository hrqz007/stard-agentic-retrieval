"""Independent replay of tool outputs, protected sets, eligibility and all rankings."""
from pathlib import Path
from collections import defaultdict,Counter
import hashlib
import random
import json
import csv
import math
import re
p=Path(__file__).resolve().parent
base=p.parent
v4=base/"depth_agent_20261213"
v6=base/"complement_ei_20261213"
def obj(path):
    return json.loads(path.read_bytes())
def lines(path):
    return list(map(json.loads,path.open()))
def score(src,k):
    a,b=([d for d,_ in src[name][:100]] for name in ("q","r"))
    rr=Counter()
    for side in (a,b):
        for r,d in enumerate(side,1):
            rr[d]+=1/(60+r)
    f=sorted(rr,key=lambda d:(-rr[d],d))[:10]
    S=set(a[:k]+b[:k]+f)
    U=set(a[:50]+b[:50]+f)
    core=set(f)|(set(a[:k])&set(b[:k]))
    quota=core.copy()
    slots=len(S)-len(f)
    limit=min(slots//2,math.ceil(slots/8))
    options=[]
    for idx,(branch,other) in enumerate([(a,b),(b,a)]):
        lane=[d for d in branch[:50] if d not in other[:50]]
        hits=len(set(lane)&core)
        for d in lane:
            if d not in core and hits<limit:
                options.append((hits,branch.index(d),idx,d))
                hits+=1
    for _,_,_,d in sorted(options)[:len(S)-len(core)]:
        quota.add(d)
    return f,U,S,core,quota

def verify():
    labels=defaultdict(set)
    for row in (base/"data/qrels.train.tsv").read_text().splitlines():
        i,_,d,y=map(int,row.split())
        assert y==1
        labels[i].add(d)
    source={r["id"]:r for part in ("pilot100","rest1135") for r in lines(base/"runs"/part/"initial.jsonl")}
    lens={d["id"]:len(re.sub(r"\s+"," ",d["content"].replace("\\n","\n")).strip()) for d in lines(base/"data/corpus.jsonl")}
    inputs=lines(p/"situations.jsonl")
    routes=lines(p/"routes.jsonl")
    traces=lines(p/"traces.jsonl")
    scores=obj(p/"metrics.json")
    sums=defaultdict(Counter)
    counters=Counter()
    evidence=[]
    calls_seen=set()
    spread=defaultdict(set)
    acted=set()
    rng=random.Random(20261213)
    for z,r,log in zip(inputs,routes,traces,strict=True):
        i=r["i"]
        assert i==z["i"]==log["i"] and i not in acted
        acted.add(i)
        F,U,S,core,quota=score(source[i],r["k"])
        assert core==set(z["mandatory"]) and quota==set(z["locked"])
        assert len(S)==z["n"] and set(z["Joint"])>=quota
        g=labels[i]
        menus=r["links"]
        pool={m:set(v["ds"]) for m,v in menus.items()}
        assert pool["Joint"]==set(z["Joint"]) and pool["Shared"]>=core and pool["Base"]==S
        assert pool["Large"]==U
        assert all(len(s)==len(S) and set(F)<=s<=U for name,s in pool.items() if name!="Large")
        other=(S|pool["Dual"])-pool["Joint"]
        free=pool["Joint"]-quota
        trigger=bool(other and free)
        assert trigger==z["active"]==bool(log["calls"])
        assert set(z["alias"][a] for a in z["incoming"])<=other
        assert set(z["alias"][a] for a in z["outgoing"])<=free
        assert len(z["incoming"])==min(3,len(other)) and len(z["outgoing"])==min(3,len(free))
        assert len(log["trace"])==log["calls"]<=2
        if log["calls"]==2:
            assert log["trace"][0]["action"]=="read_more"
        planner=0
        extra=False
        statements=[]
        for j,event in enumerate(log["trace"]):
            rec=obj(p/"agent_calls"/f"q{i}_{j}.json")
            assert rec["status"]=="ok" and rec["i"]==i and rec["finish"]=="tool_calls"
            planner+=rec["usage"]["prompt_tokens"]+rec["usage"]["completion_tokens"]
            tool,=rec["message"]["tool_calls"]
            name=tool["function"]["name"]
            params=json.loads(tool["function"]["arguments"])
            if name=="read_more":
                assert j==0 and log["calls"]==2
                ids=params["ids"]
                assert 1<=len(ids)==len(set(ids))<=2 and set(ids)<=set(z["alias"])
                sizes=[lens[z["alias"][a]] for a in ids]
                extra=any(sz>144 for sz in sizes)
                counters["read_calls"]+=1
                counters["read_items"]+=len(ids)
                counters["longer_items"]+=sum(sz>144 for sz in sizes)
                counters["longer_reads"]+=extra
                statements.append(dict(name=name,ids=ids,characters=sizes))
            elif name=="exchange":
                valid=(params.get("add") in z["incoming"] and params.get("remove") in z["outgoing"])
                if not valid:
                    assert log["end"]==event["action"]=="fallback"
                    counters["blocked"]+=1
                    statements.append(dict(name="blocked",args=params,allowed_add=z["incoming"],allowed_remove=z["outgoing"]))
                    continue
                assert valid and log["end"]==name
                statements.append(dict(name=name,args=params,add_doc=z["alias"][params["add"]],remove_doc=z["alias"][params["remove"]]))
            else:
                assert name=="keep" and log["end"]=="keep" and not params
            assert event["action"]==name and event["args"]==params
        counters["planner_calls"]+=log["calls"]
        if log["end"]=="exchange":
            counters["expansion_then_swap"]+=extra
            event=statements[-1]
            assert pool["Agent"]==((pool["Joint"]-{event["remove_doc"]})|{event["add_doc"]})
            al,dl=rng.choice([(a,b) for a in z["incoming"] for b in z["outgoing"]])
            assert pool["Matched"]==(pool["Joint"]-{z["alias"][dl]})|{z["alias"][al]}
        else:
            assert pool["Agent"]==pool["Joint"]==pool["Matched"]
        assert quota<=pool["Agent"] and quota<=pool["Matched"]
        rank=sorted(U,key=lambda d:hashlib.sha256(f"depth:20261213:{i}:{d}".encode()).digest())
        hit={}
        for name,entry in menus.items():
            s=entry["src"]
            h=entry["h"]
            ds=[t for t in rank if t in pool[name]]
            assert ds==entry["ds"]
            if s=="new":
                packet=p/"rerank_calls"/f"{h}.json"
                calls_seen.add(h)
            elif s=="six":
                packet=v6/"receipts"/f"{h}.json"
            else:
                packet=v4/"receipts"/f"k{s}_{i}.json"
            rr=obj(packet)
            assert rr["i"]==i and rr["payload"]==h
            candidates=[]
            if rr["status"]=="ok":
                try:
                    seq=json.loads(rr["raw"])["top"]
                    if len(seq)==min(10,len(ds)) and all(type(t)==int for t in seq):
                        candidates=[ds[t-101] for t in seq if 101<=t<=100+len(ds)]
                except (ValueError,KeyError,TypeError):
                    pass
            ordered=[]
            for doc in candidates+F:
                if doc not in ordered and len(ordered)<10:
                    ordered.append(doc)
            hit[name]=set(ordered)&g
            a=sums[name]
            a["hits"]+=len(hit[name])
            a["exact"]+=int(g==hit[name])
            a["recall"]+=len(hit[name])/len(g)
            a["ndcg"]+=sum(1/math.log2(2+ordered.index(d)) for d in hit[name])/sum(1/math.log2(2+j) for j in range(min(10,len(g))))
            a["tokens"]+=sum(rr.get("usage",{}).get(q,0) for q in ("prompt_tokens","completion_tokens"))
            if name in ("Agent","Matched"):
                a["tokens"]+=planner
        for name,hits in hit.items():
            sums[name]["drop_zero"]+=int(bool(hit["Large"]) and not hits)
        if hit["Agent"]!=hit["Joint"] or log["end"]=="fallback":
            evidence.append(dict(qid=i,slots=len(S),locked=len(quota),tools=statements,
                     hits={n:sorted(hit[n]) for n in ("Joint","Agent","Matched")},labels=len(g),extra=extra,tokens=planner))
        spread[r["group"]].add(r["fold"])
    assert len(spread)==1230 and all(len(s)==1 for s in spread.values())
    assert len(acted)==len(labels)==1235 and len(calls_seen)==519
    for m,metrics in sums.items():
        for label,v in metrics.items():
            if label in ("recall","ndcg"):
                v/=len(acted)
            assert abs(scores[m][label]-v)<1e-8,(m,label,v,scores[m][label])
    result=dict(checks=counters,stories=evidence,n=len(acted),groups=len(spread),methods=len(scores),
                menus=len(acted)*len(scores),new_ranks=len(calls_seen))
    buf=(json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()
    file=p/"audit.json"
    if file.exists():
        assert file.read_bytes()==buf
    else:
        file.write_bytes(buf)
    print(result)
if __name__=="__main__":
    verify()
