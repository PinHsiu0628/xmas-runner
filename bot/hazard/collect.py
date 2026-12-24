"""Collector for the hazard network's training data.

    bot/.venv/bin/python bot/hazard/collect.py --port 8790 --out ~/xr_hz/a &
    bot/.venv/bin/python bot/headless.py --port 8790 --minutes 30 --width 390 --height 844 \
        --query "haz=1&skin=rand&show=0" --reseed 90 --sizes 360x780,390x844,430x932,600x900,800x600

The page (?haz=1, see harness.js) runs the game on its own clock, as fast as the machine allows,
and sends one picture per 0.1 s of game time with the answer grid: for each of 20 moments up to
2 s ahead and each of 64 columns of the picture, would Santa get hurt there (H), and would he
pick something up there (Q).

Each picture goes through the picture-labelling network (vision/seg.pt). What is kept is that
network's answer shrunk to MH x MW (obstacle, pickup and player probabilities, 0-255), so the
hazard network learns from exactly what it will be given while playing, on any game. Shards of
--shard pictures are written as .npz files: maps, H, Q, seq (run id), idx (picture number in
the run), meta (JSON per picture).
"""
import argparse
import json
import os
import queue
import signal
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(HERE)
ROOT = os.path.dirname(BOT)
sys.path.insert(0, BOT)
import torchdev  # noqa: E402  (bot/torchdev.py: CUDA, else Apple GPU, else CPU)
from vision.model import AREA, SegNet  # noqa: E402

MH, MW = 160, 80


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


class Store:
    def __init__(self, out, tag, shard, seg_path, max_frames, keep_rgb=0):
        self.out, self.tag, self.shard, self.max = out, tag, shard, max_frames
        self.keep_rgb = keep_rgb
        os.makedirs(out, exist_ok=True)
        self.q = queue.Queue(maxsize=64)
        self.dev = torchdev.pick()
        # picture sizes and batch counts change from call to call: cuDNN's per-shape tuning would
        # run again for each new shape and cost far more than it saves
        torch.backends.cudnn.benchmark = False
        ck = torch.load(seg_path, map_location='cpu')
        self.net = SegNet()
        self.net.load_state_dict(ck['state'])
        self.net.eval().to(self.dev)
        self.buf = {k: [] for k in ('maps', 'H', 'Q', 'seq', 'idx', 'meta')}
        self.n_in = self.n_kept = self.n_shards = 0
        self.lock = threading.Lock()
        self.t0 = time.time()
        self.stop = False
        threading.Thread(target=self._work, daemon=True).start()

    @torch.no_grad()
    def _segment(self, frames):
        """list of HxWx3 uint8 (same size) -> N x 3 x MH x MW uint8 (obstacle, pickup, player)."""
        x = torch.from_numpy(np.stack(frames)).to(self.dev).permute(0, 3, 1, 2).float().div_(255.0)
        h, w = x.shape[-2:]
        s = (AREA / float(h * w)) ** 0.5
        nh, nw = max(16, int(round(h * s / 16)) * 16), max(16, int(round(w * s / 16)) * 16)
        if (nh, nw) != (h, w):
            x = F.interpolate(x, size=(nh, nw), mode='bilinear', align_corners=False, antialias=True)
        p = self.net(x).softmax(1)[:, 1:4]
        p = F.interpolate(p, size=(MH, MW), mode='area')
        return (p * 255.0 + 0.5).clamp_(0, 255).to(torch.uint8).cpu().numpy()

    def _work(self):
        while not self.stop:
            try:
                items = [self.q.get(timeout=0.5)]
            except queue.Empty:
                continue
            t_end = time.time() + 0.02
            while len(items) < 32 and time.time() < t_end:
                try:
                    items.append(self.q.get(timeout=0.005))
                except queue.Empty:
                    pass
            for it in items:
                if self.keep_rgb > 0:
                    # a few whole pictures, for checking the answers by eye
                    self.keep_rgb -= 1
                    np.savez_compressed(os.path.join(self.out, f'rgb_{it["seq"]}_{it["idx"]}.npz'), rgb=it['rgb'],
                                        H=it['H'], Q=it['Q'], meta=it['meta'])
            groups = {}
            for it in items:
                groups.setdefault(it['rgb'].shape, []).append(it)
            for g in groups.values():
                maps = self._segment([it['rgb'] for it in g])
                with self.lock:
                    for it, m in zip(g, maps):
                        h_, w_ = it['rgb'].shape[:2]
                        for x0, y0, x1, y1 in it.get('ice') or ():     # the App's ice is read right, ours not: testbench.ice_as_app
                            r = np.s_[max(0, int(y0 * MH / h_)):max(0, int(y1 * MH / h_) + 1), max(0, int(x0 * MW / w_)):max(0, int(x1 * MW / w_) + 1)]
                            m[0][r] = np.minimum(255, m[0][r].astype(int) + m[1][r]).astype(np.uint8); m[1][r] = 0
                        self.buf['maps'].append(m)
                        self.buf['H'].append(it['H'])
                        self.buf['Q'].append(it['Q'])
                        self.buf['seq'].append(it['seq'])
                        self.buf['idx'].append(it['idx'])
                        self.buf['meta'].append(it['meta'])
                        self.n_kept += 1
                    if len(self.buf['maps']) >= self.shard:
                        self._flush()

    def _flush(self):
        if not self.buf['maps']:
            return
        b = self.buf
        path = os.path.join(self.out, f'{self.tag}_{self.n_shards:04d}.npz')
        np.savez_compressed(path, maps=np.stack(b['maps']), H=np.stack(b['H']), Q=np.stack(b['Q']),
                            seq=np.array(b['seq'], np.int64), idx=np.array(b['idx'], np.int32),
                            meta=np.array(b['meta']))
        self.n_shards += 1
        log(f'寫入 {path}（{len(b["maps"])} 張，累計 {self.n_kept} 張）')
        self.buf = {k: [] for k in b}

    def flush(self):
        with self.lock:
            self._flush()


