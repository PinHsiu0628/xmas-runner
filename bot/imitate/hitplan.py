"""What the planner wanted in the second before each hit (bench recording): python hitplan.py NAME [hit index...]"""
import gzip, json, os, sys
B = r'D:\xmas-cache\bench'
name = sys.argv[1]
idx = [int(a) for a in sys.argv[2:]] or [0, 1, 2]
st = json.load(open(os.path.join(B, name + '.json'), encoding='utf-8'))
rows = [json.loads(l) for l in gzip.open(os.path.join(B, name, 'ai.jsonl.gz'), 'rt', encoding='utf-8')]
for i in idx:
    h = st['hits'][i]
    th = h['now']
    print(f"== hit {i} {h['kind']} at {th:.2f}: obstacle x {h['x'] - h['hw']:+.2f}..{h['x'] + h['hw']:+.2f} m, santa {h['px']:+.2f} m")
    for r in rows:
        if th - 1.2 <= r['t'] <= th + 0.02 and 'pu' in r:
            pu = r['pu']
            print(f"  -{th - r['t']:.2f}s u {r.get('u', 0):+.2f} target {r.get('tu', 0):+.2f} danger {r.get('danger', 0):.2f} "
                  f"plan@0.2 {pu[4]:+.2f} @0.5 {pu[10]:+.2f} @0.8 {pu[16]:+.2f} @1.0 {pu[20]:+.2f} kept {r.get('kept', '')}")
