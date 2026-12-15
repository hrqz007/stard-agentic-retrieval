"""One stateless JSON action per model turn; only validated retrieval calls run."""
from library16 import *

CFG=read(P/"policy.json")
TOOLS={"original","keywords","rewrite","related","deepen","read","fuse","finish"}
DEPTH={10,20,50,100,200}
LIMIT=5
class Invalid(ValueError):
    pass
def check(cond,reason):
    if not cond:
        raise Invalid(reason)
def short(s,n):
    return isinstance(s,str) and 0<len(s.strip())<=n and len(s)<=n
def parse(raw):
    def unique(z):
        check(len(dict(z))==len(z),"duplicate key")
        return dict(z)
    try:
        return json.loads(raw,object_pairs_hook=unique)
    except (json.JSONDecodeError,TypeError):
        raise Invalid("expect JSON object")
class Session:
    def __init__(self,q,db):
        self.q=q
        self.db=db
        self.ids={}
        self.refs={}
        self.open=set()
        self.history=[]
        self.searches={}
        self.orders={}
        self.result=None
        self.error=None
        self.status=None
    def request(self):
        assert self.result is None
        data=dict(question=self.q)
        if self.history or self.error:
            data.update(remaining=LIMIT-len(self.history),history=self.history,
                documents=[[ref,self.db.articles[doc][0],self.db.articles[doc][1] if ref in self.open else None]
                           for ref,doc in self.ids.items()])
            if self.error:
                data["validation_error"]=self.error
        msg=json.dumps(data,ensure_ascii=False,separators=(",",":"))
        return pack(dict(**{k:v for k,v in CFG.items() if k!="system"},
                    messages=[dict(role="system",content=CFG["system"]),dict(role="user",content=msg)]))
    def register(self,doc):
        if doc not in self.refs:
            key=101+len(self.refs)
            self.ids[key]=doc
            self.refs[doc]=key
        return self.refs[doc]
    def merged(self):
        score=Counter()
        # Use the deepest version of each query once, including after deepen.
        for arr in self.orders.values():
            for pos,d in enumerate(arr,1):
                score[d]+=1/(60+pos)
        return sorted(score,key=lambda d:(-score[d],d))
    def finish(self,refs,status):
        self.result=[self.ids[r] for r in refs]
        self.status=status
    def fallback(self,why):
        self.finish([self.refs[d] for d in self.merged()[:10]],"fallback:"+why)
    def act(self,z):
        check(isinstance(z,dict) and isinstance(z.get("tool"),str) and z["tool"] in TOOLS,"unknown tool")
        t=z["tool"]
        n=len(self.history)+1
        check(n<=LIMIT or t=="finish","finish only")
        check(self.searches or t in ("original","rewrite","keywords"),"must search first")
        fields={"original":"depth","keywords":"query depth","rewrite":"query depth",
                "related":"query depth source anchor","deepen":"round depth","read":"refs",
                "fuse":"","finish":"refs"}
        need=set(fields[t].split())|{"tool"}
        if t!="finish":
            need.add("focus")
        check(set(z)==need,"keys: "+",".join(sorted(need)))
        if t!="finish":
            check(short(z["focus"],60),"focus length")
        if t in ("finish","read"):
            refs=z["refs"]
            check(isinstance(refs,list) and all(type(r)==int and r in self.ids for r in refs),"only retrieved refs")
            check(len(set(refs))==len(refs),"duplicate ref")
            if t=="finish":
                check(len(refs)==min(10,len(self.ids)),"submit "+str(min(10,len(self.ids)))+" distinct refs")
                self.finish(refs,"agent" if n<=LIMIT else "limit")
                return
            check(1<=len(refs)<=12,"read between 1 and 12 refs")
            self.open.update(refs)
            rec=dict(z,step=n)
        elif t=="fuse":
            check(len(self.orders)>=2,"fusion requires distinct searches")
            refs=[self.refs[d] for d in self.merged()[:20]]
            self.open.update(refs[:10])
            rec=dict(z,step=n,refs=refs)
        else:
            k=z["depth"]
            check(type(k)==int and k in DEPTH,"depth must be one of 10,20,50,100,200")
            if t=="deepen":
                old=z["round"]
                check(type(old)==int and old in self.searches,"unknown search step")
                query=self.searches[old]
            elif t=="original":
                query=self.q
            else:
                check(short(z["query"],180),"invalid query")
                query=z["query"].strip()
                if t=="related":
                    key=z["source"]
                    check(type(key)==int and key in self.open,"related source must be a read ref")
                    a=z["anchor"]
                    check(short(a,40) and len(a.strip())>=2 and a in self.db.articles[self.ids[key]][1],"anchor not in source")
                    query=a+" "+query
            terms=tuple(sorted({w for w,_,_ in rank.words(rank.normalize(query))}))
            earlier=[r["depth"] for r in self.history if r["step"] in self.searches and
                     tuple(sorted({w for w,_,_ in rank.words(rank.normalize(self.searches[r["step"]]))}))==terms]
            check(not earlier or k>max(earlier),"same tokens: increase depth or change terms")
            arr=[item[0] for item in self.db.search(query)[:k]]
            self.orders[terms]=arr
            self.searches[n]=query
            oldcount=len(self.refs)
            refs=[self.register(d) for d in arr]
            self.open.update(refs[:10])
            rec=dict(z,step=n,refs=refs,new=len(self.refs)-oldcount)
        self.error=None
        self.history.append(rec)
    def snapshot(self):
        assert self.result is not None
        assert len(set(self.result))==len(self.result)<=10 and set(self.result)<=set(self.refs)
        return dict(history=self.history,mapping=list(self.ids.values()),opened=sorted(self.open),
                    ranking=self.result,status=self.status,searches=len(self.searches))
