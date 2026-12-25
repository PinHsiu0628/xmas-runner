"""Turn a recording (bot/recordings/<date-time>/, made by play.py) into a video with the AI's view
drawn over the game, so we can see what went wrong and what to change.

    cd ~/xmas-runner
    bot/.venv/bin/python bot/replay.py                         # the newest recording
    bot/.venv/bin/python bot/replay.py bot/recordings/20261221-230713
    bot/.venv/bin/python bot/replay.py --from 60 --to 90       # only seconds 60-90
    bot/.venv/bin/python bot/replay.py --hits                  # only 3 s before to 1 s after each hit
    bot/.venv/bin/python bot/replay.py --no-seg                # faster, without the network's colours

Writes view.mp4 (or view_hits.mp4, view_60-90.mp4) into the recording's folder, and hits.txt:
when the player seems to have been hit, to jump to (the clock at the top of the panel). "被撞":
the picture flashed red (red frame in the video); "可能": only the battery reading dropped
(orange frame), which can also be a misreading, so look before believing it.

What is drawn:
  colours       what the picture network calls an obstacle (red), a pickup (green), the player (blue)
  outlines      what the tracker believes: obstacle (red), pickup (green), not sure (yellow)
  yellow lines  the road edges it found          cyan box    where it thinks the player is
  white line    the way it plans to go           pink dot    the mouse, while it holds the button
  dimmed edges  parts of the window it found never move (a browser's or phone's bars) and so ignores
  right panel   the hazard map it plans on: 2 s ahead from the top down, the road from left to
                right, red = "standing here then gets hit"; white = planned way, cyan = player now,
                orange dashes = how far it has learned the player can go; and the battery, what it
                is doing, and what it printed
"""
import argparse
import base64
import glob
import gzip
import json
import os
import subprocess
import sys
import time
import warnings
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from recorder import find_ffmpeg, FPS  # noqa: E402

PANEL = 320
U_MAX = 1.25
STATE = {'play': '開車中', 'calibrate': '校正中', 'idle': '等待（沒在開）', 'user': '你在操作'}
# what the tracker believes each thing is: obstacle, pickup, not sure yet, a line across the road
BOX_COL = {'bad': (255, 50, 50), 'good': (60, 255, 90), 'maybe': (255, 200, 0), 'line': (255, 120, 255)}
SEG_COL = np.array([[0, 0, 0], [255, 40, 40], [40, 230, 70], [60, 120, 255]], np.float32)


def font(size):
    for p, i in (('/System/Library/Fonts/STHeiti Light.ttc', 0), ('/System/Library/Fonts/Supplemental/Arial Unicode.ttf', 0),
                 ('/System/Library/Fonts/Hiragino Sans GB.ttc', 0)):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size, index=i)
            except OSError:
                pass
    return ImageFont.load_default()


def load(folder):
    """(info, picture entries sorted by video position, log lines)"""
    info = json.load(open(os.path.join(folder, 'info.json'), encoding='utf-8'))
    ents, logs = [], []
    raw = open(os.path.join(folder, 'ai.jsonl.gz'), 'rb').read()
    # a recording cut off by a killed program ends in the middle of the compressed stream:
    # read what is there
    text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw).decode('utf-8', 'replace')
    for line in text.split('\n'):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        (logs if 'log' in e else ents).append(e)
    return info, ents, logs


