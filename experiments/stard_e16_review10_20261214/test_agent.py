"""Synthetic offline tests on live read-only index, no labels and no chat calls."""
from agent import *
from adapter16 import tests

def data(s):
    return json.loads(json.loads(s.request())["messages"][1]["content"])
def reject(s,z):
    before=s.request()
    try:
        s.act(z)
    except Invalid:
        assert before==s.request()
        return
    raise AssertionError("accepted an invalid action")

def test(db):
    tests()
    q="合同履行迟延的违约责任"
    s=Reviewed(q,db)
    assert data(s)=={"question":q}
    start=dict(tool="original",depth=50,focus="违约责任")
    refs=list(range(112,122))
    propose=dict(tool="finish",refs=refs)
    reject(s,propose)
    s.act(start)
    assert not (set(refs)&s.open)
    reject(s,dict(tool="finish",refs=refs[:-1]+[999]))
    s.act(propose)
    d=data(s)
    assert s.result is None and s.pending["auto"]==refs and d["distinct_queries"]==1
    assert d["question"]==q and set(refs)<=s.open and d["proposal"]==refs
    assert all([name,body]==list(db.articles[s.ids[r]]) for r,name,body in d["documents"])
    key=next(r for r in refs if len(db.articles[s.ids[r]][1].strip())>8)
    item=dict(ref=key,issue="合同责任",quote=db.articles[s.ids[key]][1].strip()[:8])
    reply=dict(decision="submit",checks=[item],refs=refs,gap="")
    reject(s,propose)
    reject(s,dict(reply,checks=[]))
    reject(s,dict(reply,checks=[dict(item,quote="这不是库内的法条内容")]))
    reject(s,dict(reply,checks=[dict(item,ref=145)]))
    reject(s,dict(reply,refs=refs[1:]+[145]))
    reject(s,dict(reply,refs=refs[:-1]+refs[:1]))
    again=dict(reply,decision="continue",refs=[],gap="违约金调整条件")
    reject(s,dict(again,gap=""))
    s.act(again)
    assert data(s)["must_act"] and data(s)["latest_check"]["gap"]==again["gap"]
    reject(s,propose)
    s.act(dict(tool="keywords",query="违约金调整条件",focus="违约金",depth=20))
    assert not data(s)["must_act"]
    s.act(propose)
    assert data(s)["distinct_queries"]==2 and s.pending["auto"]==[]
    s.act(dict(reply,refs=refs[::-1]))
    assert s.snapshot()["ranking"]==[s.ids[r] for r in refs[::-1]] and s.status=="confirmed"
    t=Reviewed(q,db)
    t.act(start)
    for n in range(4):
        t.act(dict(tool="read",refs=[112+n],focus="核对"))
    t.act(propose)
    assert data(t)["remaining"]==0
    reject(t,again)
    t.act(dict(reply,gap="证据不足"))
    assert t.status=="confirmed_with_gap"
    u=Reviewed(q,db)
    u.act(start)
    u.act(propose)
    u.abstain("format")
    assert u.snapshot()["ranking"]==[] and u.pending
    print(now(),"PASS full-text gate, quote checks, reopen, real tool required, reorder, stop at limit, abstain")
if __name__=="__main__":
    test(SafeLibrary())