STORE = None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ('/', '/index.html') and 'bot' in parse_qs(u.query):
            html = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
            v = int(os.path.getmtime(os.path.join(BOT, 'harness.js')))
            html = html.replace('</body>', f'<script type="module" src="/bot/harness.js?v={v}"></script>\n</body>')
            body = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == '/bot/stats':
            s = STORE
            el = max(1.0, time.time() - s.t0)
            return self._json({'frames': s.n_in, 'kept': s.n_kept, 'shards': s.n_shards, 'q': s.q.qsize(),
                               'per_s': round(s.n_in / el, 1)})
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(n) if n else b''
        if u.path == '/hz/sample':
            q = parse_qs(u.query)
            w, h, K, J = (int(q[k][0]) for k in ('w', 'h', 'k', 'j'))
            if len(body) != w * h * 4 + 2 * K * J:
                return self._json({'error': 'size'}, 400)
            if STORE.max and STORE.n_in >= STORE.max:
                return self._json({'ok': True, 'full': True})
            a = np.frombuffer(body, np.uint8)
            rgb = a[:w * h * 4].reshape(h, w, 4)[..., :3].copy()
            g = a[w * h * 4:]
            STORE.q.put({'rgb': rgb, 'H': g[:K * J].reshape(K, J).copy(), 'Q': g[K * J:].reshape(K, J).copy(),
                         'seq': int(q['seq'][0]), 'idx': int(q['i'][0]), 'meta': self.headers.get('X-Meta', '{}'), 'ice': json.loads(self.headers.get('X-Ice') or '[]')})
            STORE.n_in += 1
            return self._json({'ok': True})
        if u.path in ('/bot/reset', '/bot/telemetry', '/bot/hit'):
            return self._json({'ok': True})
        self.send_error(404)


def main():
    global STORE
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8790)
    ap.add_argument('--out', required=True)
    ap.add_argument('--shard', type=int, default=3000)
    ap.add_argument('--max', type=int, default=0, help='stop keeping pictures after this many (0: no limit)')
    ap.add_argument('--seg', default=os.path.join(BOT, 'vision', 'seg.pt'))
    ap.add_argument('--rgb', type=int, default=0, help='also keep the first N whole pictures (for checking)')
    a = ap.parse_args()
    STORE = Store(os.path.expanduser(a.out), f'p{a.port}_{int(time.time()) % 100000}', a.shard, a.seg, a.max, a.rgb)

    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    if hasattr(signal, 'SIGHUP'):
        signal.signal(signal.SIGHUP, _stop)
    # a page asks for its dozen files all at once: with the default queue of 5 waiting connections
    # macOS turns the rest away, and the page never starts
    ThreadingHTTPServer.request_queue_size = 128
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    srv.daemon_threads = True
    log(f'收集器已啟動：http://127.0.0.1:{a.port}/?bot=1&haz=1（存到 {STORE.out}，{STORE.dev}）')

    def report():
        last = 0
        while True:
            time.sleep(30)
            s = STORE
            log(f'收到 {s.n_in} 張（{(s.n_in - last) / 30:.1f} 張/秒），已處理 {s.n_kept}，佇列 {s.q.qsize()}')
            last = s.n_in
    threading.Thread(target=report, daemon=True).start()

    def stop_file():
        # Windows has no polite way to stop another process: a file named STOP in --out ends it cleanly
        f = os.path.join(STORE.out, 'STOP')
        while not os.path.exists(f):
            time.sleep(1)
        log('看到 STOP 檔，結束收集')
        srv.shutdown()
    threading.Thread(target=stop_file, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        STORE.stop = True
        time.sleep(0.3)
        # whatever is still waiting in the queue is lost; the buffer is written
        STORE.flush()
        log('收集器結束')


if __name__ == '__main__':
    main()
