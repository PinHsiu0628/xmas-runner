r"""One bench at a time, whatever happens to the ssh connection.
  python jobq.py add NAME MINUTES "QUERY" [ENV=v ...]   add a job (a name that is already done is skipped)
  python jobq.py work                                   run the queue (one worker only), keep waiting for more
  python jobq.py list
Queue: D:\xmas-cache\queue\todo\*.json, taken in order of their file name; results in D:\xmas-cache\bench."""
import glob, json, os, subprocess, sys, time
Q = os.environ.get('XR_QUEUE', r'D:\xmas-cache\queue'); BENCH = r'D:\xmas-cache\bench'
BOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ('todo', 'done'): os.makedirs(os.path.join(Q, d), exist_ok=True)
def add(name, minutes, query, *env):
    p = os.path.join(Q, 'todo', f'{int(time.time()*1000)}_{name}.json')
    json.dump({'name': name, 'minutes': float(minutes), 'query': query, 'env': list(env)}, open(p, 'w'))
def log(*a):
    with open(os.path.join(Q, 'worker.log'), 'a', encoding='utf-8') as f: print(time.strftime('%m-%d %H:%M:%S'), *a, file=f, flush=True)
def work():
    import msvcrt
    lk = open(os.path.join(Q, 'lock'), 'w')
    try: msvcrt.locking(lk.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError: print('a worker is already running'); return
    log('worker', os.getpid())
    while True:
        js = sorted(glob.glob(os.path.join(Q, 'todo', '*.json')))
        if not js: time.sleep(5); continue
        try: j = json.load(open(js[0]))
        except (ValueError, OSError): time.sleep(1); continue
        out = os.path.join(BENCH, j['name'] + '.json')
        if not os.path.exists(out):
            log('start', j['name'])
            if 'cmd' in j:      # any other single heavy job (training)
                with open(os.path.join(BENCH, j['name'] + '.log'), 'w') as f: rc = subprocess.run(j['cmd'], cwd=BOT, stdout=f, stderr=subprocess.STDOUT).returncode
                json.dump({'rc': rc}, open(out, 'w'))
            else:
                cmd = [sys.executable, os.path.join(BOT, 'imitate', 'benchrun.py'), '--name', j['name'], '--minutes', str(j['minutes']), '--query', j['query'], '--port', '8790']
                for e in j['env']: cmd += ['--env', e]
                r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
                log('end', j['name'], (r.stdout.strip().splitlines() or [r.stderr[-400:]])[-1][:600])
        try: os.replace(js[0], os.path.join(Q, 'done', os.path.basename(js[0])))
        except FileNotFoundError: pass      # taken off the list while it ran
if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'add': add(*sys.argv[2:])
    elif c == 'work': work()
    else:
        for p in sorted(glob.glob(os.path.join(Q, 'todo', '*.json'))): print(os.path.basename(p))
