"""Read recordings (never writes to them). frames(path, t0, dur, fps) -> yields (t, rgb)."""
import subprocess, glob, os, json
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def path(name):
    if name.startswith('live-'): return f'{ROOT}/algo/runs/live/{name[5:]}/video.mp4'      # our own games
    return glob.glob(ROOT + '/source/ScreenRecording*.MP4')[0] if name.startswith('phone') else f'{ROOT}/bot/recordings/{name}/video.mp4'
def size(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', p], capture_output=True, text=True).stdout.strip().split('\n')[0].split(',')
    return int(r[0]), int(r[1])
def frames(name, t0=0, dur=None, fps=None, wh=None):
    p = path(name); w, h = wh or size(p); vf = []
    if fps: vf.append(f'fps={fps}')
    if wh: vf.append(f'scale={w}:{h}')
    cmd = ['ffmpeg', '-v', 'error', '-threads', '2', '-ss', f'{t0:.3f}', '-i', p] + (['-t', str(dur)] if dur else []) + (['-vf', ','.join(vf)] if vf else []) + ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    q = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=1 << 24); n = w * h * 3; k = 0; f = fps or 30
    while True:
        b = q.stdout.read(n)
        if len(b) < n: break
        yield t0 + k / f, np.frombuffer(b, np.uint8).reshape(h, w, 3); k += 1
    q.kill()
def save(path, img):
    h, w = img.shape[:2]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-i', '-', '-update', '1', '-frames:v', '1', path], input=np.ascontiguousarray(img, np.uint8).tobytes())
