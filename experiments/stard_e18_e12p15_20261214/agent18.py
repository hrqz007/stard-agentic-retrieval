"""E18: typed document keys, exact span extraction, and paired high-effort review."""
from pathlib import Path
import hashlib,json,sys,re

ROOT=Path(__file__).resolve().parent
B=ROOT.parent
PREV=B/"stard_e17_paired15_20261214"
PIN="0d9bbfbe107a843ab6b0dba601bdec626d4ad665641f6fe257b0e1adf0c7e989"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
assert __debug__ and sha(PREV/"FINAL.sha256")==PIN
LAST={k:h for h,k in (s.split() for s in (PREV/"FINAL.sha256").read_text().splitlines())}
for n in ("paired.py","prompts.json","sealed.json"):
    assert sha(PREV/n)==LAST[n]
sys.path.insert(0,str(PREV))
import paired as base
from paired import (PINS,RANK,F,IDS,SafeLibrary,End,Invalid,CFG,terms,check,short,
                    normalize_action,pack,read,rows,save,now,digest,manifest)
U=B/"stard_fusion_1543_20261214"
UPSTREAM=manifest(U,"FINAL.sha256","53266e11f7040abe75addcd7b665b4181a969a9e0c69fc7734bf8d65648863ba")
PROMPT=read(ROOT/"prompts.json")
ARMS=("H","P")
SLOTS=("check","verify","rank")

def sources(db):
    # Verify E12P from its two precursor rankings, never opening relevance labels.
    for f in ("protected.jsonl","lists.jsonl","protect_done.json"):
        assert sha(U/f)==UPSTREAM[f]
    assert read(U/"protect_done.json")["pred"]==UPSTREAM["protected.jsonl"]
    prior={v["i"]:v["ids"] for v in rows(U/"protected.jsonl") if v["i"] in IDS}
    raw={v["i"]:v["ids"] for v in rows(U/"lists.jsonl") if v["i"] in IDS}
    lock=read(PREV/"sealed.json")["outcomes"]
    cases={}
    for i,(q,r) in base.sources(db).items():
        t=raw[i]["T"][:5]
        assert prior[i]==(t+[d for d in raw[i]["R"] if d not in t])[:10]
        assert len(prior[i])==len(set(prior[i]))==10
        name=f"P_{i}.json"
        assert sha(PREV/name)==LAST[name]==lock[name]
        record=read(PREV/name)
        assert record["i"]==i and record["log"][0]["payload"]==digest(base.request("plan",dict(question=q)))
        plan=base.valid_plan(record["plan"],q)
        cases[i]=(q,r,dict(issues=plan["issues"]),prior[i])
    return cases

def doc(j):
    return f"D{j:03d}"

def segments(key,body):
    # Partition without normalizing or dropping punctuation, whitespace, or trailing text.
    parts=[]
    start=0
    ends=[m.end() for m in re.finditer(r"[。！？；\r\n]+",body)]
    for stop in ends+[len(body)]:
        if not body[start:stop].strip():
            continue
        parts.append([key+f":S{len(parts)+1:03d}",body[start:stop]])
        start=stop
    assert parts
    parts[-1][1]+=body[start:]
    assert "".join(s for _,s in parts)==body
    return parts

def request(stage,data,retry=""):
    assert stage in SLOTS
    cfg={k:v for k,v in CFG.items() if k!="system"}
    cfg["max_tokens"]=16384 if retry else 12288
    task=PROMPT["common"]+"\n"
    if stage!="rank":
        task+=PROMPT["evidence"]+"\n"
    task+=PROMPT["repair" if "holes" in data else stage]
    if retry:
        task+="\n"+PROMPT["retry"]+" "+retry
    return pack(dict(**cfg,messages=[dict(role="system",content=task),dict(role="user",
        content=json.dumps(data,ensure_ascii=False,separators=(",",":")))]))

