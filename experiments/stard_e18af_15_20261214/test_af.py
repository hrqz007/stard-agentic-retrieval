"""Scripted tools for protocol tests only. No remote calls or score inputs."""
from agent_af import *

def invalid(fn,x):
    try:
        fn(x)
    except Invalid:
        return
    raise AssertionError("should reject")
def test(db):
    q="合同约定交付义务没有履行"
    def simulate(script):
        steps=iter(script)
        def act(stage,data,parse):
            assert data["question"]==q
            if stage=="action1":
                assert data==dict(question=q)
                invalid(parse,dict(tool="finish"))
                invalid(parse,dict(tool="related",depth=20,source="D001:S001",query="合同"))
                invalid(parse,dict(tool="deepen",step=1,depth=20))
            if stage.startswith("audit"):
                invalid(parse,dict(rows=[["direct","D999:S999",""]]))
                return parse(dict(rows=[["direct","D001:S001",""]]))
            if stage=="free_rank":
                refs=[z[0] for z in data["documents"]][:10]
                invalid(parse,dict(refs=refs[:8]+["D999",703]))
                return parse(dict(refs=refs[8:]))
            return parse(next(steps))
        result=Free(db,q).run(act)
        assert result["ranking"]==result["mapping"][:10] and result["status"]=="ok" and next(steps,None) is None
        return result
    a=simulate([dict(tool="original",depth=20),dict(tool="finish")])
    assert a["stop"]=="autonomous" and not a["audits"] and a["search_count"]==1
    b=simulate([dict(tool="keywords",query="违约责任 合同",depth=10),dict(tool="audit",issues=["违约责任"]),
        dict(tool="deepen",step=1,depth=30),dict(tool="related",source="D001:S001",query="赔偿",depth=20),
        dict(tool="rewrite",query="延迟交付 违约金",depth=50),dict(tool="finish")])
    assert b["stop"]=="autonomous" and len(b["audits"])==1 and b["search_count"]==4
    c=simulate([dict(tool="original",depth=200)])
    assert c["stop"]=="limit" and len(c["mapping"])==MAX_DOCS
    d=simulate([dict(tool="original",depth=10)]+[dict(tool="deepen",step=1,depth=k) for k in [20,30,50,100]])
    assert d["stop"]=="limit" and d["search_count"]==5
    for i,case in sources(db).items():
        p=Planned(db,*case)
        assert 10<=p.initial<=110 and p.issues==case[1]["issues"]
    print(now(),"PASS: question only, early stop, audit, anchors, invalid IDs, expand, all caps, planned pools")
if __name__=="__main__":
    test(SafeLibrary())
