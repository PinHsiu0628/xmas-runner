"""How fast he really moves sideways when the plan asks for its top speed: the controller's own law, picture by picture.
python reach.py  -> planned speed, pictures per second, what is carried out (without / with XR_STEER_FF)"""
import math
K, DT0, L = 1.1, .09, .10; TAU = .06
for dt in (.050, .035, .025, 1 / 60):
    lead = max(0, L + K * (dt - DT0)); kf = 1 - math.exp(-dt / TAU)
    print('%2.0f pictures/s: lead %.3f s, carried out per picture %2.0f%%: ' % (1 / dt, lead, 100 * kf), '  '.join('planned %.1f -> %.1f' % (v, min(12, v * lead * kf / dt)) for v in (3.5, 4, 5, 7)), ' | with FF: as planned')
