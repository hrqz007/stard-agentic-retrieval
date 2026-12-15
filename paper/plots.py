"""Redraw the six paper figures, optionally using a fresh offline export."""
import argparse
import json
from pathlib import Path

import matplotlib as mpl
mpl.use('Agg')
from matplotlib import patches as pp
import matplotlib.pyplot as plt
from matplotlib.colors import PowerNorm,LinearSegmentedColormap
import numpy as np

from matplotlib.font_manager import fontManager

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--data",type=Path,default=Path(__file__).resolve().parent / "results/figure_data.json")
parser.add_argument("--out",type=Path,default=Path("redraw"))
parser.add_argument("--lang",choices=("en","zh"),default="en")
args = parser.parse_args()
cn = args.lang == "zh"
fonts = {font.name for font in fontManager.ttflist}
families = ["Times New Roman" if "Times New Roman" in fonts else "DejaVu Serif"]
if cn or "SimSun" in fonts:
    for family in ("SimSun", "Noto Serif CJK SC", "Noto Sans CJK SC", "Noto Sans CJK JP", "Microsoft YaHei", "PingFang SC"):
        if family in fonts:
            families.append(family)
            break
    else:
        parser.error("Chinese labels require a CJK font such as Noto Sans CJK SC or SimSun.")
def t(en,zh):return zh if cn else en
data=json.loads(args.data.read_bytes())
args.out.mkdir(parents=True,exist_ok=False)
mpl.rcParams.update({'font.family':families,'font.size':8,'mathtext.fontset':'stix',
    'svg.fonttype':'path','svg.hashsalt':'en15','axes.linewidth':.6,'axes.labelsize':8,'lines.linewidth':1.1,
    'xtick.direction':'in','ytick.direction':'in','xtick.major.size':2,'ytick.major.size':2,
    'axes.axisbelow':True,'legend.frameon':False,'legend.fontsize':8,'axes.labelpad':2,
    'axes.spines.right':False,'axes.spines.top':False,'hatch.linewidth':.4})
W=250
ink='#181818'
blue='#14598c'
rust='#a64515'
def fig(h):
    return plt.figure(figsize=(W/72,h/72))
def ax(f,x,y,w,h):
    H=f.get_figheight()*72
    a=f.add_axes([x/W,y/H,w/W,h/H])
    a.grid(True,axis='y',ls=(0,(2,2)),lw=.45,color='#bfc4c9')
    return a
def save(f,n):
    for suf in ("png","svg"):
        f.savefig(args.out/f"fig{n}.{suf}",dpi=520,facecolor="white",metadata={"Date":None})
    plt.close(f)
def diagram():
    h=195
    f=fig(h)
    a=f.add_axes([0,0,1,1],xlim=(0,W),ylim=(0,h))
    a.axis('off')
    def label(x,y,s,sz=8,**kw):
        a.text(x,y,s,fontsize=sz,ha='center',va='center',linespacing=1.03,**kw)
    def box(x,y,w,s,ht=23):
        a.add_patch(pp.Rectangle((x-w/2,y-ht/2),w,ht,ec=ink,fc='white',lw=.6))
        label(x,y,s)
    def arrow(*points):
        if len(points)>2:
            a.plot(*zip(*points[:-1]),lw=.62,c=ink,solid_capstyle='butt')
        a.add_patch(pp.FancyArrowPatch(points[-2],points[-1],arrowstyle='-|>',mutation_scale=6.3,
            linewidth=.62,shrinkA=0,shrinkB=.15,color=ink))
    box(23,171,44,t('Base\npool','基础\n候选集'),27)
    box(89,182,65,t('Deepen search','提高深度'),18)
    box(89,160,65,t('Add keywords','补充关键词'),18)
    for y in (182,160):
        box(155,y,45,t('Rerank','重排'),18)
        arrow((45,171),(51,171),(51,y),(56.5,y))
        arrow((121.5,y),(132.5,y))
        arrow((177.5,y),(183,y),(183,171),(189.5,171))
    box(219,171,59,t('RRF\nTop 10','融合后\n取前 10 条'),27)
    label(125,141,t('(a) Fixed schedule: two independent branches','(a) 固定检索：两个分支分别扩展'),8.5)
    for y,words in [(116,[t('Seed list\nof 10','初始列表\n10 条'),t('Check\nsupport','核查依据'),t('Search and\nrecheck','补检并\n重新核查'),t('Rank 10','选排 10 条')]),(46,[t('Original\nquestion','原问题'),t('Select query\nand depth','选择查询\n与深度'),t('Retrieve\narticles','检索法条'),t('Rank 10','选排 10 条')])]:
        for x,w,s in zip([23,84,149,225],[44,56,50,47],words):box(x,y,w,s)
        for left,right in [(45,56),(112,124),(174,201.5)]:arrow((left,y),(right,y))
    arrow((84,104.5),(84,90),(225,90),(225,104.5))
    label(150,96.5,t('No search needed','无需补检'))
    label(125,76,t('(b) Selective search: at most one supplementary round','(b) 选择性补检：至多补检 1 轮'),8.5)
    arrow((149,34.5),(149,19),(84,19),(84,34.5))
    label(116,26,t('Continue','继续'))
    label(188,53,t('Stop','停止'))
    label(125,7,t('(c) Autonomous search: up to 5 searches and 2 checks','(c) 自主检索：至多检索 5 次、核查 2 次'),8.5)
    save(f,1)