def validate_checks(o,stage,data):
    check(isinstance(o,dict) and set(o)=={"rows"} and isinstance(o["rows"],list)
          and len(o["rows"])==len(data["issues"]),"one row per issue")
    spans={k:txt for d,_,parts in data["documents"] for k,txt in parts}
    seen={terms(x) for x in data["searches"]}
    accepted=[]
    for j,row in enumerate(o["rows"],1):
        check(isinstance(row,list) and len(row)==3,f"row {j} needs 3 fields")
        state,key,q=row
        check(state in ("direct","weak","missing","external"),f"row {j}: invalid state")
        if state in ("direct","weak"):
            check(isinstance(key,str) and key in spans,f"row {j}: use an actual Dxxx:Sxxx key")
        else:
            check(key=="",f"row {j}: missing/external use empty key")
        if stage=="check" and state in ("weak","missing"):
            check(short(q,70) and terms(q) and terms(q) not in seen,f"row {j}: need a new query")
        else:
            check(q=="",f"row {j}: leave query empty")
        accepted.append([state,key,spans.get(key,""),q])
    return accepted

class Selection:
    """Only invalid positions can change during a structural retry."""
    def __init__(self,data):
        self.view=data
        self.legal=[d for d,_,text in data["documents"] if text.strip()]
        self.fixed=[None]*data["count"]
        self.holes=list(range(len(self.fixed)))
    def __call__(self,o):
        check(isinstance(o,dict) and set(o)=={"refs"} and isinstance(o["refs"],list),"only refs array")
        values=o["refs"]
        check(len(values)<=len(self.holes),"too many entries, follow count")
        for j,value in zip(self.holes,values):
            if type(value)==str and value in self.legal and value not in self.fixed:
                self.fixed[j]=value
        self.holes=[j for j,t in enumerate(self.fixed) if t is None]
        if self.holes:
            self.view.update(holes=[j+1 for j in self.holes],accepted=list(self.fixed),
                count=len(self.holes),available=[d for d in self.legal if d not in self.fixed])
            raise Invalid("fill only the missing positions indicated in holes")
        return list(self.fixed)

class Pool(base.Pool):
    def __init__(self,db,case,arm):
        q,r,plan,prior=case
        assert arm in ARMS
        if arm=="H":
            super().__init__(db,q,plan,"H",r)
        else:
            self.q,self.db,self.issues=q,db,plan["issues"]
            self.ids=list(prior)
            self.initial=len(prior)
            self.fused=list(prior)
            self.searches=[]
            self.extra=[]
        assert len(self.fused)==10 and self.fused==self.ids[:10]
    def display(self):
        return [[doc(i),*self.db.articles[d]] for i,d in enumerate(self.ids,1)]
    def view(self):
        v=[[k,title,segments(k,body)] for k,title,body in self.display()]
        return dict(question=self.q,issues=self.issues,searches=list(self.searches),documents=v)
    def result(self,ask):
        first=last=None
        chosen=[]
        reason="ok"
        try:
            view=self.view()
            first=ask("check",view,lambda o:validate_checks(o,"check",view))
            self.supplement(first)
            if self.extra:
                view=self.view()
                last=ask("verify",view,lambda o:validate_checks(o,"verify",view))
            else:
                last=first
            final=dict(question=self.q,issues=self.issues,evidence=[k[:3] for k in last],
                       initial=[doc(i) for i in range(1,11)],documents=self.display(),count=10)
            chosen=ask("rank",final,Selection(final))
        except End as e:
            reason=str(e)
        lookup={doc(i):k for i,k in enumerate(self.ids,1)}
        ranked=[lookup[d] for d in chosen]
        assert (reason=="ok" and len(set(ranked))==len(ranked)==10) or (reason!="ok" and not ranked)
        return dict(status=reason,initial=self.initial,mapping=self.ids,initial_rrf=self.fused,extra=self.extra,
            checks=first,rechecked=last,ranking=ranked,search_digests=[digest(t.encode()) for t in self.searches])
