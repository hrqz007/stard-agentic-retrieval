"""Fixed P1 plans and P2 evidence decisions. Neither step imports the answer set."""
from foundation import *
SYS=read("prompts.json")
def checked(ok,why):
    if not ok:
        raise ValueError(why)
def trim(v):
    checked(isinstance(v,str) and v.strip(),"text")
    return v.strip()
def obj(v,names):
    checked(isinstance(v,dict) and set(v)==set(names.split()),"keys")
def seq(v,a,b):
    checked(isinstance(v,list) and a<=len(v)<=b,"size")
    return v
def unique(pairs):
    x=dict(pairs)
    checked(len(x)==len(pairs),"duplicate key")
    return x
def raw(x):
    checked(x["status"]=="ok","length")
    try:
        return json.loads(x["raw"],object_pairs_hook=unique)
    except json.JSONDecodeError:
        raise ValueError("json")
def vocab(v,m,n):
    words=[trim(k) for k in seq(v,m,n)]
    checked(all(re.fullmatch("[一-鿿]+",w) and not re.search("第[零〇一二三四五六七八九十百千万两]+条",w) for w in words),"word")
    return words
def plan(q,x):
    z=raw(x)
    obj(z,"common issues")
    if z==dict(common=[],issues=[]):
        raise ValueError("empty")
    common=vocab(z["common"],1,2)
    out=[]
    seen=set()
    dup=[]
    for h,y in enumerate(seq(z["issues"],1,3),1):
        obj(y,"id anchors subject condition ask focus")
        k="I"+str(h)
        checked(trim(y["id"])==k,"id")
        a=seq(y["anchors"],1,3)
        checked(all(trim(t) and t in q for t in a),"anchor")
        words=list(dict.fromkeys(common+vocab(y["focus"],2,6)))
        w=" ".join(words)
        checked(3<=len(words)<=8 and len(w)<=120,"words")
        v={field:trim(y[field]) for field in ("subject","condition","ask")}
        if frozenset(words) in seen:
            dup.append(k)
        else:
            seen.add(frozenset(words))
            out.append(dict(id=k,anchors=a,**v,w=w))
    return out,dup
def message(k,data):
    f=SYS["plan" if k=="P" else "check"]
    u=json.dumps(data,ensure_ascii=False,separators=(",",":"))
    return pack(dict(**old.OPTIONS,max_tokens=1024 if k=="P" else 1280,
        messages=[dict(role="system",content=f),dict(role="user",content=u)]))
def window(v,db):
    parts=[]
    origin=[]
    for n,d in enumerate(v["first"][:5],1):
        title,t=db[d]
        split=len(t)>144
        slices=[[0,108],[len(t)-36,len(t)]] if split else [[0,len(t)]]
        clips=[t[a:b] for a,b in slices]
        assert "[…节选…]".join(clips)==old.clip(t,144)
        parts.append(dict(ref=f"S{n}",title=title,parts=clips,truncated=split))
        origin.append([d,slices,sha(t.encode())])
    return parts,origin
def inspect(items,window,x):
    z=raw(x)
    obj(z,"checks")
    results=[]
    db={e["ref"]:e["parts"] for e in window}
    for y,item in zip(seq(z["checks"],len(items),len(items)),items,strict=True):
        obj(y,"id state facet cites")
        checked(trim(y["id"])==item["id"],"order")
        s,t=trim(y["state"]),trim(y["facet"])
        checked(s in ("D","N","U","P"),"enum")
        if s in ("D","U"):
            checked(t==("none" if s=="D" else "uncertain"),"facet")
        else:
            checked(t in ("actor","trigger","relation","effect","definition"),"facet")
        low,high=(1,2) if s in ("D","P") else (0,int(s=="U"))
        cites=[]
        fail=False
        for c in seq(y["cites"],low,high):
            obj(c,"ref quote")
            ref=trim(c["ref"])
            checked(ref in db,"ref")
            qt=c["quote"]
            if not isinstance(qt,str) or len(re.sub(r"\s","",qt))<2 or not any(qt in segment for segment in db[ref]):
                fail=True
            else:
                cites.append([ref,qt])
        results.append(dict(id=item["id"],state="U" if fail else s,raw=s,facet=t,quote_fail=fail,cites=cites))
    return results
def route(items,checks):
    if any(z["quote_fail"] for z in checks):
        return "W0","citation"
    if any(z["state"]=="U" for z in checks):
        return "W0","uncertain"
    for s in ("N","P"):
        for z in checks:
            if z["state"]==s:
                return z["id"],s
    return "W0","allD"
