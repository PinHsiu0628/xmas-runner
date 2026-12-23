"""Try several test-game settings side by side (benchrun.py --record each), then measure each
recording with measure.py, to find the settings that play most like the App.

    python sweep.py --minutes 2 "A:skin=orig&app=1&fw=320&cfg=RW:7,PX:6.2" "B:...@XR_STEER_VMAX=12,XR_STEER_TAU=0.06"

(after @: settings for that AI only)
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('configs', nargs='+', help='NAME:QUERY')
    ap.add_argument('--minutes', type=float, default=2)
    ap.add_argument('--out', default=r'D:\xmas-cache\bench')
    ap.add_argument('--port0', type=int, default=8790)
    ap.add_argument('--no-record', action='store_true')
    ap.add_argument('--env', action='append', default=[])
    a = ap.parse_args()
    procs = []
    for i, c in enumerate(a.configs):
        name, q = c.split(':', 1)
        q, _, envs = q.partition('@')
        cmd = [sys.executable, os.path.join(HERE, 'benchrun.py'), '--name', name, '--minutes', str(a.minutes),
               '--query', q, '--port', str(a.port0 + i), '--out', a.out]
        if not a.no_record:
            cmd.append('--record')
        for e in a.env + [e for e in envs.split(',') if e]:
            cmd += ['--env', e]
        procs.append((name, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
    for name, p in procs:
        out = p.communicate()[0].strip().splitlines()
        print(out[-1] if out else name + ': no output', flush=True)
    if a.no_record:
        return
    for name, _ in procs:
        base = os.path.join(a.out, name)
        subprocess.run([sys.executable, os.path.join(HERE, 'make_data.py'), base, '--out', base + '.npz'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'measure.py'), base + '.npz', '--win', '1000'],
                           capture_output=True, text=True)
        lines = r.stdout.strip().splitlines()
        print(name, '|', lines[1].strip() if len(lines) > 1 else '', '\n', name, '|', lines[-1].strip() if lines else r.stderr[-300:], flush=True)


if __name__ == '__main__':
    main()
