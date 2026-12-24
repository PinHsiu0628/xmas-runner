import re,ast,sys,numpy as np
S='validation/runs/';log=sys.argv[1];n=sys.argv[2]
sys.path.insert(0,'.')
from replay import load
_,ents,_=load('recordings/'+n);T0=ents[0]['t']
Z=np.load(f'realdata/maps/{n}.npz');T,M=Z['t'],Z['m'];ok=np.isfinite(M);T,M=T[ok],M[ok]
import json
true=[]
for p in json.load(open('realdata/course.json'))['pieces']:
    g,a=p['from'].split('@')
    if g==n: true+=[(float(a)+o[1],o[2],o[3]) for o in p['objects'] if o[0]=='shield']
G=[]
for l in open(log):
    m=re.match(r'SH ([\d.]+) u\S+ (\[\[.*?\]\]) (.*)',l)
    if not m: continue
    t=float(m[1])-T0
    for e in ast.literal_eval(m[2]):
        if e[3]<3: continue
        for g in G:
            if abs(g[-1][1]-(t+e[0]))<.5 and abs(g[-1][2]-e[1])<.3 and t-g[-1][0]<1.3: g.append((t,t+e[0],e[1],e[4],m[3]));break
        else: G.append([(t,t+e[0],e[1],e[4],m[3])])
hit=set();im=[]
for g in G:
    if len(g)<4: continue
    ta=np.median([a[1] for a in g[-5:]]);m=np.interp(ta,T,M);k=[i for i,q in enumerate(true) if abs(q[0]+12-m)<22 and q[1]-.3<g[-1][2]<q[2]+.3];hit|=set(k);took=[a for a in g if a[4].endswith('True)')]
    print('%.1fs m%d n%d u%.2f front %.1f lead %.1f'%(ta,m,len(g),g[-1][2],g[-1][3],ta-g[0][0]),'TRUE' if k else 'false','plans:%d'%len(took))
    if not k: im.append((g[len(g)//2][0],m))
print(len(hit),'of',len(true),'true shields found; missed',[round(q[0]) for i,q in enumerate(true) if i not in hit])
import subprocess,io
from PIL import Image,ImageDraw
if im:
    W=Image.new('RGB',(200*min(8,len(im)),440*((len(im)+7)//8)))
    for i,(t,m) in enumerate(im):
        r=subprocess.run(['ffmpeg','-v','error','-ss',f'{t:.3f}','-i',f'recordings/{n}/video.mp4','-frames:v','1','-vf','scale=200:-2','-f','image2pipe','-c:v','png','-'],capture_output=True).stdout
        p=Image.open(io.BytesIO(r)).convert('RGB');ImageDraw.Draw(p).text((3,60),'%.1f m%d'%(t,m),fill=(255,255,0));W.paste(p,(200*(i%8),440*(i//8)))
    W.save(S+'fp.png')
