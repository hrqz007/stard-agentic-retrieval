"""Offline regression of the two error modes and unrestricted reconsideration."""
from agent18 import *

def reject(fn,*args):
    try:
        fn(*args)
    except Invalid:
        return
    raise AssertionError("accepted invalid response")

def test(db):
    cases=sources(db)
    assert all("".join(t for _,t in segments("D001",body))==body for name,body in db.articles.values())
    for k in ARMS:
        x=Pool(db,cases[586],k)
        v=dict(documents=x.display(),count=10)
        validate=Selection(v)
        keys=[doc(j) for j in range(1,11)]
        reject(validate,{"refs":keys[:5]+[367,703,705,706,725]})
        assert v["holes"]==[6,7,8,9,10] and v["accepted"][:5]==keys[:5]
        assert validate({"refs":keys[5:][::-1]})==keys[:5]+keys[5:][::-1]
        v=dict(documents=x.display(),count=10)
        reject(Selection(v),dict(refs=keys[:7]+["D007","D001:S001","D999"]))
        assert v["holes"]==[8,9,10]
        v=Pool(db,cases[745],k).view()
        items=[["direct","D001:S001",""] for _ in v["issues"]]
        y=validate_checks({"rows":items},"check",v)
        assert all(r[2]==v["documents"][0][-1][0][1] for r in y)
        for bad in (101,"D001","D999:S001","D001:S999","伪造的文段"):
            reject(validate_checks,{"rows":[["direct",bad,""]]+items[1:]},"check",v)
        reject(validate_checks,dict(rows=[["missing","",""]]+items[1:]),"check",v)
        assert not Pool(db,cases[745],k).extra
    # A simulated proposal can retain all, swap many or replace all ten.
    for n in (0,1,4,10):
        p=Pool(db,cases[431],"P")
        def fake(stage,data,validate):
            if stage=="rank":
                return validate(dict(refs=[doc(i) for i in range(1+n,11+n)]))
            z=[["direct","D001:S001",""] for _ in data["issues"]]
            if stage=="check" and n:
                z[0]=["missing","","民事合同 履行义务 期限"]
            return validate(dict(rows=z))
        ret=p.result(fake)
        assert len(set(ret["ranking"])-set(p.fused))==n and bool(ret["extra"])==bool(n)
        assert ret["status"]=="ok"
    print("PASS reconstruction; plan+initial pins; anchors; partial correction; 0/1/4/10 changes; supplemental review")
if __name__=="__main__":
    test(SafeLibrary())
