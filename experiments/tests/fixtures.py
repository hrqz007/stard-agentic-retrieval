"""Synthetic controls only. Run from project root with PYTHONPATH=src."""
from probe import propose,transact
from rank import fusion
from types import SimpleNamespace
q="定做商品"
orig=list(range(1,12))
other=orig[:9]+[11]
def as_rank(lst):return [[v,1.0] for v in lst]
db=SimpleNamespace(body={x:"定做" if x==10 else "商品" for x in orig})
row=dict(id=1,q=as_rank(orig),r=as_rank(other),qr=as_rank(orig),cues=[["定做",0,2,10.0],["商品",2,4,1.]])
p=propose(db,row,q,"商品",60,100)
assert p["a"] and p["pair"]["u"]==10 and p["pair"]["v"]==11
for seq,expected in ((orig[:10],True),(other,False)):
 db.rank=lambda _:as_rank(seq)
 result=transact(p,row,db,{}, {1:q},{1:"商品"})
 assert result["gate"] is expected
assert propose(db,row,q,q,60,100)["pair"] is None
row["cues"][0][-1]=0.01
assert not propose(db,row,q,"商品",60,100)["a"]
cn=0
for pos in (51,50):
 x=[v for v in range(100,100+pos-1)]+[10]
 for L in (50,100):
  val=fusion(orig,x,60,L)[1][10]
  assert abs(val-(1/70+(1/(60+pos) if pos<=L else 0)))<1e-12
  cn+=1
print("synthetic fixtures OK: positive proposal, swapped IDs, pass, reject, no trigger, negative score;",cn,"boundary checks")
