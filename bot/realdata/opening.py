"""The first metres every App game has (measured, 8 games): what lies between the end of the dash (800 m) and the first ready-made
piece at 884 m, passed under the opening shield. Written into course.json as 'open'. python opening.py"""
import json, os
H = os.path.dirname(os.path.abspath(__file__)); p = H + '/course.json'; D = json.load(open(p)); A = json.load(open(H + '/objects_all.json')); P = json.load(open(H + '/objects.json'))
D['open'] = {}
for n, g in (('A', '20261223-003605'), ('B', '20261222-050824'), ('C', '20261222-154509'), ('P', 'phone-20261223')):
    D['open'][n] = {'from': g, 'objects': [[o[0], round(o[1] - 800, 1), o[2], o[3]] for o in (A.get(g) or P[g]) if 800 <= o[1] < 884]}
    print(n, D['open'][n])
json.dump(D, open(p, 'w'))
