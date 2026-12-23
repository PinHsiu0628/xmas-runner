"""Find the moments Santa got hit in a video of the App: the battery bar at the top (green,
"88/90") drops by a big step at once. Normal drain is about 1 per second, a battery adds.

    python imitate/hits.py video.mp4 [--fps 10]   -> prints hit times and writes VIDEO.hits.json
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def green(rgb):
    r, g, b = (rgb[..., k].astype(np.int16) for k in range(3))
    return (g > 120) & (g > r + 40) & (g > b + 30)


def find_bar(frames):
    """(y0, y1, x0, x1) of the battery bar: the rows in the top fifth with the longest green runs
    while the battery is full-ish."""
    G = np.mean([green(f[: f.shape[0] // 5]) for f in frames], axis=0)        # rows x cols, share
    rows = np.where((G > 0.5).sum(1) > 0.4 * G.shape[1])[0]
    if len(rows) == 0:
        return None
    y0, y1 = rows.min(), rows.max() + 1
    cols = (G[y0:y1] > 0.5).any(0)
    x0 = int(np.argmax(cols))
    # the bar: the unbroken run from its left end (the goal icon's ring further right is not it)
    x1, miss = x0, 0
    for i in range(x0, len(cols)):
        if cols[i]:
            x1, miss = i + 1, 0
        else:
            miss += 1
            if miss > 0.12 * len(cols):     # wider than the numbers in the middle: the bar ended
                break
    # this App's battery bar is about 0.52 of the picture wide; the goal icon's ring follows it
    x1 = min(x1, x0 + int(round(0.52 * G.shape[1])))
    return int(y0), int(y1), x0, x1


def level(f, box):
    """Share of the bar that is green: its rightmost green column inside the bar (the numbers
    in the middle and the goal icon's green ring to the right do not matter)."""
    y0, y1, x0, x1 = box
    col = green(f[y0:y1, x0:x1]).sum(0) >= 2
    if not col.any():
        return 0.0
    return float(np.where(col)[0].max() + 1) / (x1 - x0)


def main():
    import imageio_ffmpeg
    ap = argparse.ArgumentParser()
    ap.add_argument('video')
    ap.add_argument('--fps', type=float, default=10)
    ap.add_argument('--drop', type=float, default=12, help='a fall of at least this much (of 90) is a hit')
    a = ap.parse_args()
    rd = imageio_ffmpeg.read_frames(a.video, pix_fmt='rgb24', output_params=['-vf', f'fps={a.fps},scale=440:-2'])
    meta = next(rd)
    W, H = meta['size']
    F = [np.frombuffer(b, np.uint8).reshape(H, W, 3).copy() for b in rd]
    full = sorted(range(len(F)), key=lambda i: -green(F[i][: H // 5]).sum())[:50]
    box = find_bar([F[i] for i in full])
    E = np.array([level(f, box) * 90 for f in F]) if box else np.zeros(len(F))
    hits = []
    k = int(round(0.4 * a.fps))
    i = k
    while i < len(E):
        d = E[i - k] - E[i]
        if d >= a.drop and E[i - k] > 3:
            hits.append({'t': round(i / a.fps, 2), 'from': round(float(E[i - k]), 1), 'to': round(float(E[i]), 1)})
            i += int(a.fps)          # one hit, not several
        else:
            i += 1
    out = {'fps': a.fps, 'box': box, 'energy': [round(float(e), 1) for e in E], 'hits': hits}
    json.dump(out, open(a.video + '.hits.json', 'w'))
    print('bar', box, 'frames', len(E), 'hits', len(hits))
    for h in hits:
        print(f"  {h['t']:7.2f} s  {h['from']:.0f} -> {h['to']:.0f}")


if __name__ == '__main__':
    main()
