"""E16-R: retrieval, provisional shortlist and independent submission gate."""
from pathlib import Path
import hashlib
import sys

ROOT=Path(__file__).resolve().parent
PREV=ROOT.parent/"stard_autonomous_1543_20261214"
MANIFEST="7ce87e6753aa0a01d55bba86d4d635224c05817673412b421ffab56454117b07"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert __debug__ and sha(PREV/"FINAL.sha256")==MANIFEST
prior={n:h for h,n in (z.split() for z in (PREV/"FINAL.sha256").read_text().splitlines())}
for name in ("library16.py","policy.json","dialog16.py","threadsafe16.py","adapter16.py","index.json"):
    assert sha(PREV/name)==prior[name]
sys.path.insert(0,str(PREV))
from library16 import read,save,now,pack,digest,hashfile,inputs,sample,B
from threadsafe16 import SafeLibrary
from adapter16 import normalize_action
from dialog16 import Session,Invalid,CFG,LIMIT,short,check,json

PROMPT=read(ROOT/"prompts.json")
CONFIG={k:v for k,v in CFG.items() if k!="system"}
assert CONFIG["model"]=="deepseek-flash" and CONFIG["thinking"]=={"type":"enabled"}
assert CONFIG["reasoning_effort"]=="high" and LIMIT==5
SEED="E16-review10-20261214:"
IDS=sorted(set(range(1543))-set(sample()),key=lambda i:digest((SEED+str(i)).encode()))[:10]
assert IDS==[431,571,423,1162,511,1277,324,712,480,1325]

def valid_refs(refs,known,count):
    return (isinstance(refs,list) and len(refs)==count and all(type(k)==int and k in known for k in refs)
        and len(set(refs))==count)

class Reviewed(Session):
    def __init__(self,q,db):
        super().__init__(q,db)
        self.pending=None
        self.checks=[]
    def phase(self):
        return "audit" if self.pending is not None else "search"
    def must_act(self):
        return bool(self.checks and len(self.history)==self.checks[-1]["step"])
    def request(self):
        assert self.result is None
        phase=self.phase()
        if phase=="search":
            data=json.loads(json.loads(super().request())["messages"][1]["content"])
            if self.checks:
                data.update(latest_check=self.checks[-1],must_act=self.must_act())
        else:
            ranked=self.pending["proposal"]
            assert set(ranked)<=self.open
            docs=[[r,*self.db.articles[self.ids[r]]] for r in sorted(self.open)]
            data=dict(question=self.q,proposal=ranked,count=len(ranked),history=self.history,
                documents=docs,remaining=LIMIT-len(self.history),distinct_queries=len(self.orders))
            if self.checks:
                data["latest_check"]=self.checks[-1]
            if self.error:
                data["validation_error"]=self.error
        msg=json.dumps(data,ensure_ascii=False,separators=(",",":"))
        return pack(dict(**CONFIG,messages=[dict(role="system",content=PROMPT[phase]),dict(role="user",content=msg)]))
    def act(self,z):
        if self.pending is not None:
            self.decide(z)
        elif isinstance(z,dict) and z.get("tool")=="finish":
            check(bool(self.searches) and not self.must_act(),"use a retrieval tool first")
            check(set(z)=={"tool","refs"},"finish needs only tool and refs")
            refs=z["refs"]
            n=min(10,len(self.ids))
            check(n>0 and valid_refs(refs,self.ids,n),f"propose {n} distinct retrieved refs")
            auto=sorted(set(refs)-self.open)
            self.open.update(auto)
            self.pending=dict(step=len(self.history),distinct=len(self.orders),proposal=refs,auto=auto)
        else:
            super().act(z)
        self.error=None
    def decide(self,z):
        check(isinstance(z,dict) and set(z)=={"decision","gap","checks","refs"},"need decision,gap,checks,refs")
        choice,gap,items,refs=(z[k] for k in ("decision","gap","checks","refs"))
        check(choice in ("submit","continue"),"choose submit or continue")
        check(gap=="" or short(gap,100),"gap must be a string up to 100 characters")
        check(isinstance(items,list) and len(items)<=6 and bool(items or gap),"supply checks or specify missing evidence")
        for j,x in enumerate(items,1):
            check(isinstance(x,dict) and set(x)=={"issue","ref","quote"} and short(x["issue"],40),f"check {j} fields invalid")
            r,a=x["ref"],x["quote"]
            check(type(r)==int and r in self.open,f"check {j} must cite a displayed ref")
            check(short(a,90) and len(a.strip())>=4 and a in self.db.articles[self.ids[r]][1],
                  f"check {j}: quote 4-90 exact contiguous characters of ref {r} text")
        if choice=="continue":
            check(len(self.history)<LIMIT and gap and refs==[],"continue needs remaining>0, nonempty gap and refs=[]")
        else:
            n=len(self.pending["proposal"])
            check(valid_refs(refs,self.open,n),f"submit {n} distinct refs from documents, full text only")
            self.finish(refs,"confirmed" if not gap else "confirmed_with_gap")
        self.checks.append(dict(**self.pending,**z))
        self.pending=None
    def snapshot(self):
        return dict(**super().snapshot(),reviews=self.checks,pending=self.pending)
    def abstain(self,why):
        self.finish([],"abstain:"+why)
    def fallback(self,why):
        raise RuntimeError("unchecked rankings may not be released")
