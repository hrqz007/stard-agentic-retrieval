"""E18-R: replay P's first diagnostic, omit retrieval, send only the ten seed texts."""
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import sys,hashlib,json

ROOT=Path(__file__).resolve().parent
B=ROOT.parent
PREV=B/"stard_e18_e12p15_20261214"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
PIN="1d80d9df5a4bd738b58d4d42303079c0e8705179b22a19d43f5a47a7fa0bb1fe"
assert __debug__ and sha(PREV/"FINAL.sha256")==PIN
LAST={n:h for h,n in (s.split() for s in (PREV/"FINAL.sha256").read_text().splitlines())}
for n in ("agent18.py","prompts.json","sealed.json"):
    assert sha(PREV/n)==LAST[n]
sys.path.insert(0,str(PREV))
import agent18 as e
from agent18 import IDS,UPSTREAM,U,End,Invalid,Selection,request,doc,normalize_action,pack,digest,read,rows,save,now
from library16 import inputs,C
ARMS=("R",)
SLOTS=("rank",)

def sources():
    old=read(PREV/"sealed.json")
    receipts=sorted((PREV/"calls").glob("*.json"))
    assert digest(pack({p.name:sha(p) for p in receipts}))==old["bill"]["digest"]
    assert sha(U/"protected.jsonl")==UPSTREAM["protected.jsonl"]
    initial={v["i"]:v["ids"] for v in rows(U/"protected.jsonl") if v["i"] in IDS}
    docs={x for values in initial.values() for x in values}
    assert sha(C)==read(e.base.BASE/"index.json")["sources"]["data/corpus.jsonl"]
    # There is deliberately no search method on this object.
    db=SimpleNamespace(articles={v["id"]:(v["name"],v["content"]) for v in rows(C) if v["id"] in docs})
    assert set(db.articles)==docs
    qs=inputs()
    examples={}
    for i in IDS:
        q=qs[i]
        p=e.PREV/f"P_{i}.json"
        assert sha(p)==e.LAST[p.name]
        x=read(p)
        assert x["i"]==i and x["log"][0]["payload"]==digest(e.base.request("plan",dict(question=q)))
        issues=x["plan"]["issues"]
        seed=initial[i]
        assert len(seed)==len(set(seed))==10
        pool=e.Pool(db,(q,None,dict(issues=issues),seed),"P")
        view=pool.view()
        r=read(PREV/"calls"/f"P_check_1-1_{i}.json")
        assert r["i"]==i and r["status"]=="ok" and r["payload"]==digest(request("check",view))
        first=e.validate_checks(normalize_action(r["raw"])[0],"check",view)
        # As in E18-P, do not transmit generated search strings to the ranking step.
        data=dict(question=q,issues=issues,evidence=[z[:3] for z in first],
                  initial=[doc(j) for j in range(1,11)],documents=pool.display(),count=10)
        examples[i]=dict(seed=seed,diagnostic=r["payload"],data=data)
    return examples

def tests(cases):
    assert len(cases)==len(IDS)==15
    for i,v in cases.items():
        d=v["data"]
        assert set(d)=={"question","issues","evidence","initial","documents","count"}
        assert d["initial"]==[r for r,_,txt in d["documents"] if txt.strip()]
        assert len(d["initial"])==10 and all(len(a)==3 for a in d["evidence"])
        x=Selection(deepcopy(d))
        try:
            x(dict(refs=d["initial"][:8]+["D011",703]))
        except Invalid:
            assert x.view["holes"]==[9,10] and x.view["available"]==["D009","D010"]
        else:
            raise AssertionError("outside candidate accepted")
        assert x(dict(refs=["D010","D009"]))==d["initial"][:8]+["D010","D009"]
        assert Selection(deepcopy(d))(dict(refs=d["initial"][::-1]))==d["initial"][::-1]
        cfg=json.loads(request("rank",d))
        assert cfg["thinking"]=={"type":"enabled"} and cfg["reasoning_effort"]=="high"
    print("15 diagnostic hashes, seed-only texts, full permutations and invalid ref repair verified")
