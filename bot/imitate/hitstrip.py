"""Picture strips of the last second before each hit in a bench recording (with the AI's overlay
drawn: path, target, Santa box): python hitstrip.py NAME [max_hits]  (bench folder D:/xmas-cache/bench)"""
import gzip, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from recorder import find_ffmpeg
B = r'D:\xmas-cache\bench'
name, nmax = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 6
rec = os.path.join(B, name)
st = json.load(open(os.path.join(B, name + '.json'), encoding='utf-8'))
info = json.load(open(os.path.join(rec, 'info.json'), encoding='utf-8'))
v = info['videos'][0]; W, H = v['w'], v['h']
rows = [json.loads(l) for l in gzip.open(os.path.join(rec, 'ai.jsonl.gz'), 'rt', encoding='utf-8')]
rows = [r for r in rows if r.get('vf') == 1]
want = {}
for hi, h in enumerate(st['hits'][:nmax]):
    th = h['now']
    sel = [r for r in rows if th - 1.0 <= r['t'] <= th + 0.05]
    sel = sel[::max(1, len(sel) // 7)][-8:]
    for k, r in enumerate(sel):
        want.setdefault(r['v'], []).append((hi, k, r, th))
dec = subprocess.Popen([find_ffmpeg(), '-loglevel', 'quiet', '-i', os.path.join(rec, v['file']), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
tiles = {}
i = 0
mx = max(want) if want else -1
while i <= mx:
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3:
        break
    if i in want:
        img = Image.fromarray(np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy())
        d = ImageDraw.Draw(img)
        for hi, k, r, th in want[i]:
            p = r.get('path')
            if isinstance(p, str):
                try: p = json.loads(p)
                except Exception: p = None
            if p:
                d.line([tuple(q) for q in p], fill=(255, 0, 255), width=2)
            if r.get('santa'):
                d.rectangle(r['santa'], outline=(0, 255, 255), width=2)
            if r.get('mouse'):
                mxy = r['mouse']; d.ellipse([mxy[0] - 4, mxy[1] - 4, mxy[0] + 4, mxy[1] + 4], fill=(255, 255, 0))
            d.text((4, 4), f'-{th - r["t"]:.2f}s', fill=(255, 0, 0))
            tiles[(hi, k)] = img.resize((W // 2, H // 2))
    i += 1
dec.kill()
nh = len({hi for hi, k in tiles})
for hi in sorted({hi for hi, k in tiles}):
    ks = sorted(k for h_, k in tiles if h_ == hi)
    strip = Image.new('RGB', (len(ks) * (W // 2), H // 2))
    for j, k in enumerate(ks):
        strip.paste(tiles[(hi, k)], (j * (W // 2), 0))
    strip.save(os.path.join(B, f'{name}_hit{hi}.jpg'), quality=75)
print('saved', nh, 'strips')