diagram()
f=fig(126)
a=ax(f,30,26,215,83)
x=np.arange(1,11)
a.axhline(0,color=ink,lw=.6)
for m,c,marker,ls,face,txt in [('P',blue,'o','-',blue,t('vs. selective','相对选择性补检')),('E12',rust,'s','--','white',t('vs. fixed','相对固定检索'))]:
    y=np.array(data['curves']['F'])-data['curves'][m]
    a.plot(x,y,color=c,label=txt,marker=marker,ms=4,markerfacecolor=face,markeredgewidth=.85,ls=ls,lw=1.05)
a.set(xlim=(.7,10.3),xticks=x,ylim=(-2,9),yticks=range(-2,10,2),
      ylabel=t('Recall gain (pp)','召回率差值（百分点）'),xlabel=t(r'Result cutoff $k$','返回条数 k'))
a.legend(loc='lower center',bbox_to_anchor=(.5,1.0),ncol=2,columnspacing=2,borderaxespad=0,handlelength=2.3,handletextpad=.5)
save(f,2)
f=fig(132)
for j,m in enumerate(['P','E12']):
    a=ax(f,30+112*j,29,105,85)
    u,l,n,lo,hi=np.array(data['breakdown'][m]).T
    assert np.allclose(u-l,n)
    x=np.arange(3)
    a.axhline(0,color=ink,lw=.6)
    b=a.bar(x-.234,u,.222,color='#75ABCC',edgecolor=blue,lw=.6,label=t(r'Ceiling ($\Delta U$)','上限变化 (ΔU)'))
    c=a.bar(x,-l,.222,color='#FFE7CF',hatch='////',edgecolor=rust,lw=.6,label=t(r'Shortfall ($-\Delta S$)','缺口变化 (−ΔS)'))
    d=a.errorbar(x+.24,n,yerr=[n-lo,hi-n],fmt='D',color='black',ms=3.4,capsize=1.8,elinewidth=.8,markeredgewidth=.8,label=t(r'Net ($\Delta R$)','净增益 (ΔR)'))
    a.set(xticks=x,xticklabels=t(['All','Inc.','Full'],['全部','不完整','完整']),xlim=(-.5,2.5),ylim=(-10,30),yticks=np.arange(-10,31,10))
    a.set_xlabel(t(['(a) vs. selective','(b) vs. fixed'],['(a) 相对选择性补检','(b) 相对固定检索'])[j],labelpad=4)
    if not j:a.set_ylabel(t('Difference (pp)','差值（百分点）'))
    else:a.tick_params(labelleft=False)
f.legend([b,c,d],[v.get_label() for v in [b,c,d]],ncol=3,loc='upper center',
    bbox_to_anchor=(.51,1.002),handletextpad=.45,columnspacing=1.1,borderaxespad=.1,handlelength=1.2)
