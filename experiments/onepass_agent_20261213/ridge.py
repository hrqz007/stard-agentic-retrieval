"""Standardized multi-output ridge. Standard library only, Python 3.12+."""
from math import sumprod,sqrt,fsum,isfinite

def coefficients(cols,targets,penalty):
    # Cholesky of X'X + penalty I. Intercept is handled by centering.
    n=len(cols)
    L=[[0.]*n for i in range(n)]
    for i,col in enumerate(cols):
        for j in range(i+1):
            a=sumprod(col,cols[j])-sumprod(L[i][:j],L[j][:j])
            L[i][j]=sqrt(a+penalty) if i==j else a/L[j][j]
    results=[]
    for y in targets:
        rhs=[sumprod(c,y) for c in cols]
        b=[0.]*n
        for i in range(n):
            b[i]=(rhs[i]-sumprod(L[i][:i],b[:i]))/L[i][i]
        for i in reversed(range(n)):
            b[i]=(b[i]-sum(L[t][i]*b[t] for t in range(i+1,n)))/L[i][i]
        results.append(b)
    return results

def fit(x,y,d):
    assert len(x)==len(y) and len(x)>1
    n=len(x)
    norm=[]
    cols=[]
    for col in list(zip(*x))[:d]:
        u=fsum(col)/n
        sd=max(1e-9,sqrt(fsum((t-u)**2 for t in col)/n))
        z=[min(4.,max(-4.,(t-u)/sd)) for t in col]
        center=fsum(z)/n
        norm.append((u,sd,center))
        cols.append([t-center for t in z])
    intercept=[fsum(c)/n for c in zip(*y)]
    targets=[[t-u for t in col] for col,u in zip(zip(*y),intercept)]
    beta=coefficients(cols,targets,0.25*n)
    # Verify normal equation residuals with a separate Xb computation.
    if d:
        rows=list(zip(*cols))
        for b,t in zip(beta,targets):
            errors=[sumprod(r,b)-v for r,v in zip(rows,t)]
            assert max(abs(sumprod(c,errors)+.25*n*w) for c,w in zip(cols,b))<1e-6
    return dict(norm=norm,intercept=intercept,beta=beta)

def predict(model,x):
    z=[min(4.,max(-4.,(a-u)/s))-m for a,(u,s,m) in zip(x,model["norm"])]
    out=[u+sumprod(b,z) for u,b in zip(model["intercept"],model["beta"])]
    assert len(out)==4 and all(map(isfinite,out)) and out[-1]==0.
    return out

def choose(loss,cost,price):
    return min(range(4),key=lambda j:loss[j]+price*cost[j]/1000.)

def calibrate(rows,target):
    ceiling=target*sum(c[-1] for l,c in rows)
    def spend(p):
        return sum(c[choose(l,c,p)] for l,c in rows)
    if spend(0.)<=ceiling:
        return 0.
    a,b=0.,1.
    while spend(b)>ceiling:
        b*=2
        assert b<1e6
    for _ in range(38):
        mid=(a+b)/2
        if spend(mid)>ceiling:
            a=mid
        else:
            b=mid
    return b
