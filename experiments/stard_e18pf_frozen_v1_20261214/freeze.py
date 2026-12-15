"""Verify immutable inputs and price existing receipts. No model imports or execution."""
from pathlib import Path
import hashlib, json, sys
from datetime import datetime
from decimal import Decimal as D
from shutil import copyfile
from statistics import median
R = Path(__file__).resolve().parent
B = R.parent
PLAN, P, F = ["stard_e17_paired15_20261214","stard_e18_e12p15_20261214","stard_e18af_15_20261214"]
LIB, SEED = "stard_autonomous_1543_20261214", "stard_fusion_1543_20261214"
CLIENT, DATA = "stard_fulljudge_1543_20261214", "stard_failure_1543_20261214"
PINS = {
    PLAN: "0d9bbfbe107a843ab6b0dba601bdec626d4ad665641f6fe257b0e1adf0c7e989",
    P: "1d80d9df5a4bd738b58d4d42303079c0e8705179b22a19d43f5a47a7fa0bb1fe",
    F: "91397d8cb2f4203a23a1ecfd7591f860eb4d1c0777c52b82065648c6ff97968e",
    SEED: "53266e11f7040abe75addcd7b665b4181a969a9e0c69fc7734bf8d65648863ba",
    LIB: "7ce87e6753aa0a01d55bba86d4d635224c05817673412b421ffab56454117b07",
    CLIENT: "3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd",
    DATA: "e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
}
FILES = {
    PLAN: "paired.py prompts.json protocol.md trial17.py verify17.py",
    P: "agent18.py prompts.json protocol.md test18.py trial18.py verify18.py score18.py",
    F: "agent_af.py free.json protocol.md test_af.py run_af.py verify_af.py score_af.py review_af.py",
    LIB: "library16.py adapter16.py policy.json dialog16.py threadsafe16.py index.json",
    CLIENT: "api15.py run.py",
    SEED: "protected.jsonl protect_done.json lists.jsonl",
    DATA: "prefix.jsonl"
}

def sha(p):
    with p.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()

def pack(v):
    return (json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",",":")) + "\n").encode()

def read(p):
    return json.loads(p.read_bytes())

def commit(p, data):
    if create:
        with p.open("xb") as writer:
            writer.write(pack(data))
        p.chmod(0o400)
    assert p.read_bytes() == pack(data)
    print(p.name, p.stat().st_size, sha(p))

def pin(d, name, h, snapshot=False):
    src = B/d/name
    assert sha(src) == h, src
    rel = str(src.relative_to(B))
    files[rel] = h
    if snapshot:
        dst = R/"snapshot"/rel
        if create:
            dst.parent.mkdir(exist_ok=True, parents=True)
            assert not dst.exists()
            copyfile(src, dst)
            dst.chmod(0o400)
        assert sha(dst)==h
        copies.append(rel)

def verify_inputs():
    for d,h in PINS.items():
        name = "BASELINE.sha256" if d==DATA else "FINAL.sha256"
        pin(d,name,h)
        members = {n:t for t,n in (row.split(maxsplit=1) for row in (B/d/name).read_text().splitlines())}
        for n in FILES[d].split():
            pin(d,n,members[n],d not in (DATA,SEED))
        if d in (P,F,PLAN):
            for n in ["sealed.json","lock.json"]:
                pin(d,n,members[n])
    idx = read(B/LIB/"index.json")
    assert idx["docs"] == 55348
    for k,h in idx["sources"].items():
        if not k.startswith(LIB+"/"):
            pin("",k,h,k.startswith("src/"))
    pin(LIB,"bm25.sqlite",idx["index"])
    def keyed(rel,key):
        rows = [json.loads(line) for line in (B/rel).read_bytes().splitlines()]
        assert len(rows)==1543 and {x[key] for x in rows}==set(range(1543))
        return {x[key]:x for x in rows}
    keyed("stard_all_gold_v3_20261213/inference_input.jsonl","qid")
    seeds = keyed(SEED+"/protected.jsonl","i")
    raw = keyed(SEED+"/lists.jsonl","i")
    for i,v in seeds.items():
        first = raw[i]["ids"]["T"][:5]
        assert len(set(v["ids"]))==len(v["ids"])==10
        assert v["ids"]==(first+[n for n in raw[i]["ids"]["R"] if n not in first])[:10]
    print("Confirmed originals, code copies, corpus/index, 1543 frozen E12P rankings:",len(copies))

