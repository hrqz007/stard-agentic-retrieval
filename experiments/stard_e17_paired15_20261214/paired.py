"""E17 paired retrievers. Only questions, pre-existing rewrites and corpus are opened here."""
from pathlib import Path
import hashlib,sys,json

ROOT=Path(__file__).resolve().parent
B=ROOT.parent
BASE=B/"stard_autonomous_1543_20261214"
PREV=B/"stard_e16_review10_20261214"
F=B/"stard_failure_1543_20261214"
def sha(p):
    with p.open("rb") as h:
        return hashlib.file_digest(h,"sha256").hexdigest()
def manifest(d,name,fingerprint):
    path=d/name
    assert __debug__ and sha(path)==fingerprint
    return {k:v for v,k in (s.split() for s in path.read_text().splitlines())}

PINS=manifest(BASE,"FINAL.sha256","7ce87e6753aa0a01d55bba86d4d635224c05817673412b421ffab56454117b07")
LAST=manifest(PREV,"FINAL.sha256","bfb0b2a7cd21782e336d8fe350487d897e77c0bb141e7bfc701e7fb5387a9e40")
RANK=manifest(F,"BASELINE.sha256","e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe")
for file in ("adapter16.py","dialog16.py","policy.json","library16.py","threadsafe16.py","index.json"):
    assert sha(BASE/file)==PINS[file]
sys.path.insert(0,str(BASE))
from library16 import rank,save,read,inputs,rows,pack,digest,now,sample
from adapter16 import normalize_action
from dialog16 import CFG,check,short,Invalid
from threadsafe16 import SafeLibrary

IDS=[586,515,950,745,416,431,571,423,1162,511,1277,324,712,480,1325]
assert IDS[:5]==sample() and len(set(IDS))==15 and sha(PREV/"sealed.json")==LAST["sealed.json"]
assert set(map(int,read(PREV/"sealed.json")["outcomes"]))==set(IDS[5:])
PROMPT=read(ROOT/"prompts.json")
ARMS=("A","H")
SLOTS=("plan","check","verify","rank")

def terms(s):
    return frozenset(x[0] for x in rank.words(rank.normalize(s)))
def request(stage,data,retry=""):
    assert stage in SLOTS
    config={k:v for k,v in CFG.items() if k!="system"}
    # Do not let the previous 6144 output limit truncate high-effort decisions.
    config["max_tokens"]=16384 if retry else 12288
    task=PROMPT["common"]+"\n"+PROMPT[stage]
    if retry:
        task+="\n"+PROMPT["retry"]+" "+retry
    return pack(dict(**config,messages=[dict(role="system",content=task),
        dict(role="user",content=json.dumps(data,ensure_ascii=False,separators=(",",":")))]))

def sources(db):
    assert sha(F/"prefix.jsonl")==RANK["prefix.jsonl"]
    expected={v["i"]:v for v in rows(F/"prefix.jsonl") if v["i"] in IDS}
    originals=inputs()
    dev={v["i"]:v["r"] for v in rows(B/"frozen_dev_ei_20261213/revisions.jsonl") if v["i"] in IDS}
    cases={}
    for i in IDS:
        cached=[B/"runs"/d/"cloud"/f"q{i}.json" for d in ("pilot100","rest1135")]
        rewrite,=[read(p)["r"] for p in cached if p.exists()]+([dev[i]] if i in dev else [])
        q=originals[i]
        assert set(expected[i])=={"i","a","b","f"} and q.strip() and rewrite.strip()
        a,b=[[d for d,_ in db.search(text)] for text in (q,rewrite)]
        assert dict(i=i,a=a,b=b,f=rank.fusion(a,b,60,100)[0])==expected[i]
        cases[i]=(q,rewrite)
    return cases

def valid_plan(o,q):
    check(isinstance(o,dict) and set(o)=={"issues","queries"},"keys issues,queries")
    parts,qs=o["issues"],o["queries"]
    check(isinstance(parts,list) and 1<=len(parts)<=3 and all(short(x,45) for x in parts)
          and len(set(parts))==len(parts),"1-3 unique issues")
    check(isinstance(qs,list) and len(qs)==2 and all(short(x,90) for x in qs),"two short expressions")
    bags=[terms(q if x=="@" else x) for x in qs]
    check(all(bags) and bags[0]!=bags[1],"two distinct expressions required")
    return o

