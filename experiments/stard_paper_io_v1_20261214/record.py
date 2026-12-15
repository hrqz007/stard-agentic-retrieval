"""Adapter around frozen decisions. Nothing here supplies a network transport."""
import hashlib
import json

from schema import N, baselines, load, number, require, validate
from vault import MODEL, commit


class Pending(RuntimeError):
    """Missing receipt: block public export; never silently retry an uncertain debit."""


class Calls:
    def __init__(self, af, folder, qid, arm, transport):
        self.af, self.folder = af, folder
        self.qid, self.arm, self.send = qid, arm, transport
        self.events = []
        self.paths = []

    def get(self, stage, turn, body):
        cfg=json.loads(body)
        require(cfg["model"]==MODEL and cfg["thinking"]=={"type":"enabled"} and
                cfg["reasoning_effort"]=="high" and cfg["max_tokens"]==(12288 if turn==1 else 16384),
                "unexpected model configuration")
        digest=hashlib.sha256(body).hexdigest()
        key=f"{self.arm}_{stage}_{turn}"
        file=self.folder/(key+".json")
        sent=file.with_suffix(".sent")
        if not file.exists():
            if self.send is None:
                raise Pending("missing receipt: "+key)
            try:
                with sent.open("xb") as fp:
                    fp.write(digest.encode())
            except FileExistsError:
                raise Pending("unreconciled request: "+key) from None
            receipt=self.send(self.qid,key,body)
            if receipt.get("status") not in ("ok","ended_length"):
                raise Pending("unresolved transport: "+key)
            # Persist only the final JSON text, never response headers or reasoning.
            record={k:receipt[k] for k in ("model","payload","status","raw","reasoning_signal","attempts")}
            commit(file,record)
        rec=load(file)
        require(sent.read_text()==digest==rec["payload"],"changed request")
        require(rec["model"]==MODEL and rec["status"] in ("ok","ended_length")
                and type(rec["raw"]) is str and type(rec["reasoning_signal"]) is bool,
                "bad or incomplete receipt")
        number(rec["attempts"],1,4)
        self.paths.append(key)
        return rec

    def __call__(self,stage,data,validator):
        req=self.af.base.request if stage=="plan" else self.af.request
        error=""
        counter=[stage,0,0,0]
        self.events.append(counter)
        for turn in (1,2):
            rec=self.get(stage,turn,req(stage,data,error))
            counter[1]=turn
            counter[2]+=rec["attempts"]
            if rec["status"]!="ok":
                error=rec["status"]
                continue
            try:
                z,fixes=self.af.normalize_action(rec["raw"])
                counter[3]+=len(fixes)
                return validator(z)
            except self.af.Invalid as exc:
                error=str(exc)
        raise self.af.End(stage+":"+error)


class Observe:
    """Observe P's actual retrievals, including hits already present in the seed."""
    def __init__(self, db):
        self.db,self.articles,self.steps=db,db.articles,[]

    def search(self, q):
        hits=self.db.search(q)
        self.steps.append([d for d,_ in hits[:30]])
        return hits


def anchor(key, ids):
    d,s=key.split(":")
    i=number(int(d[1:]),1,len(ids))
    return [ids[i-1],int(s[1:])]


def state(op, checks, ids):
    return dict(op=op,rows=[[row[0],*(anchor(row[1],ids) if row[1] else [None,None])]
                            for row in checks])


def item(calls, events, ranking, stop="fixed"):
    return dict(status="invalid" if stop=="invalid" else "ok",ranking=ranking,
                trace=dict(stop=stop,events=events,calls=calls.events))


def assisted(af,db,q,seed,p,r):
    try:
        plan=p("plan",dict(question=q),lambda x:af.base.valid_plan(x,q))
    except af.End:
        return item(p,[],[],"invalid"),item(r,[],[],"invalid")
    spy=Observe(db)
    issues=dict(issues=plan["issues"])
    obj=af.e.Pool(spy,(q,None,issues,seed),"P")
    outcome=obj.result(p)
    checks=outcome["checks"]
    if not checks:
        require(outcome["status"]!="ok","missing initial checks")
        return item(p,[],[],"invalid"),item(r,[],[],"invalid")
    shared=state("check",checks,seed)
    events=[shared]
    mapping=list(seed)
    for info,ids in zip(outcome["extra"],spy.steps,strict=True):
        fresh=[d for d in ids if d not in mapping]
        require(info["count"]==len(fresh),"new candidate count")
        mapping.extend(fresh)
        events.append(dict(op="supplement",link=info["issue"],depth=30,ids=ids))
    require(mapping==outcome["mapping"],"P retrieval drift")
    if spy.steps and outcome["rechecked"]:
        events.append(state("verify",outcome["rechecked"],mapping))
    pres=item(p,events,outcome["ranking"],"fixed" if outcome["status"]=="ok" else "invalid")
    # Rebuild R from the initial check only; no later queries or expanded pool.
    original=af.e.Pool(db,(q,None,issues,seed),"P")
    data=dict(question=q,issues=issues["issues"],evidence=[x[:3] for x in checks],
              initial=[af.doc(i) for i in range(1,11)],documents=original.display(),count=10)
    try:
        refs=r("rank",data,af.Selection(data))
        rres=item(r,[shared],[seed[int(k[1:])-1] for k in refs])
    except af.End:
        rres=item(r,[shared],[],"invalid")
    return pres,rres


def free(af,db,q,f):
    outcome=af.Free(db,q).run(f)
    mapping=outcome["mapping"]
    events=[]
    for row in outcome["history"]:
        op=row["tool"]
        if op=="audit":
            events.append(state(op,row["rows"],mapping))
            continue
        link=anchor(row["source"],mapping) if op=="related" else row.get("step")
        ids=[mapping[int(k[1:])-1] for k in row["refs"]]
        events.append(dict(op=op,link=link,depth=row["depth"],ids=ids))
    observed=list(dict.fromkeys(d for event in events for d in event.get("ids",[])))
    require(observed==mapping,"F retrieval drift")
    return item(f,events,outcome["ranking"],outcome["stop"])


def collect(run,af,db,i,question,seed,transport=None):
    number(i,0,N-1)
    # A finished record is replay-only even if receipt files are subsequently lost.
    target=run/"records"/f"{i}.json"
    if target.exists():
        transport=None
    folder=run/"calls"/str(i)
    if transport is not None:
        folder.mkdir(parents=True,mode=0o700,exist_ok=True)
    handlers={a:Calls(af,folder,i,a,transport) for a in ("P","R","F")}
    p,r=assisted(af,db,question,baselines(seed)["E12P"],handlers["P"],handlers["R"])
    f=free(af,db,question,handlers["F"])
    known={key+suffix for h in handlers.values() for key in h.paths for suffix in (".sent",".json")}
    require(known=={path.name for path in folder.iterdir()},"orphan or pending receipt")
    row=dict(qid=i,seed=seed,P=p,R=r,F=f)
    validate(row)
    if transport is not None:
        commit(target,row)
    require(load(target)==row,"record does not match receipts")
    return row
