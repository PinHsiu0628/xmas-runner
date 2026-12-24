"""The moment that decided each real 'left the gap too early' hit: the first pictures on which the version that was playing
turned away from the gap, and what other versions want on the same pictures. Later pictures do not count: by then the
recorded mouse moves have already carried him off.   python decide.py TAG...   (deaths.py ... --tag TAG first)"""
import csv,gzip,json,os,sys
import numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
from deaths import pts
from replay import load
D=B+'/validation/deaths/';S={t:[0,0] for t in sys.argv[1:]}
for g,th,side,lim in (('20261222-050824',14.75,1,.53),('20261222-050824',17.06,-1,.50),('20261222-224349',16.96,1,.53),('20261222-224349',18.74,-1,.50),('20261223-003605',19.49,1,.53),('20261223-012326',17.28,1,.53)):
    V=pts(g);info,E,_=load(f'{B}/recordings/{g}');E=[e for e in E if e.get('vf')==1 and e.get('tu') is not None];T0=load(f'{B}/recordings/{g}')[1][0]['t']
    rec=[(V[min(e['v'],len(V)-1)],e['t']-T0,e['tu'],e.get('u')) for e in E];rec=[r for r in rec if th-.75<r[0]<th+.02]
    k=next((i for i,r in enumerate(rec) if side*r[2]<lim-.05 and side*r[3]>lim-.12 and all(side*q[2]>=lim-.05 for q in rec[max(0,i-2):i]) and i>=2),None)
    if k is None: print(g,th,'no clean turn away found');continue
    print(g,'hit %.2f, turned away %.2f s before; gap is u %s %.2f'%(th,th-rec[k][0],'>' if side>0 else '<',side*lim))
    for i in (k-1,k):
        print('   picture -%.2f s: he was at %+.2f, wished %+.2f |'%(th-rec[i][0],rec[i][3],rec[i][2]),end='')
        for t in sys.argv[1:]:
            R=list(csv.DictReader(open(f'{D}{g}-{t}.csv')));r=min(R,key=lambda r:abs(float(r['t'])-rec[i][1]));w=float(r['plan_target']) if r['plan_target'] and abs(float(r['t'])-rec[i][1])<.03 else np.nan
            print(' %s %+.2f'%(t,w),end='')
            if i==k and np.isfinite(w): S[t][1]+=1;S[t][0]+=side*w>=lim-.05
        print()
print('stays in the gap at the deciding picture:',{t:'%d of %d'%tuple(v) for t,v in S.items()})
