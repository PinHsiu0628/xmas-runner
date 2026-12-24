"""Does anything but the seed change a course?  python realdata/determinism.py   (about half a minute, exit 1 when it fails)
The same games are played in real Chrome by players that behave as differently as can be (stands still, sweeps, random, dodges with
full sight), in a different order and on pages with a different past; every piece as built must be the same, in the page, in node's
manifest, and when read from a manifest file."""
import functools, http.server, json, os, subprocess, sys, threading, time
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); SEED = 777
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
INIT = "window.__q=[];window.requestAnimationFrame=(f)=>{window.__q.push(f);return window.__q.length};window.__now=1000;"
PLAY = """([g,how,units])=>{const G=XR.game,C=XR.C;C.IMMORTAL=1;XR.world.renderer.render=()=>{};XR.gameNo=g;let s=how.length*99+g;const r=()=>{s=(s*16807)%2147483647;return s/2147483647};
 if(G.state==='playing'){G.energy=0;C.IMMORTAL=0;}
 const tick=()=>{window.__now+=1000/60;const q=window.__q;window.__q=[];for(const f of q)f(window.__now)};
 for(let i=0;i<400&&G.state!=='menu'&&G.state!=='over';i++)tick(); C.IMMORTAL=1;
 document.getElementById(G.state==='menu'?'startBtn':'againBtn').click(); let to=0,n=0,hits=0,lh=G.lastHitT;
 while(G.dist<units&&n<40000){n++;
  if(how==='still')to=0;else if(how==='sweep')to=Math.sin(n/25)*C.PX;else if(how==='random'){if(n%20===0)to=(r()*2-1)*C.PX;if(r()<.02)Math.random()}
  else{let best=1e9;for(let x=-C.PX;x<=C.PX;x+=.4){let c=Math.abs(x-G.px)*.3;for(const o of XR.ent.obstacles){const z=o.d-G.dist;if(o.alive&&z>-1&&z<16&&Math.abs(o.x-x)<o.hw+.7)c+=50-z}if(c<best){best=c;to=x}}}
  G.px+=Math.max(-.6,Math.min(.6,to-G.px));tick();if(G.lastHitT!==lh){hits++;lh=G.lastHitT}}
 const sp=XR.ent.spawner;return{hash:sp.plan.hash,built:sp.built,hits,dist:Math.round(G.dist),skates:G.skates,state:G.state}}"""
def main():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    subprocess.run(['node', os.path.join(HERE, 'manifest.js'), 'selftest', '--seed0', str(SEED), '--games', '6'], check=True); idx = json.load(open(os.path.join(HERE, 'manifests', 'selftest', 'index.json')))['hash']
    U = f'http://127.0.0.1:{srv.server_port}/?skin=orig&app=1&course=real&step=50&vary=1&cfg=CSEED:{SEED}'; R = {}; bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', headless=True, args=['--use-angle=' + ('d3d11' if os.name == 'nt' else 'metal'), '--enable-gpu', '--ignore-gpu-blocklist'])
        for how, order, extra in (('still', (1, 2, 3, 4, 5, 6), ''), ('sweep', (6, 5, 4, 3, 2, 1), ''), ('random', (3, 1, 6, 2, 5, 4), '&manifest=selftest'), ('dodges', (2, 4, 6, 1, 3, 5), '')):
            q = b.new_page(); q.add_init_script(INIT); q.goto(U + extra)
            for _ in range(100):
                if q.evaluate('()=>!!(window.XR&&XR.game&&XR.ent&&XR.ent.spawner&&XR.world&&XR.world.renderer)'): break
                time.sleep(.2)
            for g in order: R[how, g] = q.evaluate(PLAY, [g, how, 2500])
            q.close()
        b.close()
    for g in range(1, 7):
        S = {h: R[h, g] for h in ('still', 'sweep', 'random', 'dodges')}; n = min(len(s['built']) for s in S.values())
        ok = len({s['hash'] for s in S.values()} | {idx[str(g)]}) == 1 and len({tuple(s['built'][:n]) for s in S.values()}) == 1 and n >= 8; bad += not ok
        print('ok  ' if ok else 'FAIL', 'game', g, idx[str(g)], 'pieces compared', n, 'hits', {h: s['hits'] for h, s in S.items()}, 'state', {s['state'] for s in S.values()})
    print('all the same' if not bad else f'{bad} games differ'); sys.exit(bool(bad))
main()
