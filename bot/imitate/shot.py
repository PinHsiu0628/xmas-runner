"""Screenshots of the bench page with the AI's overlay: python shot.py PORT QUERY OUT_PREFIX [n] [gap_s]"""
import sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, __file__.rsplit('imitate', 1)[0])
from headless import ANGLE
port, q, out = sys.argv[1], sys.argv[2], sys.argv[3]
n, gap = int(sys.argv[4]) if len(sys.argv) > 4 else 3, float(sys.argv[5]) if len(sys.argv) > 5 else 4
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True, args=[ANGLE, '--enable-gpu', '--ignore-gpu-blocklist',
        '--disable-background-timer-throttling', '--disable-renderer-backgrounding'])
    pg = b.new_page(viewport={'width': 440, 'height': 956})
    pg.goto(f'http://127.0.0.1:{port}/?bot=1&{q}')
    pg.wait_for_timeout(15000)
    for i in range(n):
        pg.screenshot(path=f'{out}{i}.jpg', quality=70, type='jpeg')
        pg.wait_for_timeout(gap * 1000)
    b.close()