def find_hits(ents):
    """When the player seems to have been hit: [(t, sure, battery drop)].
    sure:  the whole picture flashed red (this game, and many like it, flash on a hit)
    maybe: the battery reading dropped and stayed down, without a flash. The reading can be
           wrong (a number drawn on the bar that changes, 41/50 -> 40/50, can look like a drop),
           so look at these in the video before believing them."""
    pts = [(e['t'], e.get('energy'), e.get('flash')) for e in ents if e.get('state') != 'user']
    # red flashes: the flash time the AI keeps moves forward on every red picture
    fl = []
    prev = None
    for t, _, f in pts:
        if f is not None and prev is not None and f != prev and f > -1:
            fl.append(f)
        if f is not None:
            prev = f
    flashes = []                                   # (start, end)
    for f in fl:
        if flashes and f - flashes[-1][1] < 0.3:
            flashes[-1][1] = f
        else:
            flashes.append([f, f])
    tE = [p[0] for p in pts if p[1] is not None]
    vE = [p[1] for p in pts if p[1] is not None]

    def med(a, b):
        v = [e for t, e in zip(tE, vE) if a <= t <= b]
        return float(np.median(v)) if v else None

    # a drop: a step down of more than 4 % that is still there 0.3-1 s later
    drops = []
    for i in range(1, len(tE)):
        t = tE[i]
        j = i - 1
        while j > 0 and t - tE[j] < 0.4:
            j -= 1
        if max(vE[j:i]) - vE[i] <= 0.04 or (drops and t - drops[-1][0] < 1.5):
            continue
        before, after = med(t - 0.9, t - 0.05), med(t + 0.3, t + 1.0)
        if before is not None and after is not None and before - after > 0.04:
            drops.append((t, round(before - after, 3)))
    out = []
    used = set()
    for a, b in flashes:
        d = [k for k, (t, _) in enumerate(drops) if a - 0.5 <= t <= b + 1.0]
        drop = drops[d[0]][1] if d else None
        used.update(d)
        # the AI only counts a flash when the redness covers the whole picture, corners
        # included, so even a short one (0.1 s in some games) is a hit
        out.append((a, True, drop))
    for k, (t, drop) in enumerate(drops):
        if k not in used:
            out.append((t, False, drop))
    return sorted(out)


