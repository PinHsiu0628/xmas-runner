"""Pictures of the App's double walls that come with a shield: python shieldwall.py OUT.png PIECE:METRE ..."""
import io,json,os,subprocess,sys
import numpy as np
from PIL import Image,ImageDraw
H=os.path.dirname(os.path.abspath(__file__));B=os.path.dirname(H);P=json.load(open(H+'/course.json'))['pieces'];rows=[]
for a in sys.argv[2:]:
    i,m=a.split(':');fr=P[int(i)]['from'];n,m0=fr.split('@');M0=float(m0)+float(m);Z=np.load(H+f'/maps/{n}.npz');T,M=Z['t'],Z['m'];ok=np.isfinite(M);t=float(T[ok][np.abs(M[ok]-M0).argmin()]);ims=[]
    v=B+f'/recordings/{n}/video.mp4'
    if n.startswith('phone'):
        import glob;v=glob.glob(B+'/../source/ScreenRecording_12-23-2026*.MP4')[0]
    for dt in (-.6,-.3,0,.2,.4,.6,.8):
        r=subprocess.run(['ffmpeg','-v','error','-ss',f'{t+dt:.3f}','-i',v,'-frames:v','1','-vf','scale=230:-2','-f','image2pipe','-c:v','png','-'],capture_output=True).stdout
        im=Image.open(io.BytesIO(r)).convert('RGB').crop((0,70,230,400));ImageDraw.Draw(im).text((3,3),f'{fr} +{m} {dt:+.1f}',fill=(255,255,0));ims.append(np.asarray(im))
    rows.append(np.hstack(ims))
Image.fromarray(np.vstack(rows)).save(sys.argv[1])
