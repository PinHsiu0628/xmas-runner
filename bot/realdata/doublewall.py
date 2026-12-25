"""Pairs of obstacle rows that need a move within 9 units: how often met, how often hit (r2_ff40, g1_ff). Half of all hits: the long wall with a centre gap 5 units later."""
import json,collections,numpy as np,sys
K=26/23
def ext(o): return (o['a'],o['b']) if 'a' in o else (o['x']-o.get('w',1)/2,o['x']+o.get('w',1)/2)
def rows(P):
    S=sorted([(o['d'],*ext(o)) for o in P if o['k'] in('wall','spikes','fence','ice')]); R=[]
    for d,a,b in S:
        if R and d-R[-1][0]<1.0: R[-1][1].append((a,b))
        else: R.append([d,[(a,b)]])
    return R
X=np.linspace(-5.4,5.4,109)
def free(r): return ~np.any([(X>a-.5)&(X<b+.5) for a,b in r[1]],0)
def pairs(P):
    R=rows(P); out=[]
    for i in range(len(R)-1):
        g=R[i+1][0]-R[i][0]
        if g>9: continue
        f1,f2=free(R[i]),free(R[i+1])
        if not f1.any() or not f2.any(): out.append((R[i][0],g,99)); continue
        need=np.abs(X[f1][:,None]-X[f2][None]).min(); 
        if need>.3: out.append((R[i][0],g,round(float(need),2)))
    return out
if __name__=='__main__':
    # python doublewall.py RESULT:ROADS ... (pc/y_c6:real45); without any: the two it was written for
    for f,m in ([a.split(':') for a in sys.argv[1:]] or (('pc/r2_ff40','real46'),('pc/g1_ff','real45'))):
        J=json.load(open(f'validation/runs/{f}.json')); E=collections.Counter();H=collections.Counter(); oth=0
        for r in J['runs']:
            P=[o for p in json.load(open(f'realdata/manifests/{m}/{r["game"]}.json'))['pieces'] for o in p['objs']]
            pr=[p for p in pairs(P) if 940*K<p[0]<r['dist']]; hs=[h[1] for h in r.get('hit_list',[]) if h[1]/K>940]
            for d,g,n in pr:
                z=(round(g),'%.1f'%n); E[z]+=1; H[z]+=any(-2<h-d<g+2.5 for h in hs)
            oth+=sum(not any(-2<h-d<g+2.5 for d,g,n in pr) for h in hs)
        print(f,'pairs',sum(E.values()),'hit there',sum(H.values()),'hits elsewhere',oth); T=sum(E.values())
        for z in sorted(E): 
            if H[z] or E[z]>15: print('   gap %d units, must move %s: %d met, %d hit'%(*z,E[z],H[z]))
