"""python exitcheck.py TAG...: on the pictures of the real App games, how often would this version's target, followed as
Santa really moves (0.13 s delay, 7 u/s), put him into something that arrives 0.13-0.40 s later?  (deaths.py GAME T0 T1 --tag TAG first)
Open loop: every picture is judged from the place he really was in then."""
import csv,glob,os,re,sys
H=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'validation','deaths');V=7.0;L=.13;B=.13
f=lambda s:float(s) if s not in('','nan') else None
print('%-17s'%'game',*('%-22s'%t for t in sys.argv[1:]))
T={t:[0,0,0] for t in sys.argv[1:]}
for g in sorted({os.path.basename(p)[:15] for p in glob.glob(H+'/*-%s.csv'%sys.argv[1])}):
    o=[]
    for t in sys.argv[1:]:
        n=h=e=0
        for r in csv.DictReader(open(f'{H}/{g}-{t}.csv')):
            x,tu=f(r['santa_true']),f(r['plan_target'])
            if x is None or tu is None: continue
            O=[(k,float(s),float(a),float(b)) for k,s,a,b in re.findall(r'(\w+) ([+-][\d.]+)s \[([+-][\d.]+),([+-][\d.]+)\]',r['obstacles(kind,s to hit,u0,u1)']) if k!='flame']
            O=[q for q in O if L<=q[1]<=.40]
            if not O: continue
            n+=1; at=lambda s,u:x+max(-V*(s-L),min(V*(s-L),u-x)); inn=lambda p,q:q[2]-B<p<q[3]+B
            bad=any(inn(at(q[1],tu),q) for q in O)
            can=any(not any(inn(at(q[1],u/50),q) for q in O) for u in range(-44,46))
            h+=bad and can; e+=can
            if bad and can and os.environ.get('SHOW')==t: print(g[-6:],r['t'],'at %+.2f -> %+.2f'%(x,tu),'plan.4',r['plan@.4s'],'map@plan',r['map@plan'],'imit',r['imit@.4s'],[(q[0],q[1],q[2],q[3]) for q in O])
        o.append('%d/%d pictures (%.0f%%)'%(h,e,100*h/max(e,1))); T[t][0]+=h;T[t][1]+=e
    print('%-17s'%g,*('%-22s'%s for s in o))
print('%-17s'%'all',*('%-22s'%('%d/%d (%.1f%%)'%(a,b,100*a/b)) for a,b,_ in T.values()))
