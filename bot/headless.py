"""Run the web testbench in a hidden Chrome window, so the AI can practise for hours without a
visible browser (and without the page being closed or reloaded under it).

    cd ~/xmas-runner && bot/.venv/bin/python bot/testbench.py --port 8766 &
    bot/.venv/bin/python bot/headless.py --minutes 60

It opens http://127.0.0.1:PORT/?bot=1 (plus any --query), watches /bot/stats, and reloads the
page if frames stop arriving. Needs Google Chrome and the playwright package (pip install
playwright); no separate browser download.

Training pictures for the vision network (testbench started with --samples DIR):

    bot/.venv/bin/python bot/headless.py --port 8770 --minutes 60 --query "data=1&skin=rand" --reseed 75

--reseed reloads the page every so many seconds with a new random look (seed) and a window
size picked from --sizes.
"""
import argparse
import json
import random
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

# draw WebGL on the real graphics card: Metal on a Mac, Direct3D 11 on Windows, OpenGL elsewhere
ANGLE = '--use-angle=' + {'darwin': 'metal', 'win32': 'd3d11'}.get(sys.platform, 'gl')


def stats(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/bot/stats', timeout=5) as r:
            return json.load(r)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8766)
    ap.add_argument('--minutes', type=float, default=30)
    ap.add_argument('--width', type=int, default=1024)
    ap.add_argument('--height', type=int, default=768)
    ap.add_argument('--query', default='', help='extra URL parameters, e.g. skin=2')
    ap.add_argument('--show', action='store_true', help='show the window instead of hiding it')
    ap.add_argument('--reseed', type=float, default=0, help='reload with a new seed and window size every N seconds')
    ap.add_argument('--sizes', default='1024x768,1280x720,1200x900,800x800,390x844,430x932,600x900,900x600',
                    help='window sizes for --reseed')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}/?bot=1' + (('&' + a.query) if a.query else '')
    sizes = [tuple(int(v) for v in x.split('x')) for x in a.sizes.split(',') if 'x' in x]
    t_end = time.time() + a.minutes * 60
    with sync_playwright() as p:
        browser = page = None

        def open_page(w, h, u):
            """(Re)start Chrome when it is gone (it can crash after hours of WebGL), then load u.
            Only the page itself is waited for, not three.js from the internet: a slow download
            must not count as a failed load (the page keeps loading on its own)."""
            nonlocal browser, page
            if browser is None or not browser.is_connected():
                if browser is not None:
                    print(time.strftime('%H:%M:%S'), 'Chrome closed: starting it again', flush=True)
                    try:
                        browser.close()
                    except Exception:
                        pass
                browser = p.chromium.launch(channel='chrome', headless=not a.show,
                                            args=[ANGLE, '--enable-gpu', '--ignore-gpu-blocklist',
                                                  '--disable-background-timer-throttling',
                                                  '--disable-renderer-backgrounding',
                                                  '--disable-backgrounding-occluded-windows'])
                page = None
            if page is None or page.is_closed():
                page = browser.new_page(viewport={'width': w, 'height': h})
            else:
                page.set_viewport_size({'width': w, 'height': h})
            page.goto(u, wait_until='domcontentloaded', timeout=60000)

        def load(w, h, u):
            try:
                open_page(w, h, u)
            except Exception as e:
                print(time.strftime('%H:%M:%S'), 'reload failed', str(e).splitlines()[0], flush=True)
                if browser is not None and not browser.is_connected():
                    try:
                        open_page(w, h, u)
                    except Exception as e2:
                        print(time.strftime('%H:%M:%S'), 'restart failed', str(e2).splitlines()[0], flush=True)

        load(a.width, a.height, url)
        last_frames, last_change = -1, time.time()
        next_seed = time.time() + a.reseed
        while time.time() < t_end:
            time.sleep(10)
            if a.reseed:
                if time.time() >= next_seed:
                    w, h = random.choice(sizes)
                    load(w, h, url + f'&seed={random.randrange(1, 10**9)}')
                    next_seed = time.time() + a.reseed
                continue
            s = stats(a.port)
            frames = s['frames'] if s else -1
            if frames != last_frames:
                last_frames, last_change = frames, time.time()
            elif time.time() - last_change > 40:
                print(time.strftime('%H:%M:%S'), 'no frames for 40 s: reloading', flush=True)
                # a full machine can lose Chrome's graphics process for good: start Chrome afresh
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass
                    browser = None
                load(a.width, a.height, url)
                last_change = time.time()
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass


if __name__ == '__main__':
    main()
