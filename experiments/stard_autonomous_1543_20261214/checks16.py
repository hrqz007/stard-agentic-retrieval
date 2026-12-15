from dialog16 import *

def rejected(a,op):
    state=a.request()
    try:
        a.act(op)
    except Invalid:
        assert a.request()==state
        return
    raise AssertionError("invalid operation accepted")

def check_all(db):
    q=inputs()[sample()[0]]
    sim=Session(q,db)
    assert json.loads(json.loads(sim.request())["messages"][1]["content"])==dict(question=q)
    rejected(sim,dict(tool="finish",refs=[]))
    rejected(sim,dict(tool="unlisted",query="x"))
    sim.act(dict(tool="original",depth=10,focus="原问"))
    rejected(sim,dict(tool="original",depth=10,focus="重复"))
    sim.act(dict(tool="keywords",query="民事 赔偿 损失",depth=20,focus="责任"))
    sim.act(dict(tool="deepen",round=2,depth=50,focus="扩大"))
    sim.act(dict(tool="fuse",focus="融合"))
    assert len(sim.orders)==2
    ref=next(r for r in sim.ids if r not in sim.open)
    sim.act(dict(tool="read",refs=[ref],focus="查看"))
    assert ref in sim.open and len(sim.history)==5
    rejected(sim,dict(tool="original",depth=50,focus="超限"))
    rejected(sim,dict(tool="finish",refs=[9000]))
    rejected(sim,dict(tool="finish",refs=[101]*10))
    choices=list(sim.ids)[-10:][::-1]
    sim.act(dict(tool="finish",refs=choices))
    assert sim.snapshot()["ranking"]==[sim.ids[r] for r in choices]
    sim=Session(q,db)
    sim.act(dict(tool="rewrite",depth=10,query="合同解除 责任",focus="合同"))
    ref=next(r for r in sim.open if len(db.articles[sim.ids[r]][1])>5)
    op=dict(tool="related",source=ref,query="损害赔偿",anchor="不存在的关联文字",focus="关联",depth=20)
    rejected(sim,op)
    op["anchor"]=db.articles[sim.ids[ref]][1].strip()[:5]
    sim.act(op)
    docs=json.loads(json.loads(sim.request())["messages"][1]["content"])["documents"]
    assert all(text==db.articles[sim.ids[r]][1] for r,title,text in docs if r in sim.open)
    sim.act(dict(tool="finish",refs=list(sim.ids)[:10]))
    assert sim.status=="agent"
    print(now(),"all eight tool paths, anchors, stop, invalid refs, unknown tools, duplicates and caps: OK")
if __name__=="__main__":
    check_all(Library())
