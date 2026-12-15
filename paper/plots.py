from pathlib import Path
import json
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import patches as pp
import matplotlib.pyplot as plt
from matplotlib.colors import PowerNorm,LinearSegmentedColormap
import numpy as np
base=Path(__file__).resolve().parent
data={}
for f in ['05_audit','06_data']:
    data.update(json.loads((base/(f+'.json')).read_text('utf8')))
mpl.rcParams.update({'font.family':['Times New Roman','DejaVu Serif'],'font.size':8,'mathtext.fontset':'stix',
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
    for suf,dpi in [('png',720),('svg',720)]:
        f.savefig(f'fig{n}.'+suf,dpi=dpi,facecolor='white',metadata={'Date':None})
    f.savefig(f'prev{n}.png',dpi=160,facecolor='white')
    plt.close(f)
def diagram():
    h=184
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
    box(23,160,44,'Query and\nrewrite',27)
    box(89,171,65,'Retrieve deeper',18)
    box(89,149,65,'Add keywords',18)
    box(155,171,45,'Rank 10',18)
    box(155,149,45,'Rank 10',18)
    box(219,160,59,'Fuse lists and\nreturn 10',27)
    for y in (171,149):
        arrow((45,160),(51,160),(51,y),(56.5,y))
        arrow((121.5,y),(132.5,y))
        arrow((177.5,y),(183,y),(183,160),(189.5,160))
    label(125,131,'(a) Fixed pipeline',8.5)
    for y,words in [(107,['Seed list\nof 10','Check legal\nsupport','Run extra\nqueries','Rank 10']),(45,['Original\nquestion','Choose query\nand depth','Retrieve\narticles','Rank 10'])]:
        for x,w,s in zip([23,84,149,227],[44,56,50,43],words):box(x,y,w,s)
        for left,right in [(45,56),(112,124),(174,205.5)]: arrow((left,y),(right,y))
    arrow((84,95.5),(84,82),(227,82),(227,95.5))
    label(150,88.5,'No search needed')
    label(125,70,'(b) Selective search: at most one additional round',8.5)
    arrow((149,33.5),(149,19),(84,19),(84,33.5))
    label(116,26,'Continue')
    label(189,52,'Stop')
    label(125,7,'(c) Autonomous search: up to five retrieval calls',8.5)
    save(f,1)
diagram()
f=fig(126)
a=ax(f,30,26,215,83)
x=np.arange(1,11)
a.axhline(0,color=ink,lw=.6)
for m,c,marker,ls,face,txt in [('P',blue,'o','-',blue,'vs. selective'),('E12',rust,'s','--','white','vs. fixed')]:
    y=np.array(data['curves']['F'])-data['curves'][m]
    a.plot(x,y,color=c,label=txt,marker=marker,ms=4,markerfacecolor=face,markeredgewidth=.85,ls=ls,lw=1.05)
a.set(xlim=(.7,10.3),xticks=x,ylim=(-1.25,9),yticks=range(0,10,2),
      ylabel='Recall gain (pp)',xlabel=r'Result cutoff $k$')
a.legend(loc='lower center',bbox_to_anchor=(.5,1.0),ncol=2,columnspacing=2,borderaxespad=0,handlelength=2.3,handletextpad=.5)
save(f,2)
f=fig(132)
for j,m in enumerate(['P','E12']):
    a=ax(f,30+112*j,29,105,85)
    u,l,n,lo,hi=np.array(data['breakdown'][m]).T
    assert np.allclose(u-l,n)
    x=np.arange(3)
    a.axhline(0,color=ink,lw=.6)
    b=a.bar(x-.234,u,.222,color='#75ABCC',edgecolor=blue,lw=.6,label=r'Ceiling ($\Delta U$)')
    c=a.bar(x,-l,.222,color='#FFE7CF',hatch='////',edgecolor=rust,lw=.6,label=r'Loss ($-\Delta\mathrm{Loss}$)')
    d=a.errorbar(x+.24,n,yerr=[n-lo,hi-n],fmt='D',color='black',ms=3.4,capsize=1.8,elinewidth=.8,markeredgewidth=.8,label=r'Net ($\Delta R$)')
    a.set(xticks=x,xticklabels=['All','Inc.','Full'],xlim=(-.5,2.5),ylim=(-10,30),yticks=np.arange(-10,31,10))
    a.set_xlabel(['(a) vs. selective','(b) vs. fixed'][j],labelpad=4)
    if not j:a.set_ylabel('Difference (pp)')
    else:a.tick_params(labelleft=False)
f.legend([b,c,d],[v.get_label() for v in [b,c,d]],ncol=3,loc='upper center',
    bbox_to_anchor=(.51,1.002),handletextpad=.45,columnspacing=1.1,borderaxespad=.1,handlelength=1.2)
save(f,3)
f=fig(129)
cmap=LinearSegmentedColormap.from_list('rank',['#f8fafc','#bdd7e8','#4a8dba','#123967'])
norm=PowerNorm(.36,vmin=0,vmax=1900)
for j,m in enumerate(('P','E12')):
    a=ax(f,26+125*j,29,97,97)
    a.grid(False)
    counts=np.array(data['matrix'][m])
    assert counts.sum()==2717
    for r in range(3):
        for c in range(3):
            n=counts[r,c]
            a.add_patch(pp.Rectangle((c-.5,r-.5),1,1,facecolor=cmap(norm(n)),ec='white',lw=.8))
            a.text(c,r,f'{n:,}',ha='center',va='center',fontsize=9.5,color=('white' if norm(n)>.66 else 'black'))
    labs=['Out','Below','Hit']
    a.set(xlim=(-.5,2.5),ylim=(2.5,-.5),xticks=range(3),yticks=range(3),xticklabels=labs,yticklabels=labs)
    a.set_xlabel(['(a) Selective vs. autonomous','(b) Fixed vs. autonomous'][j],labelpad=4)
    a.tick_params(length=0,pad=2)
    for edge in a.spines.values():
        edge.set_visible(True)
        edge.set_linewidth(.45)
save(f,4)
f=fig(133)
a=ax(f,32,28,215,88)
counts=np.array(data['bins'])
assert np.array_equal(counts.sum(axis=0),[2717,1905,1983,2075])
for j,(name,c,e,p) in enumerate(zip(['Fixed','Selective','Autonomous'],['#FFFFFF','#FDE4CE','#70A6CB'],['#555555',rust,blue],['','////',''])):
    a.bar(np.arange(4)+.245*(j-1),100*counts[:,j+1]/counts[:,0],.24,lw=.64,color=c,edgecolor=e,hatch=p,label=name)
a.set(ylim=(0,100),yticks=range(0,101,20),xticks=range(4),xlim=(-.51,3.51),
      xticklabels=['1–50','51–200','201+','No match'],ylabel='Top-10 hits (%)',xlabel='Best rank across the two BM25 queries')
a.legend(loc='lower center',bbox_to_anchor=(.46,1.01),ncol=3,columnspacing=1.1,handletextpad=.45,handlelength=1.45,borderaxespad=0)
save(f,5)

