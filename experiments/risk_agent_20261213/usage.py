"""Actual stage usage and model-only time per query (no first-round rewrite)."""
from collections import Counter
from statistics import median
import math
import json
from evidence import P,STAGES,pack,seal

def main():
    decisions=list(map(json.loads,(P/"decisions.jsonl").open()))
    ids=[r["i"] for r in decisions]
    records={}
    for path in sorted((P/"receipts").glob("*.json")):
        row=json.loads(path.read_text())
        assert (row["i"],row["stage"]) not in records
        assert path.with_suffix(".sent").is_file()
        records[row["i"],row["stage"]]=row
    assert len(records)==len(list((P/"receipts").glob("*.sent")))
    assert {i for i,s in records if s=="rank"}=={r["i"] for r in decisions if r["conflict"]}
    assert {i for i,s in records if s=="pair"}=={r["i"] for r in decisions if r["risk"]}
    assert {i for i,s in records if s=="read"}=={r["i"] for r in decisions if r["extended"]}
    out={}
    for selection in [("rank",),("pair",),("read",),("rank","pair"),STAGES]:
        items=[v for (i,s),v in records.items() if s in selection]
        durations=[sum(records.get((i,s),{}).get("ms",0) for s in selection) for i in ids]
        t=sorted(t for t in durations if t>0)
        usage={k:sum(v.get("usage",{}).get(k,0) for v in items) for k in
               ("prompt_tokens","completion_tokens","prompt_cache_hit_tokens","prompt_cache_miss_tokens")}
        offpeak=(usage["prompt_tokens"]-0.98*usage["prompt_cache_hit_tokens"]+4*usage["completion_tokens"])/1e6
        out["+".join(selection)]=dict(requests=len(items),status=dict(Counter(v["status"] for v in items)),
            model=dict(Counter(v.get("model","unknown") for v in items)),
            measured=sum(bool(v.get("usage")) for v in items),tokens=usage,
            estimated_cny=round(offpeak,6),seconds_mean_all=round(sum(durations)/len(ids)/1000,4),
            p50_active_s=round(median(t)/1000,4) if t else None,
            p95_active_s=round(t[math.ceil(len(t)*0.95)-1]/1000,4) if t else None)
    print("calls",len(records),"timing",min(v["utc"] for v in records.values()),max(v["utc"] for v in records.values()))
    for k,v in out.items():
        print(k,v["requests"],v["status"],v["estimated_cny"],v["p50_active_s"],v["p95_active_s"])
    seal(P/"usage.json",pack(out))

if __name__=="__main__":
    main()
