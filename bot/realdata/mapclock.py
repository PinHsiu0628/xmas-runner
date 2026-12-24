"""When does the danger map say an App obstacle passes, against the top-down map's metres (deaths.OFF)? Every obstacle of the
real AI games, every picture 0.15-0.6 s before it, at columns well inside it that nothing else crosses within 0.5 s.
Times in s around the moment the obstacle's row reaches his feet.   python mapclock.py [XR_X=1 ...]"""
import os,sys
import numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
import apptest,brain
from deaths import pts,objs,meters,OFF
def grid(n):
    return np.concatenate([np.arange(0,brain.HZ2_T1+1e-9,brain.HZ2_DT1),np.arange(brain.HZ2_T1+.1,2+1e-9,.1)])[:n]
env=dict(kv.split('=',1) for kv in sys.argv[1:]);env.setdefault('XR_IMIT','0');R={}
for g in ('20261222-021237','20261222-021323','20261222-050824','20261222-224349','20261223-003605','20261223-012326'):
    d=apptest.collect_cached(f'{B}/recordings/{g}',B+'/brain.py',env);V=pts(g);O=objs(g);at,_=meters(g);per={}
    for r in d['rows']:
        if 'u' not in r or r.get('hz') is None: continue
        m,sp=at(V[min(r['v'],len(V)-1)])
        if not np.isfinite(m) or sp<8: continue
        near=[(o,(o[1]+OFF-m)/sp) for o in O if -.6<(o[1]+OFF-m)/sp<1.2];hz=np.asarray(r['hz'],float);st=grid(len(hz))+r['lat']
        for o,s in near:
            if not .15<s<.6 or o[0] in('saw','flame'): continue
            us=[u for u in np.arange(max(-.75,o[2]+.15),min(.75,o[3]-.15)+1e-9,.1) if not any(p is not o and abs(q-s)<.5 and p[2]-.2<u<p[3]+.2 for p,q in near)]
            if not us: continue
            c=[int(round((u-d['U0'])/d['DU'])) for u in us];h=np.median(hz[:,c],1);k=np.flatnonzero((h>.3)&(abs(st-s)<.3))
            if len(k)<1: per.setdefault((o[0],o[1]),[]).append((s,np.nan,np.nan,sp));continue
            per.setdefault((o[0],o[1]),[]).append((s,st[k[0]]-s,st[k[-1]]-s,sp))
    for (k,m),v in per.items():
        v=np.array(v)
        if len(v)>=4: R.setdefault(k,[]).append((*np.nanmedian(v[:,1:3],0),v[:,3].mean(),np.isnan(v[:,1]).mean()))
for k,v in R.items():
    v=np.array(v);print(k.ljust(7),len(v),'obstacles | danger starts %+.3f ends %+.3f s | middle %+.3f, sd between obstacles %.3f | not seen on %.0f%% of pictures | speed %.0f m/s'%(np.nanmedian(v[:,0]),np.nanmedian(v[:,1]),np.nanmedian(v[:,:2].mean(1)),np.nanstd(v[:,:2].mean(1)),100*v[:,3].mean(),np.median(v[:,2])))
