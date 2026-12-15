"""Descriptive analysis only: read existing rankings, scores and numeric traces.
No retrieval, model, network, training, new rankings or calls to experiment runners.
Python 3.12+ standard library. Run beside the original archive directories.
"""
import base64
import csv
import gzip
import hashlib
import io
import json
import random
import sys
import zipfile
from collections import Counter, defaultdict
from math import fsum
from pathlib import Path

HERE = Path(__file__).resolve().parent
N = 1543
assert __debug__
sources = {}
def read(stage, name):
    path = HERE.parent / ("stard_" + stage + "_1543_20261214") / name
    raw = path.read_bytes()
    sources[str(path.relative_to(HERE.parent).as_posix())] = hashlib.sha256(raw).hexdigest()
    return raw

def data(stage, name):
    return json.loads(read(stage,name+".json"))

def keyed(rows, key="qid"):
    by = {int(x[key]): x for x in rows}
    assert len(by)==len(rows)==N and set(by)==set(range(N))
    return by

def tab(stage,name):
    return keyed(list(csv.DictReader(io.StringIO(read(stage,name).decode("utf-8-sig")))),"原始qid")

def mean(x):
    return fsum(x)/len(x)

def cross(actual, expected, tag):
    assert abs(actual-expected)<1e-10, (tag,actual,expected)

# Frozen formal rankings and evidence; do not import project or provider clients.
arc = read("formal_e18prf","STARD-E18-1543-offline.zip")
assert hashlib.sha256(arc).hexdigest()=="8ee42593864120ed8daee600eb41dee242720a6447e103fcd7301948976d2217"
z = zipfile.ZipFile(io.BytesIO(arc))
assert z.testzip() is None
for line in z.read("CHECKSUMS.sha256").decode().splitlines():
    h, name = line.split("  ",1)
    assert h==hashlib.sha256(z.read(name)).hexdigest()
def lines(p):
    return [json.loads(b) for b in z.read("replay/"+p+".jsonl").splitlines()]
labels = keyed(lines("evaluation/index"))
seed = keyed(lines("baselines"))
rank = lines("predictions")
trace = lines("traces")
r = {(x["qid"],x["method"]):x["ordered_doc_ids"] for x in rank}
t = {(x["qid"],x["method"]):x["trace"] for x in trace}
assert len(r)==len(rank)==6*N and len(t)==len(trace)==3*N
assert all(x["status"]=="ok" for x in rank)
paired = list(csv.DictReader(io.StringIO(z.read("replay/tables/paired.csv").decode())))
main = list(csv.DictReader(io.StringIO(z.read("replay/tables/main.csv").decode())))

old = json.loads(gzip.decompress(read("failure","build/tables.json.gz")))
raw = {v[0]:v[5] for v in old["cases"]}
assert len(old["cases"])==len(raw)==N
val = data("recovery","final_validation")
blob = b"".join(base64.b64decode(x,validate=True) for x in data("recovery","local_review_b64"))
assert val["ok"] and hashlib.sha256(blob).hexdigest()==val["raw"]
rec = json.loads(gzip.decompress(blob))
assert rec["order"]=="KDTH" and len(rec["rows"])==N
d1 = data("recovery","final_quality")
pools = data("recovery","final_mechanism")
gap = tab("gap","E10-E11-1543题核对表.csv")
single = tab("fulljudge","E15-1543题核对表.csv")
ref = {m:d1["metrics"][c] for m,c in zip(
    "E1 E2 E3 E4_20 E4 E5 E6 E7 E8 E9".split(),"ORFMKHDTQE", strict=True)}
ref.update({m:data("gap","quality")["ids"][c] for m,c in (("E10","A"),("E11","B"))})
last = data("fulljudge","metrics")["ids"]
ref.update({m:last[c] for m,c in zip(("E12","E12P","E13","E14","E15"),"R H L A J".split(), strict=True)})
for x in main:
    if x["scope"]=="all" and x["method"] in ("P","R","F"):
        ref[x["method"]] = {str(k):dict(recall=float(x["recall"+str(k)]),links=int(x["matches"+str(k)]))
                           for k in [5,10]}
        ref[x["method"]]["10"].update(full=round(float(x["complete10"])*N),hit=round(float(x["hit10"])*N))
results = {"original":{m:[v["5"]["recall"], v["10"]["recall"], v["10"]["links"],
                           v["10"]["hit"],v["10"]["full"]] for m,v in ref.items()}}