def hz_image(e, w, h):
    """The hazard map of one picture as an RGB array (h, w, 3), with the plan drawn in."""
    img = np.full((h, w, 3), 24, np.uint8)
    hz = e.get('hz')
    if hz:
        shape, b64 = hz
        g = np.frombuffer(base64.b64decode(b64), np.uint8).reshape(shape).astype(np.float32) / 255.0
        n, nc = g.shape
        ys = (np.arange(h) * n // h).clip(0, n - 1)
        xs = (np.arange(w) * nc // w).clip(0, nc - 1)
        v = g[ys][:, xs]
        img[..., 0] = (24 + 231 * v).astype(np.uint8)
        img[..., 1] = (24 + 40 * v).astype(np.uint8)
        img[..., 2] = (24 + 40 * v).astype(np.uint8)
    return img


def u_to_x(u, w):
    return (u + U_MAX) / (2 * U_MAX) * w


def main():
    ap = argparse.ArgumentParser(description='把錄影做成畫上 AI 判斷的影片')
    ap.add_argument('folder', nargs='?', help='錄影資料夾（預設最新的一個）')
    ap.add_argument('--from', dest='t0', type=float, default=None, help='從第幾秒開始')
    ap.add_argument('--to', dest='t1', type=float, default=None, help='到第幾秒')
    ap.add_argument('--hits', action='store_true', help='只做每次被撞的前 3 秒到後 1 秒')
    ap.add_argument('--no-seg', action='store_true', help='不畫神經網路看到的顏色（比較快）')
    ap.add_argument('--out', default=None, help='輸出檔名')
    a = ap.parse_args()

    folder = a.folder
    if folder is None:
        cands = sorted(glob.glob(os.path.join(HERE, 'recordings', '*', 'info.json')))
        if not cands:
            print('找不到錄影（bot/recordings/ 是空的）')
            return 1
        folder = os.path.dirname(cands[-1])
    folder = os.path.abspath(folder)
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        print('需要 ffmpeg（brew install ffmpeg）')
        return 1
    info, ents, logs = load(folder)
    global FPS
    FPS = info.get('fps', FPS)             # recordings from 12/25 on hold 60 pictures a second
    if not ents:
        print('這個錄影裡沒有畫面')
        return 1
    T0 = ents[0]['t']
    hits = find_hits(ents)
    nsure = sum(1 for h in hits if h[1])
    with open(os.path.join(folder, 'hits.txt'), 'w', encoding='utf-8') as f:
        f.write('看起來被撞的時間（和回放影片右上角的時間一樣，從錄影開始算）\n'
                '「被撞」：整個畫面閃紅；「可能」：只有電量讀數掉了，沒有閃紅（電量條上的數字變了也會這樣，要看影片確認）\n\n')
        for t, sure, d in hits:
            s_ = t - T0
            f.write(f'{int(s_ // 60):02d}:{s_ % 60:04.1f}  {"被撞" if sure else "可能"}'
                    f'{"" if d is None else f"  電量 -{d * 100:.0f}%"}\n')
    print(f'{folder}：{len(ents)} 張畫面，{(ents[-1]["t"] - T0) / 60:.1f} 分鐘，'
          f'看起來被撞 {nsure} 次，另外 {len(hits) - nsure} 次可能（hits.txt）')

    def wanted(t):
        s = t - T0
        if a.t0 is not None and s < a.t0:
            return False
        if a.t1 is not None and s > a.t1:
            return False
        if a.hits:
            return any(-3.0 <= t - th <= 1.0 for th, _, _ in hits)
        return True

    seg = None
    warnings.filterwarnings('ignore', message='The given NumPy array is not writable')
    if not a.no_seg:
        try:
            from vision.seg import Seg
            seg = Seg()
        except Exception as e:
            print('不畫神經網路的顏色：', e)
    vids = info.get('videos') or []
    if not vids:
        print('這個錄影只有 AI 的判斷，沒有畫面（錄的時候沒有 ffmpeg）')
        return 1
    H0 = vids[0]['h']
    W0 = int(round(vids[0]['w']))
    tag = 'hits' if a.hits else (f'{a.t0 or 0:.0f}-{a.t1:.0f}' if a.t1 is not None else (f'{a.t0:.0f}-' if a.t0 else ''))
    out = a.out or os.path.join(folder, f'view{"_" + tag if tag else ""}.mp4')
    OW = W0 + PANEL
    OW += OW % 2
    enc = subprocess.Popen([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                            '-s', f'{OW}x{H0}', '-framerate', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast',
                            '-crf', '22', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    f_big, f_mid, f_small = font(20), font(15), font(13)
    logs_t = [(e['t'], e['log']) for e in logs]
    by_file = {}
    for e in ents:
        if 'vf' in e:
            by_file.setdefault(e['vf'], []).append(e)
    written = 0
    t_start = time.time()
    hit_ts = [(t, sure) for t, sure, _ in hits]
    for vi, v in enumerate(vids, 1):
        es = sorted(by_file.get(vi, []), key=lambda e: e['v'])
        if not es:
            continue
        w, h = v['w'], v['h']
        dec = subprocess.Popen([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', os.path.join(folder, v['file']),
                                '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        j = 0
        k = 0
        last_e = None
        mask = None
        while True:
            buf = dec.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                break
            while j + 1 < len(es) and es[j + 1]['v'] <= k:
                j += 1
            e = es[j]
            t = e['t'] + max(0, k - e['v']) / FPS
            k += 1
            if not wanted(t):
                continue
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            if seg is not None and e is not last_e:
                P, _, _ = seg.run(frame)
                cls = P.argmax(2)
                ys = (np.arange(h) * cls.shape[0] // h).clip(0, cls.shape[0] - 1)
                xs = (np.arange(w) * cls.shape[1] // w).clip(0, cls.shape[1] - 1)
                mask = cls[ys][:, xs]
            last_e = e
            img = frame.astype(np.float32)
            if mask is not None:
                on = mask > 0
                img[on] = 0.6 * img[on] + 0.4 * SEG_COL[mask[on]]
            if e.get('view'):
                # the AI looks only inside this box: dim what it cut off
                vx0, vy0, vx1, vy1 = [int(round(c)) for c in e['view']]
                out_ = np.ones((h, w), bool)
                out_[max(0, vy0):max(0, vy1), max(0, vx0):max(0, vx1)] = False
                img[out_] *= 0.45
            pic = Image.fromarray(img.astype(np.uint8))
            if h != H0:
                pic = pic.resize((int(round(w * H0 / h)), H0))
            sc = H0 / h
            canvas = Image.new('RGB', (OW, H0), (16, 16, 16))
            canvas.paste(pic.crop((0, 0, min(pic.width, W0), H0)), (0, 0))
            d = ImageDraw.Draw(canvas)

            def P_(pt):
                return (pt[0] * sc, pt[1] * sc)
            for edge in e.get('edges') or []:
                d.line([P_(p) for p in edge], fill=(255, 220, 0), width=2)
            if e.get('santa'):
                x0, y0, x1, y1 = e['santa']
                d.rectangle([x0 * sc, y0 * sc, x1 * sc, y1 * sc], outline=(0, 230, 255), width=2)
            for b in e.get('boxes') or []:
                col = BOX_COL.get(b.get('k'), (200, 200, 200))
                d.polygon([P_(p) for p in b['p']], outline=col, width=2)
            if e.get('path') and len(e['path']) > 1:
                d.line([P_(p) for p in e['path']], fill=(255, 255, 255), width=2)
            if e.get('bar'):
                x0, y0, x1, y1 = e['bar']
                d.rectangle([x0 * sc, y0 * sc - 2, x1 * sc, y1 * sc + 2], outline=(255, 160, 0), width=1)
            if e.get('mouse'):
                mx, my = P_(e['mouse'])
                d.ellipse([mx - 6, my - 6, mx + 6, my + 6], fill=(255, 60, 200))
            near = [sure for th, sure in hit_ts if -0.1 <= t - th <= 0.7]
            near_hit = bool(near)
            if near_hit:
                d.rectangle([1, 1, min(pic.width, W0) - 2, H0 - 2], width=6,
                            outline=(255, 0, 0) if any(near) else (255, 150, 0))

            # ---- the panel
            px = W0 + 10
            pw = OW - px - 10
            y = 8
            st = STATE.get(e.get('state'), e.get('state') or '')
            d.text((px, y), f'{int((t - T0) // 60):02d}:{(t - T0) % 60:04.1f}  {st}', font=f_big, fill=(255, 255, 255))
            y += 30
            en = e.get('energy')
            d.text((px, y), f'電量 {"—" if en is None else f"{en * 100:.0f}%"}'
                   + (('   被撞！' if any(near) else '   可能被撞？') if near_hit else ''),
                   font=f_mid, fill=((255, 90, 90) if any(near) else (255, 170, 60)) if near_hit else (220, 220, 220))
            y += 22
            extra = []
            if e.get('coast'):
                extra.append('路面被擋住，照速度開')
            if e.get('danger') is not None:
                extra.append(f'前方危險度 {e["danger"]:.2f}')
            if extra:
                d.text((px, y), '、'.join(extra), font=f_small, fill=(200, 200, 160))
            y += 22
            # hazard map
            hh = 300
            d.text((px, y), '危險地圖（往下＝越晚，左右＝路面）', font=f_small, fill=(180, 180, 180))
            y += 18
            hz = hz_image(e, pw, hh)
            canvas.paste(Image.fromarray(hz), (px, y))
            hard = e.get('hard') or []
            if len(hard) == 2:
                # how far left / right it has learned the player can go
                for uu in (-hard[0], hard[1]):
                    xx = px + u_to_x(uu, pw)
                    for yy in range(y, y + hh, 8):
                        d.line([(xx, yy), (xx, yy + 4)], fill=(255, 170, 0), width=1)
            if e.get('pu'):
                pts = []
                n = len(e['pu'])
                hzs = e.get('hz')
                steps = hzs[0][0] if hzs else n
                for i, u in enumerate(e['pu']):
                    if i >= steps:
                        break
                    pts.append((px + u_to_x(u, pw), y + (i + 0.5) * hh / steps))
                if len(pts) > 1:
                    d.line(pts, fill=(255, 255, 255), width=2)
            if e.get('u') is not None:
                ux = px + u_to_x(e['u'], pw)
                d.polygon([(ux, y + 2), (ux - 7, y - 10), (ux + 7, y - 10)], fill=(0, 230, 255))
            for uu in (-1.0, 1.0):
                xx = px + u_to_x(uu, pw)
                d.line([(xx, y), (xx, y + hh)], fill=(90, 90, 90), width=1)
            d.text((px, y + hh + 2), '路左邊', font=f_small, fill=(150, 150, 150))
            d.text((px + pw - 40, y + hh + 2), '路右邊', font=f_small, fill=(150, 150, 150))
            y += hh + 26
            # what it printed lately
            recent = [(lt, m) for lt, m in logs_t if t - 8.0 <= lt <= t][-7:]
            for lt, m in recent:
                line = f'{lt - T0:5.1f}s {m}'
                # wrap to the panel
                while line:
                    cut = len(line)
                    while cut > 1 and d.textlength(line[:cut], font=f_small) > pw:
                        cut -= 1
                    d.text((px, y), line[:cut], font=f_small, fill=(200, 200, 200))
                    y += 17
                    line = '   ' + line[cut:] if cut < len(line) else ''
                    if y > H0 - 20:
                        break
                if y > H0 - 20:
                    break
            enc.stdin.write(np.asarray(canvas, np.uint8).tobytes())
            written += 1
            if written % 300 == 0:
                print(f'  {written} 張（{(t - T0) / 60:.1f} 分）…', flush=True)
        dec.stdout.close()
        dec.wait()
    enc.stdin.close()
    enc.wait()
    print(f'做好了：{out}（{written / FPS:.0f} 秒的影片，花了 {time.time() - t_start:.0f} 秒）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
