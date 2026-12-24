"""Does the danger map know, in the App, when an obstacle still hurts? For each real hit (keyframes.csv) and every picture
0.15-0.7 s before it: when the map says the danger at the place he was hit starts and ends, against the moment the battery
fell (video clock, s; the display may lag the touch). End before 0 = the map lets him in too early.   python hitbias.py [XR_X=1 ...]"""
import csv,os,sys
import numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
import apptest
from deaths import pts
import brain
def grid(n):
    st=np.concatenate([np.arange(0,brain.HZ2_T1+1e-9,brain.HZ2_DT1),np.arange(brain.HZ2_T1+.1,2+1e-9,.1)]);assert len(st)==n,(len(st),n);return st
env=dict(kv.split('=',1) for kv in sys.argv[1:]);env.setdefault('XR_IMIT','0');D={};S=[];E=[]
for k in csv.DictReader(open(B+'/validation/keyframes.csv')):
    g,th=k['game'],float(k['t_video_s'])
    if g not in D: D[g]=(apptest.collect_cached(f'{B}/recordings/{g}',B+'/brain.py',env),pts(g))
    d,V=D[g];col=lambda u:int(np.clip(round((u-d['U0'])/d['DU']),0,d['NC']-1));R=[r for r in d['rows'] if 'u' in r and r.get('hz') is not None and r.get('pst') is not None]
    at=[r for r in R if abs(V[min(r['v'],len(V)-1)]-th)<.06]
    if not at: print(g,th,'no plan there');continue
    uh=float(np.median([r['u'] for r in at]));o=[]
    for r in R:
        dt=th-V[min(r['v'],len(V)-1)]
        if not .15<dt<.7: continue
        hz=np.asarray(r['hz'],float);c=col(uh);h=hz[:,max(0,c-3):c+4].max(1);st=grid(len(h))+r['lat']-dt
        near=np.flatnonzero((h>.3)&(st>-.45)&(st<.35))
        if len(near):
            # the run of danger nearest to the hit
            runs=np.split(near,np.flatnonzero(np.diff(near)>1)+1);q=min(runs,key=lambda q:min(abs(st[q])) if not(st[q[0]]<=0<=st[q[-1]]) else 0);o.append((dt,st[q[0]],st[q[-1]]))
    if not o: print(g,th,k['hit_by'],'map saw nothing at u %.2f'%uh);continue
    o=np.array(o);S.append(np.median(o[:,1]));E.append(np.median(o[:,2]));print(g,k['metres'],k['hit_by'].ljust(6),'u %+.2f'%uh,'pictures',len(o),'danger from %+.2f to %+.2f s around the hit'%(S[-1],E[-1]),'| last 0.3 s: to %+.2f'%(np.median(o[o[:,0]<.35][:,2]) if (o[:,0]<.35).any() else np.nan))
print('median start %+.2f end %+.2f s'%(np.median(S),np.median(E)))
