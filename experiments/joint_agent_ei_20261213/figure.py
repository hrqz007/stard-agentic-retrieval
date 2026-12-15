"""Render the two-column method diagram from the frozen action counts."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch

root=Path(__file__).resolve().parent
read=lambda n:json.loads((root/n).read_bytes())
a=read("frozen.json")["counts"]
d=read("design.json")
x=read("audit.json")
assert d["n"]==a["skip"]+a["keep"]+a["exchange"]+a["fallback"]
plt.rcParams.update({"font.family":"DejaVu Sans","svg.fonttype":"none","svg.hashsalt":"joint_ei_7"})
fig=plt.figure(figsize=(8.1,3.72),facecolor="white")
ax=fig.add_axes([0,0,1,1],xlim=(0,1080),ylim=(496,0))
ax.set_axis_off()
ink="#162738"
teal="#006158"
blue="#174b75"
secondary="#40576c"
rust="#963a21"

def txt(x,y,s,c=ink,size=8.3,bold=False,align="center"):
    ax.text(x,y,s,ha=align,va="center",fontsize=size,color=c,fontweight="bold" if bold else "normal")
def box(x,y,w,h,lines,c=blue,bg="#f2f7fc"):
    ax.add_patch(Rectangle((x,y),w,h,ec=c,fc=bg,lw=.9))
    for j,t in enumerate(lines):
        txt(x+w/2,y+h/2+(j-(len(lines)-1)/2)*25,t,c if j==0 else ink,8.4 if j==0 else 7.55,j==0)
def flow(pts,c=secondary):
    if len(pts)>2:
        ax.plot(*zip(*pts[:-1]),color=c,lw=1,solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch(pts[-2],pts[-1],arrowstyle="-|>",shrinkA=0,shrinkB=1,
                                lw=1,color=c,mutation_scale=8))
def heading(y,s,w):
    txt(10,y,s,ink,9.3,True,"left")
    ax.plot([w,1070],[y,y],color="#9aaebb",lw=.7)

heading(22,"A   Joint evidence selection",330)
box(10,51,212,89,["Two BM25 lists","Original and rewrite","Up to 50 from each"])
box(265,51,233,89,["Lock shared core","Fused top 10 plus","top-k intersection"])
box(541,51,233,89,["Branch protection","Reserve branch-only","slots where feasible"])
box(817,51,253,89,["Fill remaining slots","Coverage and RRF ranks","Same capacity per query"])
for start,end in [(222,265),(498,541),(774,817)]:
    flow([(start,95),(end,95)])
heading(175,"B   Optional agent review before reranking",506)
box(10,268,193,93,["Review gate",f"{d['n']:,} queries","Any eligible swap?"])
flow([(106,268),(106,220),(976,220),(976,268)])
txt(515,205,f"No: {a['skip']} pools bypass agent review",secondary,8.0,True)
flow([(203,315),(270,315)],teal)
txt(236,298,"Yes",teal,7.6,True)
box(270,268,229,93,["DeepSeek agent",f"{d['stats']['active']} queries","Up to two decisions"],teal,"#ecf8f5")
flow([(499,315),(568,315)],teal)
box(568,253,252,123,["Validate action",f"Keep: {a['keep']}",f"One-for-one swap: {a['exchange']}",f"Blocked: {a['fallback']} (keep)"],teal,"#ecf8f5")
flow([(820,315),(882,315)])
box(882,268,188,93,["Rerank once","Return up to","10 provisions"])
flow([(331,361),(331,402)],teal)
flow([(444,402),(444,361)],teal)
box(195,402,385,78,["Optional excerpt lookup",f"{a['read']} lookups; {x['checks']['longer_reads']} supplied longer text"],teal,"#ecf8f5")
txt(617,425,"Server-side constraints",rust,8.2,True,"left")
txt(617,454,"Fixed capacity; locked items cannot be removed.",ink,7.65,False,"left")
with (root/"Fig1_agent.svg").open("w",encoding="utf-8",newline="\n") as stream:
    fig.savefig(stream,format="svg",metadata={"Date":None})
fig.savefig(root/"Fig1_agent.png",dpi=450)
plt.close(fig)