methods = [m for m in ref if m!="E4_20"] # Only a summary for this early depth is used.
scores = defaultdict(list)
top5 = defaultdict(list)
qinfo = []
cases = []
trigger = defaultdict(Counter)
f_tools = defaultdict(Counter)
costages = defaultdict(Counter)
rounds = defaultdict(Counter)
crosses = defaultdict(Counter)
big = Counter()
missed = Counter()
groups = defaultdict(list)
tiers = ["C50","51-200","201+","none"]
track = ["E1","E3","E4","E5","E6","E7","E8","E9","E12","E12P","R","P","F"]
allpairs = defaultdict(Counter)
macro = defaultdict(lambda:defaultdict(float))
def which(x,n):
    return "none" if x==0 else ("all" if x==n else "some")

def cm(x,y,n):
    return which(x,n)+"->"+which(y,n)

def parsed(string):
    return [int(p) for p in string.split(":",1)[1].split("|") if p.isdigit() and int(p)>0]

for i in range(N):
    g = labels[i]["positive_ids"]
    groups[labels[i]["group"]].append(i)
    n = len(g)
    assert n and g==[row[0] for row in raw[i]] and len(set(g))==n
    if n>10:
        big[n]+=1
    j,nn,choice,_,_,av = rec["rows"][i]
    assert i==j and n==nn==int(gap[i]["标注数"])==int(single[i]["标注数"])
    assert len(av)==4 and all(len(a)==n for a in av)
    pos = {m:[a[b] for a in raw[i]] for b,m in enumerate(["E1","E2","E3"],1)}
    pos.update(dict(zip(("E4","E6","E7","E5"),av,strict=True)))
    for m,c in zip(("E8","E9"),choice,strict=True):
        pos[m] = av["KDT".index(c)]
    for m in ("E1","E6","E7","E12","E12P","R","P","F"):
        ranking = seed[i]["seed"][m.lower()] if m in ("E6","E7") else r[i,m]
        assert len(set(ranking))==len(ranking)<=10
        a = [ranking.index(d)+1 if d in ranking else 0 for d in g]
        if m in pos:
            assert all((x if 0<x<=10 else 0)==y for x,y in zip(pos[m],a))
        pos[m] = a
    # Secondary CSV exports give rank multisets, not label identities.
    for m in ("E10","E11"):
        pos[m] = parsed(gap[i][m+"标注名次"])
    for m in ("E13","E14","E15"):
        pos[m] = parsed(single[i][m+"命中名次"])
    h = {m:sum(0<v<=10 for v in pos[m]) for m in methods}
    for m in methods:
        a5=sum(0<v<=5 for v in pos[m])
        scores[m].append(h[m]/n)
        top5[m].append(a5/n)
        if m in ("E10","E11","E7"):
            assert int(gap[i][m+"前十命中数"])==h[m]
        if m in ("E6","E7","E12","E12P","E13","E14","E15"):
            assert int(single[i][m+"前十命中"])==h[m]
    assert int(gap[i]["首轮前十命中数"])==h["E4"]
    gold=set(g)
    hit={m:{d for d,p in zip(g,pos[m],strict=True) if 0<p<=10} for m in track}
    def within(k):
        return {d for d,qo,qr,rr in raw[i] if 0<qo<=k or 0<qr<=k or 0<rr<=10}
    slots={k:within(k) for k in (50,100,200,500,1000,55348)}
    c50,c200,anypos=slots[50],slots[200],slots[55348]
    assert hit["E4"]<=c50 and hit["E5"]<=c50 and hit["E6"]<=c200
    assert n-len(c50)==int(gap[i]["首轮池外标注数"])
    base=hit["E12P"]
    fixed=hit["E12"]
    pairset=hit["E6"]|hit["E7"]
    assert base<=pairset and fixed<=pairset
    assert set(r[i,"R"])==set(r[i,"E12P"])
    evp=t[i,"P"]["events"]
    flag=any(u[0] in ("weak","missing") for u in evp[0]["rows"])
    assert flag == (len(evp)>1)
    steps=[e for e in t[i,"F"]["events"] if "ids" in e]
    pp=set(r[i,"E12P"]).union(*(e["ids"] for e in evp if "ids" in e))
    fp=set().union(*(e["ids"] for e in steps))
    assert set(r[i,"P"])<=pp and set(r[i,"F"])<=fp
    new = gold-base
    trig="missing" if any(u[0]=="missing" for u in evp[0]["rows"]) else ("weak" if flag else "none")
    for key in ([trig,"either"] if flag else [trig]):
        trigger[key].update(n=1,miss=int(bool(new)),lost_labels=len(new),
                            found=int(bool(pp&new)),ranked=int(bool(hit["P"]&new)),
                            gains=int(h["P"]>len(base)),losses=int(h["P"]<len(base)),
                            new=len(new&pp),chosen=len(new&hit["P"]),dropped=len(base-hit["P"]))
    first={}
    for step,e in enumerate(steps,1):
        ids=(set(e["ids"])&gold)-set(first)
        for d in ids:
            first[d]=step
        rounds[step].update(n=1,got=len(ids),selected=len(ids&hit["F"]),
                            external=len(ids&hit["F"]-c200),unreachable=len(ids&hit["F"]-anypos))
        f_tools[e["op"]].update(n=1,got=len(ids),selected=len(ids&hit["F"]),
            external=len((ids&hit["F"])-c200),unreachable=len((ids&hit["F"])-anypos),
            beyond_fixed=len((ids&hit["F"])-fixed))
    assert set(first)==fp&gold
    visible={"C50":c50,"C200":c200,"C500":slots[500],"C1000":slots[1000],"positive":anypos,
             "union67":pairset,"poolP":pp&gold,"poolF":fp&gold}
    for k,pool in visible.items():
        scores[k].append(min(10,len(pool))/n)
        missed[k]+=len(pool)
    scores["best_action"].append(max(h["E4"],h["E6"],h["E7"])/n)
    for left,right in [("F","P"),("F","E12"),("P","E12"),("F","E12P"),("P","E12P"),("F","E1")]:
        crosses[left+"-"+right][cm(h[right],h[left],n)]+=1
    for key in ("F-P","F-E12","P-E12"):
        m,b=key.split("-")
        for tag,mask in [("inside200",c200),("outside200",gold-c200)]:
            scores[key+":"+tag].append((len(mask&hit[m])-len(mask&hit[b]))/n)
    for key in ("E12","E7","E6","P"):
        cc=costages[key]
        if len(c200)==n:
            cc.update(all_win=int(h["F"]>h[key]),all_loss=int(h["F"]<h[key]))
        else:
            cc.update(gap_win=int(h["F"]>h[key]),gap_loss=int(h["F"]<h[key]))
    for d in g:
        tier=tiers[0 if d in c50 else 1 if d in c200 else 2 if d in anypos else 3]
        for k in [tier, "old" if d in base else "new", "in67" if d in pairset else "out67"]:
            allpairs[k]["labels"]+=1
            for m in track:
                if d in hit[m]:
                    allpairs[k][m]+=1
                    macro[k][m]+=100/(N*n)
            for mm,vv in (("poolP",pp),("poolF",fp)):
                if d in vv:
                    allpairs[k][mm]+=1
        def state(mm,pool):
            return "hit" if d in hit[mm] else "dropped" if d in pool else "absent"
        crosses["P-visible-to-F"][state("P",pp)+"->"+state("F",fp)]+=1
        for m,b in [("F","E12"),("F","P"),("P","E12"),("F","E6"),("F","E7")]:
            who = "gain" if d in hit[m]-hit[b] else "loss" if d in hit[b]-hit[m] else None
            if who:
                for k in [tier,"in67" if d in pairset else "out67","all"]:
                    crosses[m+"-"+b+"@"+k][who]+=1
    qinfo.append(dict(n=n,trigger=flag,c50=len(c50),c200=len(c200),union=len(pairset),
                      positive=len(anypos),seed=h["E12P"],depth=len(steps),
                      slots={k:len(v)==n for k,v in slots.items()}))
    cases.append([i,n,labels[i]["group"],trig,len(c50),len(c200),len(anypos),len(pairset),
                  len(gold&pp),len(gold&fp),len(steps),*[h[m] for m in methods]])