def selftest():
    q="用户问题"
    def sample(key,a):
        return dict(status="ok",raw=json.dumps({key:a},ensure_ascii=False))
    y=dict(id="I1",anchors=["用户"],subject="用户",condition="未说明",ask="问题",focus=["主题","条件"])
    x=dict(status="ok",raw=json.dumps(dict(common=["检索"],issues=[y,dict(y,id="I2")])))
    plan1,dup=plan(q,x)
    assert dup==["I2"]
    for v,why in [(dict(x,raw="{}"),"keys"),(dict(x,status="ended_length"),"length")]:
        try:
            plan(q,v)
        except ValueError as e:
            assert str(e)==why
        else:
            raise AssertionError()
    for s,v in [("DP","I2"),("PN","I2"),("NN","I1"),("NU","W0"),("D","W0"),("N","I1"),("PP","I1")]:
        c=[dict(state=a,id=f"I{i+1}",quote_fail=False) for i,a in enumerate(s)]
        assert route([],c)[0]==v
    for quote,id_ in [("甲乙","I1"),("乙丙","W0")]:
        x=sample("checks",[dict(id="I1",state="P",facet="trigger",cites=[dict(ref="S1",quote=quote)])])
        audit=inspect(plan1,[dict(ref="S1",parts=["甲乙","丙丁"])],x)
        assert route(plan1,audit)[0]==id_
def prepare(v,planrow,db):
    e,source=window(v,db)
    a=[{k:w for k,w in item.items() if k!="w"} for item in planrow["items"]]
    assert a and e
    return message("C",dict(question=v["q"],issues=a,evidence=e)),e,source
def lockfiles():
    return {n:filehash(P/n) for n in ("foundation.py","planning.py","prompts.json","plan.md")}
def validate():
    pins()
    selftest()
    assert read("lock.json")["code"]==lockfiles()
def prior_plans():
    z=read("P_done.json")
    assert z["frozen"]==filehash(P/"plans.jsonl") and z["calls"]==trail("P")
    return rows("plans.jsonl")
def stage(tag,threads,live=True):
    lock=guard()
    validate()
    assert tag in ("P","C")
    output=tag+"_done.json"
    if live:
        assert not (P/output).exists()
    vs=initial()
    if tag=="P":
        jobs=[(v["i"],message("P",dict(question=v["q"]))) for v in vs]
        name="plans.jsonl"
    else:
        db=old.corpus()
        a=prior_plans()
        jobs=[(i,prepare(v,a[i],db)[0]) for i,v in enumerate(vs) if a[i]["items"] and v["first"]]
        name="decisions.jsonl"
    runjobs(tag,jobs,threads,live)
    calls={i:resolved(tag,i,b) for i,b in jobs}
    out=[]
    freq=Counter()
    for i,v in enumerate(vs):
        if tag=="P":
            try:
                items,duplicates=plan(v["q"],calls[i])
                state="ok"
            except ValueError as error:
                state=str(error)
                items,duplicates=[],[]
            freq[state]+=1
            freq["n"+str(len(items))]+=1
            out.append(dict(i=i,items=items,state=state,duplicates=duplicates,qhash=sha(v["q"].encode())))
        else:
            items=a[i]["items"]
            base=items[0]["id"] if items else "W0"
            check,origin=[],[]
            target,why="W0","invalid_P"
            if items and v["first"]:
                b,e,origin=prepare(v,a[i],db)
                try:
                    check=inspect(items,e,calls[i])
                    target,why=route(items,check)
                except ValueError as error:
                    why="format_"+str(error)
            elif items:
                why="uncertain"
            risk="yes" if why in ("P","N") else "no" if why=="allD" else "unknown"
            branch=("same" if base==target else "switch" if target!="W0" else
                "allD" if why=="allD" else "uncertain" if why=="uncertain" else "invalid")
            freq[why]+=1
            freq["branch_"+branch]+=1
            freq["risk_"+risk]+=1
            out.append(dict(i=i,b=base,t=target,why=why,risk=risk,checks=check,branch=branch,origin=origin))
    assert len(out)==N
    if live:
        summary=dict(frozen=save(name,out,True),counts=freq,calls=trail(tag),ledger=bill(),when=now())
        save(output,summary)
    else:
        assert out==rows(name) and read(output)["calls"]==trail(tag)
    print(tag,"verified",len(calls),now(),dict(freq),flush=True)
if __name__=="__main__":
    op=sys.argv[1]
    if op=="lock":
        lk=guard()
        pins()
        selftest()
        cash=checkcash()
        assert cash>35 and bill()["count"]==0
        cfg=dict(when=now(),source=KNOWN,model=old.MODEL,n=N,code=lockfiles(),carry=CARRY,
                 before=cash,upper=min(LIMIT,CARRY+cash-1))
        save("lock.json",cfg)
        for n in lockfiles():
            (P/n).chmod(0o400)
        print(cfg)
    else:
        stage(op,int(sys.argv[2]),"verify" not in sys.argv[3:])
