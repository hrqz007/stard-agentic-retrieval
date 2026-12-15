"""Phase 2. Join only the fixed train qrels to the frozen lists."""
from collections import defaultdict,Counter
from statistics import mean
from math import log2
import json
import csv
import io

from decide import HERE, RUNS, SETTINGS, sha, encode, write_once

def load():
    assert sha(HERE/"frozen.json")=="cf9f7680809c140a8bbf73e5956c72a2b4388c0dea7cc6e3817bc73d663b8116"
    meta=json.loads((HERE/"frozen.json").read_text())
    for filename,k in (("predictions.jsonl","predictions"),("decide.py","code"),("protocol.md","protocol")):
        assert sha(HERE/filename)==meta[k]
    qrels=HERE.parent/"data/qrels.train.tsv"
    assert sha(qrels)=="f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9"
    gold=defaultdict(set)
    for line in qrels.read_text().splitlines():
        i,_,d,y=map(int,line.split())
        assert y==1 and d not in gold[i] and 0<=d<55348
        gold[i].add(d)
    groups=defaultdict(list)
    with (HERE/"predictions.jsonl").open() as f:
        for v in map(json.loads,f):
            v["g"]=gold[v["i"]]
            groups[v["c"],v["L"]].append(v)
    assert set(groups)==set(SETTINGS) and len(gold)==1235 and sum(map(len,gold.values()))==2205
    assert all(len(group)==1235 and {v["i"] for v in group}==set(gold) for group in groups.values())
    return groups

def value(ds,g):
    rel=[int(d in g) for d in ds]
    ideal=sum(1/log2(j+2) for j in range(min(len(g),10)))
    return sum(rel)/len(g),sum(x/log2(j+2) for j,x in enumerate(rel))/ideal

def extract(v,m):
    x,g=v["x"],v["g"]
    f,t=set(x["F"]),set(x[m])
    added,removed=(t-f)&g,(f-t)&g
    gain,loss=len(added),len(removed)
    rc,nd=value(x[m],g)
    return dict(recall=rc,ndcg=nd,hits=len(t&g),complete=int(t>=g),changed=int(t!=f),
                moved=len(t-f),plus=gain,minus=loss,grow=int(gain>loss),fall=int(loss>gain),
                harm=int(loss>0),both=int(gain>0 and loss>0),recoverO=len(added&set(x["O"])),
                recoverR=len(added&set(x["R"])),exposedO=len(removed&set(x["O"])),
                exposedR=len(removed&set(x["R"])))

def measures(group):
    result={}
    for method in group[0]["x"]:
        observations=[extract(v,method) for v in group]
        result[method]={k:round(mean(o[k] for o in observations),9)
                        if k in ("recall","ndcg") else sum(o[k] for o in observations) for k in observations[0]}
    return result

def flow(group):
    rows=[]
    caps=defaultdict(float)
    counts=Counter()
    for v in group:
        i,g,x,pair=v["i"],v["g"],v["x"],v["t"]
        f=set(x["F"])
        missing=(set(x["O"]+x["R"])-f)&g
        locked=set(x["O"][:3]+x["R"][:3])
        protected=locked&missing
        counts["O_loss_q"]+=int(bool(set(x["O"])&missing))
        counts["R_loss_q"]+=int(bool(set(x["R"])&missing))
        counts["any_loss_q"]+=int(bool(missing))
        counts["lost_O"]+=len(set(x["O"])&missing)
        counts["lost_R"]+=len(set(x["R"])&missing)
        counts["any_missing_labels"]+=len(missing)
        counts["in_top3_q"]+=int(bool(protected))
        caps["one_any"]+=bool(missing)/len(g)
        caps["one_top3"]+=bool(protected)/len(g)
        if not pair:
            continue
        u,w=pair["u"],pair["v"]
        inc,rem=int(u in g),int(w in g)
        delta=(inc-rem)/len(g)
        typ=("trade" if rem else "plus") if inc else ("minus" if rem else "zero")
        counts[pair["route"]+"_"+typ]+=1
        counts["proposed_positive"]+=inc
        counts["remove_positive"]+=rem
        caps["chosen_in"]+=inc/len(g)
        caps["positive_pair"]+=max(0,delta)
        caps["damage"]+=max(0,-delta)
        counts["rank1_"+typ]+=int(min(r for r in pair["ru"] if r is not None)==1)
        a=extract(v,"D3")
        assert a["plus"]==inc and a["minus"]==rem
        rows.append([i,v["set"],len(g),pair["route"],u,w,*pair["ru"],*pair["rv"],pair["slot"],
                     inc,rem,round(delta,9),int(x["Margin3"]!=x["F"]),int(x["Free3"]!=x["F"])])
    header="qid,batch,n,source,add_id,remove_id,O_in,R_in,O_out,R_out,slot,plus,minus,delta,margin,free"
    def csv_data(rows):
        out=io.StringIO()
        out.write(header+"\n")
        csv.writer(out,lineterminator="\n").writerows(rows)
        return out.getvalue().encode()
    write_once(HERE/"changes.csv",csv_data(rows))
    write_once(HERE/"label_changes.csv",csv_data([r for r in rows if r[11] or r[12]]))
    return dict(counts=dict(counts),macro={k:round(y/len(group),9) for k,y in caps.items()})

def main():
    groups=load()
    assert sha(RUNS/"training.json")=="936d8fe1d562b55f32bb80e5fee959f07e0969e71243e7d948403a3fa2a54718"
    previous=json.loads((RUNS/"training.json").read_text())["configs"]
    for c,L in SETTINGS:
        group=groups[c,L]
        table=measures(group)
        for m in ("F","O","R"):
            ref=previous[f"{c}-{L}"]["methods"][m]
            t=table[m]
            assert abs(t["recall"]-ref[0])<1e-7 and abs(t["ndcg"]-ref[1])<1e-7
            assert t["hits"]==ref[2] and t["complete"]==ref[3]
        print(c,L,"prior O/R/F verified")
        write_once(HERE/f"metrics_{c}_{L}.json",encode(table))
        if (c,L)==SETTINGS[0]:
            drill=flow(group)
            print("flow",drill)
            assert abs(drill["macro"]["positive_pair"]-drill["macro"]["damage"]
                       -table["D3"]["recall"]+table["F"]["recall"])<1e-7
            for m,t in table.items():
                print(m,*(t[k] for k in ("recall","ndcg","hits","changed","plus","minus","harm")))
            write_once(HERE/"flow.json",encode(drill))
        else:
            print("F D3 Sum",*[round(table[m]["recall"]*100,4) for m in ("F","D3","Sum")])

if __name__=="__main__":
    main()
