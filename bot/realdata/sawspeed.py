"""How App saws move: follow each one down the picture (obstacle blobs of the picture network at the metres where the
top-down map found a saw) and give its place across the road against time.   python sawspeed.py -> table"""
import json,os,subprocess,sys
import numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
from roadmap import edges
from objects import comps
import torch,torchdev,hud
from vision.model import SegNet
from imitate.make_data import seg_maps
n='20261222-154509';dev=torchdev.pick();net=SegNet();net.load_state_dict(torch.load(B+'/vision/seg.pt',map_location='cpu')['state']);net.eval().to(dev)
O=[o for o in json.load(open(H+'/objects_all.json'))[n] if o[0]=='saw' and .3<o[3]-o[2]<.6];Z=np.load(H+f'/maps/{n}.npz');T,M=Z['t'],Z['m'];W,Hh=432,952;tr=[]
for o in O:
    ok=np.isfinite(M);t1=float(T[ok][np.abs(M[ok]-o[1]).argmin()]);t0=t1-1.1
    r=subprocess.run(['ffmpeg','-v','error','-ss',f'{t0:.3f}','-i',B+f'/recordings/{n}/video.mp4','-t','1.35','-vf',f'fps=30,scale={W}:{Hh}','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
    F=np.frombuffer(r,np.uint8).reshape(-1,Hh,W,3);S=np.asarray(seg_maps(net,dev,list(F)))[:,0];mh,mw=S.shape[1:]
    k1=min(len(S)-1,round(1.1*30));u,y=(o[2]+o[3])/2,.5;pt=[]
    for k in range(k1,-1,-1):                       # backwards from the scan line, up the picture
        best=None
        for rr,cc in comps(S[k]>110):
            yy=(rr.max()+1)/mh;l,rgt=edges(yy);uu=((cc.min()+cc.max()+1)/2/mw-(l+rgt)/2)/((rgt-l)/2);wd=(np.ptp(cc)+1)/mw/((rgt-l)/2)
            if not .2<wd<.75 or yy>y+.02 or yy<y-.05: continue
            d=abs(uu-u)+3*abs(yy-y+.008)
            if best is None or d<best[0]: best=(d,uu,yy)
        if best is None or best[0]>.3: break
        u,y=best[1],best[2];pt.append(((k-k1)/30,u,y))
    if len(pt)>=9: tr.append((o[1],pt))
v=[]
for m,pt in tr:
    p=np.array(pt);a=np.polyfit(p[:,0],p[:,1],1)[0];v.append(abs(a));print(m,'%.2f s followed'%-p[-1,0],'u from %+.2f to %+.2f'%(p[-1,1],p[0,1]),'speed %+.2f u/s'%a)
v=np.array(v);print(len(v),'saws; speed u/s median %.2f p90 %.2f max %.2f'%(np.median(v),np.percentile(v,90),v.max()))
