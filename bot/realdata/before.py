"""python before.py GAME T0 T1: what the AI recorded while playing (video clock): true and read place, target, command."""
import gzip,json,os,sys,numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
import deaths
def lerp(e,y):
    (x0,y0),(x1,y1)=e;return x0+(x1-x0)*(y-y0)/(y1-y0)
g,a,b=sys.argv[1],float(sys.argv[2]),float(sys.argv[3])
L=[l for l in map(json.loads,gzip.open(f'{B}/recordings/{g}/ai.jsonl.gz','rt')) if 'v' in l];VT=deaths.pts(g);Z=np.load(f'{H}/santa/{g}.npz')
for l in L:
    if l['v']>=len(VT) or not a<=VT[l['v']]<=b or 'u' not in l: continue
    y=l['santa'][3];p,q=lerp(l['edges'][0],y),lerp(l['edges'][1],y);c,h=(p+q)/2,(q-p)/2
    pu=l.get('pu') or []
    print('%.2f true %+.2f read %+.2f target %+.2f | plan %s | delay %.3f gain %.2f rate %.0f | sent %s'%(VT[l['v']],(Z['x'][l['v']]*435-c)/h,l['u'],l['tu'] if l.get('tu') is not None else np.nan,' '.join('%+.2f'%v for v in pu[:9]),l['lat'],l['gain'],l['rate'],json.dumps(l['acts'])[:80]))
