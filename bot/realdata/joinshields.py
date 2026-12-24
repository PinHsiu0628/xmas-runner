"""Put pieces back together that were cut between a shield and what it is for (12/24: in all recordings the human ran
through the tight wall pairs still carrying the shield picked up ~70 m earlier).   python realdata/joinshields.py   (safe to run again)"""
import json,os
H=os.path.dirname(os.path.abspath(__file__));p=H+'/course.json';D=json.load(open(p));P=D['pieces'];n=D['n'];L,N=P[:n],P[n:];K=5*23
def tight(q):
    """metres of the first two rows with > 0.8 u to go between them in < 6 m (no player can)"""
    rows={}
    for k,m,a,b in q['objects']:
        if k in('wall','spikes','fence','ice'): rows.setdefault(round(m*2)/2,[]).append((a,b))
    def free(m):
        g=[];x=-.9
        for a,b in sorted(rows[m]):
            if a-.13>x: g.append((x,a-.13))
            x=max(x,b+.13)
        return g+([(x,.9)] if x<.9 else [])
    ms=sorted(rows)
    return [a for a,b in zip(ms,ms[1:]) if b-a<=6 and min([max(0,y[0]-x[1],x[0]-y[1]) for x in free(a) for y in free(b)],default=9)>.8]
import numpy as np
from objects import comps
O=json.load(open(H+'/objects.json'));SH={}
def shields(n):                                          # as in shields.py
    if n not in SH:
        z=np.load(f'{H}/maps/{n}.npz');om,cm,us,m0,res=z['om'],z['cm'].astype(int),z['us'],float(z['m0']),float(z['res']);SH[n]=[]
        for r,c in comps((om[:,1]>110)&(np.abs(us)<1.12)):
            x=cm[r,c]
            if len(r)>=25 and ((x[:,0]-x[:,2]>50)&(x[:,1]-x[:,2]>25)).mean()>=.45: SH[n].append((m0+r.min()*res,float(us[c].min()),float(us[c].max())))
    return SH[n]
out=[];lost=[]
for q in L:
    g,a=q['from'].split('@');a=float(a);t=tight(q)
    if t and not any(o[0]=='shield' and 0<t[0]-o[1]<K for o in q['objects']):
        r=out[-1] if out else None
        if r:
            g1,a1=r['from'].split('@');a1=float(a1);s=[o[1] for o in r['objects'] if o[0]=='shield']
            if g1==g and abs(a1+r['len']-a)<1 and s and a+t[0]-(a1+s[-1])<K:
                r['objects']+=[[o[0],round(o[1]+a-a1,1),*o[2:]] for o in q['objects']];r['len']=a+q['len']-a1;r['joined']=1;continue
        s=[x for x in shields(g) if 0<a+t[0]-x[0]<K]
        if s:                                            # the piece before it is not in the list: start at the shield instead
            b=round(s[-1][0]-12);ob=[[o[0],round(o[1]-b,1),*o[2:]] for o in O[g] if b<=o[1]<a and not(o[0]=='can' and abs(o[1]-s[-1][0])<3 and o[2]<s[-1][2] and o[3]>s[-1][1])]
            out.append({**q,'from':f'{g}@{b}','len':a+q['len']-b,'joined':2,'objects':ob+[['shield',round(s[-1][0]-b,1),round(s[-1][1],2),round(s[-1][2],2)]]+[[o[0],round(o[1]+a-b,1),*o[2:]] for o in q['objects']]});continue
        lost.append((q['from'],t[0]))
    out.append(dict(q))
print(len(L),'pieces ->',len(out),'; joined',sum('joined' in q for q in out),'; tight pairs without a shield before them:',lost)
D['pieces']=out+N;D['n']=len(out);D['named']={k:v-n+len(out) for k,v in D['named'].items()};json.dump(D,open(p,'w'))
