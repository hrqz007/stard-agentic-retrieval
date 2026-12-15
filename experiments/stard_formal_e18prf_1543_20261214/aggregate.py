"""Write compact, machine readable results for the research report after release."""
from pathlib import Path
import csv,json,hashlib
from collections import Counter,defaultdict
from math import fsum

root=Path("review-v1")
def load(name):
    return json.loads(Path(name).read_bytes())
def nums(row):
    return {k:float(v) if k not in ["scope","method","left","right","stop"] else v for k,v in row.items()}
def table(name):
    with (root/"tables"/(name+".csv")).open() as f:
        return [nums(r) for r in csv.DictReader(f)]
def save(name,data):
    raw=(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()
    p=Path(name)
    if not p.exists():
        with p.open("xb") as f:
            f.write(raw)
    assert p.read_bytes()==raw
    print(name,len(raw),hashlib.sha256(raw).hexdigest())

def gather():
    assert (Path("STARD-E18-1543-reproduction.zip")).is_file()
    groups=load("extra/groups.json")
    assert groups["kind"]=="formal"
    views=groups["groups"]
    top={z["method"]:{k:v for k,v in z.items() if k not in ("method","scope")} for z in table("main") if z["scope"]=="all"}
    minus={z["method"]:[z["recall5"],z["recall10"]] for z in table("main") if z["scope"]=="without_pilot"}
    for a in ("P","F","R","E12P"):
        for k in (5,10):
            assert abs(minus[a][int(k==10)]-views["nonpilot"]["metrics"][a]["r"+str(k)])<1e-10
    paired={r["left"]+"-"+r["right"]+"@"+str(int(r["k"])):r for r in table("paired")}
    usage={r["method"]:r for r in table("behavior")}
    out={}
    for name,view in views.items():
        out[name]=dict(n=view["n"],labels=view["labels"],
                       metrics={a:[v["r5"],v["r10"],v["matches10"]] for a,v in view["metrics"].items()},
                       fvp=view["contrasts"]["F_P_10"])
    exposures=defaultdict(Counter)
    errors=defaultdict(Counter)
    steps=Counter()
    for line in (root/"traces.jsonl").open():
        x=json.loads(line)
        a=x["method"]
        t=x["trace"]
        for event in t["events"]:
            if "rows" in event:
                exposures[a+"_"+event["op"]].update(z[0] for z in event["rows"])
        for stage,rounds,attempts,fixes in t["calls"]:
            errors[a].update(repairs=rounds-1,transport=attempts-rounds,fixes=fixes)
        if a=="F" and t["events"]:
            steps[t["events"][0]["op"]]+=1
    for a in ("P","F","R"):
        assert errors[a]["repairs"]==usage[a]["repairs"]
    a=load("audit.json")
    assert sum(z["transport"] for z in errors.values())==sum(a["recovered_transmissions"].values())
    save("results.json",dict(main=top,omitting15=minus,intervals=paired,actions=usage,checks=exposures,errors=errors,
                              first_F=steps,meta=load(str(root/"manifest.json"))))
    save("breakdown.json",dict(views=out,**{k:v for k,v in groups.items() if k!="groups"}))
if __name__=="__main__":gather()
