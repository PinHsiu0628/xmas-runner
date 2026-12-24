"""Time the whole decision (picture network + danger network + plan) on the frames of a real App recording, as play.py calls it."""
import os,sys,time,json
import numpy as np, subprocess
B=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path.insert(0,B)
from brain import Brain, PLAY; from vision.seg import Seg; from hazard.net import Hazard
g=sys.argv[1] if len(sys.argv)>1 else '20261222-154509';W,H=436,954;c=subprocess.Popen(['ffmpeg','-v','error','-ss','10','-i',f'{B}/recordings/{g}/video.mp4','-vf',f'scale={W}:{H}','-pix_fmt','rgba','-f','rawvideo','-'],stdout=subprocess.PIPE);b=Brain(memory={},log=lambda *a:None,seg=Seg(),haz=Hazard());ms=[];i=0
while len(ms)<900:
    r=c.stdout.read(W*H*4)
    if len(r)<W*H*4:break
    f=np.frombuffer(r,np.uint8).reshape(H,W,4)
    i+=1
    if b.state!=PLAY and b.santa.ok and b.road.valid: b.calibrated=True;b._start_play(i/30,'')
    if b.size is not None: b.mouse=[218.,600.];b.pressed=True
    t=time.perf_counter();b.step(f,i/30);d_=(time.perf_counter()-t)*1000
    if b.state==PLAY: ms.append(d_)
m=np.array(ms[60:]);print(json.dumps({'pictures':len(m),'p50_ms':round(float(np.median(m)),1),'p95_ms':round(float(np.percentile(m,95)),1),'max_ms':round(float(m.max()),1),'fps_p50':round(1000/float(np.median(m)),1),'fps_p95':round(1000/float(np.percentile(m,95)),1)}))
c.kill(); print('state', b.state, 'planned', getattr(b, 'hz_t', None), i/30)
