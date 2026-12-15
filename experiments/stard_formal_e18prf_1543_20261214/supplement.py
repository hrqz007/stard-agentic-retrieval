"""Post-seal analyses using ONLY the numeric public release. No model access."""
from pathlib import Path
from collections import Counter,defaultdict
from math import fsum
import hashlib, csv, sys

def summarize(root, fixture=False):
    sys.path.insert(0,str(root))
    from schema import N, METHODS, PILOT, load, lines, validate
    from replay import checksums, combine
    meta=load(root/"manifest.json")
    n=meta["questions"]
    assert __debug__ and meta["kind"]==("synthetic" if fixture else "formal")
    assert n==N or (fixture and n<50)
    assert checksums(root,fixture)==(root/"SHA256SUMS").read_bytes()
    rows=combine(root,n)
    labels=list(lines(root/"evaluation/index.jsonl"))
    groups=defaultdict(list)
    details=[]
    origins=Counter()
    tools=Counter()
    by_tool=defaultdict(Counter)
    stability=Counter()
    for j,(row,lab) in enumerate(zip(rows,labels,strict=True)):
        assert lab["qid"]==j
        g=set(lab["positive_ids"])
        base,pools=validate(row)
        first,pool=pools["F"]
        events=row["F"]["trace"]["events"]
        steps=[x for x in events if "ids" in x]
        stop=row["F"]["trace"]["stop"]
        ix=[row[a]["status"]=="ok" for a in ("P","R","F")]
        shared=(len(row["P"]["trace"]["events"])==1 and all(ix[:2]))
        memberships=["all","single" if len(g)==1 else "multi","pilot" if j in PILOT else "nonpilot",
                     "P_expanded" if len(row["P"]["trace"]["events"])>1 else "P_not_expanded",
                     "F_"+stop, "F_searches_"+str(len(steps))]
        if all(ix):
            memberships.append("all_valid")
        for key in memberships:
            groups[key].append(j)
        item=dict(qid=j,labels=len(g),stop=stop,searches=len(steps))
        for a in METHODS:
            hits=g&set(base[a])
            item[a+"10"]=len(hits)
            item[a+"5"]=len(g&set(base[a][:5]))
            item[a+"1"]=int(bool(g&set(base[a][:1])))
            item[a+"mrr"]=next((1/r for r,d in enumerate(base[a],1) if d in g),0)
        for arm in ("P","F"):
            init,seen=pools[arm]
            chosen=set(base[arm])
            ref=set(base["E12P"])
            item[arm+"initial"]=len(init&g)
            item[arm+"covered"]=len(seen&g)
            item[arm+"new"]=len((seen-init)&g)
            item[arm+"used"]=len((seen-init)&g&chosen)
            item[arm+"not_selected"]=len(g&(seen-chosen))
            item[arm+"never_retrieved"]=len(g-seen)
            item[arm+"saved"]=len((chosen-ref)&g)
            item[arm+"dropped"]=len((ref-chosen)&g)
            assert len(g)==item[arm+"never_retrieved"]+item[arm+"not_selected"]+item[arm+"10"]
        if shared:
            stability["no_supplement_valid"]+=1
            stability["rank_different"]+=int(base["P"]!=base["R"])
            stability["top5_set_different"]+=int(set(base["P"][:5])!=set(base["R"][:5]))
            stability["R5_higher"]+=int(item["R5"]>item["P5"])
            stability["P5_higher"]+=int(item["R5"]<item["P5"])
        earlier=set()
        for t,ev in enumerate(steps,1):
            label=ev["op"]
            tools[label]+=1
            key="first" if t==1 else label
            now=set(ev["ids"])-earlier
            earlier.update(now)
            by_tool[key].update(searches=1,new_unique=len(now),new_positive=len(now&g),
                                positive_selected=len(now&g&set(base["F"])),
                                positive_top5=len(now&g&set(base["F"][:5])))
        tools["audit"]+=sum(e["op"]=="audit" for e in events)
        assert earlier==pool
        start=set(base["E12P"])
        for d in g:
            tag="".join(a for a in ("P","F") if d in base[a]) or "neither"
            origins[("seed_" if d in start else "out_")+tag]+=1
        for a,b in (("F","P"),("F","E12P"),("P","E12P"),("P","R"),("R","E12P")):
            for k in (5,10):
                la=set(base[a][:k])
                lb=set(base[b][:k])
                key=a+"_"+b+"_"+str(k)
                item[key+"_plus"]=len(g&(la-lb))
                item[key+"_minus"]=len(g&(lb-la))
                assert item[key+"_plus"]-item[key+"_minus"]==item[a+str(k)]-item[b+str(k)]
        details.append(item)
    def report(indices):
        rows=[details[i] for i in indices]
        m=len(rows)
        def total(key):
            return sum(r[key] for r in rows)
        def macro(key):
            return fsum(r[key]/r["labels"] for r in rows)/m
        metrics={}
        for a in ("E12P","P","F","R"):
            metrics[a]=dict(matches10=total(a+"10"),matches5=total(a+"5"),r10=macro(a+"10"),
                            r5=macro(a+"5"),top1=total(a+"1"),mrr=total(a+"mrr")/m,
                            hit=sum(bool(x[a+"10"]) for x in rows),
                            full=sum(x[a+"10"]==x["labels"] for x in rows))
            if a in ("P","F"):
                metrics[a].update({k:total(a+k) for k in
                   ("initial","covered","new","used","not_selected","never_retrieved","saved","dropped")})
                metrics[a].update(candidate_macro=macro(a+"covered"))
        contrasts={}
        for a,b in (("F","P"),("F","E12P"),("P","E12P"),("P","R"),("R","E12P")):
            for k in (5,10):
                key=a+"_"+b+"_"+str(k)
                dif=[x[a+str(k)]-x[b+str(k)] for x in rows]
                contrasts[key]=dict(gained_pairs=total(key+"_plus"),lost_pairs=total(key+"_minus"),
                    gain=sum(v>0 for v in dif),loss=sum(v<0 for v in dif),same=dif.count(0),
                    equal_count_different_ids=sum(not v and x[key+"_plus"]>0 for v,x in zip(dif,rows)),
                    delta=macro(a+str(k))-macro(b+str(k)))
        return dict(n=m,labels=total("labels"),metrics=metrics,contrasts=contrasts)
    results={k:report(ix) for k,ix in groups.items()}
    check=results["all"]
    # Independent count arithmetic against all six rows in the paper table.
    with (root/"tables/main.csv").open(encoding="utf-8") as fp:
        for row in csv.DictReader(fp):
            a=row["method"]
            if row["scope"]!="all" or a not in METHODS:
                continue
            for k in ("5","10"):
                assert int(row["matches"+k])==sum(x[a+k] for x in details)
                assert abs(float(row["recall"+k])-fsum(x[a+k]/x["labels"] for x in details)/n)<1e-10
            assert abs(float(row["mrr10"])-fsum(x[a+"mrr"] for x in details)/n)<1e-10
    assert sum(origins.values())==check["labels"]
    assert sum(v["positive_selected"] for k,v in by_tool.items() if k!="first")==check["metrics"]["F"]["used"]
    return dict(source_sha256=hashlib.sha256((root/"SHA256SUMS").read_bytes()).hexdigest(),
                groups=results,origins=origins,tools=tools,by_tool=by_tool,
                shared_seed_stability=stability,kind=meta["kind"]),details

if __name__=="__main__":
    assert __debug__ and len(sys.argv) in (3,4)
    fixture=sys.argv[3:]==["--fixture"]
    root,output=map(Path,sys.argv[1:3])
    report,details=summarize(root,fixture)
    output.mkdir(exist_ok=False)
    from schema import pack
    from replay import csv_bytes
    (output/"groups.json").write_bytes(pack(report))
    (output/"detail.csv").write_bytes(csv_bytes(details))
    brief={k:v for k,v in report.items() if k!="groups"}
    brief["groups"]={name:rec for name,rec in report["groups"].items() if name in ("all","single","multi")}
    (output/"brief.json").write_bytes(pack(brief))
    print(report["kind"],len(details),sorted(report["groups"]),(output/"brief.json").stat().st_size)
