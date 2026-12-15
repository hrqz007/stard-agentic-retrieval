"""Independent replay of membership, scoring and exploratory O/R/F diagnostics."""
from collections import Counter,defaultdict
from math import isclose,log2
from pathlib import Path
from statistics import mean
import hashlib
import json

def read(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

data = Path("data")
runs = Path("runs")
docs = {d["id"]:d for d in read(data/"corpus.jsonl")}
gold = defaultdict(set)
for z in (data/"qrels.train.tsv").read_text().splitlines():
    qid,_,d,y = map(int,z.split())
    assert d in docs and y==1 and d not in gold[qid]
    gold[qid].add(d)
assert len(gold)==1235 and sum(map(len,gold.values()))==2205
seen=set()
all_forms=defaultdict(list)
sources={}
config_hash=None
changes=[]
api=[]
for name in ("pilot100","rest1135"):
    path = runs/name
    queries = {r["id"]:r["q"] for r in read(path/"queries.jsonl")}
    assert set(queries).isdisjoint(seen)
    seen.update(queries)
    cfg = sha(path/"cloud/config.json")
    assert config_hash in (None,cfg)
    config_hash=cfg
    assert len(list((path/"cloud").glob("q*.sent")))==len(queries)
    for i in sorted(queries):
        api.append(json.loads((path/"cloud"/f"q{i}.json").read_text()))
    source = json.loads((path/"summary.json").read_text())
    files=["queries.jsonl","initial.jsonl","proposals.jsonl","actions.jsonl","probes.jsonl","per_query.csv","summary.json"]
    sources[name]={filename:sha(path/filename) for filename in files}
    sums=source["meta"]["audit_hash"]
    assert all(sources[name][f]==sums[f] for f in ("proposals.jsonl","actions.jsonl"))
    raw = {r["id"]:r for r in read(path/"initial.jsonl")}
    probes = {(r["id"],r["s"]):r["rank"] for r in read(path/"probes.jsonl")}
    feedback = {(r["id"],r["c"],r["L"]):r for r in read(path/"actions.jsonl")}
    recomputed=defaultdict(list)
    for p in read(path/"proposals.jsonl"):
        i,c,L=p["id"],p["c"],p["L"]
        g,lists=gold[i],raw[i]
        def check_rank(rows):
            assert len(rows)<=200 and len(set(k for k,v in rows))==len(rows)
            assert rows==sorted(rows,key=lambda x:(-x[1],x[0]))
            return [k for k,v in rows]
        def fuse(a,b,ratio=1):
            x={d:t for t,d in enumerate(a[:L],1)}
            y={d:t for t,d in enumerate(b[:L],1)}
            def value(d):
                return (ratio/(c+x[d]) if d in x else 0)+(1/(c+y[d]) if d in y else 0)
            return sorted(x.keys()|y.keys(),key=lambda d:(-value(d),d))[:10]
        a,b=map(check_rank,(lists["q"],lists["r"]))
        assert p["O"]==a[:10] and p["R"]==b[:10] and p["F"]==fuse(a,b)
        assert p["weighted"]==fuse(a,b,2) and p["concat"]==check_rank(lists["qr"])[:10]
        f=p["F"]
        event=feedback[i,c,L]
        gate=False
        if p["pair"]:
            pair=p["pair"]
            u,v,s=pair["u"],pair["v"],pair["s"]
            assert u in set(a[:10])-set(f) and v in f and u in p["D"]
            prior=check_rank(probes[i,s])
            new=fuse(a,prior)
            gate=u in new and v not in new
            assert new==event["P"] and (pair["B"]>0)==p["a"]
        else:
            assert not p["D"] and not p["a"] and event["P"] is None
        assert gate==event["gate"]
        methods={k:p[k] for k in ("O","R","F","guard","weighted","concat")}
        methods["rule"]=[u if d==v else d for d in f] if p["a"] else f
        methods["probe"]=methods["rule"] if gate else f
        key=f"{c}-{L}"
        hit={k:set(vv)&g for k,vv in methods.items()}
        record=dict(size=len(g),hits={k:len(vv) for k,vv in hit.items()},n=i,part=name)
        record["ndcg"]={k:sum(1/log2(2+j) for j,d in enumerate(vv) if d in g)/sum(1/log2(2+j) for j in range(min(len(g),10))) for k,vv in methods.items()}
        O,R,F=hit["O"],hit["R"],hit["F"]
        record.update(trigger=int(bool(p["pair"])),act=int(p["a"] and gate),rule=int(p["a"]),
                      O_not_F=len(O-F),F_not_O=len(F-O),R_not_F=len(R-F),F_not_R=len(F-R),
                      O_not_R=len(O-R),R_not_O=len(R-O),D_hit=len(g.intersection(p["D"])),
                      union_not_F=len((O|R)-F),F_new=len(F-(O|R)))
        for k in (1,3,5,10):
            left,right,fused=[set(lst[:k])&g for lst in (a,b,f)]
            record[f"K{k}"]=(bool(left-fused),bool(fused-left),bool(right-fused))
        if key=="60-100" and (O!=F or R!=F):
            changes.append([i,len(g),sorted(O-F),sorted(F-O),sorted(R-F),sorted(g.intersection(p["D"]))])
        recomputed[key].append(record)
        all_forms[key].append(record)
    for k,table in recomputed.items():
        assert len(table)==len(queries)
        for m,st in source["results"][k]["methods"].items():
            assert isclose(mean(e["hits"][m]/e["size"] for e in table),st["recall"],abs_tol=1e-7)
            assert isclose(mean(e["ndcg"][m] for e in table),st["ndcg"],abs_tol=1e-7)
        assert sum(e["act"] for e in table)==source["results"][k]["counts"]["actual"]
    print("replay verified",name,len(queries),flush=True)
    del raw,probes,feedback

assert seen==set(gold)
def summarize(records):
    table={}
    for k in records[0]["hits"]:
        table[k]=[round(mean(r["hits"][k]/r["size"] for r in records),8),
                  round(mean(r["ndcg"][k] for r in records),8),
                  sum(r["hits"][k] for r in records),sum(r["hits"][k]==r["size"] for r in records)]
    counts={k:sum(bool(r[k]) for r in records) for k in (
        "O_not_F","F_not_O","R_not_F","F_not_R","O_not_R","R_not_O",
        "union_not_F","F_new","D_hit","trigger","act","rule")}
    ceilings={k:round(mean(bool(r[k])/r["size"] for r in records),8) for k in
              ("O_not_F","R_not_F","D_hit","union_not_F")}
    depth={k:[sum(x) for x in zip(*(r[k] for r in records))] for k in ("K1","K3","K5","K10")}
    return dict(methods=table,affected=counts,upper=ceilings,byK=depth)
pool={config:summarize(v) for config,v in all_forms.items()}
assert all(len(g)==1235 and {e["n"] for e in g}==seen for g in all_forms.values())
counts=dict(Counter(e["status"] for e in api))
usage={t:sum(x.get("usage",{}).get(t,0) for x in api) for t in
       ("prompt_tokens","completion_tokens","prompt_cache_hit_tokens","prompt_cache_miss_tokens")}
report=dict(data_sha=sha(data/"manifest.json"),configs=pool,api=counts,usage=usage,sources=sources,
            cloud_config_sha=config_hash,eval="replay-check/train-only",cases=len(changes),
            run_ranges={n:sum(e["part"]==n for e in all_forms["60-100"]) for n in sources})
print("combined",counts,usage)
print("primary",pool["60-100"])
print("other",[(k,v["affected"],v["upper"]) for k,v in pool.items() if k!="60-100"])
print("changed",len(changes))
(runs/"training.json").write_text(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n")
(runs/"changed_ids.json").write_text(json.dumps(sorted(changes),separators=(",",":"))+"\n")
