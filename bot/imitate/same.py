"""Check that &cfg=CSEED:N gives the same course on two pages: python same.py PORT QUERY"""
import sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, __file__.rsplit('imitate', 1)[0])
from headless import ANGLE
port, q = sys.argv[1], sys.argv[2]
js = "() => XR.ent.obstacles.filter(o => o.alive).slice(0, 10).map(o => o.kind[0] + Math.round(o.d) + ':' + o.x.toFixed(1)).join(' ')"
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=[ANGLE])
    for k in range(2):
        pg = b.new_page(viewport={'width': 440, 'height': 956})
        pg.goto(f'http://127.0.0.1:{port}/?bot=1&fps=0.01&{q}')
        pg.wait_for_timeout(9000 + 3000 * k)
        print(pg.evaluate(js), flush=True)
        pg.close()
    b.close()