def valid_audit(o,stage,view):
    check(isinstance(o,dict) and set(o)=={"rows"} and isinstance(o["rows"],list)
          and len(o["rows"])==len(view["issues"]),"one row per issue")
    docs={r:txt for r,_,txt in view["documents"]}
    used={terms(s) for s in view["searches"]}
    for j,row in enumerate(o["rows"],1):
        check(type(row)==list and len(row)==4,f"row {j} needs four fields")
        state,r,quote,query=row
        check(state in ("direct","weak","missing","external") and type(r)==int,f"row {j}: invalid state/ref")
        if state in ("direct","weak"):
            check(r in docs and short(quote,60) and len(quote.strip())>=4 and quote in docs[r],
                f"row {j}: copy 4-60 contiguous characters from the cited text exactly")
        else:
            check(r==0 and quote=="",f"row {j}: ref=0, empty quote")
        if stage=="check" and state in ("weak","missing"):
            check(short(query,70) and terms(query) and terms(query) not in used,f"row {j}: use new query terms")
        else:
            check(query=="",f"row {j}: empty last field")
    return o["rows"]

def valid_ranking(o,view):
    valid={r for r,_,txt in view["documents"] if txt.strip()}
    check(isinstance(o,dict) and set(o)=={"refs"} and isinstance(o["refs"],list),"only refs list")
    refs=o["refs"]
    check(len(refs)==view["count"] and all(type(r)==int and r in valid for r in refs)
          and len(set(refs))==len(refs),"exactly count unique, displayed integer refs")
    return refs

class End(Exception):
    pass

class Pool:
    def __init__(self,db,question,plan,arm,rewrite):
        self.db=db
        self.q=question
        self.issues=plan["issues"]
        assert arm in ARMS
        self.searches=[question,rewrite] if arm=="H" else [question if t=="@" else t for t in plan["queries"]]
        a,b=[[d for d,_ in db.search(t)] for t in self.searches]
        self.fused,scores=rank.fusion(a,b,60,100)
        union=set(a[:50]+b[:50]+self.fused)
        self.ids=sorted(union,key=lambda d:(-scores[d],d))
        assert self.ids[:len(self.fused)]==self.fused
        self.initial=len(self.ids)
        self.extra=[]
    def view(self):
        return dict(question=self.q,issues=self.issues,searches=list(self.searches),
            documents=[[j,*self.db.articles[d]] for j,d in enumerate(self.ids,101)])
    def supplement(self,checks):
        assert not self.extra
        used={terms(t) for t in self.searches}
        for j,(_,_,_,q) in enumerate(checks):
            if not q or terms(q) in used:
                continue
            used.add(terms(q))
            self.searches.append(q)
            seen=set(self.ids)
            more=[d for d,_ in self.db.search(q)[:30] if d not in seen]
            self.extra.append(dict(issue=j,count=len(more)))
            self.ids.extend(more)
        assert len(self.ids)==len(set(self.ids)) and len(self.extra)<=len(self.issues)
    def result(self,ask):
        before=after=refs=None
        reason="ok"
        try:
            v=self.view()
            before=ask("check",v,lambda o:valid_audit(o,"check",v))
            self.supplement(before)
            if self.extra:
                v=self.view()
                after=ask("verify",v,lambda o:valid_audit(o,"verify",v))
            else:
                after=before
            final=dict(question=self.q,issues=self.issues,documents=v["documents"],
                       evidence=[x[:3] for x in after],count=min(10,len(self.ids)))
            refs=ask("rank",final,lambda o:valid_ranking(o,final))
        except End as err:
            reason=str(err)
        ids=[self.ids[r-101] for r in (refs or [])]
        return dict(status=reason,initial=self.initial,mapping=self.ids,initial_rrf=self.fused,extra=self.extra,
            checks=before,rechecked=after,ranking=ids,search_digests=[digest(t.encode()) for t in self.searches])
