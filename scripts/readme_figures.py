"""Render the English and Chinese README plates from verified score and receipt data."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle, Polygon
from matplotlib.font_manager import fontManager

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "docs" / "visuals"
DEST.mkdir(exist_ok=True)
AUDIT = json.loads((ROOT / "paper/05_audit.json").read_bytes())
with (ROOT / "reproduction/replay/tables/main.csv").open(encoding="utf8") as f:
    SCORES = {r["method"]: r for r in csv.DictReader(f) if r["scope"] == "all"}
FONTS = {f.name for f in fontManager.ttflist}
CJK = next((s for s in ["Noto Sans SC", "Noto Sans CJK SC", "Microsoft YaHei", "SimHei"] if s in FONTS), None)
if CJK is None:
    raise SystemExit("Install Noto Sans SC or an equivalent CJK font to render the Chinese edition.")
LATIN = "Segoe UI" if "Segoe UI" in FONTS else "DejaVu Sans"
INK, SUB, RULE, PALE = "#102E35", "#48636B", "#D6E1E2", "#F0F6F5"
TEAL, ORANGE, BLUE, WHITE = "#007765", "#BA4A2C", "#355A9C", "#FFFFFF"
DARK, MINT, GOLD, LIGHT = "#0A3037", "#6CE1BF", "#FFC372", "#BDD8D9"

def board(h, bg=WHITE):
    global fig, ax
    fig = plt.figure(figsize=(10, h/100), dpi=200, facecolor=bg)
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0,1000), ylim=(h,0))
    ax.axis("off")

def t(x, y, text, size=16, color=INK, bold=False, align="left", mono=False):
    family = "DejaVu Sans Mono" if mono else CJK if any(ord(i)>0x2fff for i in text) else LATIN
    ax.text(x,y,text,color=color,ha=align,va="center",fontname=family,fontsize=size*.72,
            fontweight="bold" if bold else "normal")

def line(x,y,x1,y1,color=RULE,width=1):
    ax.plot([x,x1],[y,y1],color=color,lw=width*.72,solid_capstyle="butt")

def dot(x,y,r,color):
    ax.scatter([x],[y],s=(r*1.44)**2,color=color,edgecolors="none",zorder=4)

def block(x,y,w,h,c):
    ax.add_patch(Rectangle((x,y),w,h,color=c,lw=0))

def save(name):
    fig.savefig(DEST/(name+("-zh" if zh else "-en")+".png"), dpi=200)
    plt.close(fig)

def L(en,cn):return cn if zh else en

def cover():
    board(314,DARK)
    block(0,0,9,314,MINT)
    t(44,37,"STARD   /   INFORMATION RETRIEVAL",15,MINT,True,mono=True)
    t(42,93,L("Chinese Statute Retrieval","中文法条检索"),42,WHITE,True)
    t(44,147,L("From fixed pipelines to autonomous search","从固定流程到智能体自主检索"),23,WHITE)
    t(44,186,L("Tracing recall gains and ranking losses","追踪召回增益与排序损失"),20,LIGHT)
    line(44,222,956,222,"#376068")
    for i,(value,en,cn) in enumerate([("1,543","questions","道问题"),("55,348","articles","条法条"),
                                    ("9,258","ranked lists","份排名"),("4,629","agent traces","条轨迹")]):
        x=44+i*237
        if i:line(x-19,243,x-19,292,"#376068")
        t(x,264,value,29,WHITE,True)
        t(x+112,266,L(en,cn),16,LIGHT)
    t(570,34,L("Macro recall by cutoff","不同返回条数下的宏平均召回率"),16,WHITE,True)
    y=lambda n:188-(n-40)*2.85
    for val in (40,60,80):
        line(604,y(val),906,y(val),"#355962")
        t(596,y(val),f"{val}%",12,LIGHT,align="right")
    for j in [1,3,5,7,10]:t(612+(j-1)*32,202,f"k={j}",11,LIGHT,align="center")
    for m,c,lab in [("E12",LIGHT,135),("P",GOLD,102),("F",MINT,69)]:
        a=AUDIT["curves"][m]
        for j,(b,e) in enumerate(zip(a,a[1:])):line(612+j*32,y(b),644+j*32,y(e),c,2.5)
        dot(900,y(a[-1]),4,c)
        line(904,y(a[-1]),923,lab,c,1.3)
        t(930,lab,m,16,c,True)
    save("cover")

def route():
    board(316)
    t(33,34,L("Three retrieval policies","三种检索策略"),25,INK,True)
    t(968,34,L("Same corpus  /  Same output size","同一法条库   /   同样返回十条"),16,SUB,align="right")
    labels = [
      ("E12", L("Fixed","固定检索"),L("Question + rewrite","原始问题与改写"),L("Depth and keyword branches","加深检索与补充关键词"),L("Fuse two top tens","融合两组前十名")),
      ("P",L("Selective","选择性补检"),L("Question + seed","问题与初始十条"),L("Check support, expand once if needed","核查依据，按需补检一轮"),L("Rank candidates","按相关性排序")),
      ("F",L("Autonomous","自主检索"),L("Question only","仅原始问题"),L("Choose queries and depth, up to 5 calls","自主选择查询及深度，最多检索五次"),L("Rank candidates","按相关性排序"))]
    for j,((m,label,first,decision,last),c) in enumerate(zip(labels,[SUB,BLUE,TEAL])):
        y=103+81*j
        line(32,y-39,968,y-39)
        block(32,y-19,4,38,c)
        t(48,y-10,m,14,c,True,mono=True)
        t(48,y+10,label,16,c,True)
        for x,text in [(246,first),(531,decision),(808,last)]:
            t(x,y,text,15,INK,align="center")
        for x in [344,703,895]:
            line(x-6,y,x+12,y,c,1.6)
            ax.add_patch(Polygon([(x+12,y-4),(x+19,y),(x+12,y+4)],color=c,lw=0))
        t(941,y,"10",23,c,True)
    save("routes")

def scores():
    board(391)
    t(33,36,L("Recall at 5 and 10","前五与前十召回率"),25,INK,True)
    for x,label,c in [(688,"R@5",BLUE),(804,"R@10",TEAL)]:
        dot(x,37,6,c)
        t(x+14,36,label,16,c,True)
    X=lambda v:253+(v-30)*9.55
    for n in range(30,81,10):
        line(X(n),87,X(n),371,RULE)
        t(X(n),72,f"{n}%",14,SUB,align="center")
    for x,label,c in [(851,"R@5",BLUE),(954,"R@10",TEAL)]:t(x,73,label,14,c,True,"right")
    rows=[("E1","BM25","原始问题"),("E12","Fixed","固定检索"),("E12P","Seed","初始列表"),
          ("R","Rerank only","仅重排"),("P","Selective","选择性补检"),("F","Autonomous","自主检索")]
    for j,(m,en,cn) in enumerate(rows):
        y=110+47*j
        if j==5:block(22,y-21,955,42,"#E5F6F1")
        t(34,y,m,16,SUB,True,mono=True)
        t(104,y,L(en,cn),17,INK,True)
        a,b=[float(SCORES[m][k])*100 for k in ("recall5","recall10")]
        line(X(a),y,X(b),y,"#A2BAC0",4)
        dot(X(a),y,7,BLUE)
        dot(X(b),y,7,TEAL)
        t(851,y,f"{a:.2f}%",17,BLUE,True,"right")
        t(954,y,f"{b:.2f}%",17,TEAL,True,"right")
    save("scores")

def coverage():
    board(310)
    t(33,35,L("When does autonomy help?","自主检索在什么情况下有效？"),25,INK,True)
    t(967,35,L("F minus P   /   95% paired interval","自主检索减选择性补检   /   95% 配对区间"),16,SUB,align="right")
    line(33,64,967,64)
    X=lambda v:380+v*26
    for v in [-4,0,4,8,12,16]:
        line(X(v),80,X(v),248,SUB if v==0 else RULE,1.5 if v==0 else 1)
        t(X(v),265,str(v),14,SUB,align="center")
    for j,(_,_,delta,a,b) in enumerate(AUDIT["breakdown"]["P"]):
        label=[L("All questions","全部问题"),L("Incomplete","覆盖不足"),L("Complete","覆盖完整")][j]
        n=AUDIT["tables"]["3"][j+1][1]
        y=103+60*j
        t(33,y,label,17,INK,True)
        t(239,y,"n="+n,14,SUB,align="right")
        c=TEAL if delta>=0 else ORANGE
        line(X(a),y,X(b),y,c,3)
        for point in [a,b]:line(X(point),y-7,X(point),y+7,c,2)
        dot(X(delta),y,7,c)
        t(955,y,f"{delta:+.2f} pp",19,c,True,"right")
    t(538,292,L("Change in macro Recall@10 (percentage points)","宏平均前十召回率变化（百分点）"),15,SUB,align="center")
    save("coverage")

def history():
    meta=json.loads((ROOT/"evidence/summary.json").read_bytes())
    board(392)
    t(34,37,L("API request attempts","API 请求尝试次数"),25,INK,True)
    t(964,37,f"{meta['total']:,} "+L("in total","次合计"),22,TEAL,True,"right")
    for j,((k,v),en,cn) in enumerate(zip(meta["groups"].items(),
        ["Early development","Retrieval controls","Gap diagnosis","Fusion / verification","Agent pilots","Formal E18"],
        ["早期探索","检索与补检对照","证据缺口诊断","融合与验证","智能体先导实验","E18 正式实验"], strict=True)):
        y=89+j*43
        c=TEAL if j==5 else BLUE
        t(34,y,L(en,cn),16,INK,True)
        block(247,y-9,577,18,PALE)
        block(247,y-9,577*v/max(meta["groups"].values()),18,c)
        t(953,y,f"{v:,}",19,c,True,"right")
    line(33,336,967,336)
    t(34,362,L("Formal E18 only","仅 E18 正式实验"),16,INK,True)
    for x,m in [(270,"R"),(505,"P"),(740,"F")]:
        t(x,362,f"{m}    {meta['formal'][m]['attempts']:,}",18,TEAL,True,mono=True)
    save("history")

if __name__=="__main__":
    for zh in [False,True]:
        cover()
        route()
        scores()
        coverage()
        if (ROOT/"evidence/summary.json").exists():
            history()
