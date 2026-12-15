"""Use the same evaluation for the network-recovered and original request chains."""
from assess import *
from recover import bootstrap

def final_inputs():
    bootstrap()
    initial=evidence()
    manifest=read("network_done.json")
    assert manifest["predictions"]==filehash(P/"complete.jsonl") and not manifest["unresolved"]
    for n,h in manifest["sources"].items():
        assert filehash(P/n)==h,n
    fixed=metrics.loaded("base")
    small=metrics.loaded("B2_20")
    vs=fill(dataset())
    new=list(records(P/"complete.jsonl"))
    line=read("lineage.json")
    edited={int(k):p for k,p in read("reretrieval.json")["pools"].items()}
    assert len(new)==N and line["count"]==len(line["patch"])==manifest["targets"]
    for i,p in edited.items():
        vs[i].update(p)
        fixed[i]["s"]=p["s"]
    for v in line["patch"]:
        i=v["i"]
        small[i]["s"]["B2_20"]=v["short"]["ids"]
        vs[i]["first"]=v["first"]
        vs[i]["act"]=v["route"]
    for i,p in enumerate(new):
        if i not in line["affected"]:
            assert p==initial[i]
        assert p["i"]==vs[i]["i"]==i and p["choices"]==vs[i]["act"]
        assert p["p"]["K"]["ids"]==vs[i]["first"]
        for s in "QE":
            assert p["p"][s]==p["p"][p["choices"][s]]
    return new,fixed,small,vs

def extra(inputs):
    new,base,small,vs=inputs
    original=evidence()
    g,q=metrics.gold()
    net=read("lineage.json")
    impact={}
    sensitivity={}
    names=list(new[0]["p"])
    for k in (5,10):
        def h(rows,s,strict="ids"):
            return [set(z["p"][s][strict][:k])&r for z,r in zip(rows,g)]
        impact[k]={s:stats(h(original,s),h(new,s),g)[0] for s in names}
        sensitivity[k]=stats(h(new,"Q","strict"),h(new,"E","strict"),g)[0]
    save("network_effect.json",dict(impact=impact,strict_EQ=sensitivity,affected=len(net["affected"])))

if __name__=="__main__":
    inputs=final_inputs()
    score(inputs)
    extra(inputs)