save(f,3)
f=fig(133)
cmap=LinearSegmentedColormap.from_list('rank',['#f8fafc','#bdd7e8','#4a8dba','#123967'])
norm=PowerNorm(.36,vmin=0,vmax=1900)
for j,m in enumerate(('P','E12')):
    a=ax(f,32+125*j,28,91,91)
    a.grid(False)
    counts=np.array(data['matrix'][m])
    assert counts.sum()==2717
    for r in range(3):
        for c in range(3):
            n=counts[r,c]
            a.add_patch(pp.Rectangle((c-.5,r-.5),1,1,facecolor=cmap(norm(n)),ec='white',lw=.8))
            a.text(c,r,f'{n:,}',ha='center',va='center',fontsize=9.5,color=('white' if norm(n)>.66 else 'black'))
    labs=t(['Out','Miss','Hit'],['未见','落选','命中'])
    a.set(xlim=(-.5,2.5),ylim=(2.5,-.5),xticks=range(3),yticks=range(3),xticklabels=labs,yticklabels=labs)
    a.set_xlabel(t('Autonomous','自主检索'),labelpad=3)
    a.set_ylabel(t(['(a) Selective','(b) Fixed'],['(a) 选择性补检','(b) 固定检索'])[j], labelpad=2)
    a.tick_params(length=0,pad=2)
    for edge in a.spines.values():
        edge.set_visible(True)
        edge.set_linewidth(.45)
save(f,4)
f=fig(133)
a=ax(f,32,28,215,88)
counts=np.array(data['bins'])
assert np.array_equal(counts.sum(axis=0),[2717,1905,1983,2075])
for j,(name,c,e,p) in enumerate(zip(t(['Fixed','Selective','Autonomous'],['固定检索','选择性补检','自主检索']),['#FFFFFF','#FDE4CE','#70A6CB'],['#555555',rust,blue],['','////',''])):
    a.bar(np.arange(4)+.245*(j-1),100*counts[:,j+1]/counts[:,0],.24,lw=.64,color=c,edgecolor=e,hatch=p,label=name)
a.set(ylim=(0,100),yticks=range(0,101,20),xticks=range(4),xlim=(-.51,3.51),
      xticklabels=['1–50','51–200','201+',t('No match','无匹配')],ylabel=t('Top-10 hits (%)','前 10 位命中比例 (%)'),xlabel=t('Best rank across the two BM25 queries','两个 BM25 查询中的较好排名'))
a.legend(loc='lower center',bbox_to_anchor=(.46,1.01),ncol=3,columnspacing=1.1,handletextpad=.45,handlelength=1.45,borderaxespad=0)
save(f,6)
# Use the same two-decimal plotting precision as the manuscript; raw values are in the JSON.
groups=data["pool_size"]
def series(metric):
    return [round(row[metric],2) for row in groups]
f=fig(143)
a=ax(f,32,28,214,90)
x=np.arange(4)
a.axhline(0,color=ink,lw=.6)
for j,(name,v,c,e,h) in enumerate([
    (t('Autonomous shortfall','自主检索缺口'),series('F'),'#8cbbd7',blue,''),
    (t('Selective shortfall','选择性补检缺口'),series('P'),'#FDE4CE',rust,'////')]):
    a.bar(x+(j-.5)*.25,v,.235,color=c,edgecolor=e,hatch=h,lw=.65,label=name)
a.scatter(x+.31,series('gain'),marker='D',s=16,c='black',label=t('Net gain','净增益'),zorder=5)
a.set(ylim=(-2,9),yticks=range(-2,9,2),xlim=(-.5,3.52),xticks=x,
      xticklabels=[f"{row['low']}–{row['high']}" for row in groups],ylabel=t('Percentage points','百分点'),xlabel=t('Articles in the autonomous pool','自主检索最终候选集中的法条数'))
a.legend(loc='lower center',bbox_to_anchor=(.46,1.01),ncol=3,columnspacing=.9,handletextpad=.4,handlelength=1.2,borderaxespad=0,fontsize=7.7)
save(f,5)

