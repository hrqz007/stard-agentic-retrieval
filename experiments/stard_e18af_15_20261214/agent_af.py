"""Two additional arms. Read no results or labels when constructing model inputs."""
from pathlib import Path
import hashlib,json,sys

ROOT=Path(__file__).resolve().parent
B=ROOT.parent
E18=B/"stard_e18_e12p15_20261214"
PREV=B/"stard_e18r_rerank15_20261214"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

assert __debug__ and sha(E18/"FINAL.sha256")=="1d80d9df5a4bd738b58d4d42303079c0e8705179b22a19d43f5a47a7fa0bb1fe"
PIN="5a65929b060f1a802cbdd68b001be995322b069bc45b0b8c6751a5ee3bf26076"
assert sha(PREV/"FINAL.sha256")==PIN
def entries(d):
    return {n:h for h,n in (s.split() for s in (d/"FINAL.sha256").read_text().splitlines())}
E18HASH=entries(E18)
LAST=entries(PREV)
assert sha(PREV/"sealed.json")==LAST["sealed.json"]
for name in ("agent18.py","prompts.json"):
    assert sha(E18/name)==E18HASH[name]
sys.path.insert(0,str(E18))
import agent18 as e
from agent18 import (base,IDS,SafeLibrary,End,Invalid,Selection,read,rows,now,save,pack,digest,terms,normalize_action,
                     check,short,doc,segments,manifest)
from library16 import inputs
ARMS=("A","F")
SLOTS=("check","verify","rank",*[f"action{j}" for j in range(1,8)],"audit1","audit2","free_rank")
POLICY=read(ROOT/"free.json")
MAX_Q,MAX_A,MAX_DOCS=5,2,200
def sources(db):
    qs=inputs()
    cases={}
    for i in IDS:
        f=e.PREV/f"P_{i}.json"
        assert sha(f)==e.LAST[f.name]
        x=read(f)
        assert x["i"]==i and digest(base.request("plan",dict(question=qs[i])))==x["log"][0]["payload"]
        cases[i]=(qs[i],base.valid_plan(x["plan"],qs[i]))
    return cases
class Planned(e.Pool):
    def __init__(self,db,q,plan):
        base.Pool.__init__(self,db,q,plan,"A",None)
        assert len(self.fused)==10 and self.ids[:10]==self.fused

def request(stage,data,retry=""):
    assert stage in SLOTS
    if stage in e.SLOTS:
        return e.request(stage,data,retry)
    if stage.startswith("audit"):
        return e.request("verify",data,retry)
    cfg={k:v for k,v in e.CFG.items() if k!="system"}
    cfg["max_tokens"]=16384 if retry else 12288
    task=e.PROMPT["common"]+"\n"
    task+=e.PROMPT["repair"] if "holes" in data else POLICY["rank" if stage=="free_rank" else "route"]
    if retry:
        task+="\n上次输出未通过校验，只提交符合规则的 JSON。"+retry
    return pack(dict(**cfg,messages=[dict(role="system",content=task),dict(role="user",
        content=json.dumps(data,ensure_ascii=False,separators=(",",":")))]))

class Free:
    def __init__(self,db,question):
        self.db=db
        self.q=question
        self.history=[]
        self.ids=[]
        self.lookup={}
        self.searches={}
        self.audits=[]
        self.initial=0
    def display(self,indexed=True):
        result=[]
        for j,d in enumerate(self.ids,1):
            t,b=self.db.articles[d]
            key=doc(j)
            result.append([key,t,segments(key,b) if indexed else b])
        return result
    def view(self):
        if not self.history:
            return {"question":self.q}
        return dict(question=self.q,history=self.history,documents=self.display(),
            remaining=dict(search=MAX_Q-len(self.searches),audit=MAX_A-len(self.audits),documents=MAX_DOCS-len(self.ids)))
    def validate(self,z):
        fields={"original":"depth","keywords":"depth query","rewrite":"depth query",
                "related":"depth query source","deepen":"depth step","audit":"issues","finish":""}
        check(isinstance(z,dict) and isinstance(z.get("tool"),str) and z["tool"] in fields,"choose one listed tool")
        tool=z["tool"]
        check(set(z)=={"tool",*fields[tool].split()},"check tool parameters: "+fields[tool])
        if tool=="finish":
            check(self.ids,"retrieve documents first")
            return z,None
        if tool=="audit":
            issues=z["issues"]
            check(self.ids and len(self.audits)<MAX_A,"audit unavailable")
            check(isinstance(issues,list) and 1<=len(issues)<=3 and all(short(a,45) for a in issues)
                  and len(set(issues))==len(issues),"1-3 different issues, 1-45 chars")
            return z,None
        k=z["depth"]
        check(type(k)==int and k in (10,20,30,50,100,200),"invalid depth")
        check(len(self.searches)<MAX_Q and len(self.ids)<MAX_DOCS,"search limit")
        if tool=="original":
            q=self.q
        elif tool=="deepen":
            s=z["step"]
            check(type(s)==int and s in self.searches,"choose a previous search step")
            q=self.searches[s]
        else:
            check(short(z["query"],100),"need a search query of 1-100 chars")
            q=z["query"].strip()
            if tool=="related":
                spans={s:t for _,_,xs in self.display() for s,t in xs}
                check(isinstance(z["source"],str) and z["source"] in spans,"need displayed Dxxx:Sxxx")
                q=spans[z["source"]]+" "+q
        bag=terms(q)
        check(bag,"empty query")
        for s,old in self.searches.items():
            if terms(old)==bag:
                check(k>self.history[s-1]["depth"],"same terms: increase depth or use new terms")
        return z,q
    def run(self,ask):
        status="ok"
        reason="limit"
        ranked=[]
        try:
            for step in range(1,MAX_Q+MAX_A+1):
                if len(self.ids)>=MAX_DOCS or len(self.searches)==MAX_Q:
                    break
                z,q=ask(f"action{step}",self.view(),self.validate)
                tool=z["tool"]
                if tool=="finish":
                    reason="autonomous"
                    break
                if tool=="audit":
                    v=dict(question=self.q,issues=z["issues"],searches=list(self.searches.values()),documents=self.display())
                    result=ask("audit"+str(len(self.audits)+1),v,lambda o:e.validate_checks(o,"verify",v))
                    self.audits.append(result)
                    row=dict(z,turn=step,rows=[w[:3] for w in result])
                else:
                    self.searches[step]=q
                    before=len(self.ids)
                    refs=[]
                    for d,_ in self.db.search(q)[:z["depth"]]:
                        if d not in self.lookup:
                            if len(self.ids)==MAX_DOCS:
                                break
                            self.ids.append(d)
                            self.lookup[d]=doc(len(self.ids))
                        refs.append(self.lookup[d])
                    row=dict(z,turn=step,refs=refs,new=len(self.ids)-before)
                    if len(self.searches)==1:
                        self.initial=len(self.ids)
                self.history.append(row)
            if not self.ids:
                raise End("empty")
            final=dict(question=self.q,history=self.history,documents=self.display(False),count=min(10,len(self.ids)))
            refs=ask("free_rank",final,Selection(final))
            ranked=[self.ids[int(key[1:])-1] for key in refs]
            assert len(set(ranked))==len(ranked)==min(10,len(self.ids))
        except End as err:
            status=str(err)
            reason="invalid"
        return dict(status=status,stop=reason,history=self.history,initial=self.initial,mapping=self.ids,
                    ranking=ranked,search_count=len(self.searches),audits=self.audits)