def price(d,arm):
    ledger = read(B/d/"sealed.json")["bill"]
    receipts = sorted((B/d/"calls").glob("*.json"))
    digest = hashlib.sha256(pack({p.name:sha(p) for p in receipts})).hexdigest()
    assert ledger["digest"]==digest and ledger["count"]==len(receipts)
    rows=[json.loads(p.read_bytes(),parse_float=D) for p in receipts]
    assert sum(x["charge"] for x in rows)==D(str(ledger["spent"])) and not ledger["reserve"]
    bills=[x for x in rows if x["slot"].startswith(arm+"_")]
    assert {x["i"] for x in bills}==set(ids)
    for x in bills:
        t=datetime.fromisoformat(x["utc"])
        assert str(t.date())=="2026-12-14" and t.utcoffset().total_seconds()==28800 and 9<=t.hour<12
        assert x["model"]=="deepseek-flash" and x["status"]=="ok" and x["reasoning_signal"]
        if d==PLAN:
            assert x["slot"].startswith("P_plan_")
    totals = {i:sum(x["charge"] for x in bills if x["i"]==i) for i in ids}
    return dict(calls=len(bills),peak_cny=str(sum(totals.values())),
                by_qid={str(i):str(v) for i,v in totals.items()})

def estimate():
    fees={"planning":price(PLAN,"P"),"P":price(P,"P"),"F":price(F,"F")}
    s={k:D(v["peak_cny"]) for k,v in fees.items()}
    spent=D(str(read(B/F/"sealed.json")["bill"]["total"]))
    assert spent==D("101.72031168")
    balance=D(200)-spent
    def rounded(x):
        return str(x.quantize(D("0.000001")))
    def cost(n,div=2,plan_n=None):
        p=(s["planning"]*(n if plan_n is None else plan_n)+s["P"]*n)/(15*div)
        f=s["F"]*n/(15*div)
        total=p+f
        return dict(P=rounded(p),F=rounded(f),combined=rounded(total),gap=rounded(total-balance),
                    cumulative=rounded(spent+total),with_20pct=rounded(total*D("1.2")),
                    gap_with_20pct=rounded(total*D("1.2")-balance))
    pairs=[sum(D(t["by_qid"][str(i)]) for t in fees.values())/2 for i in ids]
    return dict(currency="CNY",source="https://api-docs.deepseek.com/zh-cn/quick_start/pricing/",
                peak_rate=[0.04,2,8],off_peak_rate=[0.02,1,4],units="CNY per million: hit, miss, output",
                pilot=fees,project_cap=200,prior_cny=str(spent),available_cny=str(balance),
                off_peak_pair_min_median_max=[rounded(k) for k in [min(pairs),median(pairs),max(pairs)]],
                all_new_offpeak=cost(1543),new_rankings_reuse_15_plans_offpeak=cost(1543,plan_n=1528),
                all_new_peak=cost(1543,1),reuse_15_offpeak=cost(1528),reuse_15_peak=cost(1528,1))

if __name__=="__main__":
    assert __debug__ and len(sys.argv)==2 and sys.argv[1] in ("freeze","check")
    create=sys.argv[1]=="freeze"
    if create: assert not any((R/n).exists() for n in ("snapshot","frozen.json","budget.json"))
    files,copies={},[]
    verify_inputs()
    ids=read(B/F/"lock.json")["config"]["ids"]
    assert len(set(ids))==len(ids)==15
    for d in (PLAN,P):
        assert read(B/d/"lock.json")["config"]["ids"]==ids
    spec=dict(version="E18-P+F/1.0",date="2026-12-14",site="shanghai",model="deepseek-flash",
              published_alias_target="DeepSeek-V4.1-Flash-1017",thinking="enabled",reasoning_effort="high",
              corpus=55348,questions=1543,pilot=ids,top=10,primary="macro Recall@10",
              P=dict(seed="E12P",planning="E17-plan",issues_max=3,per_query=30,rounds=1,locked_ranks=0),
              F=dict(start="question",depths=[10,20,30,50,100,200],max_search=5,max_audit=2,max_docs=200),
              full_text=True,one_repair=True,max_network_attempts=4,output_limits=[12288,16384],
              launch_allowed=False,snapshots=sorted(copies),files=files)
    b=estimate()
    commit(R/"frozen.json",spec)
    commit(R/"budget.json",b)
    print(b["all_new_offpeak"],b["reuse_15_offpeak"],b["off_peak_pair_min_median_max"])