# Verify against independently archived stage totals before calculating new contrasts.
assert len(groups)==1536 and sum(q["n"] for q in qinfo)==2717
for m in methods:
    for k,vec in [(5,top5[m]),(10,scores[m])]:
        expected=ref[m][str(k)]
        cross(mean(vec),expected["recall"],(m,k,"recall"))
        cross(fsum(v*q["n"] for v,q in zip(vec,qinfo)),expected["links"],(m,k,"matches"))
    assert sum(v==1 for v in scores[m])==ref[m]["10"]["full"]
    assert sum(v>0 for v in scores[m])==ref[m]["10"]["hit"]
for k,st in zip((50,200,500,1000,55348),("C50","C200","C500","C1000","positive")):
    cross(mean(scores[st]),old["summary"]["metrics"]["C"][str(k)]["upper"],st)
    assert missed[st]==old["summary"]["metrics"]["C"][str(k)]["links"]
cross(mean(scores["best_action"]),pools["oracle"]["10"]["upper"],"selector")
for t0,k0 in [("C200","D"),("C50","K")]:
    cross(mean(scores[t0]),pools["bounds"][k0]["upper10"]["upper"],t0)
assert missed["poolF"]==2274 and missed["poolP"]==2065
assert sum(a["labels"] for k,a in allpairs.items() if k in tiers)==2717
for m in track:
    cross(fsum(macro[k][m] for k in tiers),mean(scores[m])*100, m)
    assert sum(allpairs[k][m] for k in tiers)==ref[m]["10"]["links"]
