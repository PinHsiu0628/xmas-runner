"""What is a battery worth against the risk of a hit, by how much is left?  From the rates measured on whole games: V(e) = metres still to come
with e left (drain, batteries and hits come at their measured rates per km; a hit costs 36, dead at 0). Then for the planner, where a sure hit
costs 1000:  worth(e) = 1000 * (V(e+5) - V(e)) / (V(e) - V(e-36)).      python value.py DRAIN CANS HITS"""
import sys, numpy as np
drain, cans, hits = map(float, sys.argv[1:4]); dt = 0.25 / drain * 1.0; g = np.arange(0, 90.01, .25); n = len(g); V = np.zeros(n)      # dt km in which 0.25 battery runs out
pc, ph = cans * dt, hits * dt; up = np.minimum(np.arange(n) + 20, n - 1); dn = np.arange(n) - 144
for _ in range(60000):
    W = lambda i: np.where(i > 0, V[np.maximum(i, 0)], 0.0); b = np.arange(n) - 1; N = dt * 1000 + (1 - pc - ph) * W(b) + pc * W(up - 1) + ph * W(dn - 1); N[0] = 0
    if np.max(np.abs(N - V)) < 1e-5: break
    V = N
print('drain %.1f cans %.1f hits %.2f per km: from 90 left %.0f m to come' % (drain, cans, hits, V[-1]))
for e in (5, 10, 15, 20, 30, 36, 40, 50, 60, 70, 75, 80, 85, 88): i = int(e * 4); lost = V[i] - (V[i - 144] if i > 144 else 0); print('  %2d left: %5.0f m to come, a battery +%4.0f m, a hit -%5.0f m -> worth %4.0f' % (e, V[i], V[min(i + 20, n - 1)] - V[i], lost, 1000 * (V[min(i + 20, n - 1)] - V[i]) / lost))
