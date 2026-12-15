"""Offline contract tests. No model calls or relevance labels."""
from paired import *

def rejected(fn,*args):
    try:
        fn(*args)
    except Invalid:
        return
    raise AssertionError("invalid reply accepted")

def test(db):
    q="合同不能履行能否主张违约金"
    x=dict(issues=["违约责任","法定事由"],queries=["@","合同不履行 违约责任"])
    valid_plan(x,q)
    rejected(valid_plan,dict(x,queries=["@",q]),q)
    def simulate(stage,data,validate):
        d=data["documents"]
        assert data["question"]==q and all(t for _,_,t in d)
        r,_,txt=next(z for z in d if len(z[2].strip())>6)
        if stage=="rank":
            assert data["count"]==10
            rejected(validate,dict(refs=[r]*10))
            rejected(validate,dict(refs=[99999]+[a for a,_,_ in d[1:10]]))
            return validate(dict(refs=[v[0] for v in d[-10:]][::-1]))
        first=["direct",r,txt.strip()[:6],""]
        second=["missing",0,"","不可抗力 免责" if stage=="check" else ""]
        rejected(validate,dict(rows=[first]))
        rejected(validate,dict(rows=[["direct",r,"完全不存在这句话",""],second]))
        rejected(validate,dict(rows=[first,["weak",r,first[2],q]]))
        rejected(validate,dict(rows=[first,["weak",9999,first[2],"责任"]]))
        return validate(dict(rows=[first,second]))
    for arm in ARMS:
        p=Pool(db,q,x,arm,"合同 违约金 责任")
        assert len(p.view()["documents"])==p.initial and p.ids[:10]==p.fused
        y=p.result(simulate)
        assert y["status"]=="ok" and len(y["extra"])==1 and y["ranking"]==p.ids[-10:][::-1]
        assert y["checks"][1][3] and not y["rechecked"][1][3]
        assert len(p.ids)>p.initial
        z=Pool(db,q,x,arm,"合同 违约金 责任")
        z.supplement([["external",0,"",""],["direct",101,"短句示例",""]])
        assert not z.extra
        def fail(stage,data,validate):
            raise End("test")
        assert z.result(fail)["ranking"]==[]
    print("PASS: both arms, issues, fulltext, citations, gap, no gap, rerank, fail closed")
if __name__=="__main__":
    test(SafeLibrary())