for m,c in [("E7","T"),("E8","Q"),("E9","E")]:
    results.setdefault("reported_upper",{})[m]=pools["bounds"][c]["upper10"]["upper"]
results["ceilings"]={m:mean(v) for m,v in scores.items() if m not in methods and ":" not in m}
results.update(tools=f_tools,wins_by_coverage=costages)
results.update(label_counts=Counter(a["n"] for a in qinfo),pairs=allpairs,macros=macro,
               flow=crosses,flags=trigger,steps=rounds,unattainable=big)
subsets={"single":lambda q:q["n"]==1, "multi":lambda q:q["n"]>1,
         "all_at50":lambda q:q["c50"]==q["n"], "filled_200":lambda q:q["c50"]<q["n"]==q["c200"],
         "deep":lambda q:q["c200"]<q["n"]==q["positive"],"zero_score":lambda q:q["positive"]<q["n"],
         "none50":lambda q:q["c50"]==0, "none200":lambda q:q["c200"]==0,
         "none_any":lambda q:q["positive"]==0,
         "seed_all":lambda q:q["seed"]==q["n"],"seed_some":lambda q:0<q["seed"]<q["n"],
         "seed_none":lambda q:q["seed"]==0}
for k in (50,100,200,500,1000,55348):
    for status in ("all","gap"):
        subsets[str(k)+status]=lambda q,k=k,status=status:q["slots"][k]==(status=="all")
for status in ("all","gap"):
    for tag in ("single","multi"):
        subsets[status+tag]=lambda q,status=status,tag=tag:q["slots"][200]==(status=="all") and (q["n"]>1)==(tag=="multi")
for key,fn in subsets.items():
    ii=[i for i,q in enumerate(qinfo) if fn(q)]
    results.setdefault("strata",{})[key]=dict(n=len(ii),multi=sum(qinfo[i]["n"]>1 for i in ii),
        macro={m:mean([scores[m][i] for i in ii]) for m in methods},
        full={m:sum(scores[m][i]==1 for i in ii) for m in track},
        hit={m:sum(scores[m][i]>0 for i in ii) for m in track})
# Descriptive paired uncertainty; no method is selected or generated here.
diffs=[("F","P"),("F","E12"),("P","E12"),("E12","E7"),("E5","E4"),
       ("E9","E7"),("E9","E8"),("E11","E10"),("E11","E7"),("E15","E13"),
       ("E7","E6"),("E4","E3"),("E3","E1"),("E6","E4"),("E7","E4"),
       ("F","C200"),("F","C500"),("F","C1000"),("F","union67"),("P","union67")]
def contrast(a,b):
    return [v-w for v,w in zip(scores[a],scores[b],strict=True)]

cols={a+"-"+b:contrast(a,b) for a,b in diffs}
for key in ("F-P","F-E12","P-E12"):
    for tag in ("inside200","outside200"):
        cols[key+":"+tag]=scores[key+":"+tag]
    for left,x,y in zip(cols[key],cols[key+":inside200"],cols[key+":outside200"]):
        cross(left,x+y,key)
for tag in ("200all","200gap","allsingle","allmulti","gapsingle","gapmulti"):
    active=[int(subsets[tag](q)) for q in qinfo]
    cols["n:"+tag]=active
    for key in ("F-P","F-E12","P-E12"):
        cols[key+":"+tag]=[v*y for v,y in zip(cols[key],active)]
