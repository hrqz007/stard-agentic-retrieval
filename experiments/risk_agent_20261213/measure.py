"""Phase 3 only: score frozen policies against training annotations."""
from collections import Counter,defaultdict
from statistics import mean
from math import log2
import csv
import io
import json
from evidence import P,BASE,sha,pack,seal,checked

def load():
    meta=json.loads(checked(P/"frozen.json","e073f705a44bd6998c673c59962ddff0d0d48454d86090440f7f6efb8fd27067"))
    for f,h in meta.items():
        if f=="receipts":
            assert sha(b"".join(p.read_bytes() for p in sorted((P/"receipts").glob("*.json"))))==h
        else:
            checked(P/f,h)
    rel=checked(BASE/"data/qrels.train.tsv","f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9")
    g=defaultdict(set)
    for ln in rel.splitlines():
        i,_,d,y=map(int,ln.split())
        assert y==1 and d not in g[i]
        g[i].add(d)
    rows=list(map(json.loads,(P/"decisions.jsonl").open()))
    assert len(rows)==len({v["i"] for v in rows})==len(g)==1235
    assert {v["i"] for v in rows}==g.keys() and sum(map(len,g.values()))==2205
    for v in rows:
        v["g"]=g[v["i"]]
    return rows

def observation(v,k):
    x,g=v["policy"],v["g"]
    a=x[k]
    f=set(x["F"])
    t=set(a)
    plus=(t-f)&g
    minus=(f-t)&g
    dcg=sum(1/log2(j+2) for j,d in enumerate(a) if d in g)
    norm=sum(1/log2(j+2) for j in range(min(len(g),10)))
    return dict(recall=len(t&g)/len(g),ndcg=dcg/norm,complete=int(t>=g),hits=len(t&g),
                harm=int(bool(minus)),changed=int(t!=f),moved=len(t-f),plus=len(plus),minus=len(minus),
                grow=int(len(plus)>len(minus)),fall=int(len(plus)<len(minus)),
                both=int(bool(plus) and bool(minus)),recoverO=len(plus&set(x["O"])),recoverR=len(plus&set(x["R"])))

def measure(rows,ms):
    table={}
    for m in ms:
        obs=[observation(v,m) for v in rows]
        table[m]={k:(round(mean(o[k] for o in obs),9) if k in ("recall","ndcg") else sum(o[k] for o in obs)) for k in obs[0]}
    return table

def diagnose(rows):
    tally=defaultdict(Counter)
    totals=Counter()
    log=[]
    for v in rows:
        g,x=v["g"],v["policy"]
        i=v["i"]
        f=set(x["F"])
        lost=g&(set(x["O"]+x["R"])-f)
        totals["lost_q"]+=int(bool(lost))
        totals["lost_labels"]+=len(lost)
        totals["cap"]+=int(bool(lost))/len(g)
        if not v["pair"]:
            continue
        u,w=v["pair"]
        assert w in f and u not in f
        inc,rem=int(u in g),int(w in g)
        delta=(inc-rem)/len(g)
        case=("trade" if rem else "gain") if inc else ("loss" if rem else "zero")
        high=v["risk"]
        decision=x["Agent"]!=x["F"]
        forced=x["Pair"]!=x["F"]
        answer=v["last"]
        tag=answer["support"] if answer else ("ERROR" if high else "AUTO")
        reasons="auto" if not high else ("review_yes" if decision else "review_no")
        for label in ("all",reasons,"high" if high else "low","pass" if decision else "veto",
                      "forced_yes" if forced else "forced_no","signal_"+tag):
            tally[label][case]+=1
        if not decision:
            totals["prevented"]+=max(0,-delta)
            totals["foregone"]+=max(delta,0)
        totals["cap_proposal"]+=max(0,delta)
        if inc or rem:
            log.append([i,v["batch"],len(g),u,w,int(high),tag,int(forced),int(decision),inc,rem,
                        int(u in x["O"]),int(u in x["R"])])
    out=io.StringIO()
    out.write("qid,batch,n,add_id,remove_id,risk,support,pair_accept,agent_accept,plus,minus,from_o,from_r\n")
    csv.writer(out,lineterminator="\n").writerows(sorted(log))
    seal(P/"affected.csv",out.getvalue().encode())
    result={"flow":{k:dict(c) for k,c in tally.items()},"totals":{k:(v if k.startswith("lost") else round(v/len(rows),9)) for k,v in totals.items()}}
    return result

def main():
    rows=load()
    table=measure(rows,rows[0]["policy"].keys())
    # The independent second-round baselines are regression anchors.
    previous=json.loads(checked(BASE/"dual_guard_20261213/metrics_60_100.json","3c69e4d07ec3eedc76859fbd0b49d8d643e86226e4ba82923a347ac1f74aa287"))
    for m in ("O","R","F","D3","Free3","RR_R"):
        for k,value in table[m].items():
            assert previous[m][k]==value,(m,k)
    result=diagnose(rows)
    totals=result["totals"]
    assert abs(table["Agent"]["recall"]-table["One"]["recall"]-totals["prevented"]+totals["foregone"])<1e-7
    for k,d in table.items():
        print(k,*(d[x] for x in ("recall","ndcg","hits","complete","changed","plus","minus","harm")))
    print(result)
    splits={}
    for label,group in [("pilot",[v for v in rows if v["batch"]=="pilot100"]),
                        ("rest",[v for v in rows if v["batch"]=="rest1135"]),
                        ("single",[v for v in rows if len(v["g"])==1]),
                        ("multi",[v for v in rows if len(v["g"])>1]),
                        ("review",[v for v in rows if v["risk"]]),
                        ("invalid_rank",[v for v in rows if "RANK" in v["steps"] and
                          json.loads((P/"receipts"/f"rank_{v['i']}.json").read_text())["status"]!="ok"])]:
        if group:
            scores=measure(group,("F","Direct","One","Free","Pair","Agent"))
            splits[label]=dict(n=len(group),scores={m:[d["recall"],d["ndcg"],d["plus"],d["minus"],d["harm"]] for m,d in scores.items()})
            print(label,len(group),{m:round(a["recall"],5) for m,a in scores.items()})
    for name,content in (("metrics",table),("diagnosis",result),("splits",splits)):
        seal(P/f"{name}.json",pack(content))
if __name__=="__main__":
    main()
