"""E12P: keep E7 top 5 verbatim, then take the first five other IDs from E12."""
from fuse import *

def protected(live=False):
    xs=process(False)
    scope=dict(code=sha(P/"protect.py"),old=sha(P/"list_lock.json"),audit=sha(P/"audit.json"))
    if live:
        save("protect_lock.json",dict(at=now(),scope=scope))
    assert read(P/"protect_lock.json")["scope"]==scope
    result=[]
    for i,v in enumerate(xs):
        r={"i":i}
        for k in ["ids","strict"]:
            x=v[k]
            prefix=x["T"][:5]
            y=(prefix+[d for d in x["R"] if d not in prefix])[:10]
            assert len(set(y))==len(y)==10 and y[:5]==prefix
            r[k]=y
        result.append(r)
    if live:
        h=save("protected.jsonl",result,True)
        save("protect_done.json",dict(at=now(),n=N,pred=h,lock=sha(P/"protect_lock.json"),fee=0))
    z=read(P/"protect_done.json")
    assert z["lock"]==sha(P/"protect_lock.json") and z["pred"]==sha(P/"protected.jsonl")
    assert result==rows(P/"protected.jsonl")
    return xs,result

if __name__=="__main__":
    protected(True)
    print(now(),read(P/"protect_done.json"))
