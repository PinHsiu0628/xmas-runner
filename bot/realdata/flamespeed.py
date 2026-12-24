"""How App burners turn: axis of the whole fire (both jets) in the picture, laid on the road plane, against time.
The burner itself is followed by the metres (it stands still on the road).   python flamespeed.py -> table"""
import json,os,subprocess,sys
import numpy as np
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);sys.path[:0]=[H,B]
from roadmap import edges
n='20261222-154509';O=[o for o in json.load(open(H+'/objects_all.json'))[n] if o[0]=='flame'];Z=np.load(H+f'/maps/{n}.npz');T,M=Z['t'],Z['m'];W,Hh=216,476;ok=np.isfinite(M);T,M=T[ok],M[ok];out=[];last=-9
zy=lambda y:21.6/(y+.003)-30.9
pl=lambda x,y:np.array([(x-sum(edges(y))/2)/((edges(y)[1]-edges(y)[0])/2)*5.1,zy(y)])
for o in O:
    if o[1]-last<14: continue
    last=o[1];t1=float(T[np.abs(M-o[1]).argmin()]);t0=t1-1.1
    r=subprocess.run(['ffmpeg','-v','error','-ss',f'{t0:.3f}','-i',B+f'/recordings/{n}/video.mp4','-t','1.3','-vf',f'fps=30,scale={W}:{Hh}','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
    F=np.frombuffer(r,np.uint8).reshape(-1,Hh,W,3).astype(int);A=[];ym,xm=np.mgrid[:Hh,:W];ym=(ym+.5)/Hh;xm=(xm+.5)/W;c=None
    for k in range(min(len(F)-1,33),-1,-1):
        f=F[k];w=(f[...,0]-f[...,2]>70)&(f[...,0]>170)&(ym>.17)&(ym<.68)
        if c is None: c=np.array([None,.47],object)
        yc=c[1];l,g=edges(yc);hw=(g-l)/2
        u0=(o[2]+o[3])/2 if c[0] is None else c[0]
        for it in range(3):
            l,g=edges(yc);hw=(g-l)/2;xc=(l+g)/2+u0*hw
            s=w&(np.abs(xm-xc)<.75*hw)&(np.abs(ym-yc)<.36*hw+.02)
            if s.sum()<40: break
            yc=float(ym[s].mean());u0=float(((xm[s]).mean()-(l+g)/2)/hw)
        if s.sum()<40: break
        X=np.stack([(xm[s]-xm[s].mean())*W,(ym[s]-ym[s].mean())*Hh],1);ev,v=np.linalg.eigh(X.T@X/len(X));d=v[:,1]*np.sqrt(ev[1]);R=np.sqrt(ev[1]/max(ev[0],.1))
        p,q=[pl(xm[s].mean()+sg*d[0]/W,ym[s].mean()+sg*d[1]/Hh) for sg in(-1,1)];e=q-p
        if R>1.6: A.append((k/30,np.arctan2(e[1],e[0]),np.hypot(*e)*1.73,u0,yc))    # evenly lit rod: end to end = 2 sd * 1.73
        c=[u0,yc-.007*(yc/.45)]
        if c[1]<.22: break
    if len(A)>=12:
        a=np.array(A[::-1]);th=np.unwrap(a[:,1]*2)/2;w=np.polyfit(a[:,0],th,1);res=np.std(th-np.polyval(w,a[:,0]));nr=a[:,4]>.35
        L=np.median(a[nr,2]) if nr.any() else np.nan;out.append((w[0],L,res,th[-1]%np.pi,np.median(a[:,3])));print(o[1],'%.2f s'%(a[-1,0]-a[0,0]),'u %+.2f'%np.median(a[:,3]),'angle %+.0f -> %+.0f deg'%(np.degrees(th[0]),np.degrees(th[-1])),'%+.2f rad/s'%w[0],'length %.1f m'%L,'fit err %.2f'%res)
o=np.array(out);g=o[o[:,2]<.2];print(len(g),'of',len(o),'burners fit; rad/s median %+.2f p10 %+.2f p90 %+.2f; length median %.1f m p90 %.1f; last angle median %.0f sd %.0f deg'%(np.median(g[:,0]),*np.percentile(g[:,0],[10,90]),np.nanmedian(g[:,1]),np.nanpercentile(g[:,1],90),np.degrees(np.median(g[:,3])),np.degrees(np.std(g[:,3]))))