for m,b in [("F","P"),("F","E12")]:
    vec=cols[m+"-"+b]
    for tag,flag in [("single",False),("multi",True)]:
        key=m+"-"+b+":"+tag
        cols[key]=[v if (q["n"]>1)==flag else 0 for v,q in zip(vec,qinfo)]
for key in ["F-P","F-E12"]:
    m,b=key.split("-")
    results.setdefault("stratum_contribution",{})[key]={}
    for tag in ("single","multi"):
        delta=cols[key+":"+tag]
        results["stratum_contribution"][key][tag]=[mean(delta),sum(x>0 for x in delta),sum(x<0 for x in delta)]
assert len(cases)==N
# Make draws common to all paired contrasts; the two subset means use their own denominators.
sizes=[len(g) for g in groups.values()]
nmulti=[sum(qinfo[i]["n"]>1 for i in g) for g in groups.values()]
clustered={k:[fsum(v[i] for i in g) for g in groups.values()] for k,v in cols.items()}
pop=range(len(sizes))
def summary(d,m,values):
    out={k:v/d for k,v in values.items() if ":" not in k}
    for k in ("F-P","F-E12","P-E12"):
        for tag in ("inside200","outside200"):
            out[k+":"+tag]=values[k+":"+tag]/d
        for tag in ("200all","200gap","allsingle","allmulti","gapsingle","gapmulti"):
            out[k+":"+tag]=values[k+":"+tag]/values["n:"+tag]
        out[k+":coverage_contrast"]=out[k+":200gap"]-out[k+":200all"]
    for k in ("F-P","F-E12"):
        out[k+":single"]=values[k+":single"]/(d-m)
        out[k+":multi"]=values[k+":multi"]/m
        out[k+":interaction"]=out[k+":multi"]-out[k+":single"]
    return out
theta=summary(N,sum(nmulti),{k:fsum(v) for k,v in cols.items()})
draws=[]
rng=random.Random(20261214)
# Compress groups identical on all contrasts and group sizes; resample indices in original order.
keys=list(clustered)
vectors=[(sizes[i],nmulti[i],*(clustered[k][i] for k in keys)) for i in pop]
unique=list(dict.fromkeys(vectors))
lookup={v:j for j,v in enumerate(unique)}
uids=[lookup[v] for v in vectors]
nz=[[(j,x) for j,x in enumerate(col) if x] for col in zip(*unique)]
for _ in range(10000):
    counts=Counter(rng.choices(uids,k=len(sizes)))
    d,m,*tot=[fsum(x*counts[j] for j,x in col) for col in nz]
    draws.append(summary(d,m,dict(zip(keys,tot))))
def percentile(a,p):
    j,f=divmod(p*(len(a)-1),1)
    return a[int(j)]*(1-f)+a[int(j)+1]*f
ci={}
for k,u in theta.items():
    a=sorted(row[k] for row in draws)
    ci[k]=[v*100 for v in (u,percentile(a,.025),percentile(a,.975))]
for refrow in paired:
    k=refrow["left"]+"-"+refrow["right"]
    if k in ci and refrow["k"]=="10":
        for val0,lbl in zip(ci[k],("delta","lower","upper")):
            cross(val0/100,float(refrow[lbl]),(k,lbl))
results["ci_pp"]=ci
results["source_hashes"]=sources
results["note"]="Post hoc summary of fixed archives. No inference calls, no new rankings. CI in percentage points. Original rows: macro5,macro10,pairs,hit,complete."
results["strict_KH"]=data("recovery","posthoc")["comparisons"]["strict_decode"]["HK"]["10"]
out=HERE / (sys.argv[1] if len(sys.argv)>1 else "analysis")
assert out.resolve().parent==HERE
out.mkdir(exist_ok=False)
(out/"summaries.json").write_bytes((json.dumps(results,sort_keys=True,indent=2)+"\n").encode())
with (out/"counts.csv").open("x",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f)
    w.writerow(["qid","labels","group","P_flag","C50_labels","C200_labels","any_positive_labels",
                "E6_or_E7_top10_labels","P_pool_labels","F_pool_labels","F_searches",*methods])
    w.writerows(cases)
print("Validated",len(methods),"per-question variants;",len(ref),"summary rows;",len(raw),"queries;",
      len(groups),"clusters;",sum(v["n"] for v in qinfo),"labels.")
