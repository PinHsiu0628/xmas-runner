"""Obstacle rows per 100 m and their widths in the test game, straight from the game (no AI).
Start testbench.py on PORT first.   python rows.py PORT "query1" "query2" ..."""
import sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, __file__.rsplit('imitate', 1)[0])
from headless import ANGLE
port = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=[ANGLE, '--enable-gpu', '--ignore-gpu-blocklist'])
    for q in sys.argv[2:]:
        pg = b.new_page(viewport={'width': 440, 'height': 956})
        pg.goto(f'http://127.0.0.1:{port}/?bot=1&fps=0.01&{q}')
        pg.wait_for_timeout(12000)
        r = pg.evaluate("""() => { const G = XR.game, C = XR.C; const os = XR.ent.obstacles.filter(o => o.alive && o.d > G.dist);
            const rows = {}; for (const o of os) { const k = Math.round(o.d); (rows[k] = rows[k] || []).push(o.hw * 2); }
            const ks = Object.keys(rows).map(Number).sort((a, b) => a - b); const span = ks[ks.length - 1] - ks[0];
            const cover = ks.map(k => rows[k].reduce((a, b) => a + b, 0) / (2 * C.RW));
            return [ks.length, span, ks.length / span * 100, cover.reduce((a, b) => a + b, 0) / ks.length, C.RW, C.GAP_MUL, C.SPEED, G.dist]; }""")
        print(f'{q}: {r[0]} rows over {r[1]:.0f} m = {r[2]:.1f} per 100 m, mean row cover {r[3]:.2f} of road (RW {r[4]}, GAP_MUL {r[5]}, SPEED {r[6]}, at {r[7]:.0f} m)', flush=True)
        pg.close()
    b.close()
