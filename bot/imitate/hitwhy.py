"""Sort the bench's hit explanations (testbench log) into causes: python hitwhy.py LOG [k]
k: AI u per true u (aim u_per_m x RW; default 1.26)."""
import io, re, sys
from collections import Counter
log, k = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 1.26
pat = re.compile(r'撞到 (\w+)（u ([+-][\d.]+)…([+-][\d.]+)）角色 u ([+-][\d.]+)（AI 以為 ([+-][\d.]+)）；(.*?)；目標 u：撞前0.5s ([+-][\d.]+)、0.25s ([+-][\d.]+)')
C, kinds = Counter(), Counter()
for line in io.open(log, encoding='utf-8', errors='replace'):
    if '撞到' not in line:
        continue
    m = pat.search(line)
    if not m:
        C['not driving' if '沒在駕駛' in line else 'unparsed'] += 1
        continue
    kind, a, b, su, ai, mid, t5, t2 = m.groups()
    a, b, su, ai, t5, t2 = map(float, (a, b, su, ai, t5, t2))
    hz = re.findall(r'([\d.]+)', mid.split('：')[-1]) if '危險' in mid else []
    hz5 = float(hz[1]) if len(hz) > 1 else None   # first number is '0.5'
    kinds[kind] += 1
    pad = 0.5 / 7 + 0.02                           # Santa's half width in u, plus a little
    T = t2 / k                                     # the AI's target a quarter second before, in true u
    inside = a - pad < T < b + pad
    if hz5 is not None and hz5 < 0.5:
        C['hazard net missed it (0.5 s before)'] += 1
    elif inside:
        C['target was inside the obstacle'] += 1
    else:
        C['target clear, Santa did not get there'] += 1
        if '-v' in sys.argv:
            print(f'  {kind:8s} obst {a:+.2f}..{b:+.2f}  santa {su:+.2f}  AI thinks {ai / k:+.2f}  target {T:+.2f} (0.5s before {t5 / k:+.2f})')
tot = sum(C.values())
for c, n in C.most_common():
    print(f'{n:4d} {n / tot:5.0%}  {c}')
print('kinds', dict(kinds))
