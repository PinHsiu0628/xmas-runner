"""How fast the bench page runs: game metres per second, ticks per second and pictures sent.
Start testbench.py on PORT first.   python probe.py PORT "skin=orig&app=1" [seconds]"""
import sys, time
from playwright.sync_api import sync_playwright
sys.path.insert(0, __file__.rsplit('imitate', 1)[0])
from headless import ANGLE
port, q, secs = sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 30
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=[ANGLE, '--enable-gpu', '--ignore-gpu-blocklist',
        '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows'])
    pg = b.new_page(viewport={'width': 440, 'height': 956})
    pg.goto(f'http://127.0.0.1:{port}/?bot=1&{q}')
    pg.wait_for_timeout(8000)
    pg.evaluate("""() => { window.__n = 0; const r0 = XR.world.renderer.render; XR.world.renderer.render = function (s, c) { window.__n++; return r0.call(this, s, c); }; }""")
    def snap():
        return pg.evaluate("() => [performance.now(), XR.game.dist, window.__n, XR.game.state, XR.C.SPEED, XR.game.speed]")
    a = snap(); pg.wait_for_timeout(secs * 1000); z = snap()
    dt = (z[0] - a[0]) / 1000
    print(f'{dt:.1f}s  state {z[3]}  metres/s {(z[1]-a[1])/dt:.1f} (SPEED {z[4]}, G.speed {z[5]:.1f})  renders/s {(z[2]-a[2])/dt:.1f}')
    ct = pg.evaluate("() => window.__capT || [0,0,0,0]")
    if ct[0]:
        print(f'captures {ct[0]}: compose {ct[1]/ct[0]:.1f} ms, getImageData {ct[2]/ct[0]:.1f} ms, truth+hazard {ct[3]/ct[0]:.1f} ms')
    b.close()
