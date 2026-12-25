"""Pixel-only autopilot for a lane-free endless runner (the Xmas Runner clone, or the original
phone game seen through iPhone Mirroring).

It never reads game state. From each picture it works out:

  road     the two straight road edges and the row where they meet (the horizon). Every point
           on the road then gets a lateral position u (-1 = left edge, +1 = right edge) and a
           depth value q = 1 / (y - horizon_y). On a flat road q grows linearly with distance,
           whatever the camera height, tilt, field of view or window size.
  grid     the road is resampled into rows of equal q (= equal distance = equal time) and
           columns of equal u, so the road slides down the grid at one steady rate.
  flow     that rate is measured by matching the road texture between frames. The time left
           before something reaches Santa is its row / rate: no speed constants anywhere.
  santa    the blob near the bottom that stays put while the road moves; confirmed by
           checking that it follows the mouse (which also measures gain and input delay).
  objects  anything on the road that does not look like asphalt, tracked frame to frame and
           judged by size, fire colours and sideways motion, then by what touching it did to
           the battery bar (up = good, down = bad), so new icons are learnt while playing.
  plan     dynamic programming over (row = time, column = lateral position).
  control  a held mouse drag that moves Santa to the planned column, corrected by where Santa
           is actually seen, allowing for the measured input delay.
"""
import base64
import math
import os
import numpy as np

NC = 120                  # grid columns
U_MAX = 1.25              # the grid covers u in [-U_MAX, U_MAX], a bit past both road edges
DU = 2 * U_MAX / NC
COL_U = (-U_MAX + (np.arange(NC) + 0.5) * DU).astype(np.float32)
RA = 110                  # grid rows from Santa's feet to the far limit
RB_MAX = 24               # grid rows behind Santa, towards the bottom of the screen
FAR = 0.13                # far limit, as a fraction of the height between feet and horizon
LUMA = np.array([0.299, 0.587, 0.114], np.float32)

IDLE, CALIB, PLAY = 'idle', 'calibrate', 'play'
LABELS = ('bad', 'energy', 'pickup', 'pass')
LAGS = np.arange(0.0, 0.461, 0.02)   # input delays tried when re-measuring the delay while playing
# Steering closes the gap to the target with this time constant (seconds) rather than in one
# frame: a one-frame (deadbeat) correction starts to wobble as soon as the delay guess is a
# little off or frames come unevenly, and then he never stands still where he should be.
STEER_TAU = float(os.environ.get('XR_STEER_TAU', 0.06))    # 0.12 before 12/23 (bench App mode: 8.4 -> 6.5 hits/km); 0: the old one-frame correction (for comparing)
STEER_VMAX = float(os.environ.get('XR_STEER_VMAX', 12.0))  # fastest sideways steering, road half widths per second
PLAN_DEPTH = os.environ.get('XR_PLAN_DEPTH', 'recent')  # 'union': a box reaches as far as it ever looked (old way)
OLD_CONFIRM = os.environ.get('XR_OLD_CONFIRM') == '1'    # the old confirmation rules (for comparing)
HAZ_ON = os.environ.get('XR_NO_HAZ') != '1'              # plan from the hazard network when there is one
HZ_MARGIN = int(os.environ.get('XR_HZ_MARGIN', 4))       # extra columns kept clear on each side
HZ_SKIP_OLD = os.environ.get('XR_HZ_KEEP_OLD') != '1'    # skip the box detector while the hazard network plans
# While playing, how long the road may seem to stand still before letting go: a big message and
# confetti over the road (a goal reached) can hide the motion for 1.5 s, and letting go then
# leaves him unsteered for seconds. The end screen is let go of only a little later.
STOP_RELEASE = float(os.environ.get('XR_STOP_RELEASE', 2.6))
# The road's scrolling can't be read for a few seconds, but the picture keeps changing about as
# much as it did while running (a goal's big text and confetti in a tall phone picture): the game
# runs on, so keep driving at the last measured speed for up to this long (0: let go as before).
COAST_MAX = float(os.environ.get('XR_COAST_MAX', 12.0))
COAST_FRAC = float(os.environ.get('XR_COAST_FRAC', 0.3))  # "changing": at least this share of the running amount
HZ_TDIL = int(os.environ.get('XR_HZ_TDIL', 1))           # a moment counts as dangerous as its neighbours (steps)
HZ_VLAT = float(os.environ.get('XR_HZ_VLAT', 5.0))       # sideways speed the plan may use (u per second)
HZ_LEAD_K = float(os.environ.get('XR_HZ_LEAD_K', 1.1))   # lead grows by this per second of time between pictures (12/23 bench: best 0.11 s at 0.044 s, 0.16 at 0.09)
HZ_LEAD_DT0 = 0.09                                         # ...counted from the bench's (~11 pictures a second)
HZ_LEAD = float(os.environ.get('XR_HZ_LEAD', 0.16))      # steer towards where the plan is this long after lat
SANTA_OUT = float(os.environ.get('XR_SANTA_OUT', 0.009))     # take this much (road half widths) off his reading outwards
SANTA_VK = float(os.environ.get('XR_SANTA_VK', 0.012))       # and this many seconds of his sideways speed
SANTA_ERR = float(os.environ.get('XR_SANTA_ERR', 0))          # test bench: extra reading error, std in road half widths (the App: ~0.06 in all)
HZ_W = float(os.environ.get('XR_HZ_W', 1000.0))          # cost of a sure hurt
HZ_POW = float(os.environ.get('XR_HZ_POW', 1.0))         # probability ** HZ_POW before weighing
HZ_LAM = float(os.environ.get('XR_HZ_LAM', 0.12))        # cost per column moved (grows with time)
HZ_HYST = float(os.environ.get('XR_HZ_HYST', 0.012))     # cost per column away from the last plan
HZ_QV = float(os.environ.get('XR_HZ_QV', 1.0))           # scale of the pickup value
HZ_EDGE = float(os.environ.get('XR_HZ_EDGE', 0.0))       # scale of _plan's costs for nearing the road edges
HZ_SOFT_W = float(os.environ.get('XR_HZ_SOFT_W', 100.0))   # cost of being near danger (fades over HZ_SOFT_R columns)
HZ_SOFT_R = int(os.environ.get('XR_HZ_SOFT_R', 12))
# a sideways move pays for the danger it passes through: 0 no, 1 the worse of the two steps'
# danger, 2 the lesser (each step's danger already spreads to its neighbours, see HZ_TDIL)
HZ_SWEEP = int(os.environ.get('XR_HZ_SWEEP', 2))
HZ_CENTRE = float(os.environ.get('XR_HZ_CENTRE', 0.25))  # cost per u away from the middle
# The road's edges are found in the median of a few frames from the last second instead of the
# newest frame alone: the camera stands still, so the road stays put while Santa, obstacles,
# pickups and their glows move on and drop out. One frame's edges can follow a fence, a glow or a
# gauge and put the horizon far off, and the depth grid, the road's speed and the timing of the
# near guard all hang on it.
ROAD_BG = os.environ.get('XR_ROAD_BG', '1') == '1'
# The near guard (see _near_guard): obstacles the picture labelling sees right in front of Santa
# count as danger at the moment the road's speed brings them to him, whatever the hazard network
# says. A camera, sizes or speeds the network was not trained on make it unsure exactly there.
GEO_ON = os.environ.get('XR_GEO', '1') == '1'
GEO_T = float(os.environ.get('XR_GEO_T', 0.8))          # how far ahead it looks (s)
GEO_P = float(os.environ.get('XR_GEO_P', 0.5))          # obstacle probability that counts
GEO_K = float(os.environ.get('XR_GEO_K', 0.9))          # how sure a mark is, as a hurt probability
GEO_LEN = float(os.environ.get('XR_GEO_LEN', 0.3))      # longest a thing may stay in the way (s)
GEO_PAD = float(os.environ.get('XR_GEO_PAD', 0.08))     # timing error allowed on each side (s)
GEO_SHIFT = float(os.environ.get('XR_GEO_SHIFT', 4.0))  # compare with the picture from when it was this many rows further
GEO_CONFIRM = os.environ.get('XR_GEO_CONFIRM', '1') == '1'  # 0: only drop what stays put (the first version)
# ---- The planner since 12/22 (XR_PLAN=1 brings back the one before, for comparing). What the real
# App recordings showed (bot/apptest.py): the old one widened every danger to its neighbours at full
# strength, sideways (HZ_MARGIN) and in time (HZ_TDIL, GEO_PAD on top of the guard's own window),
# and timed the near guard one row early. A real gap of 0.2 s between two obstacles then vanished
# from its map, every way looked as bad as the obstacle itself, and the cheapest of the bad ways
# could be straight through a row of spikes while he stood where nothing would have touched him.
PLAN_V = int(os.environ.get('XR_PLAN', 2))
# XR_IMIT=1: where to steer comes from the imitation network (imitate/imit.pt, learned from a
# person playing the real game) instead of the planner; everything else (finding Santa,
# calibration, how the mouse moves him) stays the same. XR_IMIT_HOR: how far ahead it looks.
IMIT = os.environ.get('XR_IMIT', '0') == '1' or float(os.environ.get('XR_IMIT_PREF', 0)) > 0
IMIT_PT = os.environ.get('XR_IMIT_PT')
# XR_IMIT_PREF=w: the imitation network only leans the planner's choice (cost w per u away from its wish, a
# sure hurt costs 1000) and never steers. XR_SAFE=1: every target passes safety.py before the mouse moves
IMIT_PREF = float(os.environ.get('XR_IMIT_PREF', 0))
SAFE_ON = os.environ.get('XR_SAFE', '0') == '1'
IMIT_HOR = float(os.environ.get('XR_IMIT_HOR', '0.4'))
# the near guard: when a thing's foot reaches his feet = rows ahead / road speed (measured on the
# App recordings: median error -0.06 .. 0.00 s, where "one row less" was 0.07 - 0.13 s early); it
# touches him from GEO_PRE before that to GEO_POST after, and the timing is unsure by
# GEO_SIG0 + GEO_SIG1 * (time to go): the chance it touches him at each moment, not a hard window
GEO_V2 = os.environ.get('XR_GEO_V2', '1' if PLAN_V == 2 else '0') == '1'
GEO_PRE = float(os.environ.get('XR_GEO_PRE', 0.04))
GEO_POST = float(os.environ.get('XR_GEO_POST', 0.12))
# Two rows of obstacles 0.2 s apart (12/25: half of all hits): the network's map has a moment every 0.1 s, so the way between them closes in
# the blur. 1: the near guard is worked out at the planner's own moments, and where it sees a thing standing in a column, the network's danger
# there within GEO_FINE_W s of it is taken for the same thing, at the guard's time. What the guard does not see (what moves) stays the network's.
# 2: only worked out at the planner's own moments; the network's danger stays whole (12/25: on the App's pictures mode 1 loses real danger, 88 -> 66%, hzcurve.py).
GEO_FINE = int(os.environ.get('XR_GEO_FINE', '0'))
# The map goes on calling a place danger for 0.1-0.15 s after the obstacle has gone by, on the App's pictures as on the bench's (hzcurve.py), so he turns
# back too late behind a long wall (dw_base: 29 of 34 hits). > 0: danger ends this many s earlier; where it comes closer (rises) nothing is taken away.
HZ_TRAIL = float(os.environ.get('XR_HZ_TRAIL', 0))
GEO_FINE_W = float(os.environ.get('XR_GEO_FINE_W', 0.12))
GEO_FINE_T = float(os.environ.get('XR_GEO_FINE_T', 0.6))     # this far ahead
GEO_SIG0 = float(os.environ.get('XR_GEO_SIG0', 0.03))
GEO_SIG1 = float(os.environ.get('XR_GEO_SIG1', 0.08))
# XR_GEO_MULTI=1: the guard's check that a thing came with the road compares with every picture
# from GEO_MULTI_LO to GEO_MULTI_HI s ago, not only the one nearest 0.3 s ago. The App's hollow
# fences are labelled in some pictures and not in others; with one picture to compare, a fence
# missing from it is thrown away as "stays put" (App recordings: 14% of the things that reached him
# 0.1-0.3 s later; against every picture 4%, while marks with nothing arriving there went from 10%
# to 12%). Off: on the App recordings it changed no dangerous command, and on the test bench it
# cost 13-16 ms a picture and was hit more (close camera: 2.83 a km against 2.25, 22 spike hits
# against 10). Worth another try only done faster.
GEO_MULTI = os.environ.get('XR_GEO_MULTI', '0') == '1'
GEO_MULTI_LO = 0.08
GEO_MULTI_HI = 0.4
# danger itself costs HZ_W * chance; being next to it costs less: sideways, fading over HZ2_MR
# columns from HZ2_MW, and a moment just before or after it HZ2_TW. So when no way is free, a near
# miss is chosen over a sure hit
HZ2_MW = float(os.environ.get('XR_HZ2_MW', 500.0))
HZ2_MR = int(os.environ.get('XR_HZ2_MR', 6))
HZ2_TW = float(os.environ.get('XR_HZ2_TW', 300.0))
# the next HZ2_NEAR s after the commands already sent arrive: never step into sure danger
# (chance >= HZ2_PF) while any way through that time avoids it; only when none does, the least bad
HZ2_NEAR = float(os.environ.get('XR_HZ2_NEAR', 0.6))
HZ2_PF = float(os.environ.get('XR_HZ2_PF', 0.5))
# sideways speed the plan may count on (u per second): on the App he really moved at most 3.5 - 4.3
# over 0.1 s, but only because the plans never asked for more. Measured from the mouse (12/24,
# realdata/motion.py): Santa follows it after 0.13 s with no lag, up to 7.6. 7 is what he can do
HZ2_VLAT = float(os.environ.get('XR_HZ2_VLAT', 3.5))
# keep the way chosen a moment ago (re-planned from where he is) unless the new best is cheaper by
# this much: two nearly equal ways must not make him swing from side to side frame after frame
HZ2_SWITCH = float(os.environ.get('XR_HZ2_SWITCH', 60.0))
HZ2_BIG = 1e5
# when no way is clean (a tight pair of obstacles), the least bad one changes with every small wobble
# of the map, and each change of mind costs 0.05-0.1 s of the dodge. The last way is then kept unless
# its worst moment is more than this much worse than the best way's. 0 = off
HZ2_KEEP = float(os.environ.get('XR_HZ2_KEEP', 0))
# a move of d columns in 0.05 s costs this * d^2: with a high top speed allowed (HZ2_VLAT) the plan would
# wait on the far side and dash at the last moment; this makes it drift towards the next way out early,
# and keeps the dash for when nothing else is left. 0 = off
# The smoothing below (STEER_TAU) carries out only 1 - exp(-dt/TAU) of what the plan asks per picture: planned at 7 half
# widths/s he moved at 4.4 (0.05 s a picture; 4.0 at the App's 0.035), so 'there is still time' was not true and he left
# too late (12/24, realdata/esc.py). 1: a step of a real sideways move is carried out whole; small ones stay smoothed.
# The App's beginning is a dash far too fast to measure: its false readings then held on for seconds (or for
# good: with the search range empty nothing ever lowered the trust in them). 1 = every picture also looks at
# all shifts, and readings that agree with each other but not with the rate in use replace it.
# Road edges: an upright strip of the game's display beside the road passed for the road's edge, the horizon came out a whole
# picture too high and stayed there for 3-4 s after the dash (two App games). 1 = both sides must lean like a road, and
# several pictures that agree with each other replace what is in use.
ROAD_FIX = os.environ.get('XR_ROAD_FIX', '0') == '1'
ROAD_YH = float(os.environ.get("XR_ROAD_YH", 0.25))      # the horizon is at most this far above the picture (picture heights)
FLOW_FIX = os.environ.get('XR_FLOW_FIX', '0') == '1'
STEER_FF = float(os.environ.get('XR_STEER_FF', 0))
HZ2_ACC = float(os.environ.get('XR_HZ2_ACC', 0))
# a shield (a gold pickup) makes what follows harmless for a few seconds. The App puts one right in front of
# a double wall that is close to impossible to thread (12/24, realdata/shieldwall.py: the human took it and ran
# through; without it he was hit there both times). > 0: the planner knows this, and a way over a
# shield is taken unless it costs this much more than the best other way. 0 = off: a pickup like any other
SHIELD = float(os.environ.get('XR_SHIELD', 0))
SHIELD_GOLD = float(os.environ.get('XR_SHIELD_GOLD', 0.4))   # least share of the pickup that is gold
SHIELD_T = float(os.environ.get('XR_SHIELD_T', 3.0))      # seconds it surely lasts (4 on the App's display)
# XR_CAN_V: what touching a battery is worth to the planner, where a sure hurt costs 1000 (0: as before, every pickup 25-95).
# In the App (2 long recordings) a hit costs 36, a battery gives 5 and 1.9 a second run out: 5/36 of a hurt = 139, and he starves
# without them. Skates: 14 give 5 s at 1.5x, some 57 m for nothing = 4.6 battery, so 9 each (XR_SKATE_V). Told apart by colour.
CAN_V = float(os.environ.get('XR_CAN_V', 0))
SKATE_V = float(os.environ.get('XR_SKATE_V', 10))
# XR_CAN_DYN=1: that worth goes by how much is left. From realdata/value.py: metres still to come with e left, at the measured drain, batteries and
# hits a km; worth = 1000 x what a battery adds / what a hit takes. Flat in the middle, steep when nearly empty (a hit ends it there anyway), little when nearly full.
CAN_DYN = os.environ.get('XR_CAN_DYN', '0') == '1'
CAN_DYN_E = (0.0, 0.055, 0.11, 0.167, 0.222, 0.333, 0.667, 0.778, 0.833, 0.889, 0.944, 0.978, 1.0)
CAN_DYN_F = (7.0, 6.5, 3.3, 2.1, 1.55, 1.0, 1.0, 0.9, 0.82, 0.67, 0.4, 0.14, 0.05)
SHIELD_SURE = os.environ.get('XR_SHIELD_SURE', '0') == '1'  # a shield he can no longer reach (the moves sent decide it) opens no wall
SHIELD_IN = float(os.environ.get('XR_SHIELD_IN', 0))   # go this much (u) inside its edges: misses by a hair cost the double rows 70-90 m later (12/24)
SHIELD_V = float(os.environ.get('XR_SHIELD_V', 0))        # u/s counted on for the way to a shield (0: as for the rest)
SHIELD_EARLY = float(os.environ.get('XR_SHIELD_EARLY', 0))  # it hovers, so it looks further away than it is: s it comes earlier than it seems
# planned moments: HZ2_DT1 apart for the first HZ2_T1 s after the commands arrive, then 0.1 s
# how far out his body centre can get before anything is learned. It was 1.22: the plan then went
# round the outside of walls that reach the road side, where he cannot go, and he ran into them
CAL_V2 = os.environ.get('XR_CAL2', '1') == '1'
LAT0 = 0.13          # delay to start from when it could not be measured (the phone window: 0.13 s)
HARD0 = float(os.environ.get('XR_HARD0', 1.22))
SANTA_NN = os.environ.get('XR_SANTA_NN', '1') == '1'   # find Santa by the network first, colour second (12/23: bench 53 -> 39 hits)
HZ2_TMAX = os.environ.get('XR_HZ2_TMAX', '1') == '1'   # moments between map rows take the worse row (with SANTA_NN: 39 -> 33)
HZ2_DT1 = float(os.environ.get('XR_HZ2_DT1', 0.05))
HZ2_T1 = float(os.environ.get('XR_HZ2_T1', 1.0))
# how much the hazard network's own danger map counts (0: danger comes only from the near guard,
# which then should look the whole 2 s ahead, XR_GEO_T=2)
HZ_NET_W = float(os.environ.get('XR_HZ_NET_W', 1.0))
# Things drawn over the road that stay put on the screen while the road moves under them (the App's
# "Express Delivery" banner, a score, a gauge): obstacles pass behind them and come out close to
# Santa. Without this the near guard sees them come out of nowhere, takes them for something that
# stays put, and drops them. With it: (1) a thing coming out from under such a cover counts as
# having come with the road, and (2) what went in under a cover is carried on at the road's speed
# while it cannot be seen, and counts as danger there.
OCC_ON = os.environ.get('XR_OCC', '1') == '1'
OCC_MIN_W = float(os.environ.get('XR_OCC_MIN_W', 0.15))      # a cover counts when at least this share of the screen wide
OCC_MIN_CELLS = int(os.environ.get('XR_OCC_MIN_CELLS', 40))    # ... and this many cells of the coarse map (4 x 4 pixels each)
GEO_BESIDE = os.environ.get('XR_GEO_BESIDE', '1') == '1'   # the near guard also counts things just beside him
OCC_DISC = float(os.environ.get('XR_OCC_DISC', 60.0))   # least difference (sum of RGB, 0-255) that can tell cover from road


def _erf(x):
    """error function (Abramowitz & Stegun 7.1.26, error < 1.5e-7), on arrays"""
    s = np.sign(x)
    a = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * a)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-a * a)
    return s * y


def col_of(u):
    return (u + U_MAX) / DU - 0.5


def median_frames(frames):
    """np.median(np.stack(frames), 0) for a few uint8 pictures, ~15x faster: an odd-even
    transposition sort, element by element."""
    a = list(frames)
    n = len(a)
    for p in range(n):
        for i in range(p % 2, n - 1, 2):
            lo = np.minimum(a[i], a[i + 1])
            a[i + 1] = np.maximum(a[i], a[i + 1])
            a[i] = lo
    if n % 2:
        return a[n // 2].astype(np.float64)
    return (a[n // 2 - 1].astype(np.float64) + a[n // 2]) / 2


def rgb_range(a):
    """max - min over the last axis (3 colours) of a float array, quickly."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)


def label_runs(mask):
    """8-connected components of a 2-D bool array, found on runs. Returns a list of
    (rows, starts, ends) arrays, one entry per run (ends exclusive)."""
    H, W = mask.shape
    pad = np.zeros((H, W + 2), np.int8)
    pad[:, 1:-1] = mask
    d = np.diff(pad, axis=1)
    rs, cs = np.nonzero(d == 1)
    _, ce = np.nonzero(d == -1)
    n = len(rs)
    if n == 0:
        return []
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    first = np.searchsorted(rs, np.arange(H + 1))
    for r in range(1, H):
        i, a1 = first[r - 1], first[r]
        j, b1 = first[r], first[r + 1]
        while i < a1 and j < b1:
            if cs[j] <= ce[i] and cs[i] <= ce[j]:
                x, y = find(i), find(j)
                if x != y:
                    parent[y] = x
            if ce[i] < ce[j]:
                i += 1
            else:
                j += 1
    groups = {}
    for k in range(n):
        groups.setdefault(find(k), []).append(k)
    out = []
    for idx in groups.values():
        idx = np.asarray(idx)
        out.append((rs[idx], cs[idx], ce[idx]))
    return out


def row_runs(m):
    """For each True cell, the length of the run of True cells it belongs to along its row."""
    h, w = m.shape
    pad = np.zeros((h, w + 2), np.int8)
    pad[:, 1:-1] = m
    d = np.diff(pad, axis=1)
    out = np.zeros((h, w), np.int32)
    rs, cs = np.nonzero(d == 1)
    re_, ce = np.nonzero(d == -1)
    for r, a, b in zip(rs, cs, ce):
        out[r, a:b] = b - a
    return out


def dilate(m):
    d = m.copy()
    d[1:] |= m[:-1]
    d[:-1] |= m[1:]
    e = d.copy()
    e[:, 1:] |= d[:, :-1]
    e[:, :-1] |= d[:, 1:]
    return e


def hue_of(rgb):
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mx = rgb.max(1)
    c = mx - rgb.min(1) + 1e-6
    h = np.where(mx == r, ((g - b) / c) % 6, np.where(mx == g, (b - r) / c + 2, (r - g) / c + 4))
    return h * 60.0


# ---------------------------------------------------------------------------------- road
class RoadModel:
    """Straight road edges x = a + b*y, the horizon row where they meet, the asphalt colour."""

    def __init__(self):
        self.valid = False
        self.p = None          # aL, bL, aR, bR
        self.ref = None        # asphalt colour (RGB)
        self.tau = 30.0        # colour distance that still counts as asphalt
        self.pending = None
        self.agree = 0
        self.fits = []         # the last fits (ROAD_FIX)
        self.doubt = False     # the last fit did not agree with the road in use
        self.miss = 0
        self.version = 0
        self.yh = 0.0
        self.bg = []           # a few recent frames (every other row) for the still picture
        self.bg_t = -1e9

    BG_N, BG_DT = 7, 0.15

    def observe(self, Af, t):
        """Keep one frame every BG_DT seconds, the last BG_N of them (about a second)."""
        if not ROAD_BG:
            return
        if t < self.bg_t or self.bg and self.bg[-1].shape != Af[::2].shape:
            self.bg = []
        if t - self.bg_t >= self.BG_DT:
            self.bg_t = t
            self.bg.append(Af[::2].astype(np.uint8))
            if len(self.bg) > self.BG_N:
                self.bg.pop(0)

    def _still(self, Af, h):
        """The median of the kept frames, at full height (rows doubled), or this frame."""
        if not ROAD_BG or len(self.bg) < 4 or self.bg[-1].shape != Af[::2].shape:
            return Af
        med = median_frames(self.bg).astype(np.float32)
        return np.repeat(med, 2, axis=0)[:h]

    def xl(self, y):
        return self.p[0] + self.p[1] * y

    def xr(self, y):
        return self.p[2] + self.p[3] * y

    def xc(self, y):
        return 0.5 * (self.xl(y) + self.xr(y))

    def hw(self, y):
        return 0.5 * (self.xr(y) - self.xl(y))

    def u_at(self, x, y):
        return (x - self.xc(y)) / max(1e-3, self.hw(y))

    def x_at(self, u, y):
        return self.xc(y) + u * self.hw(y)

    def _scan(self, Af, h, w):
        """Per row, the asphalt stretch around the middle, bridging things standing on the road
        (Santa, items, banners) so that only the true outer edges are reported."""
        y0, y1 = int(0.2 * h), int(0.97 * h)
        ys = np.arange(y0, y1, 2)
        road = np.abs(Af[ys] - self.ref).sum(2) < self.tau
        pad = np.zeros((len(ys), w + 2), np.int8)
        pad[:, 1:-1] = road
        d = np.diff(pad, axis=1)
        rs, starts = np.nonzero(d == 1)
        _, ends = np.nonzero(d == -1)
        first = np.searchsorted(rs, np.arange(len(ys) + 1))
        minrun = max(2, int(0.01 * w))
        pl, pr = [], []
        for i, y in enumerate(ys):
            s = starts[first[i]:first[i + 1]]
            e = ends[first[i]:first[i + 1]]
            keep = (e - s) >= minrun
            s, e = s[keep], e[keep]
            if len(s) == 0:
                continue
            seed = self.xc(y) if self.valid else w / 2
            dist = np.where((s <= seed) & (seed < e), 0, np.minimum(np.abs(s - seed), np.abs(e - seed)))
            k = int(np.argmin(dist))
            if dist[k] > w / 6:
                continue
            a, b = int(s[k]), int(e[k])
            j = k - 1
            while j >= 0 and a - e[j] <= min(0.22 * w, 0.7 * (b - a) + 4):
                a = int(s[j])
                j -= 1
            j = k + 1
            while j < len(s) and s[j] - b <= min(0.22 * w, 0.7 * (b - a) + 4):
                b = int(e[j])
                j += 1
            if b - a < 0.06 * w:
                continue
            if a > 1:
                pl.append((y, a))
            if b < w - 1:
                pr.append((y, b - 1))
        return pl, pr

    @staticmethod
    def _ransac(pts, tol, iters=160, slopes=None, need=0.22):
        """A line x = a + b*y through most edge points: (a, b, points on it), or None.
        slopes: only lines with b in this range."""
        if len(pts) < 8:
            return None
        P = np.asarray(pts, np.float32)
        y, x = P[:, 0], P[:, 1]
        n = len(P)
        i = np.random.randint(0, n, iters)
        j = np.random.randint(0, n, iters)
        ok = np.abs(y[i] - y[j]) > 6
        i, j = i[ok], j[ok]
        if len(i) == 0:
            return None
        b = (x[j] - x[i]) / (y[j] - y[i])
        a = x[i] - b * y[i]
        if slopes is not None:
            keep = (b >= slopes[0]) & (b <= slopes[1])
            a, b = a[keep], b[keep]
            if len(b) == 0:
                return None
        res = np.abs(x[None, :] - (a[:, None] + b[:, None] * y[None, :]))
        k = int(np.argmax((res < tol).sum(1)))
        inl = res[k] < tol
        if inl.sum() < max(8, need * n) or np.ptp(y[inl]) < 0.12 * (y.max() + 1):
            return None
        bb, aa = np.polyfit(y[inl], x[inl], 1)
        return float(aa), float(bb), int(inl.sum())

    def _diff(self, p, q, h):
        ys = np.array([0.5 * h, 0.95 * h])
        return float(max(np.abs((p[0] + p[1] * ys) - (q[0] + q[1] * ys)).max(),
                         np.abs((p[2] + p[3] * ys) - (q[2] + q[3] * ys)).max()))

    def update(self, Af, h, w):
        Af = self._still(Af, h)
        if self.ref is None:
            # asphalt = the most common colour in the lower middle of the picture
            patch = Af[int(.5 * h):int(.97 * h):2, int(.2 * w):int(.8 * w):2].reshape(-1, 3)
            q = (patch // 16).astype(np.int32)
            key = (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]
            cnt = np.bincount(key, minlength=4096)
            # smooth the histogram a little so a colour split across two bins still wins
            top = int(np.argmax(cnt))
            centre = np.array([(top >> 8) & 15, (top >> 4) & 15, top & 15], np.float32) * 16 + 8
            near = np.abs(patch - centre).sum(1) < 36
            self.ref = np.median(patch[near], 0) if near.sum() > 20 else centre
            # tolerance: where the distance histogram falls off after the asphalt peak
            dist = np.abs(patch - self.ref).sum(1)
            hist = np.bincount(np.minimum(dist // 4, 99).astype(int), minlength=100)
            pk = int(np.argmax(hist[:15]))
            low = np.flatnonzero(hist[pk:] < 0.1 * hist[pk])
            cut = (pk + int(low[0])) * 4 if len(low) else 40
            self.tau = float(np.clip(cut * 1.15 + 6, 22, 52))
        pl, pr = self._scan(Af, h, w)
        tol = 0.012 * w + 1.0
        fl, fr = self._ransac(pl, tol), self._ransac(pr, tol)
        if ROAD_FIX and fl is not None and fr is not None:
            # with the two edges meeting at yh <= -ROAD_YH*h the road would look (nearly) parallel-sided
            wb = 0.5 * ((fr[0] + fr[1] * h) - (fl[0] + fl[1] * h)); lo = max(0.03, wb / ((1 + ROAD_YH) * h) * 0.75)
            if fl[1] > -lo:
                fl = self._ransac(pl, tol, slopes=(-max(3 * lo, 3 * fr[1]), -lo), need=0.1)
            if fr[1] < lo:
                fr = self._ransac(pr, tol, slopes=(lo, max(3 * lo, 3 * lo if fl is None else -3 * fl[1])), need=0.1)
        if fl is not None and fr is not None and not (fl[1] < -0.03 and fr[1] > 0.03 and 1 / 3 <= fr[1] / -fl[1] <= 3):
            # the camera looks along the road, so its two edges lean about equally. One that
            # stands (nearly) upright is most likely a straight HUD gauge next to the road, whose
            # dark inside passes for asphalt (it made the road look parallel-sided, the horizon
            # far above the picture). Refit each side leaning like the other, and keep the pair
            # that explains more edge points
            cands = []
            if fl[1] < -0.03:
                r2 = self._ransac(pr, tol, slopes=(-fl[1] / 3, -fl[1] * 3), need=0.1)
                if r2 is not None:
                    cands.append((fl[2] + r2[2], fl, r2))
            if fr[1] > 0.03:
                l2 = self._ransac(pl, tol, slopes=(-fr[1] * 3, -fr[1] / 3), need=0.1)
                if l2 is not None:
                    cands.append((l2[2] + fr[2], l2, fr))
            if cands:
                _, fl, fr = max(cands, key=lambda c: c[0])
        ok = fl is not None and fr is not None
        if ok:
            new = np.array([fl[0], fl[1], fr[0], fr[1]], np.float64)
            ok = new[1] < -0.03 and new[3] > 0.03
            if ok:
                yh = (new[2] - new[0]) / (new[1] - new[3])
                width_bottom = (new[2] + new[3] * h) - (new[0] + new[1] * h)
                ok = (-ROAD_YH if ROAD_FIX else -2.5) * h < yh < 0.3 * h and width_bottom > 0.25 * w
        if not ok:
            self.miss += 1
            if self.miss > 12:
                self.valid = False
            if self.miss > 40:               # the asphalt colour may be wrong: measure it again
                self.ref = None
                self.miss = 0
            return
        self.miss = 0
        tolw = 0.035 * w
        if self.valid:
            self.doubt = self._diff(new, self.p, h) >= tolw
            if ROAD_FIX:
                self.fits = self.fits[-7:] + [new]
                m = np.median(self.fits[-5:], 0)
                if self.doubt and len(self.fits) >= 5 and self._diff(m, self.p, h) >= tolw \
                        and sum(self._diff(q, m, h) < tolw for q in self.fits[-5:]) >= 4:
                    self.p, self.pending, self.agree, self.doubt = m, None, 0, False
                    new = m
            if self._diff(new, self.p, h) < tolw:
                self.p = 0.85 * self.p + 0.15 * new
                self.agree = 0
            else:
                if self.pending is not None and self._diff(new, self.pending, h) < tolw:
                    self.agree += 1
                else:
                    self.agree = 1
                self.pending = new
                if self.agree >= 6:
                    self.p = new
                    self.agree = 0
        else:
            if self.pending is not None and self._diff(new, self.pending, h) < tolw:
                self.agree += 1
            else:
                self.agree = 1
            self.pending = new
            if self.agree >= 2:
                self.p = new
                self.valid = True
                self.agree = 0
        if not self.valid:
            return
        self.yh =(self.p[2] - self.p[0]) / (self.p[1] - self.p[3])
        self.version += 1
        # keep the asphalt colour current (lower half of the road, middle 60 %)
        ys = np.arange(int(0.55 * h), int(0.95 * h), 4)
        if len(ys):
            xs = (self.xc(ys)[:, None] + np.linspace(-0.6, 0.6, 15)[None, :] * self.hw(ys)[:, None])
            xs = np.clip(np.rint(xs), 0, w - 1).astype(int)
            px = Af[ys[:, None], xs].reshape(-1, 3)
            near = np.abs(px - self.ref).sum(1) < self.tau
            if near.sum() > 20:
                self.ref = 0.9 * self.ref + 0.1 * np.median(px[near], 0)


# --------------------------------------------------------------------------------- santa
def colour_index(A):
    q = (A >> 5).astype(np.int32)
    return (q[..., 0] << 6) | (q[..., 1] << 3) | q[..., 2]


class Santa:
    """The player character: found as the animated blob that stays put near the bottom while
    the road flows, then followed with a colour model learnt from it. His feet stay on one row
    and his box keeps the size it had when he was found, so the tracker cannot creep onto
    scenery; when he is briefly hidden (a shield bubble, sparks) his position is carried on
    from the mouse moves."""

    def __init__(self):
        self.ok = False
        self.x = self.yfeet = self.ytop = 0.0
        self.y_lock = 0.0
        self.w = 10.0
        self.H = 10.0
        self.ratio = None
        self.mass = 1.0
        self.conf = 0.0
        self.seen_t = 0.0
        self.cand = None
        self.cand_n = 0
        self.shape = None
        self.fg = self.dm = self.pL = None
        self.failed = []       # candidates that did not follow the mouse: (x, feet, time)
        self.good_ratio = None # colour model from a lock that then steered fine for a while

    def reset_search(self):
        self.shape = None
        self.cand = None
        self.cand_n = 0

    def acquire(self, A, Af, L, road, t):
        h, w = L.shape
        y_lo = int(max(0.3 * h, road.yh + 0.42 * (h - road.yh)))
        y_hi = int(0.985 * h)
        if y_hi - y_lo < 20:
            return False
        sub = Af[y_lo:y_hi:2, 0:w:2]
        subL = L[y_lo:y_hi:2, 0:w:2]
        ys = np.arange(y_lo, y_hi, 2)[:sub.shape[0]]
        xs = np.arange(0, w, 2)[:sub.shape[1]]
        if self.shape != sub.shape[:2]:
            self.shape = sub.shape[:2]
            self.fg = np.zeros(self.shape, np.float32)
            self.dm = np.zeros(self.shape, np.float32)
            self.pL = subL
        fg = np.abs(sub - road.ref).sum(2) > road.tau * 1.15
        u = (xs[None, :] - road.xc(ys)[:, None]) / np.maximum(1, road.hw(ys))[:, None]
        # once his colours are known he can be looked for everywhere he can go (also off the
        # dark road surface at the sides), because only things in his colours are accepted
        known = self.ratio is not None
        fg &= np.abs(u) < (1.3 if known else 1.0)
        self.fg = 0.8 * self.fg + 0.2 * fg
        self.dm = 0.8 * self.dm + 0.2 * np.abs(subL - self.pL)
        self.pL = subL
        best = None
        for rows, c0, c1 in label_runs(self.fg > 0.75):
            area = int((c1 - c0).sum())
            if area < 30:
                continue
            r_min, r_max = int(rows.min()), int(rows.max())
            x_min, x_max = int(c0.min()), int(c1.max())
            hpx = (r_max - r_min + 1) * 2
            if hpx < 0.05 * h or (x_max - x_min) * 2 > 0.5 * w:
                continue
            anim = tot = 0
            cx = 0.0
            for r, a, b in zip(rows, c0, c1):
                seg = self.dm[r, a:b]
                anim += int((seg > 3.5).sum())
                tot += b - a
                cx += (a + b - 1) * 0.5 * (b - a)
            cx = cx / tot * 2
            feet = y_lo + r_max * 2
            uc = road.u_at(cx, feet)
            if abs(uc) > (1.2 if known else 0.8) or anim / tot < 0.03:
                continue
            if any(abs(cx - fx) < 8 and abs(feet - fy) < 10 for fx, fy, ft in self.failed if t - ft < 6):
                continue
            if known:
                box = A[y_lo + r_min * 2:y_lo + r_max * 2 + 1, x_min * 2:x_max * 2 + 1]
                like = float((self.ratio[colour_index(box)] > 2.0).mean()) if box.size else 0.0
                if like < 0.12:
                    continue                  # moving, but not in his colours: not him
                score = area * (0.4 + like) * (1.3 - 0.5 * abs(uc))
            else:
                score = area * (1.2 - abs(uc))
            if best is None or score > best[0]:
                best = (score, cx, feet, y_lo + r_min * 2, x_min * 2, x_max * 2 + 1)
        if best is None:
            self.cand_n = 0
            return False
        if self.cand and abs(best[1] - self.cand[1]) < 5 and abs(best[2] - self.cand[2]) < 6:
            self.cand_n += 1
        else:
            self.cand_n = 1
        self.cand = best
        if self.cand_n >= 6:
            return self._lock(A, Af, road, best, t)
        return False

    def _lock(self, A, Af, road, cand, t, mask=None):
        h, w = A.shape[:2]
        _, cx, feet, top, x0, x1 = cand
        y0, y1 = int(max(0, top)), int(min(h, feet + 1))
        x0, x1 = int(max(0, x0)), int(min(w, x1))
        if y1 - y0 < 4 or x1 - x0 < 3:
            return False
        if mask is not None:
            char = mask(y0, y1, x0, x1)       # where the network says he is
        else:
            char = np.abs(Af[y0:y1, x0:x1] - road.ref).sum(2) > road.tau * 1.15
        if char.sum() < 30:
            return False
        idx = colour_index(A[y0:y1, x0:x1])
        hc = np.bincount(idx[char], minlength=512).astype(np.float64)
        # the rest of the lower picture is background, so colours that are common elsewhere
        # (snow, trees, asphalt, road paint) do not count as Santa
        yb = int(max(0, min(y0, road.yh + 0.3 * (h - road.yh))))
        bidx = colour_index(A[yb::2, ::2])
        inside = np.zeros(bidx.shape, bool)
        inside[max(0, (y0 - yb) // 2):max(0, (y1 - yb + 1) // 2), x0 // 2:(x1 + 1) // 2] = True
        hb = np.bincount(bidx[~inside], minlength=512).astype(np.float64)
        self.ratio = ((hc + 0.5) / (hc.sum() + 256)) / ((hb + 0.5) / (hb.sum() + 256))
        lik = self.ratio[idx] > 2.0
        if lik.sum() < 15:
            return False
        # shrink the box to where his colours are (the blob may include a shadow or a marking)
        rs, cs_ = lik.sum(1), lik.sum(0)
        rk = np.flatnonzero(rs >= max(1, 0.15 * rs.max()))
        ck = np.flatnonzero(cs_ >= max(1, 0.15 * cs_.max()))
        lik = lik[rk[0]:rk[-1] + 1, ck[0]:ck[-1] + 1]
        y0, y1 = y0 + int(rk[0]), y0 + int(rk[-1]) + 1
        x0, x1 = x0 + int(ck[0]), x0 + int(ck[-1]) + 1
        self.mass = float(lik.sum())
        cols = lik.sum(0)
        self.x = x0 + float((cols * np.arange(len(cols))).sum() / cols.sum())
        self.yfeet = self.y_lock = float(y1 - 1)
        self.H = float(max(4, y1 - y0))
        self.ytop = self.yfeet - self.H + 1
        self.w = float(max(4, x1 - x0))
        self.ok = True
        self.conf = 1.0
        self.seen_t = t
        return True

    def track(self, A, t, x_pred, max_dev):
        """Look for him near x_pred. Returns True if seen; if not, x follows x_pred."""
        h, w = A.shape[:2]
        kh = int(max(4, round(self.H)))
        kw = int(max(3, round(self.w)))
        ytol = 0.04 * h + 2
        ya = int(max(0, self.y_lock - kh + 1 - ytol))
        yb = int(min(h, self.y_lock + ytol + 1))
        xa = int(max(0, x_pred - max_dev - kw))
        xb = int(min(w, x_pred + max_dev + kw + 1))
        if xb - xa < kw + 1 or yb - ya < kh + 1:
            return self._miss(t, x_pred)
        lik = self.ratio[colour_index(A[ya:yb, xa:xb])] > 2.0
        ii = np.zeros((yb - ya + 1, xb - xa + 1), np.float32)
        ii[1:, 1:] = lik.cumsum(0).cumsum(1)
        S = ii[kh:, kw:] - ii[:-kh, kw:] - ii[kh:, :-kw] + ii[:-kh, :-kw]
        cx = xa + np.arange(S.shape[1]) + (kw - 1) / 2.0
        fy = ya + np.arange(S.shape[0]) + kh - 1
        dx = np.abs(cx - x_pred)
        ok = (dx[None, :] <= max_dev) & (np.abs(fy - self.y_lock)[:, None] <= ytol)
        if not ok.any():
            return self._miss(t, x_pred)
        # prefer the nearest of several good matches
        score = np.where(ok, S - 0.2 * self.mass * (dx / max(1.0, max_dev))[None, :], -1e9)
        i, j = np.unravel_index(int(np.argmax(score)), S.shape)
        self.conf = float(S[i, j] / self.mass)
        if self.conf < 0.3:
            return self._miss(t, x_pred)
        seg = lik[i:i + kh, j:j + kw].sum(0).astype(np.float64)
        cs = np.cumsum(seg)
        m = int(np.searchsorted(cs, 0.5 * cs[-1]))
        prev = cs[m - 1] if m > 0 else 0.0
        frac = (0.5 * cs[-1] - prev) / max(1e-6, seg[m]) if m < kw else 0.5
        self.x = xa + j + m - 0.5 + float(frac)
        self.yfeet = 0.8 * self.yfeet + 0.2 * float(fy[i])
        self.ytop = self.yfeet - self.H + 1
        self.seen_t = t
        return True

    def _miss(self, t, x_pred):
        self.x = x_pred
        if t - self.seen_t > 1.2:
            self.ok = False
        return False


# ---------------------------------------------------------------------------- energy bar
class EnergyBar:
    """Finds the HUD bar near the top or bottom edge whose coloured fill changes length, and reads
    how full it is. Used to rank batteries and to tell, after touching something, whether it was good."""

    def __init__(self):
        self.found = False
        self.seen = []
        self.level = None
        self.lmax = 1.0
        self.hist = []          # (t, level)
        self.redbase = None
        self.cellbase = None
        self.flash_t = -9.0
        self.lens = []
        self.empty_since = None   # since when the bar found has shown no fill at all

    def _rows(self, C, L, h, w):
        # HUD bars sit along the top or the bottom edge; whatever moves there (the road) is
        # weeded out later by asking for the same place many times over
        ys = list(range(int(0.34 * h))) + list(range(int(0.72 * h), h))
        sat = (C > 55) & (L > 45)
        best = None
        gmax = max(2, int(0.04 * w))
        for y in ys:
            row = sat[y]
            if row.sum() < 0.08 * w:
                continue
            d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
            s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
            # join runs split by text drawn on the bar
            js, je = [s[0]], [e[0]]
            for a, b in zip(s[1:], e[1:]):
                if a - je[-1] <= gmax:
                    je[-1] = b
                else:
                    js.append(a)
                    je.append(b)
            ln = np.array(je) - np.array(js)
            # a run that reaches the side of the picture is sky, snow or grass, not a HUD bar
            ln[(np.array(js) <= 0) | (np.array(je) >= w)] = 0
            k = int(np.argmax(ln))
            if ln[k] >= 0.1 * w and (best is None or ln[k] > best[1]):
                best = (y, int(ln[k]), int(js[k]))
        return best

    def update(self, Af, L, C, t, fi, look=True):
        """look: may look for the bar now (not on a menu: a coloured strip there was taken for
        it once, and then the battery read 0 for the whole game)"""
        h, w = L.shape
        # a red flash over the whole picture (or around its edges) is another sign of a hit.
        # A red banner sliding in ("magnet!") also reddens the picture, and with red things on
        # the road (flames, striped barriers, the player's red suit) half of it, but not its
        # corners: the redness has to cover most of a 4 x 4 grid, all four corners included
        # (a hit in our game: all 16 cells, corners +50 or more; banner: 8-11 cells, top corners 0)
        R = Af[::8, ::8, 0] - Af[::8, ::8, 1]
        red = float(R.mean())
        gh, gw = R.shape[0] // 4, R.shape[1] // 4
        cells = R[:4 * gh, :4 * gw].reshape(4, gh, 4, gw).mean((1, 3))
        if self.redbase is None or self.cellbase is None or self.cellbase.shape != cells.shape:
            self.redbase = red
            self.cellbase = cells.copy()
        tint = red - self.redbase
        ct = cells - self.cellbase
        spread = int((ct > 4).sum()) >= 12 and float(min(ct[0, 0], ct[0, -1], ct[-1, 0], ct[-1, -1])) > 4
        if tint > 14 and spread:
            self.flash_t = t
        if tint < 4:
            self.redbase = 0.95 * self.redbase + 0.05 * red
        else:
            self.redbase = 0.995 * self.redbase + 0.005 * red
        self.cellbase += np.where(ct < 4, 0.05, 0.005) * (cells - self.cellbase)
        if (tint > 4 and spread) or t - self.flash_t < 0.15:
            return                            # colours are off while the picture flashes
        if not self.found:
            if fi % 3 or not look:
                return
            b = self._rows(C, L, h, w)
            if b is None:
                self.seen = []
                return
            self.seen.append(b)
            self.seen = self.seen[-10:]
            if len(self.seen) >= 8:
                ys = np.array([s[0] for s in self.seen])
                xs = np.array([s[2] for s in self.seen])
                if ys.std() < 2.0 and xs.std() < 2.0:
                    y = int(np.median(ys))
                    self.x0 = int(np.median(xs))
                    sat = (C[:, self.x0:self.x0 + 3] > 55).any(1)
                    y0 = y
                    while y0 > 0 and sat[y0 - 1]:
                        y0 -= 1
                    y1 = y
                    while y1 < h - 1 and sat[y1 + 1]:
                        y1 += 1
                    lmax = float(max(s[1] for s in self.seen))
                    if y1 - y0 + 1 > max(6, 0.35 * lmax, 0.1 * h):
                        self.seen = []                # a tall coloured patch (a road, a sign), not a bar
                        return
                    self.y0, self.y1 = y0, y1
                    self.lmax = lmax
                    self.found = True
            return
        x0 = self.x0
        span = int(min(w - x0, 1.35 * self.lmax + 4))
        # the bar's rows and some above and below, to tell the fill (a flat band) from icons
        # drawn next to it (a can at its start, a gift at its end), which stick out of the band
        pad = max(3, (self.y1 - self.y0 + 1) // 2)
        ya, yb = max(0, self.y0 - pad), min(h, self.y1 + pad + 1)
        S = (C[ya:yb, x0:x0 + span] > 55) & (L[ya:yb, x0:x0 + span] > 45)
        band = S[self.y0 - ya:self.y1 + 1 - ya]
        cols = np.flatnonzero(band.mean(0) > 0.2)
        ln = None
        if len(cols) and cols[0] <= 0.3 * self.lmax:
            # the rows the fill takes up: coloured in most of the coloured columns
            rp = band[:, cols].mean(1)
            rows = np.flatnonzero(rp >= 0.6 * rp.max()) + (self.y0 - ya)
            r0, r1 = int(rows[0]), int(rows[-1])
            n_all = S.sum(0)
            n_out = n_all - S[max(0, r0 - 1):r1 + 2].sum(0)
            fillish = (S[r0:r1 + 1].mean(0) >= 0.3) & (n_out <= 0.3 * np.maximum(n_all, 1))
            fc = np.flatnonzero(fillish)
            if len(fc):
                br = np.flatnonzero(np.diff(fc) > 1)
                st = np.concatenate(([fc[0]], fc[br + 1]))
                en = np.concatenate((fc[br] + 1, [fc[-1] + 1]))
                # the fill starts with the first run of some length (bits of an icon at the start
                # of the bar can look like a short one)
                k0 = np.flatnonzero((en - st >= max(3, 0.05 * self.lmax)) & (st <= 0.3 * self.lmax))
            if len(fc) and len(k0):
                # runs of fill-like columns, followed from the first. A narrow hole is crossed.
                # Behind a wider one, short runs are the fill showing between the digits of a
                # number drawn over the bar ("22/50"): the fill goes on if a longer run of the
                # same colour comes not too far after. The empty part of the bar ends it, and
                # an icon after it (a gift) is not fill-like. Counting such a gift made a bar at
                # 80 % read 100 % one moment and 86 % the next
                st, en = st[k0[0]:], en[k0[0]:]
                Ab = Af[ya + r0:ya + r1 + 1, x0:x0 + span]
                Sb = S[r0:r1 + 1]

                def colour(a, b):
                    m = Sb[:, a:b]
                    return Ab[:, a:b][m].mean(0) if m.any() else None
                narrow = max(3, 0.04 * self.lmax)
                sub = max(3, 0.05 * self.lmax)
                end, col = int(en[0]), colour(st[0], en[0])
                for a, b in zip(st[1:], en[1:]):
                    if a - end <= narrow:
                        end = int(b)
                        continue
                    if b - a < sub:
                        continue
                    c2 = colour(a, b)
                    if a - end > 0.35 * self.lmax or c2 is None or col is None or np.abs(c2 - col).max() > 60:
                        break
                    end, col = int(b), c2
                ln = float(end)
        if ln is None:
            lvl = 0.0
            self.empty_since = self.empty_since or t
        else:
            self.empty_since = None
            self.lens.append(ln)
            self.lens = self.lens[-40:]
            if len(self.lens) <= 10:
                # the length found with the bar may include an icon touching a full bar: the
                # first readings set it
                self.lmax = max(self.lens)
            elif len(self.lens) >= 5:
                top = float(np.percentile(self.lens, 80))
                if top > self.lmax * 1.02:     # a longer fill held for a while: the bar is longer
                    self.lmax = 0.8 * self.lmax + 0.2 * top
            lvl = min(1.0, ln / self.lmax)
        self.hist.append((t, lvl))
        self.hist = [p for p in self.hist if t - p[0] < 2.0]
        self.level = float(np.median([p[1] for p in self.hist[-3:]]))

    def at(self, t0):
        """Bar level just before time t0 (median of the 0.25 s before it)."""
        v = [p[1] for p in self.hist if t0 - 0.25 <= p[0] <= t0]
        return float(np.median(v)) if v else None


# ------------------------------------------------------------------------------- the game's part of the window
class Viewport:
    """The part of the window that is the game. A browser (Safari on a mirrored iPhone: its
    status bar on top, its toolbar below) or a game in a window of another shape adds bands
    along the edges that never change. Found while the game runs, they are cut off, so the
    rest of the AI sees only the game, as if it filled the window, as in all its practice:
    otherwise the road speed was read off the game's own HUD (pushed down into the road by
    the bar above it), the battery bar was looked for in the wrong place, and the hazard
    network saw the game squeezed into the middle of its picture.
    The game's own HUD stays: the scene behind it, its numbers and its flashes change it now
    and then, while a browser's bars do not change at all (in a mirrored video not even by
    compression noise)."""
    WAIT = 6.0            # seconds of the running game to look at before deciding (a game's own
                          # HUD over a quiet sky can sit still for 2 s; over 6 s it changes)
    QUIET = 0.05          # mean change of a row (0-255) above which it "changed" in that frame
    STILL = 0.02          # a row that changed in fewer frames than this is part of a still band
    MOST = 0.2            # no band cut off is taller (or wider) than this share of the window

    def __init__(self):
        self.full = None
        self.box = None             # (y0, y1, x0, x1) in analysis pixels; None = the whole picture
        self.pending = None         # a box found while the AI drives: used from its next stop on
        self.decided = False
        self.note = None            # what to say once the box is used
        self._clear()

    def _clear(self):
        self.prev = None
        self.n = 0
        self.act_r = None
        self.act_c = None
        self.run_t = 0.0
        self.t_last = None

    def off(self):
        return (0, 0) if self.box is None else (self.box[2], self.box[0])

    def update(self, A, t, running, idle=True, keep=None):
        """A: the whole picture (analysis size); running: the AI sees the road move and the
        player on it (not a menu, whose background may move too); idle: the AI is not driving,
        so the picture may change size (which starts everything over). Returns the game's part."""
        if self.full != A.shape[:2]:
            self.full = A.shape[:2]
            self.box = self.pending = None
            self.decided = False
            self._clear()
        if not self.decided:
            g = A[::2, ::2].astype(np.float32).mean(2)
            changed = False
            if self.prev is not None and self.prev.shape == g.shape:
                d = np.abs(g - self.prev)
                r, c = d.mean(1), d.mean(0)
                n = len(r)
                changed = float(np.median(r[n // 4:3 * n // 4])) > 1.0
                if running and changed:
                    if self.act_r is None:
                        self.act_r = np.zeros(len(r))
                        self.act_c = np.zeros(len(c))
                    self.act_r += r > self.QUIET
                    self.act_c += c > self.QUIET
                    self.n += 1
                    if self.t_last is not None:
                        self.run_t += min(0.25, max(0.0, t - self.t_last))
            self.prev = g
            # the same picture twice (captured faster than the game draws) is no time of its own:
            # the time runs from the last new picture
            if changed or self.t_last is None:
                self.t_last = t
            if self.run_t >= self.WAIT and self.n >= 60:
                self._decide(keep)
        if self.pending is not None and idle:
            self.box, self.pending = self.pending, None
            y0, y1, x0, x1 = self.box
            H, W = self.full
            self.note = (f'視窗邊上有不會動的地方（瀏覽器或手機的工具列之類）：上 {y0} 、下 {H - y1}、左 {x0}、右 {W - x1} '
                         f'（分析用的像素），之後只看中間遊戲的部分')
        if self.box is None:
            return A
        y0, y1, x0, x1 = self.box
        return A[y0:y1, x0:x1]

    def _decide(self, keep=None):
        """keep: rows (y0, y1) that are surely the game's (its battery bar): never cut off."""
        self.decided = True
        H, W = self.full

        def ends(act):
            q = act / max(1, self.n)
            k = 9                      # a lone row with a little noise in a still band is looked past
            pad = np.concatenate([np.full(k // 2, q[0]), q, np.full(k // 2, q[-1])])
            still = np.array([np.median(pad[i:i + k]) for i in range(len(q))]) < self.STILL
            a = 0
            while a < len(q) and still[a]:
                a += 1
            b = 0
            while b < len(q) - a and still[len(q) - 1 - b]:
                b += 1
            return a, b, len(q)
        t_, b_, nr = ends(self.act_r)
        l_, r_, nc = ends(self.act_c)
        # in analysis pixels; bands thinner than 2 % are left alone, and none takes more than MOST
        def cut(a, n, size):
            px = 2 * a
            return 0 if px < 0.02 * size or px > self.MOST * size else px
        y0, y1 = cut(t_, nr, H), H - cut(b_, nr, H)
        x0, x1 = cut(l_, nc, W), W - cut(r_, nc, W)
        if keep is not None:
            m = 4
            if y0 > keep[0] - m:
                y0 = 0
            if y1 < keep[1] + m:
                y1 = H
        if (y0, y1, x0, x1) == (0, H, 0, W) or y1 - y0 < 0.5 * H or x1 - x0 < 0.5 * W:
            return
        self.pending = (y0, y1, x0, x1)


# ------------------------------------------------------------------------------- memory
class Memory:
    """What touching things did, keyed by how they looked: a small nearest-neighbour model that
    is saved between sessions. Look-alike memories with the same outcome are merged (with a
    count), so long practice keeps many different things instead of many copies of one."""
    K0 = 2.0
    SIG = 0.22
    # colour and brightness decide likeness; size only partly (the same kind of obstacle comes
    # in many widths, and is often seen in pieces)
    SCALE = np.array([1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 3, 1, 1.0, 0.4], np.float32)
    CAP = 1500
    WMAX = 8.0                    # a merged memory counts at most this much: habits can change

    def __init__(self, data=None):
        self.F = np.zeros((0, 14), np.float32)
        self.lab = np.zeros(0, np.int64)
        self.W = np.zeros(0, np.float32)
        self.L = []
        for it in data or []:
            try:
                self.add(np.asarray(it['f'], np.float32), it['l'], float(it.get('w', 1.0)))
            except (KeyError, ValueError, TypeError):
                pass

    def _d2(self, f):
        return (((self.F - f[None, :]) * self.SCALE) ** 2).sum(1)

    def add(self, f, label, w=1.0):
        if label not in LABELS or f.shape != (14,):
            return
        k = LABELS.index(label)
        if len(self.L):
            d2 = self._d2(f)
            same = np.flatnonzero((d2 < (0.35 * self.SIG) ** 2) & (self.lab == k))
            if len(same):
                i = int(same[np.argmin(d2[same])])
                tot = float(self.W[i]) + w
                fi = (self.F[i] * self.W[i] + f * w) / tot
                self._drop(i)                         # merged and moved to the newest end
                f, w = fi.astype(np.float32), min(tot, self.WMAX)
        self.F = np.vstack([self.F, f[None, :]])
        self.lab = np.append(self.lab, k)
        self.W = np.append(self.W, np.float32(w))
        self.L.append(label)
        if len(self.L) > self.CAP:
            self._drop(0)

    def _drop(self, i):
        self.F = np.delete(self.F, i, 0)
        self.lab = np.delete(self.lab, i)
        self.W = np.delete(self.W, i)
        del self.L[i]

    def query(self, f):
        if not self.L:
            return {}
        wts = np.exp(-self._d2(f) / (2 * self.SIG ** 2))
        wts[wts < 1e-3] = 0.0
        sums = np.bincount(self.lab, weights=wts * self.W, minlength=len(LABELS))
        return {lb: float(v) for lb, v in zip(LABELS, sums) if v > 1e-3}

    def counts(self):
        return {lb: round(float(self.W[self.lab == k].sum()), 1) for k, lb in enumerate(LABELS)
                if (self.lab == k).any()}

    def export(self):
        return [{'f': [round(float(v), 4) for v in f], 'l': lb, 'w': round(float(w), 2)}
                for f, lb, w in zip(self.F, self.L, self.W)]


# ------------------------------------------------------------------------------- tracks
class Track:
    def __init__(self, tid, det, t):
        self.id = tid
        self.ref = det['rc']
        self.born = det['rc']
        self.t0 = self.t_last = t
        self.hits, self.miss = 1, 0
        self.conf = False
        self.obs = [(t, det['r0'] - det['rc'], det['r1'] - det['rc'], det['c0'], det['c1'])]
        self.f = det['f'].copy()
        self.fire = det['fire'] > 0.1
        self.kind = det['kind']
        self.exp = 0.0
        self.got = 0.0
        self.last_rc = det['rc']
        self.contact_t = None
        self.behind = False
        self.e_before = None
        self.labelled = False
        self.pbad = 0.5
        self.value = 0.0
        self.attracted = False
        self.fast = 0
        self.r0s = [(t, det['r0'])]
        self.static = False
        self.p_far = None
        self.passed = False
        self.missed = 0
        self.wrow = det['wrow']
        self.chain = 1.0 if det['chain'] else 0.0
        self.scenery = False
        self.swing = None              # (mean, a, b, omega, t_ref, residual) of a side-to-side motion
        self.q = det.get('q')          # network: how much it looks like (an obstacle, a pickup)

    def extents(self, t):
        rec = [o for o in self.obs if t - o[0] < 1.5] or self.obs[-1:]
        return (min(o[1] for o in rec), max(o[2] for o in rec),
                min(o[3] for o in rec), max(o[4] for o in rec))

    def lat_range(self, t):
        """How far it has slid sideways lately. Something that really slides moves both of its
        edges; a box that only grows or shrinks on one side (seen better as it comes closer,
        or cut off by the edge of the picture) is standing still."""
        rec = [o for o in self.obs if t - o[0] < 1.5]
        if len(rec) <= 2:
            return 0.0
        mid = [0.5 * (o[3] + o[4]) for o in rec]
        wid = [o[4] - o[3] for o in rec]
        r_mid, r_wid = max(mid) - min(mid), max(wid) - min(wid)
        # sliding moves the middle and keeps the width; coming closer (seen better, wider)
        # or being cut by the picture's edge changes the width as much as or more than the middle
        return r_mid * DU if r_mid > 1.2 * r_wid else 0.0


# -------------------------------------------------------------------------------- brain
class Brain:
    FLOW_TRIM = 0.3       # share of the road rows the road-speed match may leave out (see _flow)

    def __init__(self, memory=None, log=print, learn=True, seg=None, haz=None):
        self.log = log
        self.seg = seg                # optional picture-labelling network (vision/seg.py)
        self.haz = haz                # optional hazard network (hazard/net.py), needs seg
        self.seg_g = None
        if isinstance(memory, dict):              # saved knowledge: memories + calibrations
            self.setups = dict(memory.get('setups') or {})
            memory = memory.get('items')
        else:
            self.setups = {}
        self.mem = Memory(memory)
        self.learn = learn
        self.size = None
        self.view = Viewport()
        self.imit = None
        self.safety = None
        if SAFE_ON:
            from safety import Safety
            self.safety = Safety()
        if IMIT:
            from imitate.policy import Imitator, Oracle, DEFAULT as IMIT_DEFAULT
            if os.environ.get('XR_IMIT_ORACLE'):
                self.imit = Oracle(os.environ['XR_IMIT_ORACLE'])     # checking the checker only
            else:
                self.imit = Imitator(IMIT_PT or IMIT_DEFAULT)
            self.log('用模仿網路決定往哪走（學自真人玩 App）')
        # real play (play.py sets safe): the AI never starts a game, and after letting go because
        # the game may have ended it does not press again on its own. A press on a start or end
        # screen can land on a button (play again, revive, shop) and use up a game, or money
        self.safe = False
        self.wait_user = False      # wait until the person has started the game / handed the mouse over
        self.wait_said = False
        self.user_t = None          # when the person last handed the mouse over
        self.cal_reset = False      # the remembered ratio was wrong (another game): replace it when saving
        self.full_reset()

    def export(self):
        """Everything worth remembering next time: what things did, and how the mouse maps
        to Santa for each picture size seen (so the next start can skip the test drag)."""
        if self.size is not None and self.cal_new:
            key = self._setup_key()
            old = self.setups.get(key, {})
            hist = (old.get('hist') or ([[old['gain'], old['lat']]] if 'gain' in old else [])) + self.cal_new
            if self.cal_reset:
                # what was remembered for this window size turned out to be another game's: start over
                hist = list(self.cal_new)
                self.cal_reset = False
            hist = hist[-7:]
            # the answer is the middle of the agreeing measurements: one that is far off the
            # others (a test drag that watched the wrong thing) does not move it
            gm = float(np.median([g for g, _ in hist]))
            ok = [(g, l) for g, l in hist if abs(math.log(g / gm)) < math.log(1.3)] or hist
            self.setups[key] = {'gain': round(float(np.median([g for g, _ in ok])), 4),
                                'lat': round(float(np.median([l for _, l in ok])), 4),
                                'hist': [[round(g, 4), round(l, 4)] for g, l in hist]}
            self.cal_new = []
        return {'version': 2, 'items': self.mem.export(), 'setups': self.setups}

    def _setup_key(self):
        h, w, f = self.size
        if self.view.full is not None:
            # the whole window: how the mouse moves the player does not depend on the bars
            # cut off around the game (which can come out a little different each time)
            h, w = self.view.full
        return f'{w * f}x{h * f}'

    def _find_setup(self):
        """The calibration for this window size; a window a few percent bigger or smaller
        (iPhone Mirroring does not always open at the same size) uses the closest one."""
        key = self._setup_key()
        if key in self.setups:
            return self.setups[key]
        try:
            w, h = (float(v) for v in key.split('x'))
        except ValueError:
            return None
        best, bd = None, None
        for k, sv in self.setups.items():
            try:
                w0, h0 = (float(v) for v in k.split('x'))
            except ValueError:
                continue
            d = max(abs(math.log(w / w0)), abs(math.log(h / h0)))
            if d < 0.06 and (bd is None or d < bd):
                best, bd = sv, d
        return best

    # ---------------------------------------------------------------- state
    def full_reset(self):
        if self.haz is not None:
            self.haz.reset()
        self.hz_used = 0
        self.hz_missed = 0             # frames planned the old way (no prediction: frames too far apart)
        self.lag_err = None
        self.g_out = 0
        self.road = RoadModel()
        self.santa = Santa()
        self.bar = EnergyBar()
        self.state = IDLE
        self.pressed = False
        self.mouse = None
        self.cmds = []
        self.gain = 1.0
        self.lat = 0.10
        self.lat_known = False
        self.santa_raw_x = None
        # how far out Santa can go, per side (0 = left, 1 = right): soft = known to be fine,
        # hard = where the game stops him (learnt when he gets stuck), seen = furthest seen
        self.soft = [0.8, 0.8]
        self.hard = [HARD0, HARD0]
        self.seen_u = [0.0, 0.0]
        self.blk_n = 0
        self.t_prev = None
        self.fi = 0
        self.idle_since = None
        self.cool_until = 0.0
        self.calib = None
        self.calibrated = False
        self.g_cal = 1.0
        self.cal_saved = False     # the ratio is remembered from an earlier time, not measured now
        self.santa_wu = 0.3
        self.wu_hist = []
        self.learn_log = []
        self.snaps = []
        self.g_num = self.g_den = 0.0
        self.sx_hist = []          # (t, x) where Santa was really seen
        self.unresp_since = None
        self.unresp_last = -99.0
        self.play_t0 = 0.0
        self.cal_new = getattr(self, 'cal_new', [])   # test-drag results not yet saved
        self.cal_odd = []          # test drags that disagreed with the saved calibration
        self.lost_since = None     # since when Santa could not be found
        self.seg_P = None          # this frame's network output (P, sy, sx)
        self.nn_cand = None
        self.nn_cand_n = 0
        self.nn_off = 0.0          # colour tracker's middle minus the network's, when both see him
        self.scene_reset()

    def scene_reset(self):
        self.grid_ver = -1
        self.grid_yc = -1.0
        self.profs = []
        self.rate = 0.0
        self.rate_ok = 0
        self.wide = []             # (time, rate) lately found over all shifts (FLOW_FIX)
        self.prevL = None
        self.dema = None
        self.mark = np.zeros(NC, np.float32)
        self.prev_fg = None
        self.tracks = []
        self.next_id = 1
        self.path = None
        self.path_prev = None
        self.moving_since = None
        self.stopped_since = None
        self.act_hist = []         # (t, how much the road picture changed since the last frame)
        self.occ = None            # per grid cell: how sure it is that something still covers the road there
        self.occ_hist = []         # (t, grid picture) for finding covers
        self.carry = None          # obstacle cells believed to be under a cover now
        self.carry_t = None
        self.carry_off = 0.0
        self.act_run = None        # that amount while the scrolling could be measured
        self.flow_t = None         # last time the scrolling was measured
        self.coast_t0 = None       # start of the current stretch driven on the last speed
        self.labels_new = 0
        self.lost_since = None
        self.trace = []            # recent decisions, for test reports
        self.passings = []         # (t, u, features) of small things that went past Santa
        self.pending = []          # things Santa touched, waiting to see what they did

    # ---------------------------------------------------------------- helpers
    def _prep(self, frame):
        H0, W0 = frame.shape[:2]
        f = max(1, int(round(max(H0, W0) / 560)))
        f = min(f, max(1, min(H0, W0) // 200))
        img = frame[..., :3]
        if f == 1:
            return np.ascontiguousarray(img), 1
        h, w = H0 // f, W0 // f
        a = img[:h * f:f, :w * f:f].astype(np.uint16)
        b = img[f // 2:h * f:f, f // 2:w * f:f][:h, :w].astype(np.uint16)
        return ((a + b) >> 1).astype(np.uint8), f

    def _act(self, kind, x=None, y=None):
        if x is None:
            return {'type': kind}
        f = self.size[2]
        ox, oy = self.view.off()
        return {'type': kind, 'x': float((x + ox) * f + (f - 1) / 2), 'y': float((y + oy) * f + (f - 1) / 2)}

    # ------------------------------------------------------------ the player, as the network sees him
    def _nn_blobs(self, h, w):
        """Blobs the network calls "player" in the lower picture: (mass, cx, feet, top, x0, x1)
        in picture pixels. The network was trained on thousands of looks, so it finds him
        whatever his colours, also where a colour model learnt from one look gets lost."""
        if self.seg_P is None:
            return []
        P, sy, sx = self.seg_P
        p3 = P[..., 3].astype(np.float32)
        y_lo = int(max(0.3 * h, self.road.yh + 0.3 * (h - self.road.yh)) * sy)
        sub = p3[y_lo:]
        out = []
        for rows, c0, c1 in label_runs(sub > 0.5):
            area = int((c1 - c0).sum())
            if area < 8:
                continue
            r0, r1 = int(rows.min()), int(rows.max())
            a, b = int(c0.min()), int(c1.max())
            box = sub[r0:r1 + 1, a:b]
            cols = box.sum(0)
            cx = (a + float((cols * (np.arange(len(cols)) + 0.5)).sum() / max(1e-6, float(cols.sum())))) / sx
            out.append((float(box.sum()), cx, (y_lo + r1 + 1) / sy - 1, (y_lo + r0) / sy, a / sx, b / sx))
        return out

    def _nn_mask(self, y0, y1, x0, x1):
        P, sy, sx = self.seg_P
        ph, pw = P.shape[:2]
        yy = np.clip(((np.arange(y0, y1) + 0.5) * sy).astype(np.intp), 0, ph - 1)
        xx = np.clip(((np.arange(x0, x1) + 0.5) * sx).astype(np.intp), 0, pw - 1)
        return P[yy[:, None], xx[None, :], 3] > 0.5

    def _nn_acquire(self, A, Af, t):
        """Lock on to the network's player blob once it has stayed in one place for a few frames."""
        h, w = A.shape[:2]
        best = None
        for bl in self._nn_blobs(h, w):
            mass, cx, feet = bl[0], bl[1], bl[2]
            if abs(self.road.u_at(cx, feet)) > 1.25:
                continue
            if any(abs(cx - fx) < 8 and abs(feet - fy) < 10 for fx, fy, ft in self.santa.failed if t - ft < 6):
                continue
            if best is None or mass > best[0]:
                best = bl
        sa = self.santa
        if best is None:
            self.nn_cand_n = 0
            return False
        if self.nn_cand is not None and abs(best[1] - self.nn_cand[1]) < 0.04 * w + 3 \
                and abs(best[2] - self.nn_cand[2]) < 0.03 * h + 3:
            self.nn_cand_n += 1
        else:
            self.nn_cand_n = 1
        self.nn_cand = best
        if self.nn_cand_n >= 4:
            if sa._lock(A, Af, self.road, best, t, mask=self._nn_mask):
                self.nn_off = 0.0
                return True
        return False

    def _nn_follow(self, t, x_pred, max_dev, seen):
        """While he is tracked by colour: check with the network. Where the colour model lost him
        or sits on something else, take the network's answer."""
        sa = self.santa
        h = self.size[0] if self.size else 0
        ytol = 0.06 * h + 4
        cands = [bl for bl in self._nn_blobs(h, 0)
                 if abs(bl[2] - sa.y_lock) <= ytol + 0.3 * sa.H
                 and abs(bl[1] + self.nn_off - x_pred) <= max_dev + 0.5 * sa.w]
        if not cands:
            return seen
        near = min(cands, key=lambda bl: abs(bl[1] + self.nn_off - x_pred))
        grp = [bl for bl in cands if abs(bl[1] - near[1]) < 0.8 * sa.w]     # he may come in pieces
        m = sum(bl[0] for bl in grp)
        cx = sum(bl[0] * bl[1] for bl in grp) / m
        x_nn = cx + self.nn_off
        if SANTA_NN:
            # the network's answer first: the colour model is pulled by red things next to him
            # (barrier stripes, flames, the hit flash), and that is when it matters most
            sa.x = cx
            sa.seen_t = t
            sa.conf = max(sa.conf, 0.5)
            return True
        if seen and abs(sa.x - x_nn) < 0.6 * sa.w:
            # both see him: learn the small difference between the two ways of finding his middle
            self.nn_off = 0.95 * self.nn_off + 0.05 * float(np.clip(sa.x - cx, -0.3 * sa.w, 0.3 * sa.w))
            return True
        sa.x = x_nn
        sa.seen_t = t
        sa.conf = max(sa.conf, 0.5)
        return True

    def _release(self, acts, why):
        if self.state == PLAY and self.lag_err is not None and self.lag_n >= 150:
            # what playing showed is a better answer than the one test drag: keep it for next time
            self.cal_new.append([float(self.gain), float(self.lat)])
            self.lag_n = 40
        if self.pressed:
            acts.append(self._act('up'))
            self.pressed = False
            self.log('放開滑鼠：' + why)
        self.state = IDLE
        self.calib = None
        self.cmds = []

    def x_of_col(self, c):
        return self.road.x_at(COL_U[0] + c * DU, self.santa.yfeet)

    def col_of_x(self, x):
        return col_of(self.road.u_at(x, self.santa.yfeet))

    # ---------------------------------------------------------------- grid
    def _build_grid(self, h, w, yc):
        rd = self.road
        yh = rd.yh
        yc = max(yc, yh + 8)
        qc = 1.0 / (yc - yh)
        # far limit near the horizon, but never above the top of the picture: a camera looking
        # steeply down has its horizon far off screen, and rows there would all be wasted
        yf = max(yh + FAR * (yc - yh), min(0.03 * h, yh + 0.5 * (yc - yh)))
        qf = 1.0 / (yf - yh)
        dq = (qf - qc) / RA
        rb = RB_MAX
        rows = np.arange(-rb, RA)
        q = qc + rows * dq
        y = yh + 1.0 / q
        X = rd.xc(y)[:, None] + COL_U[None, :] * rd.hw(y)[:, None]
        Y = np.repeat(y[:, None], NC, 1)
        self.gvalid = (X >= 0) & (X <= w - 1) & (Y >= 0) & (Y <= h - 1)
        self.gx = np.clip(np.rint(X), 0, w - 1).astype(np.intp)
        self.gy = np.clip(np.rint(Y), 0, h - 1).astype(np.intp)
        self.gx1 = np.clip(self.gx + 1, 0, w - 1)
        self.gy1 = np.clip(self.gy + 1, 0, h - 1)
        self.grow_y = y
        self.rb, self.qc, self.dq = rb, qc, dq
        self.grid_ver = rd.version
        self.grid_yc = yc
        shape = (rb + RA, NC)
        if self.dema is None or self.dema.shape != shape:
            self.dema = np.full(shape, 50.0, np.float32)
            self.prevL = None
            self.profs = []
            self.tracks = []

    def row_of_y(self, y):
        return (1.0 / max(1e-3, y - self.road.yh) - self.qc) / self.dq

    def y_of_row(self, r):
        return self.road.yh + 1.0 / (self.qc + r * self.dq)

    # ---------------------------------------------------------------- flow
    def _flow(self, Lg, t, r_head):
        i0 = self.rb + max(2, int(r_head) + 2)
        c0, c1 = int(col_of(-0.8)), int(col_of(0.8))
        # only rows that are really on screen and below the top strip where HUDs usually sit
        h = self.size[0]
        ok = self.gvalid[:, NC // 2] & (self.grow_y >= 0.18 * h)
        i1 = i0
        while i1 < len(ok) and ok[i1]:
            i1 += 1
        if i1 - i0 < 20:
            return
        k = 7

        def band(ca, cb):
            p = Lg[i0:i1, ca:cb].mean(1)
            pad = np.concatenate([np.full(k, p[0]), p, np.full(k, p[-1])])
            cs = np.cumsum(np.concatenate([[0.0], pad]))
            return p - (cs[2 * k + 1:] - cs[:-2 * k - 1]) / (2 * k + 1)
        prof = band(c0, c1)
        if float((prof ** 2).mean()) < 2.0:
            # a plain dark road with hardly any texture (a night level): the road sides (snow,
            # grass, kerbs) scroll by just the same, so add them, each scaled to the same contrast
            parts = [prof / max(0.05, float(np.sqrt((prof ** 2).mean())))]
            for ua, ub in ((-1.22, -0.86), (0.86, 1.22)):
                ca, cb = int(col_of(ua)), int(col_of(ub))
                if self.gvalid[i0:i1, ca:cb].mean() < 0.9:
                    continue
                q = band(ca, cb)
                rq = float(np.sqrt((q ** 2).mean()))
                if rq > 0.4:
                    parts.append(q / rq)
            if len(parts) > 1:
                prof = np.mean(parts[1:], 0) if float((prof ** 2).mean()) < 0.5 else np.mean(parts, 0)
                prof = prof * 2.0              # contrast of the scaled profile: about 1 * 2 * 2 = 4 > 0.5
        self.profs.append((t, prof))
        self.profs = [p for p in self.profs if t - p[0] < 0.4]
        cands = [p for p in self.profs if t - p[0] >= 0.06 and len(p[1]) == len(prof)]
        if not cands:
            return
        old = min(cands, key=lambda p: abs(t - p[0] - 0.2))
        dt = t - old[0]
        prev = old[1]
        n = len(prof)
        kmax = min(n // 3, 40)
        if self.rate_ok >= 3 and self.rate > 3:
            exp = self.rate * dt
            ks = range(max(0, int(exp * 0.55) - 1), min(kmax, int(exp * 1.6) + 3) + 1)
        else:
            ks = range(0, kmax + 1)
        errs = {}
        keep = {}
        if FLOW_FIX:
            near, ks = ks, range(0, kmax + 1)
        for s in ks:
            a, b = prof[:n - s], prev[s:]
            if len(a) < 12:
                continue
            # the rows that disagree most are left out: a score, a banner or a gauge drawn over
            # the road stands still while the road under it moves, so at the road's true shift
            # those rows disagree, however strongly drawn, and they must not outvote the road
            d = (a - b) ** 2
            m = max(12, int(len(d) * (1.0 - self.FLOW_TRIM)))
            if m < len(d):
                idx = np.argpartition(d, m - 1)[:m]
                errs[s] = float(d[idx].mean())
                keep[s] = idx
            else:
                errs[s] = float(d.mean())
                keep[s] = None
        if FLOW_FIX and len(errs) >= 3:
            # the best of all shifts: three in a row that agree with each other, but not with the rate in use
            w = min(errs, key=errs.get)
            cw = float((prof ** 2).mean() if keep[w] is None else (prof[:n - w][keep[w]] ** 2).mean())
            if w > 0 and dt >= 0.12 and cw >= 0.5 and errs[w] < 0.2 * cw:
                sw = float(w)
                if w - 1 in errs and w + 1 in errs:
                    den = errs[w - 1] - 2 * errs[w] + errs[w + 1]
                    if den > 1e-9:
                        sw += 0.5 * (errs[w - 1] - errs[w + 1]) / den
                self.wide = [p for p in self.wide[-2:] if t - p[0] < 0.4] + [(t, sw / dt)]
                v = [p[1] for p in self.wide]
                if len(v) == 3 and max(v) < 1.25 * min(v) and not (0.75 < self.rate / float(np.median(v)) < 1.33):
                    self.rate, self.rate_ok = float(np.median(v)), max(4, self.rate_ok)
                    return
            else:
                self.wide = []
            errs = {q: e for q, e in errs.items() if q in near}
            if len(errs) < 3:                 # the rate in use cannot even be looked for: do not trust it
                self.rate_ok = max(0, self.rate_ok - 1)
        if len(errs) < 3:
            return
        s = min(errs, key=errs.get)
        e0 = errs[s]
        sub = float(s)
        if s - 1 in errs and s + 1 in errs:
            den = errs[s - 1] - 2 * e0 + errs[s + 1]
            if den > 1e-9:
                sub = s + 0.5 * (errs[s - 1] - errs[s + 1]) / den
        # how much there is to match, in the rows that were matched
        contrast = float((prof ** 2).mean() if keep[s] is None else (prof[:n - s][keep[s]] ** 2).mean())
        if contrast < 0.5 or e0 > 0.7 * contrast:
            self.rate_ok = max(0, self.rate_ok - 1)
            return
        r = sub / dt
        if self.rate_ok >= 3 and self.rate > 1 and not (0.5 * self.rate < r < 1.8 * self.rate):
            self.rate_ok = max(0, self.rate_ok - 1)
            return
        self.rate = r if self.rate_ok == 0 else 0.8 * self.rate + 0.2 * r
        self.rate_ok = min(10, self.rate_ok + 1)

    # ---------------------------------------------------------------- detection
    def _detect(self, G, Lg, Cg, t, k_rows):
        nrow = Lg.shape[0]
        if self.seg_g is not None:
            # the network says, cell by cell, whether something (an obstacle or a pickup) is there
            S = self.seg_g
            fg = (S[..., 1] + S[..., 2]) > 0.5
        else:
            fg = self._fg_rules(G, Lg, Cg)
        fg &= self.gvalid
        return self._detect_rest(fg, G, Lg, Cg, t, k_rows)

    def _fg_rules(self, G, Lg, Cg):
        road_cols = np.abs(COL_U) < 0.95
        Lr, Cr = Lg[:, road_cols], Cg[:, road_cols]
        # the road's own look in each row, from its darker, greyer part: obstacles can cover
        # most of a row (a strip of spikes with one gap), so the median would be the obstacle
        ML, thL = self._baseline(Lr, 12.0)
        MC, thC = self._baseline(Cr, 22.0)
        bright = (Lg - ML[:, None]) > thL[:, None]
        colour = (Cg - MC[:, None]) > thC[:, None]
        # lane markings: columns where bright grey cells keep turning up
        near = slice(self.rb + 4, self.rb + 60)
        bl = bright & (Cg < MC[:, None] + 22)
        a = 0.05 if self.fi > 40 else 0.25
        self.mark = (1 - a) * self.mark + a * bl[near].mean(0)
        # three kinds of often-bright columns: road paint (very often bright, a thin band) and
        # the snow at the sides count only by colour; a wide stretch of road that is often a bit
        # bright (worn, dusty asphalt, where rows of ice spikes also keep turning up) counts
        # only what is far brighter than the asphalt there, so white spikes are still seen
        mk = self.mark > 0.12
        hi = self.mark > 0.35
        paint = np.zeros_like(mk)
        c = 0
        while c < NC:
            if hi[c]:
                e = c
                while e < NC and hi[e]:
                    e += 1
                if e - c <= 9:
                    paint[c:e] = True
                c = e
            else:
                c += 1
        side = mk & (np.abs(COL_U) >= 0.9)
        busy = mk & ~paint & ~side
        fg = bright | colour
        quiet = paint | side
        fg[:, quiet] = colour[:, quiet]
        strong = (Lg - ML[:, None]) > np.maximum(2.5 * thL, 40.0)[:, None]
        # ...and only as part of a wide bright strip across the road (a row of spikes), not
        # the small glow around a pickup, which would join a whole file of them into one blob
        strong &= row_runs(strong) >= 8
        fg[:, busy] = (strong | colour)[:, busy]
        return fg

    def _detect_rest(self, fg, G, Lg, Cg, t, k_rows):
        nrow = Lg.shape[0]
        fg &= (np.abs(COL_U) < U_MAX - 0.05)[None, :]
        if self.rate > 3 and self.dema is not None:
            fg &= self.dema > 1.6                     # still pixels while the road moves: HUD
        # Santa himself (and the mouse, which sits at his feet)
        if self.santa.ok:
            cc = self.col_of_x(self.santa.x)
            hwc = 0.5 * self.santa.w / max(1.0, self.road.hw(self.santa.yfeet)) / DU
            r_head = self.row_of_y(self.santa.ytop)
            a, b = int(max(0, cc - hwc - 2)), int(min(NC, cc + hwc + 3))
            fg[max(0, self.rb - 4):int(self.rb + max(1, r_head) + 1), a:b] = False
        raw = fg
        if self.prev_fg is not None and self.prev_fg.shape == fg.shape:
            k0 = int(math.floor(k_rows))
            moved = np.zeros_like(fg)
            for k in (k0, k0 + 1):
                if 0 <= k < nrow:
                    moved[:nrow - k] |= self.prev_fg[k:]
            moved = dilate(dilate(moved))
            fg = fg & moved
        self.prev_fg = raw
        self.dbg_fg = fg
        dets = []
        lab = dilate(fg)
        lab[:, 1:] |= lab[:, :-1].copy()          # bridge sideways gaps of up to 3 cells (a strip of spikes)
        comps = label_runs(lab)
        for rows, s, e in comps:
            cells_r, cells_c = [], []
            for r, a, b in zip(rows, s, e):
                cc = np.flatnonzero(fg[r, a:b])
                if len(cc):
                    cells_r.append(np.full(len(cc), r))
                    cells_c.append(cc + a)
            if not cells_r:
                continue
            R = np.concatenate(cells_r)
            Cc = np.concatenate(cells_c)
            if len(R) < 4 or (np.ptp(R) == 0 and np.ptp(Cc) < 3) or (np.ptp(Cc) == 0 and np.ptp(R) < 3):
                continue
            for part in self._split(R, Cc):
                d = self._describe(part[0], part[1], part[2], G, Lg, Cg)
                if d is not None:
                    dets.append(d)
        return dets

    @staticmethod
    def _baseline(X, floor):
        """Per row: the road's typical value and how far from it counts as something else.
        Normally the median and 3.5 MADs; when the median sits far above what the row's darker
        fifth says the road looks like, most of the row is covered (a strip of spikes with one
        gap), so the road's value comes from that darker part instead."""
        med = np.median(X, 1)
        mad = np.median(np.abs(X - med[:, None]), 1)
        p5, p20 = np.percentile(X, [5, 20], axis=1)
        sig = np.maximum(1.0, (p20 - p5) / 0.80)
        road = p20 + 0.84 * sig
        covered = med > road + 2.0 * sig + 4.0
        return np.where(covered, road, med), np.maximum(floor, np.where(covered, 2.4 * sig, 3.5 * mad))

    def _split(self, R, Cc):
        """A wide thin line with thick bits on it (a rail with a saw, a goal line) becomes a
        harmless line plus separate objects for the thick bits."""
        c0, c1 = int(Cc.min()), int(Cc.max())
        width_u = (c1 - c0 + 1) * DU
        full = c0 <= col_of(-0.9) and c1 >= col_of(0.9)
        if not full:
            return [(R, Cc, 'obj')]
        cnt = np.bincount(Cc - c0, minlength=c1 - c0 + 1)
        nz = cnt[cnt > 0]
        base = float(np.percentile(nz, 30))
        thick = cnt >= max(4.0, 2.2 * base)
        if base > 2.5 or not thick.any():
            return [(R, Cc, 'line')]
        out = []
        idx = np.flatnonzero(thick)
        groups = np.split(idx, np.flatnonzero(np.diff(idx) > 2) + 1)
        used = np.zeros(len(Cc), bool)
        for g in groups:
            if len(g) < 2:
                continue
            m = (Cc - c0 >= g[0]) & (Cc - c0 <= g[-1])
            used |= m
            out.append((R[m], Cc[m], 'obj'))
        if (~used).sum() >= 3:
            out.append((R[~used], Cc[~used], 'line'))
        return out

    def _describe(self, R, Cc, kind, G, Lg, Cg):
        if len(R) < 3:
            return None
        rgb = G[R, Cc]
        lum = Lg[R, Cc]
        chroma = Cg[R, Cc]
        hue = hue_of(rgb)
        fire = (chroma > 70) & (lum > 140) & (hue < 52) & (rgb[:, 0] > 180)
        hist = np.bincount((hue // 45).astype(int) % 8, weights=chroma, minlength=8)[:8]
        hs = hist.sum()
        hist = hist / hs if hs > 1 else hist * 0
        c0, c1 = int(Cc.min()), int(Cc.max())
        r0, r1 = int(R.min()) - self.rb, int(R.max()) - self.rb
        width_u = (c1 - c0 + 1) * DU
        # width row by row, and how far the rows' centres wander: a file of pickups laid out on
        # a diagonal or a wave merges into one slanted blob that is wide overall but narrow in
        # every row; obstacles stand across the road
        rr = R - int(R.min())
        n = int(rr.max()) + 1
        lo = np.full(n, 1e9)
        hi = np.full(n, -1e9)
        np.minimum.at(lo, rr, Cc)
        np.maximum.at(hi, rr, Cc)
        okr = hi >= lo
        span = (hi - lo + 1)[okr]
        cen = 0.5 * (lo + hi)[okr]
        wrow = float(np.median(span)) * DU
        drift = float(cen.max() - cen.min()) * DU if len(cen) >= 6 else 0.0
        f = np.concatenate([hist, [chroma.mean() / 255.0, lum.mean() / 255.0, fire.mean(),
                                   (lum > 200).mean(), math.log(width_u + 0.02), math.log(len(R) / 100.0)]]
                           ).astype(np.float32)
        q = self.seg_g[R, Cc, 1:3].mean(0).astype(np.float32) if self.seg_g is not None else None
        return {'r0': r0, 'r1': r1, 'rc': 0.5 * (r0 + r1), 'c0': c0, 'c1': c1, 'n': len(R), 'q': q,
                'f': f, 'fire': float(fire.mean()), 'kind': kind, 'width': width_u,
                'wrow': wrow, 'chain': bool(len(cen) >= 6 and drift >= max(1.2 * wrow, 0.15))}

    # ---------------------------------------------------------------- tracking
    def _track(self, dets, t, dt, k_rows, santa_span):
        for tr in self.tracks:
            tr.ref -= k_rows
            tr.exp += k_rows
        pairs = []
        for ti, tr in enumerate(self.tracks):
            o = tr.obs[-1]
            tw = 0.5 * (o[4] - o[3]) + 1
            tc = 0.5 * (o[3] + o[4])
            for di, d in enumerate(dets):
                gate = 3.0 + 0.35 * (d['r1'] - d['r0'])
                dr = abs(d['rc'] - tr.ref)
                if dr > gate:
                    continue
                if d['c1'] < o[3] - 3 or d['c0'] > o[4] + 3:
                    continue
                dc = abs(0.5 * (d['c0'] + d['c1']) - tc)
                pairs.append((dr / gate + dc / (tw + 3), ti, di))
        pairs.sort()
        used_t, used_d = set(), set()
        for _, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            tr, d = self.tracks[ti], dets[di]
            tr.got += tr.last_rc - d['rc']
            step = tr.r0s[-1][1] - d['r0'] if tr.r0s else 0.0
            tr.fast = tr.fast + 1 if k_rows > 0.2 and step > 1.8 * k_rows + 0.5 else 0
            tr.last_rc = d['rc']
            tr.ref += 0.3 * (d['rc'] - tr.ref)
            tr.obs.append((t, d['r0'] - d['rc'], d['r1'] - d['rc'], d['c0'], d['c1']))
            tr.obs = [o for o in tr.obs if t - o[0] < 3.0]
            tr.f = 0.8 * tr.f + 0.2 * d['f']
            if d.get('q') is not None:
                tr.q = d['q'] if tr.q is None else 0.8 * tr.q + 0.2 * d['q']
            tr.wrow = 0.7 * tr.wrow + 0.3 * d['wrow']
            tr.chain = 0.7 * tr.chain + 0.3 * (1.0 if d['chain'] else 0.0)
            tr.fire = tr.fire or d['fire'] > 0.1
            if d['kind'] == 'obj':
                tr.kind = 'obj'
            tr.hits += 1
            tr.miss = 0
            tr.t_last = t
            if tr.contact_t is not None and d['r1'] < -2:
                tr.behind = True
            tr.r0s.append((t, d['r0']))
            tr.r0s = tr.r0s[-12:]
            if tr.conf and self.rate > 2 and len(tr.r0s) >= 8 and tr.r0s[-1][0] - tr.r0s[0][0] > 0.2 \
                    and d['r0'] > 2:
                ts = np.array([p[0] for p in tr.r0s])
                sl = np.polyfit(ts - ts[-1], np.array([p[1] for p in tr.r0s], np.float64), 1)[0]
                if -sl / self.rate < 0.35:
                    tr.conf = False
                    tr.static = True
            # (a track once judged standing still may be confirmed again: far off, where its
            # near edge is hard to see, a real barrier can look still for a moment, and keeping it
            # unconfirmed for good let Santa run into it; things that really stand still, like
            # the HUD, never pass the test below)
            if not tr.conf and not (OLD_CONFIRM and tr.static) and self.rate > 2 and len(tr.r0s) >= 5:
                ts = np.array([p[0] for p in tr.r0s])
                rs = np.array([p[1] for p in tr.r0s], np.float64)
                if ts[-1] - ts[0] >= 0.13 and tr.hits >= 0.7 * (tr.hits + tr.missed):
                    sl, ic = np.polyfit(ts - ts[-1], rs, 1)
                    res = float(np.sqrt(((rs - (ic + sl * (ts - ts[-1]))) ** 2).mean()))
                    if 0.72 < -sl / self.rate < 1.4 and res < 1.2:
                        tr.conf = True
                        if tr.static and not OLD_CONFIRM:
                            # taken for something standing still before (or it was, and something
                            # real has come along in its place): what it looked like back then
                            # must not widen its box now
                            tr.obs = [o for o in tr.obs if t - o[0] < 0.35] or tr.obs[-1:]
                            tr.static = False
            # moving towards Santa much faster than the road: pulled in by a magnet
            if tr.fast >= 3:
                tr.attracted = True
        keep = []
        for ti, tr in enumerate(self.tracks):
            if ti not in used_t:
                hidden = santa_span is not None and tr.ref < santa_span[2] and \
                    tr.obs[-1][4] >= santa_span[0] and tr.obs[-1][3] <= santa_span[1]
                if not hidden:
                    tr.miss += 1
                    tr.missed += 1
                tr.last_rc -= k_rows
            dmin, dmax, cmin, cmax = tr.extents(t)
            if tr.miss > 6 or tr.ref + dmax < -self.rb - 2 or t - tr.t0 > 20:
                continue
            keep.append(tr)
        for di, d in enumerate(dets):
            if di not in used_d:
                keep.append(Track(self.next_id, d, t))
                self.next_id += 1
        self.tracks = keep

    def _judge(self, tr, t, energy):
        dmin, dmax, cmin, cmax = tr.extents(t)
        width = (cmax - cmin + 1) * DU
        lat = tr.lat_range(t)
        tr.swing = None
        f = tr.f
        reach_l = min(self.hard[0], self.soft[0] + 0.1) - 0.05
        reach_r = min(self.hard[1], self.soft[1] + 0.1) - 0.05
        # width in Santa widths: the typical width of single sightings, not of their union (a
        # pickup that bobs and spins sweeps a wider box than it is)
        rw = [(o[4] - o[3] + 1) * DU for o in tr.obs if t - o[0] < 1.0] or [width]
        wv = max(float(np.median(rw)), getattr(tr, 'group_w', 0.0))
        # something sizeable that reaches the edge of the road surface probably goes on into
        # the snow, where it is hard to see: count it as blocking all the way to his limit
        if wv >= 0.6 * self.santa_wu:
            u_lo, u_hi = COL_U[0] + cmin * DU, COL_U[0] + (cmax + 1) * DU
            if u_lo <= -0.93:
                wv = max(wv, u_hi + self.hard[0])
            if u_hi >= 0.93:
                wv = max(wv, self.hard[1] - u_lo)
        ws = wv / max(0.05, self.santa_wu)
        if tr.kind == 'line':
            prior = 0.08
        elif tr.fire:
            prior = 0.97
        elif lat > 0.4 * self.santa_wu and tr.chain <= 0.5:
            prior = 0.9                  # slides sideways: a saw
            tr.swing = self._swing(tr, t)
        elif COL_U[0] + cmin * DU <= -reach_l and COL_U[0] + (cmax + 1) * DU >= reach_r:
            prior = 0.1                  # covers everywhere he can go: cannot be avoided, so scenery
        elif tr.chain > 0.5 and ws < 1.2:
            prior = 0.25                 # a slanted file of small things: pickups laid out as a trail
        elif ws >= 1.4:
            prior = 0.85
        elif ws >= 0.9:
            prior = 0.55
        elif self._scenery(tr, t, cmin, cmax):
            prior = 0.12
            tr.scenery = True
        else:
            prior = 0.3                  # small: maybe a pickup; touching it once will tell
        # what the network thinks it looks like counts as much as its shape; experience (the
        # memory below) still has the last word
        if tr.q is not None and tr.kind == 'obj' and not tr.fire and prior not in (0.1, 0.12):
            qo, qp = float(tr.q[0]), float(tr.q[1])
            if qo > 0.55 and qo > 2 * qp:
                prior = max(prior, min(0.95, 0.55 + 0.4 * qo))
            elif qp > 0.55 and qp > 2 * qo:
                prior = 0.25 if prior < 0.85 else prior
        hit = self.mem.query(f) if (tr.kind == 'obj' and not tr.fire) else {}
        # 'pass' (touched, nothing happened, still there) is weak evidence: a shield does that too
        bad = 3.0 * hit.get('bad', 0.0)
        tot = bad + hit.get('energy', 0.0) + hit.get('pickup', 0.0) + 0.5 * hit.get('pass', 0.0)
        # strong evidence from the shape (wide, moving, a file of pickups) needs more memories
        # of looking-alike things to be overturned
        k0 = Memory.K0 * (3.0 if (prior >= 0.85 or prior == 0.25) else 1.0)
        p = (k0 * prior + bad) / (k0 + tot)
        tr.prior = prior
        if tr.kind != 'line':
            near = tr.ref + dmin < 6
            if not near:
                tr.p_far = p
            elif tr.p_far is not None:
                p = max(p, tr.p_far)
        tr.pbad = p
        tr.why = (prior, hit.get('bad', 0.0), tot, ws, lat / max(0.05, self.santa_wu), width)
        e = 0.6 if energy is None else energy
        good = hit.get('energy', 0.0) + hit.get('pickup', 0.0)
        passed = hit.get('pass', 0.0)
        if good > 0.3 and hit.get('energy', 0.0) > hit.get('pickup', 0.0):
            tr.value = 25 + 70 * (1 - e)
        elif good > 0.3:
            tr.value = 22
        elif tr.scenery or (passed > 0.3 and passed > good):
            tr.value = 0.0               # road-side stuff, or touched before and it did nothing
        else:
            tr.value = 14 + 30 * (1 - e)  # unknown: worth a look
        return dmin, dmax, cmin, cmax

    def _group_widths(self):
        """Pieces at the same depth with gaps narrower than half of Santa cannot be passed
        between, so they count as one wall (a strip of spikes is often seen in pieces)."""
        conf = [tr for tr in self.tracks if tr.conf and tr.kind == 'obj']
        gap = 0.5 * self.santa_wu / DU
        bx = []
        for tr in conf:
            o = tr.obs[-1]
            bx.append([tr.ref + o[1], tr.ref + o[2], o[3], o[4]])
        parent = list(range(len(conf)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        order = sorted(range(len(conf)), key=lambda i: bx[i][2])
        for ii, i in enumerate(order):
            for j in order[ii + 1:]:
                if bx[j][2] - bx[i][3] > gap:
                    break
                lo, hi = max(bx[i][0], bx[j][0]), min(bx[i][1], bx[j][1])
                if hi - lo >= 0.5 * min(bx[i][1] - bx[i][0], bx[j][1] - bx[j][0]) and hi - lo >= 0:
                    parent[find(j)] = find(i)
        span = {}
        for i in range(len(conf)):
            r = find(i)
            a, b = span.get(r, (1e9, -1e9))
            span[r] = (min(a, bx[i][2]), max(b, bx[i][3]))
        for i, tr in enumerate(conf):
            a, b = span[find(i)]
            tr.group_w = (b - a + 1) * DU

    @staticmethod
    def _swing(tr, t):
        """Fit centre(time) = m + a sin(w s) + b cos(w s), s = time - now, to the last 3 s of
        something that slides from side to side, so its position can be foreseen."""
        if len(tr.obs) < 12 or tr.obs[-1][0] - tr.obs[0][0] < 0.6:
            return None
        ss = np.array([o[0] for o in tr.obs]) - t
        cs = np.array([0.5 * (o[3] + o[4]) for o in tr.obs])
        best = None
        for w in np.linspace(2 * np.pi / 4.0, 2 * np.pi / 0.8, 28):
            A = np.stack([np.ones_like(ss), np.sin(w * ss), np.cos(w * ss)], 1)
            coef = np.linalg.lstsq(A, cs, rcond=None)[0]
            r = float(np.sqrt(np.mean((A @ coef - cs) ** 2)))
            if best is None or r < best[0]:
                best = (r, float(w), coef)
        return best

    @staticmethod
    def _swing_at(sw, s):
        r, w, (m, a, b) = sw
        return m + a * math.sin(w * s) + b * math.cos(w * s)

    def _scenery(self, tr, t, cmin, cmax):
        """Small things that keep passing at the same spot near the side of the road, looking
        alike, are road-side scenery rather than obstacles or pickups."""
        uc = COL_U[0] + 0.5 * (cmin + cmax) * DU
        if abs(uc) < 0.65:
            return False
        n = 0
        for (tp, up, fp) in self.passings:
            if t - tp < 12 and abs(up - uc) < 0.1 and float((((fp - tr.f) * Memory.SCALE) ** 2).sum()) < 0.5:
                n += 1
        return n >= 3

    def _note_passing(self, t):
        for tr in self.tracks:
            if tr.conf and tr.kind == 'obj' and not tr.passed and tr.ref < 3:
                tr.passed = True
                dmin, dmax, cmin, cmax = tr.extents(t)
                if (cmax - cmin + 1) * DU < 0.9 * self.santa_wu:
                    self.passings.append((t, float(COL_U[0] + 0.5 * (cmin + cmax) * DU), tr.f.copy()))
        self.passings = [p for p in self.passings if t - p[0] < 12][-60:]

    # ---------------------------------------------------------------- learning
    def _learn(self, t, santa_cols):
        if santa_cols is None:
            return
        lo, hi = santa_cols
        for tr in self.tracks:
            if not tr.conf or tr.contact_t is not None or tr.kind != 'obj':
                continue
            dmin, dmax, cmin, cmax = tr.extents(t)
            mid, q = 0.5 * (lo + hi), 0.25 * (hi - lo)
            # most hits are a clip with his side; those count too, but only a touch across his
            # middle may teach "nothing happened" (a clip may have been a near miss)
            if tr.ref + dmin <= 0.5 and tr.ref + dmax >= -1 and cmax >= lo and cmin <= hi:
                tr.edge_only = not (cmax >= mid - q and cmin <= mid + q)
                tr.contact_t = t
                tr.e_before = self.bar.at(t)
                self.pending.append(tr)       # kept until judged, even after it leaves the picture
        self.pending = [tr for tr in self.pending if not tr.labelled and t - tr.contact_t < 4.0]
        if not self.learn or not self.bar.found:
            return
        due = [tr for tr in self.pending if not tr.labelled and t - tr.contact_t > 1.0]
        for tr in due:
            if tr.labelled:
                continue
            # things touched within 0.3 s of each other share one battery reading; that is fine
            # when they look alike (a row of batteries), otherwise nobody can tell who did what
            group = [tr]
            changed = True
            while changed:
                changed = False
                for o in self.pending:
                    if o in group or o.labelled:
                        continue
                    if any(abs(o.contact_t - g.contact_t) < 0.3 for g in group):
                        group.append(o)
                        changed = True
            t_first = min(g.contact_t for g in group)
            t_last = max(g.contact_t for g in group)
            if t - t_last <= 1.0:
                continue                      # wait until the last one has had its effect
            for g in group:
                g.labelled = True
            if any(g.attracted or g.kind != 'obj' for g in group):
                self.learn_log.append((round(t, 2), len(group), 'attracted'))
                continue
            mixed = False
            if len(group) > 1:
                F = np.array([g.f for g in group])
                mixed = float(((F - F.mean(0)) * Memory.SCALE).std(0).max()) > Memory.SIG
            e0 = self.bar.at(t_first)
            after = [p[1] for p in self.bar.hist if t_last + 0.12 <= p[0] <= t_last + 1.0][:4]
            flash = any(abs(self.bar.flash_t - g.contact_t) < 0.3 for g in group)
            if e0 is None or len(after) < 2:
                if not flash:
                    self.learn_log.append((round(t, 2), len(group), 'no bar'))
                    continue
                de = 0.0
            else:
                de = (float(np.median(after)) - e0) / len(group)
            if mixed and not (de <= -0.03 or flash):
                # different-looking things touched together: only a hurt is worth keeping
                # (being careful about all of them is safe; calling all of them good is not)
                self.learn_log.append((round(t, 2), len(group), 'mixed'))
                continue
            if de <= -0.03 or (flash and de < 0.01):
                lb = 'bad'
            elif de >= 0.03:
                lb = 'energy'
            elif any(getattr(g, 'edge_only', False) for g in group):
                self.learn_log.append((round(t, 2), len(group), 'clip, nothing'))
                continue
            elif all(g.behind for g in group) or (e0 is not None and e0 < 0.93):
                lb = 'pass'                   # touched it and nothing happened to the battery
            else:
                # the battery was full: a battery pack would not have shown either
                self.learn_log.append((round(t, 2), len(group), 'unclear %+.2f' % de))
                continue
            self.learn_log.append((round(t, 2), len(group), '%s %+.2f' % (lb, de),
                                   [(round(g.contact_t, 2), round(float(COL_U[0] + 0.5 * (g.obs[-1][3] + g.obs[-1][4]) * DU), 2),
                                     round(g.prior, 2)) for g in group]))
            self.learn_log = self.learn_log[-60:]
            for g in group:
                if lb in ('pass', 'pickup') and getattr(g, 'prior', 0.5) >= 0.85:
                    continue
                self.mem.add(g.f.copy(), lb)
                self.labels_new += 1

    # ---------------------------------------------------------------- planning
    def _plan(self, t, energy, c_now, hwc):
        rate = max(self.rate, 1.0)
        r_start = int(min(RA - 2, max(0, round(self.lat * rate))))
        horizon = int(min(RA, max(r_start + 10, 3.2 * rate)))
        D = np.zeros((horizon, NC), np.float32)
        Wd = np.zeros((horizon, NC), np.float32)
        mr = max(1, int(math.ceil(0.07 * rate)))
        mc = hwc + 6.0
        boxes = []
        self._group_widths()
        for tr in self.tracks:
            if not tr.conf:
                continue
            dmin, dmax, cmin, cmax = self._judge(tr, t, energy)
            if PLAN_DEPTH == 'recent':
                # how far down the road it reaches: the top of a tall thing lands further away
                # the further off it is seen, so the union over the last 1.5 s makes a thin
                # barrier look metres deep, and two barriers in a zigzag look impassable.
                # The nearest looks (the last few) are the honest ones.
                far = [o[2] for o in tr.obs[-3:] if t - o[0] < 0.3]
                if far:
                    dmax = max(dmin + 1.0, min(dmax, float(np.median(far))))
            boxes.append((tr, dmin, dmax, cmin, cmax))
            if tr.kind == 'line' or tr.pbad < 0.35:
                if tr.kind == 'line' or tr.attracted or tr.born < 12:
                    continue
                o = tr.obs[-1]
                r0 = int(math.floor(tr.ref + o[1])) - 1
                r1 = r0 + 3
                a, b = int(max(0, o[3] - 0.6 * hwc)), int(min(NC, o[4] + 0.6 * hwc + 1))
                if r1 < 0 or r0 >= horizon:
                    continue
                Wd[max(0, r0):min(horizon, r1), a:b] = np.minimum(
                    Wd[max(0, r0):min(horizon, r1), a:b], -tr.value * (1 - tr.pbad))
                continue
            val = tr.pbad
            r0 = int(math.floor(tr.ref + dmin)) - mr
            r1 = int(math.ceil(tr.ref + dmax)) + mr + 1
            if r1 < 0 or r0 >= horizon:
                continue
            sw = tr.swing
            if sw is not None and sw[0] < 4.0 and tr.prior >= 0.85 and not tr.fire:
                # a side-to-side mover: block where it will be while Santa crosses its rows
                o = tr.obs[-1]
                half = 0.5 * (o[4] - o[3]) + 1
                for s_ in np.linspace(max(0.0, r0 / rate), max(0.0, r1 / rate), 5):
                    pc = self._swing_at(sw, s_)
                    unc = 2.0 * sw[0] + 4.0 * s_
                    a = int(max(0, pc - half - mc - unc))
                    b = int(min(NC, pc + half + mc + unc + 1))
                    if b > a:
                        sl = D[max(0, r0):min(horizon, r1), a:b]
                        np.maximum(sl, val, out=sl)
                continue
            a, b = int(max(0, cmin - mc)), int(min(NC, cmax + mc + 1))
            sl = D[max(0, r0):min(horizon, r1), a:b]
            np.maximum(sl, val, out=sl)
        au = np.abs(COL_U)
        left = COL_U < 0
        soft = np.where(left, self.soft[0], self.soft[1])
        hard = np.where(left, self.hard[0], self.hard[1])
        base = 0.25 * au + np.where(au > 0.72, 0.8, 0.0)
        base = base + np.where(au > soft, 2.0 + 8.0 * (au - soft), 0.0)
        # the far sides are where things are seen worst (half in the snow, cut by the picture's
        # edge): go there to get out of the way, not to run along them
        base = base + np.where(au > 0.92, 1.5 + 6.0 * (au - 0.92), 0.0)
        base = base + np.where(au > hard, 1e6, 0.0)
        cost = 1000.0 * D + Wd + base[None, :].astype(np.float32)
        # keep to the way chosen a moment ago unless something new makes it worse: without
        # this, two nearly equal ways round an obstacle can win in turn, frame after frame, and
        # the dithering ends inside it
        pp = getattr(self, 'path_prev', None)
        if pp is not None and 0 < t - pp[0] < 0.3:
            shift = (t - pp[0]) * rate
            rr_ = np.array([r - shift for r, c in pp[1]], np.float32)
            cc_ = np.array([c for r, c in pp[1]], np.float32)
            rows = np.arange(r_start, min(horizon, r_start + int(1.2 * rate)))
            if len(rows) and len(rr_) >= 2 and rr_[-1] > rows[0]:
                cprev = np.interp(rows, rr_, cc_)
                cost[rows] += 0.012 * np.abs(np.arange(NC)[None, :] - cprev[:, None]).astype(np.float32)
        self.dbg_cost = cost
        k = max(1, int(round(2.2 / DU / rate)))
        # sideways moves cost more the later they happen, so the path gets out of the way early
        # instead of at the last possible moment
        lam = 0.12 * (1.0 + 0.05 * np.maximum(0, np.arange(horizon) - r_start))
        J = np.empty_like(cost)
        J[-1] = cost[-1]
        for r in range(horizon - 2, r_start - 1, -1):
            nxt = J[r + 1]
            best = nxt.copy()
            for d in range(1, k + 1):
                pen = lam[r] * d
                np.minimum(best[d:], nxt[:-d] + pen, out=best[d:])
                np.minimum(best[:-d], nxt[d:] + pen, out=best[:-d])
            J[r] = cost[r] + best
        c = int(np.clip(round(c_now), 0, NC - 1))
        path = [(r_start, c)]
        for r in range(r_start, min(horizon - 1, r_start + 40)):
            lo_c, hi_c = max(0, c - k), min(NC, c + k + 1)
            seg = J[r + 1, lo_c:hi_c] + lam[r] * np.abs(np.arange(lo_c, hi_c) - c)
            c = lo_c + int(np.argmin(seg))
            path.append((r + 1, c))
        self.path = path
        self.path_prev = (t, path)
        self.boxes = boxes
        ahead = D[r_start:min(horizon, r_start + max(1, int(0.8 * rate)))]
        danger_ahead = float(ahead.max()) if ahead.size else 0.0
        target = path[min(len(path) - 1, max(2, int(round(0.18 * rate))))][1]
        return target, danger_ahead

    def _update_occ(self, Af, t, moving):
        """Find what covers the road: cells whose picture now matches the picture a moment ago
        at the same place on the screen much better than the one the road's speed brings there,
        where the two differ enough to tell. A plain road matches both and is left out. Kept on
        a coarse map of the screen (the road grid is rebuilt whenever Santa's feet move a little;
        a cover stays put on the screen)."""
        h, w = Af.shape[:2]
        sh = (h // 4 + 1, w // 4 + 1)
        if self.occ is None or self.occ.shape != sh:
            self.occ = np.zeros(sh, np.float32)
            self.occ_hist = []
        hist = [p for p in self.occ_hist if 0 < t - p[0] < 0.5 and p[1].shape == Af.shape]
        self.occ_hist = hist + [(t, Af)]
        if not moving or self.rate_ok < 3 or self.rate < 2.0:
            return
        cand = [p for p in hist if 0.05 < t - p[0] < 0.45 and self.rate * (t - p[0]) >= 2.5]
        if not cand:
            return
        want = min(0.35, max(0.08, 5.0 / self.rate))
        tp, Ap = min(cand, key=lambda p: abs(t - p[0] - want))
        G = self.dbg_G
        gy, gx = self.gy, self.gx
        Gp = Ap[gy, gx].astype(np.float32)
        si = int(round(self.rate * (t - tp)))
        R = G.shape[0]
        if si < 2 or si > R // 3:
            return

        def box(X, k=2):
            c = np.cumsum(np.cumsum(np.pad(X, ((k + 1, k), (k + 1, k))), 0), 1)
            return (c[2 * k + 1:, 2 * k + 1:] - c[:-2 * k - 1, 2 * k + 1:] - c[2 * k + 1:, :-2 * k - 1]
                    + c[:-2 * k - 1, :-2 * k - 1]) / float((2 * k + 1) ** 2)
        n = R - si - 1
        d_stat = box(np.abs(G[:n] - Gp[:n]).sum(2))
        # the road's shift is known to a row or so: the road gets the best of three
        d_road = np.minimum(np.minimum(box(np.abs(G[:n] - Gp[si:si + n]).sum(2)),
                                       box(np.abs(G[:n] - Gp[si - 1:si - 1 + n]).sum(2))),
                            box(np.abs(G[:n] - Gp[si + 1:si + 1 + n]).sum(2)))
        disc = box(np.abs(Gp[:n] - Gp[si:si + n]).sum(2))
        ok = (disc > OCC_DISC) & self.gvalid[:n] & self.gvalid[si + 1:si + 1 + n]
        # only the stretch that matters: up to about 1.5 s ahead of his feet
        far = min(n, self.rb + int(self.rate * 1.5) + 4)
        ok[far:] = False
        # Santa himself stays put on the screen too: he is not a cover
        if self.santa.ok:
            yy, xx = self.gy[:n], self.gx[:n]
            sw = self.santa.w
            ok &= ~((np.abs(xx - self.santa.x) < 0.8 * sw) & (yy > self.santa.ytop - 0.3 * sw)
                    & (yy < self.santa.yfeet + 0.3 * sw))
        ev = np.clip((d_road - d_stat) / np.maximum(disc, 1.0), -1.0, 1.0)
        val = np.where(ev > 0.5, 1.0, np.where(ev < 0.1, 0.0, -1.0))   # -1: can't tell
        ys, xs = gy[:n][ok] // 4, gx[:n][ok] // 4
        v = val[ok]
        sel = v >= 0
        cur = self.occ[ys[sel], xs[sel]]
        self.occ[ys[sel], xs[sel]] = 0.8 * cur + 0.2 * v[sel]
        self.occ *= 0.99                   # what is not seen again fades within a few seconds

    def occ_mask(self):
        if self.occ is None or self.dbg_G is None:
            return None
        big = self.occ > 0.6
        if big.any():
            # only big covers (a banner, a panel): small specks are mostly misreadings of the road
            keep = np.zeros_like(big)
            W4 = big.shape[1]
            # a cover is seen only where the road behind it has some texture: join pieces up to
            # a few cells apart before measuring
            jn = big.copy()
            for _ in range(2):
                g = jn.copy()
                g[1:] |= jn[:-1]
                g[:-1] |= jn[1:]
                g[:, 1:] |= jn[:, :-1]
                g[:, :-1] |= jn[:, 1:]
                jn = g
            for rr, aa, bb in label_runs(jn):
                if bb.max() - aa.min() >= OCC_MIN_W * W4:
                    for r_, a_, b_ in zip(rr, aa, bb):
                        keep[r_, a_:b_] = True
            big = keep & big
            if big.sum() < OCC_MIN_CELLS:
                big[:] = False
        m = big[self.gy // 4, self.gx // 4] & self.gvalid
        # grow by a cell: its edges blur into the road
        g = m.copy()
        g[1:] |= m[:-1]
        g[:-1] |= m[1:]
        g[:, 1:] |= m[:, :-1]
        g[:, :-1] |= m[:, 1:]
        return g

    def _carry_update(self, t, M, O):
        """What went in under a cover, carried on at the road's speed while hidden."""
        if self.carry is None or self.carry.shape != M.shape or self.carry_t is None or not 0 < t - self.carry_t < 0.3:
            self.carry = np.zeros_like(M)
            self.carry_t = t
            self.carry_off = 0.0
            return self.carry
        src = (M & ~O) | self.carry
        self.carry_off += self.rate * (t - self.carry_t)
        k = int(self.carry_off)
        self.carry_off -= k
        self.carry_t = t
        if k > 0:
            sh = np.zeros_like(src)
            sh[:-k] = src[k:]
        else:
            sh = src
        self.carry = sh & O
        return self.carry

    def _guard_mask(self):
        """Grid cells the picture labelling calls an obstacle (not Santa himself), lone cells left out."""
        S = self.seg_g
        m = (S[..., 1] > GEO_P) & (S[..., 3] < 0.3) & self.gvalid
        nb = np.zeros_like(m)
        nb[1:] |= m[:-1]
        nb[:-1] |= m[1:]
        nb[:, 1:] |= m[:, :-1]
        nb[:, :-1] |= m[:, 1:]
        return m & nb

    def _near_guard(self, t, t0, nk, dt_k, tk=None):
        """Danger from what the picture labelling sees right in front of Santa, on the hazard
        network's grid (step k = dt_k * (k + 1) after t0, grid columns). An obstacle cell in row
        r of the road-aligned grid reaches his feet after r / rate seconds. A tall thing also
        covers rows behind its foot, so a run of cells in a column counts from its nearest row
        on, for at most GEO_LEN. Only the next GEO_T seconds: close up the picture is clear and
        a mistake costs most; further on the network, which also sees how things move, judges.
        Only what came closer with the road counts: each run of cells must have been where the
        road's speed brings it from, a moment ago. That leaves out a banner or a picture of the
        HUD over the road (they stay put), and things that also move sideways, such as a
        spinning jet of fire or a swinging saw: where they are now is not where they will be."""
        S = self.seg_g
        if S is None or self.rate_ok < 3 or self.rate < 2.0 or not self.santa.ok:
            return None
        rb = self.rb
        n = int(min(RA - 2, math.ceil(self.rate * (GEO_T + GEO_PAD))))
        if n < 2:
            return None
        M = self._guard_mask()
        O = self.occ_mask() if OCC_ON else None
        if O is not None and O.shape != M.shape:
            O = None
        carry = self._carry_update(t, M, O) if O is not None else None
        self.dbg_occ = None if O is None else int(O.sum())
        hist = [h for h in getattr(self, 'geo_hist', []) if 0 < t - h[0] < 0.5 and h[1].shape == M.shape]
        # the older picture: far enough back that the road has moved a few rows (a thing that
        # stays put cannot pass for one that came), not so far that speed errors add up
        dt_want = min(0.3, max(0.1, GEO_SHIFT / self.rate)) if GEO_CONFIRM else 0.15
        prev = min(hist, key=lambda h: abs(t - h[0] - dt_want)) if hist else None
        self.geo_hist = hist + [(t, M)]
        if prev is not None and not 0.06 < t - prev[0] < 0.4:
            prev = None
        # rows 1 .. n ahead of his feet, and when GEO_V2 also the few rows just behind them: a
        # thing beside him still touches him for GEO_POST after its foot passed his, so a step
        # sideways into it is not free
        kb = min(rb - 1, int(math.ceil(GEO_POST * self.rate)) + 1) if (GEO_V2 and GEO_BESIDE) else 0
        r0 = rb + 1 - kb
        n_all = n + kb
        rows = slice(r0, r0 + n_all)
        m = M[rows].copy()
        ob = S[rows, :, 1]
        self.dbg_geo = None
        self.dbg_geo_static = 0
        if GEO_CONFIRM:
            if GEO_MULTI:
                prevs = [h for h in hist if GEO_MULTI_LO <= t - h[0] <= GEO_MULTI_HI]
            else:
                prevs = [prev] if prev is not None else []
            if not prevs:
                return None
            if m.any():
                refs = []
                for h in prevs:
                    Mp = h[1]
                    s = self.rate * (t - h[0])
                    tol = 1.0 + 0.25 * s                  # the speed is measured further up the road
                    bp = Mp & ~np.vstack([np.zeros((1, NC), bool), Mp[:-1]])   # nearest cell of each run
                    bp[:, 1:] |= bp[:, :-1].copy()
                    bp[:, :-1] |= bp[:, 1:].copy()       # a column either way
                    if O is not None:
                        bp |= O                          # it may have come out from under a cover
                    cs = np.vstack([np.zeros((1, NC), np.int32), np.cumsum(bp, 0, dtype=np.int32)])
                    refs.append((s, tol, cs, Mp.shape[0]))
                below = M[r0 - 1].copy()
                keep = np.zeros_like(m)
                for i in range(n_all):
                    I = r0 + i
                    base = m[i] & ~below
                    below = m[i]
                    if O is not None:
                        base &= ~O[I]                    # a cover itself is not a thing that came
                    if base.any():
                        for s, tol, cs, R in refs:
                            a = min(R, max(0, int(math.ceil(I + s - tol))))
                            b = min(R, max(0, int(math.floor(I + s + tol)) + 1))
                            if b > a:
                                keep[i] |= base & ((cs[b] - cs[a]) > 0)
                    if i:
                        keep[i] |= keep[i - 1] & m[i]
                self.dbg_geo_static = int(m.sum() - keep.sum())
                m = keep
            if carry is not None:
                m = m | carry[rows]
                ob = np.where(carry[rows], np.maximum(ob, 0.8), ob)
        elif prev is not None and m.any():
            # each run of cells in a column, by its nearest cell: did a run start there a moment
            # ago too (it stays put), and none where the road's speed would have brought it from?
            Mp = prev[1]
            R = Mp.shape[0]
            s = self.rate * (t - prev[0])
            bp = Mp & ~np.vstack([np.zeros((1, NC), bool), Mp[:-1]])
            cs = np.vstack([np.zeros((1, NC), np.int32), np.cumsum(bp, 0, dtype=np.int32)])
            below = M[r0 - 1].copy()
            stat = np.zeros_like(m)
            for i in range(n_all):
                I = r0 + i
                base = m[i] & ~below
                below = m[i]
                if base.any():
                    a = min(R, max(0, int(math.floor(I + s - 1.5))))
                    b = min(R, max(0, int(math.ceil(I + s + 1.5)) + 1))
                    came = (cs[b] - cs[a]) > 0
                    stays = (cs[min(R, I + 2)] - cs[max(0, I - 1)]) > 0
                    stat[i] = base & stays & ~came
                if i:
                    stat[i] |= stat[i - 1] & m[i]
            self.dbg_geo_static = int(stat.sum())
            m &= ~stat
        out = np.zeros((nk, NC), np.float32)
        if not m.any():
            return out
        cap = max(1, int(round(GEO_LEN * self.rate)))
        run = np.zeros(NC, np.int32)
        val = np.zeros(m.shape, np.float32)
        for i in range(n_all):
            run = np.where(m[i], run + 1, 0)
            val[i] = np.where(m[i] & (run <= cap), GEO_K * np.minimum(1.0, ob[i]), 0.0)
        # the network's columns are where his middle would be hurt: widen by half his width
        hw = 0.5 * self.santa.w / max(1.0, self.road.hw(self.santa.yfeet)) / DU * 0.85
        Rw = int(math.ceil(hw))
        if Rw > 0:
            pad = np.pad(val, ((0, 0), (Rw, Rw)))
            val = np.max(np.stack([pad[:, Rw + d:Rw + d + NC] for d in range(-Rw, Rw + 1)]), 0)
        tk = dt_k * (np.arange(nk) + 1.0) if tk is None else tk
        if GEO_V2:
            # row i of m is i + 1 rows from his feet; its foot reaches him (i + 1) / rate from the
            # frame. The chance that it touches him at the moment tk: tk within [tau - PRE,
            # tau + POST], with tau itself unsure by sig
            tau = (t - t0) + (np.arange(n_all) + 1.0 - kb) / self.rate
            sig = GEO_SIG0 + GEO_SIG1 * np.maximum(tau, 0.0)
            z1 = (tk[:, None] + GEO_PRE - tau[None, :]) / (sig[None, :] * math.sqrt(2.0))
            z0 = (tk[:, None] - GEO_POST - tau[None, :]) / (sig[None, :] * math.sqrt(2.0))
            wgt = (0.5 * (_erf(z1) - _erf(z0))).astype(np.float32)          # (nk, n)
            rows_on = np.flatnonzero(val.any(1))
            if len(rows_on):
                out = (wgt[:, rows_on, None] * val[None, rows_on, :]).max(1)
            self.dbg_geo = out
            return out
        # when each row reaches him: row r is r rows from his feet, but his body reaches a little
        # ahead of them, so count one row less
        tau = (t - t0) + np.arange(n) / self.rate
        near = np.abs(tau[None, :] - tk[:, None]) <= 0.5 * dt_k + GEO_PAD
        for k in np.flatnonzero(near.any(1)):
            out[k] = val[near[k]].max(0)
        self.dbg_geo = out
        return out

    def _plan_hz(self, t, energy, c_now, hz):
        """Plan from the hazard network: it says, for each moment 0.1 .. 2 s after the newest
        frame and each x of the picture at Santa's height, how likely he gets hurt there (H) and
        how likely he picks something up there (Q). Choose the way through that costs least:
        hurt is expensive, things are worth more when the battery is low, moving sideways costs
        a little (more the later it is left), and the edges cost as in _plan."""
        H, Q, t0 = hz
        from hazard.net import DT as HDT, J as HJ, K as HK
        boxes = []
        if not HZ_SKIP_OLD:
            # the boxes are still judged: learning what things are (and the debug view) uses it
            self._group_widths()
            for tr in self.tracks:
                if tr.conf:
                    boxes.append((tr,) + tuple(self._judge(tr, t, energy)))
        w = self.size[1]
        yf = self.santa.yfeet
        xs = self.road.xc(yf) + COL_U * self.road.hw(yf)          # picture x of each grid column
        jf = np.clip(xs / w * HJ - 0.5, 0, HJ - 1)
        j0 = np.floor(jf).astype(np.intp)
        j1 = np.minimum(j0 + 1, HJ - 1)
        fr = (jf - j0).astype(np.float32)
        Hu = H[:, j0] * (1 - fr) + H[:, j1] * fr                    # (K, NC)
        Qu = Q[:, j0] * (1 - fr) + Q[:, j1] * fr
        if GEO_ON:
            Hg = self._near_guard(t, t0, HK, HDT)
            if Hg is not None:
                Hu = np.maximum(Hu, Hg)
        # a little room for steering error: the answer already includes Santa's own width
        if HZ_MARGIN > 0:
            pad = np.pad(Hu, ((0, 0), (HZ_MARGIN, HZ_MARGIN)), mode='edge')
            Hu = np.max(np.stack([pad[:, i:i + NC] for i in range(2 * HZ_MARGIN + 1)]), 0)
        # ... and for timing error: a moment also counts as dangerous as its neighbours
        for _ in range(HZ_TDIL):
            Hu = np.maximum(Hu, np.vstack([Hu[1:], Hu[-1:]]))
            Hu = np.maximum(Hu, np.vstack([Hu[:1], Hu[:-1]]))
        # step 0 is where Santa will be once the commands already sent arrive (lat from now);
        # step k is 0.1 s * k after that. The grid's row r is 0.1 s * (r + 1) after the frame.
        n = HK + 1
        tau = (t - t0) + self.lat + HDT * np.arange(n)
        rf = np.clip(tau / HDT - 1.0, 0, HK - 1)
        r0 = np.floor(rf).astype(np.intp)
        r1 = np.minimum(r0 + 1, HK - 1)
        a = (rf - r0).astype(np.float32)[:, None]
        Hs = Hu[r0] * (1 - a) + Hu[r1] * a
        Qs = Qu[r0] * (1 - a) + Qu[r1] * a
        Hs[0] = 0.0
        Qs[0] = 0.0
        e = 0.6 if energy is None else energy
        value = (25 + 70 * (1 - e)) * HZ_QV
        au = np.abs(COL_U)
        left = COL_U < 0
        soft = np.where(left, self.soft[0], self.soft[1])
        hard = np.where(left, self.hard[0], self.hard[1])
        # the network already marks where he cannot go as dangerous, so the edge costs of _plan
        # (made for a planner that could not see the edges) only make him hug what he dodges
        edge = np.where(au > 0.72, 0.8, 0.0) + np.where(au > soft, 2.0 + 8.0 * (au - soft), 0.0)
        edge = edge + np.where(au > 0.92, 1.5 + 6.0 * (au - 0.92), 0.0)
        base = HZ_CENTRE * au + HZ_EDGE * edge + np.where(au > hard, 1e6, 0.0)
        hs = Hs if HZ_POW == 1.0 else np.power(np.clip(Hs, 0, 1), HZ_POW)
        hurt = (HZ_W * hs).astype(np.float32)
        cost = (hurt - value * Qs + base[None, :]).astype(np.float32)
        if HZ_SOFT_W > 0 and HZ_SOFT_R > 0:
            # keep some room from danger where there is room: a near miss is the first thing
            # an error in reading his position or a late reaction turns into a hit
            R = HZ_SOFT_R
            pad = np.pad(hs, ((0, 0), (R, R)), mode='edge')
            soft = np.zeros_like(hs)
            for d in range(-R, R + 1):
                np.maximum(soft, pad[:, R + d:R + d + NC] * (1.0 - abs(d) / (R + 1.0)), out=soft)
            cost += (HZ_SOFT_W * soft).astype(np.float32)
        pp = getattr(self, 'path_prev_hz', None)
        if pp is not None and 0 < t - pp[0] < 0.3:
            # keep to the way chosen a moment ago unless something new makes it worse
            tt = (t - pp[0]) + HDT * np.arange(n)
            ks = np.flatnonzero(tt <= 1.2 + (t - pp[0]))
            cprev = np.interp(tt[ks], HDT * np.arange(len(pp[1])), np.array(pp[1], np.float32))
            cost[ks] += HZ_HYST * np.abs(np.arange(NC)[None, :] - cprev[:, None]).astype(np.float32)
        self.dbg_cost = cost
        self.hz_grid = Hs.astype(np.float16)           # step k = lat + 0.1 s * k from now, per grid column
        kmax = max(1, int(round(HZ_VLAT * HDT / DU)))
        lam = HZ_LAM * (1.0 + 0.1 * np.arange(n))
        Jv = cost[-1].copy()
        pol = np.empty((n, NC), np.intp)
        cols = np.arange(NC)
        for k in range(n - 2, -1, -1):
            best = Jv.copy()
            arg = cols.copy()
            # moving sideways by d sweeps the columns in between on the way, a moment when both
            # step k's and step k+1's danger can be there: the worst of them is paid too
            hzk = None
            if HZ_SWEEP == 1:
                hzk = np.maximum(hurt[k], hurt[k + 1])
            elif HZ_SWEEP:
                hzk = np.minimum(hurt[k], hurt[k + 1])
            R = np.zeros(NC, np.float32)                  # R[c]: worst danger strictly between c and c + d
            for d in range(1, kmax + 1):
                pen = lam[k] * d
                if HZ_SWEEP and d >= 2:
                    np.maximum(R[:NC - d + 1], hzk[d - 1:], out=R[:NC - d + 1])
                ex = R[:NC - d] if HZ_SWEEP else 0.0
                cand = Jv[d:] + pen + ex                  # move right by d
                m = cand < best[:-d]
                best[:-d][m] = cand[m]
                arg[:-d][m] = cols[d:][m]
                cand = Jv[:-d] + pen + ex                 # move left by d (the same columns in between)
                m = cand < best[d:]
                best[d:][m] = cand[m]
                arg[d:][m] = cols[:-d][m]
            Jv = cost[k] + best
            pol[k] = arg
        c = int(np.clip(round(c_now), 0, NC - 1))
        path = [c]
        for k in range(n - 1):
            c = int(pol[k][c])
            path.append(c)
        self.path_prev_hz = (t, path)
        rate = max(self.rate, 1.0)
        self.path = [(int(round((self.lat + HDT * k) * rate)), c) for k, c in enumerate(path)]
        self.path_prev = None
        self.boxes = boxes
        near = Hs[1:9]
        danger = float(near.max()) if near.size else 0.0
        f = min(HK - 1.0, max(0.0, HZ_LEAD / HDT))
        k0 = int(f)
        target = path[k0] + (f - k0) * (path[k0 + 1] - path[k0])
        return target, danger

    @staticmethod
    def _dp_hz(cost, sweep_hz, lam, kmax, mu=None):
        """The planner's dynamic programme: the cheapest way through steps 0..n-1, moving at most
        kmax[k] columns from step k to k + 1. A move pays lam per column and the lesser of the two
        steps' danger it passes through on the way. Returns (cost to go from each column at step
        0, policy)."""
        n, nc = cost.shape
        Jv = cost[-1].astype(np.float64).copy()
        pol = np.empty((n, nc), np.intp)
        cols = np.arange(nc)
        for k in range(n - 2, -1, -1):
            best = Jv.copy()
            arg = cols.copy()
            hzk = np.minimum(sweep_hz[k], sweep_hz[k + 1])
            R = np.zeros(nc, np.float64)
            for d in range(1, int(kmax[k]) + 1):
                pen = lam * d + (0.0 if mu is None else mu[k] * d * d)
                if d >= 2:
                    np.maximum(R[:nc - d + 1], hzk[d - 1:], out=R[:nc - d + 1])
                ex = R[:nc - d]
                cand = Jv[d:] + pen + ex
                m = cand < best[:-d]
                best[:-d][m] = cand[m]
                arg[:-d][m] = cols[d:][m]
                cand = Jv[:-d] + pen + ex
                m = cand < best[d:]
                best[d:][m] = cand[m]
                arg[d:][m] = cols[:-d][m]
            Jv = cost[k] + best
            pol[k] = arg
        return Jv, pol

    @staticmethod
    def _dp_worst(P, kmax, nk):
        """Over steps 1..nk-1: from each column at step 0, the least possible worst danger on the
        way (danger at each step, and the lesser of two steps' danger in the columns a move
        passes through). Returns that, per column at step 0."""
        n, nc = P.shape
        Bv = P[nk - 1].astype(np.float64).copy()
        for k in range(nk - 2, -1, -1):
            best = Bv.copy()
            hzk = np.minimum(P[k], P[k + 1])
            R = np.zeros(nc, np.float64)
            for d in range(1, int(kmax[k]) + 1):
                if d >= 2:
                    np.maximum(R[:nc - d + 1], hzk[d - 1:], out=R[:nc - d + 1])
                ex = R[:nc - d]
                np.minimum(best[:-d], np.maximum(Bv[d:], ex), out=best[:-d])
                np.minimum(best[d:], np.maximum(Bv[:-d], ex), out=best[d:])
            Bv = best if k == 0 else np.maximum(P[k], best)
        return Bv

    @staticmethod
    def _route_worst(route, P, kmax, nk):
        """the worst danger a given way meets over steps 1..nk-1, columns passed through included"""
        w = 0.0
        for k in range(nk - 1):
            a, b = route[k], route[k + 1]
            if abs(b - a) > kmax[k]:
                return float('inf')
            w = max(w, float(P[k + 1, b]))
            if abs(b - a) >= 2:
                lo, hi = sorted((a, b))
                w = max(w, float(np.minimum(P[k], P[k + 1])[lo + 1:hi].max()))
        return w

    @staticmethod
    def _route_cost(route, cost, sweep_hz, lam, kmax, mu=None):
        """what _dp_hz charges for a given way (inf if it moves faster than kmax allows)"""
        tot = 0.0
        for k, c in enumerate(route):
            tot += float(cost[k, c])
            if k + 1 < len(route):
                d = abs(route[k + 1] - c)
                if d > kmax[k]:
                    return float('inf')
                tot += lam * d + (0.0 if mu is None else mu[k] * d * d)
                if d >= 2:
                    lo, hi = sorted((c, route[k + 1]))
                    tot += float(np.minimum(sweep_hz[k], sweep_hz[k + 1])[lo + 1:hi].max())
        return tot

    def _pickup_find(self, t, G):
        """Batteries and skates on the road ahead: [when it reaches his feet, middle u, half width, is a skate (0-1), times seen, last seen]."""
        L = self.pickups = [e for e in getattr(self, 'pickups', []) if e[0] > t - 0.05 and t - e[5] < (0.5 if e[4] >= 3 else 0.15)]
        if os.environ.get('XR_PICK_LOG'):
            for e in L:
                if len(e) == 9 and e[0] <= t + 0.05 and e[4] >= 3 and e[8] < 0.5 and abs(e[1]) < 1.2:
                    print('PK %.2f u%+.2f hw%.2f %s n%d' % (e[0], e[1], e[2], 'skate' if e[3] > 0.5 else 'can', e[4]), flush=True); e.append(1)
        if self.rate_ok < 3 or self.rate < 2.0:
            return
        S, rb = self.seg_g, self.rb
        m = (S[..., 2] > 0.4) & self.gvalid
        m[:rb + 1] = False
        R, K = np.nonzero(m)
        if len(R) < 4:
            return
        C = G[..., :3].astype(np.float32)
        blue = (C[..., 2] - C[..., 0] > 35) & (C[..., 1] - C[..., 0] > 15)
        left = set(zip(R.tolist(), K.tolist()))
        while left:
            q = [left.pop()]
            for (r, c) in q:
                for a in (-1, 0, 1):
                    for b in (-2, -1, 0, 1, 2):
                        if (r + a, c + b) in left:
                            left.remove((r + a, c + b))
                            q.append((r + a, c + b))
            rs, cs = np.array(q).T
            if len(q) < 4 or (cs.max() - cs.min() + 1) * DU > 0.6:
                continue
            eta, u, hw = t + (rs.min() - rb) / self.rate, float(COL_U[cs].mean()), (cs.max() - cs.min() + 1) * DU / 2
            sk = float(blue[rs, cs].mean() > 0.5)
            for e in L:
                if abs(e[0] - eta) < 0.12 and abs(e[1] - u) < 0.2:
                    e[0] += 0.5 * (eta - e[0]); e[1] += 0.5 * (u - e[1]); e[2] += 0.5 * (hw - e[2]); e[3] += 0.4 * (sk - e[3]); e[4] += 1; e[5] = t
                    e[8] = (eta - e[7]) / max(1e-3, t - e[6])       # 0: comes with the road; 1: stays put on the screen (a number, a prize)
                    break
            else:
                L.append([eta, u, hw, sk, 1, t, t, eta, 0.0])

    def _pickup_gain(self, t, st, Qs, e):
        """What being at each column at each moment is worth. The network's map says where pickups are, the colour says which."""
        full = min(1.0, max(0.1, (1.0 - e) * 10.0))         # nearly full: +5 would be lost
        can = CAN_V * (float(np.interp(e, CAN_DYN_E, CAN_DYN_F)) if CAN_DYN else full)
        V = Qs * (0.5 * can)                                 # seen by the network only: could be either
        when = t + self.lat + st
        for eta, u, hw, sk, n, still in (e[:5] + [e[8]] for e in getattr(self, 'pickups', [])):
            if n < 2 or still > 0.5 or abs(u) > 1.2:
                continue
            near = np.abs(COL_U - u)[None, :] < 0.2          # his body and the thing: +-0.21 u in the App and the bench
            dt = np.abs(when - eta)[:, None]
            k = 0.57 * (SKATE_V if sk > 0.5 else can)       # 0.57: the times below add up to 0.176 s, costs are per 0.1 s
            V = np.where(near & (dt < 0.12), k * np.clip(1.4 - dt / 0.1, 0.0, 1.0), V)
        return V

    def _shield_find(self, t, G):
        """Gold pickups on the road ahead, kept as [when it reaches his feet, u0, u1, times seen, last seen,
        nothing solid in front of it]. Whether a wall stands before or behind it decides everything,
        and is read off the order of their nearest rows, which needs no exact timing."""
        L = [e for e in getattr(self, 'shields', []) if e[0] > t - 0.1 and t - e[4] < (1.2 if e[3] >= 5 else 0.5 if e[3] >= 3 else 0.2)]
        self.shields = L
        if self.rate_ok < 3 or self.rate < 2.0:
            return
        S, rb = self.seg_g, self.rb
        C = G[..., :3].astype(np.float32)
        m = (S[..., 2] > 0.35) & (C[..., 0] - C[..., 2] > 50) & (C[..., 1] - C[..., 2] > 25) & self.gvalid
        m[:rb + 1] = False
        R, K = np.nonzero(m)
        if len(R) < 6:
            return
        pick, ob = S[..., 2] > 0.35, self._guard_mask()
        left = set(zip(R.tolist(), K.tolist()))
        while left:
            q = [left.pop()]
            for (r, c) in q:
                for a in range(-2, 3):
                    for b in range(-3, 4):
                        if (r + a, c + b) in left:
                            left.remove((r + a, c + b))
                            q.append((r + a, c + b))
            rs, cs = np.array(q).T
            wu = (cs.max() - cs.min() + 1) * DU
            if len(q) < 6 or not 0.1 < wu < 0.55:
                continue
            # with a little around it: the gold bells on a gift have the red of the gift about them
            box = pick[max(rb + 1, rs.min() - 3):rs.max() + 4, max(0, cs.min() - 4):cs.max() + 5]
            if len(q) < SHIELD_GOLD * box.sum():
                continue                                 # mostly another colour: a battery, a magnet
            mid = slice(cs.min() + (cs.max() - cs.min()) // 4, cs.max() - (cs.max() - cs.min()) // 4 + 1)
            r0 = int(rs.min())
            front = not (ob[max(rb + 1, r0 - 14):r0, mid].any(1).sum() >= 2)
            eta, u0, u1 = t + (r0 - rb) / self.rate, float(COL_U[cs.min()]), float(COL_U[cs.max()])
            for e in L:
                if abs(e[0] - eta) < 0.3 and u0 < e[2] and u1 > e[1]:
                    e[0] += 0.4 * (eta - e[0]); e[1] += 0.4 * (u0 - e[1]); e[2] += 0.4 * (u1 - e[2])
                    e[3] += 1; e[4] = t; e[5] += 0.3 * (front - e[5])
                    # a sign on the screen (the shield's own icon, a prize flying by) does not come nearer
                    e[8] = (eta - e[7]) / max(1e-3, t - e[6])
                    break
            else:
                L.append([eta, u0, u1, 1, t, float(front), t, eta, 1.0])

    def _shield_way(self, t, st, Hs, cost, cost0, free, sweep, lam, kmax, mu, c):
        """The cheapest way that picks up a shield: to it with everything counted, from it on with
        nothing able to hurt. Returns (cost, path) or None."""
        best, n = None, len(st)
        for eta, u0, u1, seen, last, front, t1, eta1, drift in getattr(self, 'shields', []):
            if seen < 3 or last - t1 < 0.35 or abs(drift) > 0.4 or abs(u0 + u1) > 1.86:
                continue
            on = (COL_U >= u0 - 0.02) & (COL_U <= u1 + 0.02) & (cost0[1] < 1e5)
            if SHIELD_IN > 0:
                deep = on & (COL_U >= u0 + SHIELD_IN) & (COL_U <= u1 - SHIELD_IN)
                on = deep if deep.any() else on
            if not on.any():
                continue
            ks = int(np.searchsorted(st, eta - t - self.lat - SHIELD_EARLY))
            if SHIELD_EARLY > 0 and ks < 1 and eta - t > 0.05:
                ks = 1                                   # nearly there: no turning away now
            hw = Hs[:, on].mean(1) > 0.3
            if SHIELD_EARLY > 0:
                # a wall behind it begins after a clear moment; the mark of the ice just passed does not
                wall = np.flatnonzero(hw[1:] & ~hw[:-1]) + 1
                wall = wall[wall >= max(2, ks - 1)]
            else:
                wall = np.flatnonzero(hw & (np.arange(n) >= max(1, ks - 5)))
            if front >= 0.5 and len(wall) and wall[0] <= ks + 3:
                ks = int(wall[0]) - 1                    # it stands in front of that: he has it by then
            # in time if he can; else a little late or at its edge, which may still touch it: turning back never does
            ks0, near = ks, (COL_U >= u0 - 0.08) & (COL_U <= u1 + 0.08) & (cost0[1] < 1e5)
            if SHIELD_SURE and (not near.any() or np.abs(COL_U[near] - COL_U[c]).min() > HZ2_VLAT * (max(0.0, eta - t - self.lat) + 0.01)):
                continue
            for late in ((0, 1, 2) if SHIELD_EARLY > 0 else (0,)):
                ks = ks0 + late
                if late:
                    on = near
                if ks < 1 or ks > n - 3:
                    continue
                ke = min(n - 1, int(np.searchsorted(st, st[ks] + SHIELD_T)))
                tail = cost0.copy()
                tail[ks:ke + 1] = free[ks:ke + 1]
                sw = sweep.copy()
                sw[ks:ke + 1] = 0.0
                Jt, pt = self._dp_hz(tail[ks:], sw[ks:], lam, kmax[ks:], None if mu is None else mu[ks:])
                head = cost[:ks + 1].copy()
                head[ks] = np.where(on, np.minimum(cost0[ks], free[ks]) - free[ks] + Jt, 1e9)
                # a shield missed by a hair costs the wall pair behind it: go early enough to have it at an
                # ordinary speed too, unless that way is much more dangerous
                m_ = None if mu is None else mu[:ks]
                Jh, ph = self._dp_hz(head, sweep[:ks + 1], lam, kmax[:ks], m_)
                if 0 < SHIELD_V < HZ2_VLAT:
                    km = np.maximum(1, np.floor(kmax[:ks] * (SHIELD_V / HZ2_VLAT) + 0.5)).astype(int)
                    J2, p2 = self._dp_hz(head, sweep[:ks + 1], lam, km, m_)
                    if J2[c] < Jh[c] + 0.5 * HZ_W:
                        Jh, ph = J2, p2
                path = [c]
                for k in range(ks):
                    path.append(int(ph[k][path[-1]]))
                if not on[path[-1]]:
                    continue
                for k in range(n - 1 - ks):
                    path.append(int(pt[k][path[-1]]))
                if best is None or Jh[c] < best[0]:
                    best = (float(Jh[c]), path)
                break
        return best

    def _plan_hz2(self, t, energy, c_now, hz):
        """Plan from the hazard network and the near guard (the planner since 12/22).

        The map is the chance of being hurt at each moment and column, not widened at full
        strength: being next to danger, sideways or a moment before or after it, costs part of
        what the danger costs (near misses are what errors in timing or position turn into hits,
        so they are kept away from where there is room, but they are never as bad as a hit).
        Moments are HZ2_DT1 apart for the first HZ2_T1 s (gaps between obstacles there can be
        0.2 s: a 0.1 s grid can lose them), then 0.1 s. Then, in order:
          1. the next HZ2_NEAR s: no step into sure danger, as long as any way through that time
             avoids it (a sure hit now is never traded for a maybe later; the later part is
             planned again every frame, when it is closer and better seen);
          2. among those ways, the cheapest over the whole 2 s;
          3. the way chosen a moment ago is kept unless the new one is clearly cheaper, so two
             nearly equal ways do not make him swing from side to side.
        Moving later costs no more than moving now: he stays where he is until a move is needed."""
        H, Q, t0 = hz
        from hazard.net import DT as HDT, J as HJ, K as HK
        boxes = []
        if not HZ_SKIP_OLD:
            self._group_widths()
            for tr in self.tracks:
                if tr.conf:
                    boxes.append((tr,) + tuple(self._judge(tr, t, energy)))
        w = self.size[1]
        yf = self.santa.yfeet
        xs = self.road.xc(yf) + COL_U * self.road.hw(yf)
        jf = np.clip(xs / w * HJ - 0.5, 0, HJ - 1)
        j0 = np.floor(jf).astype(np.intp)
        j1 = np.minimum(j0 + 1, HJ - 1)
        fr = (jf - j0).astype(np.float32)
        Hu = (H[:, j0] * (1 - fr) + H[:, j1] * fr) * HZ_NET_W
        Qu = Q[:, j0] * (1 - fr) + Q[:, j1] * fr
        if GEO_ON:
            if GEO_FINE and GEO_V2:
                Hg = None                # below, at the planner's own moments
            else:
                Hg = self._near_guard(t, t0, HK, HDT)
            if Hg is not None:
                Hu = np.maximum(Hu, Hg)
        # the moments planned for, from when the moves already sent arrive (lat from now)
        st = np.concatenate([np.arange(0.0, HZ2_T1 + 1e-9, HZ2_DT1),
                             np.arange(HZ2_T1 + HDT, HK * HDT + 1e-9, HDT)])
        n = len(st)
        dts = np.diff(st)
        wk = np.concatenate([[dts[0]], dts]) / HDT      # each moment stands for this much of 0.1 s
        tau = (t - t0) + self.lat + st
        rf = np.clip(tau / HDT - 1.0, 0, HK - 1)
        r0 = np.floor(rf).astype(np.intp)
        r1 = np.minimum(r0 + 1, HK - 1)
        a = (rf - r0).astype(np.float32)[:, None]
        if HZ2_TMAX:
            # between two rows of the map the worse one counts: a row is 0.1 s (2-3 m) of road,
            # and an obstacle seen in only one of them is still there half way between
            Hs = np.maximum(Hu[r0], Hu[r1]).astype(np.float32)
        else:
            Hs = (Hu[r0] * (1 - a) + Hu[r1] * a).astype(np.float32)
        if GEO_ON and GEO_FINE and GEO_V2:
            Hg = self._near_guard(t, t0, n, 0.0, tk=tau)
            if Hg is not None:
                seen = np.zeros_like(Hg)
                for k in range(n):
                    seen[k] = Hg[np.abs(st - st[k]) <= GEO_FINE_W].max(0)
                own = (seen >= 0.5) & (self.lat + st <= GEO_FINE_T)[:, None] & (GEO_FINE == 1)     # the guard knows this one: its time counts
                Hs = np.where(own, Hg, np.maximum(Hs, Hg)).astype(np.float32)
        if HZ_TRAIL > 0:
            x = np.interp(st + HZ_TRAIL, st, np.arange(n)); x0 = np.floor(x).astype(np.intp); x1 = np.minimum(x0 + 1, n - 1); f = (x - x0).astype(np.float32)[:, None]
            Hs = np.where((self.lat + st <= 0.6)[:, None], np.minimum(Hs, Hs[x0] * (1 - f) + Hs[x1] * f), Hs).astype(np.float32)      # further on the map is unsure anyway
        Qs = (Qu[r0] * (1 - a) + Qu[r1] * a).astype(np.float32)
        Hs[0] = 0.0                       # step 0: where the moves already sent put him
        Qs[0] = 0.0
        e = 0.6 if energy is None else energy
        value = (25 + 70 * (1 - e)) * HZ_QV
        au = np.abs(COL_U)
        left = COL_U < 0
        soft = np.where(left, self.soft[0], self.soft[1])
        hard = np.where(left, self.hard[0], self.hard[1])
        edge = np.where(au > 0.72, 0.8, 0.0) + np.where(au > soft, 2.0 + 8.0 * (au - soft), 0.0)
        edge = edge + np.where(au > 0.92, 1.5 + 6.0 * (au - 0.92), 0.0)
        base = HZ_CENTRE * au + HZ_EDGE * edge
        hurt = (HZ_W * Hs).astype(np.float64)
        # next to danger: sideways (fading over HZ2_MR columns) and a moment before or after
        M = HZ2_MR
        side = np.zeros_like(Hs)
        if M > 0:
            pad = np.pad(Hs, ((0, 0), (M, M)), mode='edge')
            for d in range(1, M + 1):
                f_ = 1.0 - d / (M + 1.0)
                np.maximum(side, pad[:, M + d:M + d + NC] * f_, out=side)
                np.maximum(side, pad[:, M - d:M - d + NC] * f_, out=side)
        # "a moment before or after": within 0.1 s, whatever the step
        tnb = np.zeros_like(Hs)
        for k in range(1, n):
            ks = np.flatnonzero((np.abs(st - st[k]) <= HDT + 1e-6) & (np.arange(n) != k))
            tnb[k] = Hs[ks].max(0)
        risk = HZ2_MW * np.maximum(side - Hs, 0.0) + HZ2_TW * np.maximum(tnb - Hs, 0.0)
        gain = value * Qs if CAN_V <= 0 else self._pickup_gain(t, st, Qs, e)
        cost = hurt - gain + base[None, :] + risk
        if HZ_SOFT_W > 0 and HZ_SOFT_R > 0:
            R = HZ_SOFT_R
            pad = np.pad(Hs, ((0, 0), (R, R)), mode='edge')
            sft = np.zeros_like(Hs)
            for d in range(-R, R + 1):
                np.maximum(sft, pad[:, R + d:R + d + NC] * (1.0 - abs(d) / (R + 1.0)), out=sft)
            cost += HZ_SOFT_W * sft
        pp = getattr(self, 'path_prev_hz', None)
        prev_route = None
        if pp is not None and len(pp) == 3 and 0 < t - pp[0] < 0.3:
            tt = (t - pp[0]) + st
            ks = np.flatnonzero(tt <= 1.2 + (t - pp[0]))
            cprev = np.interp(tt[ks], pp[1], np.array(pp[2], np.float64))
            cost[ks] += HZ_HYST * np.abs(np.arange(NC)[None, :] - cprev[:, None])
            # the way chosen a moment ago, from where he is now
            cp_all = np.interp(tt, pp[1], np.array(pp[2], np.float64))
            prev_route = [int(np.clip(round(c_now), 0, NC - 1))] + [int(round(c)) for c in cp_all[1:]]
        if IMIT_PREF > 0 and self.imit is not None:
            xi = self.imit.target(t, IMIT_HOR)
            if xi is not None:
                ui = float(self.road.u_at(float(np.clip(xi, 0.03, 0.97)) * w, yf))
                near_ = np.clip(1.0 - np.abs(st + self.lat - IMIT_HOR) / 0.3, 0.0, 1.0)
                cost += IMIT_PREF * near_[:, None] * np.abs(COL_U - ui)[None, :]
        cost *= wk[:, None]                # costs per 0.1 s, whatever the step
        cost += np.where(au > hard, 1e6, 0.0)[None, :]
        sweep0 = hurt * wk[:, None]
        cost0 = cost
        self.dbg_cost = cost
        self.hz_grid = Hs.astype(np.float16)
        self.hz_t = t
        kmax = np.maximum(1, np.round(HZ2_VLAT * np.diff(st) / DU)).astype(int)
        lam = HZ_LAM
        c = int(np.clip(round(c_now), 0, NC - 1))
        # 1. the near time: no step into sure danger while some way avoids it. When none does
        #    (the map is unsure exactly where one obstacle ends and the next begins), only the
        #    ways whose worst moment is least bad are allowed: a 0.55 there beats a 0.6, however
        #    long either lasts
        nearm = st <= HZ2_NEAR + 1e-6
        nk = int(nearm.sum())
        sweep = sweep0
        self.dbg_corridor = None
        near_worst = None
        Pn = Hs.astype(np.float64).copy()
        Pn[0] = 0.0
        if nk >= 2 and (Pn[:nk] >= HZ2_PF).any():
            worst = float(self._dp_worst(Pn, kmax, nk)[c])
            near_worst = worst
            th = max(HZ2_PF, worst + 1e-6)
            forb = (Pn > th) | ((Pn >= HZ2_PF) & (th <= HZ2_PF))
            forb &= nearm[:, None]
            forb[0] = False
            if forb.any():
                cost = cost + HZ2_BIG * forb
                sweep = sweep0 + HZ2_BIG * forb
            self.dbg_corridor = round(worst, 3)
        mu = HZ2_ACC * 0.05 / np.diff(st) if HZ2_ACC > 0 else None     # quick moves cost more than slow ones
        Jv, pol = self._dp_hz(cost, sweep, lam, kmax, mu)
        path = [c]
        for k in range(n - 1):
            path.append(int(pol[k][path[-1]]))
        # 3. keep the last way unless the new one is clearly cheaper
        self.dbg_kept = False
        if prev_route is not None and len(prev_route) == n and prev_route != path:
            cp_ = self._route_cost(prev_route, cost, sweep, lam, kmax, mu)
            keep = cp_ <= Jv[c] + HZ2_SWITCH
            if not keep and HZ2_KEEP > 0 and near_worst is not None and near_worst >= HZ2_PF:
                keep = self._route_worst(prev_route, Pn, kmax, nk) <= near_worst + HZ2_KEEP
            if keep:
                path = prev_route
                self.dbg_kept = True
        self.dbg_shield = None
        if SHIELD > 0 and getattr(self, 'shields', None):
            free = (base[None, :] - gain) * wk[:, None] + np.where(au > hard, 1e6, 0.0)[None, :]
            sh = self._shield_way(t, st, Hs, cost, cost0, free, sweep0, lam, kmax, mu, c)
            if sh is not None:
                other = self._route_cost(path, cost0, sweep0, lam, kmax, mu)
                if sh[0] < other + SHIELD:
                    path = sh[1]
                self.dbg_shield = (round(sh[0], 1), round(other, 1), path is sh[1])
            if os.environ.get('XR_SHIELD_LOG') and self.shields:
                print('SH %.2f u%+.2f tgt%s' % (t, COL_U[c], ' '.join('%+.2f' % COL_U[path[k]] for k in (0, 2, 4, 6, 8))), [[round(e[0] - t, 2)] + [round(x, 2) for x in e[1:3]] + [e[3], round(e[5], 1), round(e[8], 1)] for e in self.shields], self.dbg_shield, flush=True)
        self.path_prev_hz = (t, st, path)
        self.path_st = st
        if os.environ.get('XR_PICK_LOG') and CAN_V > 0:
            for eta, u, hw, sk, nn, _, _, _, still in (x[:9] for x in getattr(self, 'pickups', [])):
                if sk <= 0.5 and 0.2 < eta - t < 1.8 and abs(u - COL_U[c]) > 0.2:
                    k = int(np.argmin(np.abs(st - (eta - t - self.lat)))); cc = int(np.argmin(np.abs(COL_U - u)))
                    near = float(Hs[max(0, k - 1):k + 2, max(0, cc - 2):cc + 3].min()); alt = list(path); 
                    print('CN %.2f in %.2f u%+.2f n%d still%.1f he%+.2f plan%+.2f e%.2f danger there %.2f gain %.0f cost %.0f vs plan cell gain %.0f cost %.0f' % (t, eta - t, u, nn, still, COL_U[c], COL_U[path[k]], e, near, gain[k, cc], cost[k, cc], gain[k, path[k]], cost[k, path[k]]), flush=True)
        rate = max(self.rate, 1.0)
        self.path = [(int(round((self.lat + s_) * rate)), c_) for s_, c_ in zip(st, path)]
        self.path_prev = None
        self.boxes = boxes
        near = Hs[(st >= 0.1 - 1e-6) & (st <= 0.8 + 1e-6)]
        danger = float(near.max()) if near.size else 0.0
        lead = HZ_LEAD + HZ_LEAD_K * (getattr(self, 'dt_avg', HZ_LEAD_DT0) - HZ_LEAD_DT0)
        target = float(np.interp(max(0.0, lead), st, np.array(path, np.float64)))
        return target, danger

    # ---------------------------------------------------------------- control
    # where a press may start: away from the game's edges and corners, where games put their
    # buttons (back, pause, boosts) and a phone its own gestures (a drag up from the bottom edge
    # leaves the app). The player moves as far as the mouse is dragged, wherever it was pressed,
    # so a press a little off his feet (should he ever be looked for in the wrong place) changes
    # nothing but where it lands
    PRESS_X = (0.15, 0.85)
    PRESS_Y = (0.35, 0.86)

    def _press_at(self, x, y):
        h, w = self.size[0], self.size[1]
        return [float(np.clip(x, self.PRESS_X[0] * w, self.PRESS_X[1] * w)),
                float(np.clip(y, self.PRESS_Y[0] * h, self.PRESS_Y[1] * h))]

    def _press(self, acts, t):
        h = self.size[0]
        self.mouse = self._press_at(self.santa.x, self.santa.yfeet + 0.04 * h)
        acts.append(self._act('down', *self.mouse))
        self.pressed = True
        self.cmds = []

    def _move(self, acts, t, dx):
        if abs(dx) < 0.25:
            return
        w = self.size[1]
        nx = self.mouse[0] + dx
        if nx < 0.03 * w or nx > 0.97 * w:      # out of room: let go and grab again nearer the middle
            if self.safe and self.unresp_since is not None:
                # real play, and the player already seems not to follow (a result screen?): a new
                # press could land on one of its buttons. Stay put; letting go follows (_responsive)
                return
            acts.append(self._act('up'))
            self.mouse = self._press_at(float(np.clip(self.santa.x, 0.2 * w, 0.8 * w)), self.mouse[1])
            acts.append(self._act('move', *self.mouse))
            acts.append(self._act('down', *self.mouse))
            nx = self.mouse[0] + dx
        self.mouse[0] = nx
        self.cmds.append((t, dx))
        self.cmds = [c for c in self.cmds if t - c[0] < 1.6]
        acts.append(self._act('move', *self.mouse))

    def _calibrate(self, acts, t, seen):
        """Press, move right by D, look how far and how soon Santa follows, move back."""
        c = self.calib
        if seen:
            c['log'].append((t, self.santa.x))
        D = c['D']
        if c['phase'] == 0 and t - c['t0'] > 0.2:
            xs = [x for (tt, x) in c['log'] if tt > c['t0'] + 0.04]
            if len(xs) < 3:
                if t - c['t0'] > 1.0:
                    self._calib_fail(acts, t, '校正時看不清楚角色')
                return
            c['x0'] = float(np.median(xs))
            c['phase'], c['tm'] = 1, t
            self._move(acts, t, D)
        elif c['phase'] == 1 and t - c['tm'] > 0.5:
            xs = [x for (tt, x) in c['log'] if tt > t - 0.13]
            if len(xs) < 2:
                self._calib_fail(acts, t, '校正時看不清楚角色')
                return
            moved = float(np.median(xs)) - c['x0']
            g = moved / D
            if not 0.25 < g < 4.0:
                self._calib_fail(acts, t, '角色沒有跟著滑鼠動' if g <= 0.25 else f'量到的比例不合理（{g:.1f}）')
                return
            # the same window size was measured before: a very different answer more likely
            # means the test drag watched the wrong thing; believe it only when it repeats
            sv = self.setups.get(self._setup_key())
            # (only a setup measured more than once counts: a single measurement can be the wrong one)
            g_ref = sv.get('gain') if sv and len(sv.get('hist') or []) >= 2 else None
            if g_ref and abs(math.log(g / g_ref)) > math.log(1.35):
                self.cal_odd = [x for x in self.cal_odd if abs(math.log(x / g)) < math.log(1.15)] + [g]
                if len(self.cal_odd) < 3:
                    self._calib_fail(acts, t, f'量到的比例 {g:.2f} 跟之前的 {g_ref:.2f} 差很多')
                    return
            self.cal_odd = []
            self.cal_fails = 0
            th = c['x0'] + 0.5 * moved
            cross = [tt for (tt, x) in c['log'] if tt > c['tm'] and (x - th) * np.sign(moved) >= 0]
            lat = (cross[0] - c['tm']) if cross else 0.1
            if CAL_V2 and cross:
                # the answer came somewhere between the last picture where he had not moved yet and the
                # first where he had. A quick jump can hide him for 0.3 s: then that says next to nothing
                # (it was once taken for a delay of 0.45 s, and every plan after it was that late), and
                # what was known before is kept, inside the limits the two pictures give
                a_ = max([tt - c['tm'] for (tt, x) in c['log'] if tt < cross[0] and (x - th) * np.sign(moved) < 0] + [0.0])
                lat = 0.5 * (a_ + lat) if lat - a_ < 0.12 else float(np.clip(self.lat if self.lat_known else LAT0, a_, lat))
            self.lat_known = True
            if os.environ.get('XR_CALDBG'):
                self.log('CAL ' + ' '.join('%.3f:%.1f' % (tt - c['tm'], x - c['x0']) for (tt, x) in c['log']) + ' | D %.1f' % D)
            self.gain = self.g_cal = float(g)
            self.cal_saved = False
            self.g_num = self.g_den = 0.0
            self.lag_err = None
            self.g_out = 0
            self.lat = float(np.clip(lat, 0.0, 0.45))
            c['phase'], c['tm'], c['moved'] = 2, t, moved
            self._move(acts, t, -D)
        elif c['phase'] == 2 and t - c['tm'] > max(0.3, self.lat + 0.2):
            xs = [x for (tt, x) in c['log'] if tt > t - 0.1]
            back = (float(np.median(xs)) if xs else self.santa.x) - c['x0']
            if abs(back) > 0.4 * abs(c['moved']):
                self._calib_fail(acts, t, '角色沒有跟著滑鼠回來')
                return
            self.calibrated = True
            self.cal_new.append([float(self.gain), float(self.lat)])
            self._start_play(t, f'開始自動駕駛（比例 {self.gain:.2f}，延遲 {self.lat * 1000:.0f} ms，'
                                f'視窗 {self.size[1] * self.size[2]}x{self.size[0] * self.size[2]}）')

    def _calib_fail(self, acts, t, why):
        self.log(why + '，換個位置重試')
        # several failures in a row: the ratio it starts from may be the problem (a test drag
        # that is far too short or too long), so start again from a neutral one
        self.cal_fails = getattr(self, 'cal_fails', 0) + 1
        if self.cal_fails >= 3 and abs(math.log(max(0.05, self.gain))) > math.log(1.3):
            self.log(f'連續校正失敗，比例從 {self.gain:.2f} 改回 1.00 重新量')
            self.gain = 1.0
            self.cal_odd = []
        self.santa.failed.append((self.santa.x, self.santa.yfeet, t))
        self._release(acts, '校正失敗')
        if self.cal_fails >= 3:
            # the picture may not be a game that is running at all: real play stops pressing here
            self._hold(f'連續 {self.cal_fails} 次校正失敗')
        self.santa.ok = False
        self.santa.reset_search()
        self.cool_until = t + 0.6

    def _start_play(self, t, msg):
        self.state = PLAY
        self.calib = None
        self.play_t0 = t
        self.unresp_since = None
        self.log(msg)

    def _refine_gain(self, t):
        """Keep the mouse-to-Santa ratio and the delay honest while playing. One test drag at
        the start can be badly off (a busy computer, a lagging mirror), so keep comparing where
        he went over the last 0.4 s with what the mouse asked for, for every delay in LAGS, and
        take the delay and ratio that explain his moves best (skipping times he may have been
        pressed against a side, or was stumbling after a hit)."""
        win = 0.4
        if not self.sx_hist or t - self.sx_hist[-1][0] > 0.05:
            return
        if t - self.bar.flash_t < 1.2:
            return
        old = [p for p in self.sx_hist if abs(p[0] - (t - win)) < 0.03]
        if not old or not self.cmds:
            return
        x_old = old[0][1]
        hwp = max(4.0, self.road.hw(self.santa.yfeet))
        y = self.santa.yfeet
        for tt, x in self.sx_hist:        # anywhere near a side during the window: he may have been stopped there
            if tt >= old[0][0] - 0.001:
                u = self.road.u_at(x, y)
                if abs(u) > self._lim(u) - 0.08:
                    return
        tc_ = np.array([c[0] for c in self.cmds])
        dx_ = np.array([c[1] for c in self.cmds])
        cl = np.array([dx_[(tc_ > t - win - L) & (tc_ <= t - L)].sum() for L in LAGS])
        if float(np.abs(cl).max()) * self.gain < 0.3 * hwp:
            return                        # too little asked for to tell anything
        obs = self.santa.x - x_old
        if self.lag_err is None:
            self.lag_err = np.zeros(len(LAGS))     # sum of obs * cl
            self.lag_den = np.zeros(len(LAGS))     # sum of cl * cl
            self.lag_sq = 0.0                      # sum of obs * obs
            self.lag_n = 0
        self.lag_err = 0.97 * self.lag_err + obs * cl
        self.lag_den = 0.97 * self.lag_den + cl * cl
        self.lag_sq = 0.97 * self.lag_sq + obs * obs
        self.lag_n += 1
        if self.lag_n < 40:
            return
        # what is left unexplained with the best ratio for each delay
        res = self.lag_sq - self.lag_err ** 2 / np.maximum(self.lag_den, 1e-9)
        k = int(np.argmin(res))
        if self.lag_den[k] < 3 * (0.5 * hwp) ** 2:
            return
        if float(np.ptp(res)) > 0.2 * float(res[k] + 1e-6):
            self.lat = float(0.92 * self.lat + 0.08 * LAGS[k])
        g = float(self.lag_err[k] / self.lag_den[k])
        # a ratio remembered from an earlier time may be another game's (same window size, a
        # different game): it only gets the small corrections a measured one gets if play agrees
        # with it closely; otherwise, again and again, play's own answer replaces it
        lo, hi = (0.8, 1.25) if self.cal_saved else (0.6, 1.6)
        if lo * self.g_cal < g < hi * self.g_cal:
            self.gain = float(np.clip(0.9 * self.gain + 0.1 * g, 0.8 * self.g_cal, 1.25 * self.g_cal))
            self.g_out = 0
        else:
            # far off the test drag's answer, again and again: the test drag was wrong
            self.g_out += 1
            if self.g_out > 40 and 0.25 < g < 4.0:
                if self.cal_saved:
                    self.log(f'上次記的比例 {self.g_cal:.2f} 跟現在玩的時候量到的 {g:.2f} 一直不合'
                             f'（可能換了遊戲），改用 {g:.2f}（延遲 {self.lat * 1000:.0f} ms）')
                else:
                    self.log(f'玩的時候量到的比例 {g:.2f} 跟校正的 {self.g_cal:.2f} 一直不合，改用 {g:.2f}'
                             f'（延遲 {self.lat * 1000:.0f} ms）')
                if self.cal_saved:
                    self.cal_reset = True
                    self.cal_new = []
                self.gain = self.g_cal = g
                self.cal_saved = False
                self.g_out = 0
                self.cal_new.append([float(g), float(self.lat)])

    def _lim(self, u):
        k = 1 if u > 0 else 0
        return min(self.soft[k], self.hard[k])

    def _blocked(self, t, u_now):
        """|u| where Santa is pressed against the side, or None: he stands still for a while
        although the mouse keeps pushing him outwards. A runner that leans into a sideways move
        and straightens up again afterwards looks, for a moment, as if he had stopped while the
        mouse still pushes: so only count it when he was not moving fast just before, and the
        push is far larger than straightening up could hide."""
        hwp = max(4.0, self.road.hw(self.santa.yfeet))
        win, calm = 0.35, 0.3
        cond = False
        if abs(u_now) >= 0.5 and self.sx_hist and self.sx_hist[0][0] < t - win - calm:
            recent = [p[1] for p in self.sx_hist if p[0] > t - win]
            before = [p[1] for p in self.sx_hist if t - win - calm < p[0] <= t - win]
            still = len(recent) >= 5 and float(np.ptp(recent)) < 0.05 * hwp
            settled = len(before) >= 3 and float(np.ptp(before)) < 0.25 * hwp
            push = self.gain * sum(dx for tc, dx in self.cmds if t - win - self.lat < tc <= t - self.lat)
            cond = still and settled and push * np.sign(u_now) > 0.18 * hwp
        self.blk_n = self.blk_n + 1 if cond else 0
        if self.blk_n < 4:
            return None
        self.blk_n = 0
        if len(self.snaps) < 6:
            s = self.santa
            self.snaps.append({'A': self._A.copy(), 'box': [s.x - s.w / 2, s.ytop, s.x + s.w / 2, s.yfeet],
                               'mouse': list(self.mouse), 'u': u_now,
                               'hist': [(p[0] - t, p[1]) for p in self.sx_hist if p[0] > t - 0.9],
                               'cmds': [(c[0] - t, c[1]) for c in self.cmds if c[0] > t - 0.9]})
        return abs(u_now)

    def _responsive(self, t):
        """False once steering has visibly stopped working for a while: a game-over screen, a
        drag that the game cancelled, or the tracker following the wrong thing."""
        bad = False
        win = 0.6
        if t - self.play_t0 > 0.6 and self.sx_hist and self.sx_hist[0][0] < t - win:
            x_old = min(self.sx_hist, key=lambda p: abs(p[0] - (t - win)))[1]
            exp = self.gain * sum(dx for tc, dx in self.cmds if t - win - self.lat < tc <= t - self.lat)
            hwp = max(4.0, self.road.hw(self.santa.yfeet))
            u_old = self.road.u_at(x_old, self.santa.yfeet)
            last_seen = self.sx_hist[-1]
            if abs(exp) > 0.35 * hwp and np.sign(exp) * u_old < self._lim(exp) - 0.12 \
                    and t - last_seen[0] < 0.2:
                bad = (last_seen[1] - x_old) * np.sign(exp) < 0.3 * abs(exp)
        if not bad:
            self.unresp_since = None
            return True
        self.unresp_since = self.unresp_since or t
        # just after a hit he stumbles and debris in his colours flies about: be slower to judge
        return t - self.unresp_since < (0.7 if t - self.bar.flash_t < 1.0 else 0.3)

    # ---------------------------------------------------------------- main step
    def step(self, frame, t):
        """frame: (H, W, 3|4) uint8 RGB(A); t: capture time in seconds.
        Returns (actions, info). Actions are dicts {'type': down|move|up, 'x', 'y'} in frame pixels."""
        acts = []
        A, f = self._prep(frame)
        A = self.view.update(A, t, self.road.valid and self.santa.ok and self.rate_ok >= 3 and self.rate > 2.0,
                             idle=self.state == IDLE and not self.pressed,
                             keep=(self.bar.y0, self.bar.y1) if self.bar.found and self.view.box is None else None)
        if self.view.note:
            self.log(self.view.note)
            self.view.note = None
        self._A = A
        h, w = A.shape[:2]
        if self.imit is not None:
            # the same part of the picture it learned from: the game area, at full size
            if self.view.box is not None:
                y0, y1, x0, x1 = (int(round(v * f)) for v in self.view.box)
                self.imit.push(t, frame[y0:y1, x0:x1])
            else:
                self.imit.push(t, frame)
        if self.size != (h, w, f):
            if self.pressed:
                acts.append({'type': 'up'})
            self.size = (h, w, f)
            self.full_reset()
            self.size = (h, w, f)
            sv = self._find_setup()
            if sv and 0.25 <= sv.get('gain', 0) <= 4 and 0 <= sv.get('lat', -1) <= 0.6:
                self.gain = self.g_cal = float(sv['gain'])
                self.lat = float(sv['lat'])
                self.lat_known = True
                self.calibrated = True
                self.cal_saved = True
                self.log(f'用上次這個畫面大小的校正：比例 {self.gain:.2f}、延遲 {self.lat * 1000:.0f} ms（不準會自動重校）')
        dt = 1 / 30 if self.t_prev is None else float(np.clip(t - self.t_prev, 0.004, 0.25))
        self.t_prev = t
        self.dt_avg = 0.95 * getattr(self, 'dt_avg', dt) + 0.05 * dt     # time between pictures
        self.fi += 1
        Af = A.astype(np.float32)
        L = Af @ LUMA
        # colour range per pixel: three channel-wise compares (numpy's max/min over a length-3
        # last axis is ~20x slower and took ~13 ms a frame)
        C = rgb_range(Af)
        info = {'state': self.state, 'size': (w, h), 'scale': f}

        self.road.observe(Af, t)
        if not self.road.valid or self.fi % (2 if ROAD_FIX and self.road.doubt else 6) == 0:
            self.road.update(Af, h, w)
        self.bar.update(Af, L, C, t, self.fi, look=self.state != IDLE)
        if self.state == PLAY and self.bar.found and self.bar.empty_since is not None and t - self.bar.empty_since > 3.0:
            # an empty battery ends the game: a bar that reads nothing while playing on is not it
            self.log('電量條一直讀到 0，但遊戲還在跑：應該找錯了，重新找')
            self.bar = EnergyBar()
        info['energy'] = self.bar.level
        if not self.road.valid:
            self._lose(acts, t, '找不到道路')
            info['state'] = self.state
            return acts, info

        self.seg_P = self.seg.run(A) if self.seg is not None else None
        self.hz_pred = None
        if self.haz is not None and self.seg_P is not None:
            self.haz.push(t, self.seg_P[0])
            if HAZ_ON and self.state == PLAY:
                self.hz_pred = self.haz.predict()
                # test bench only (XR_HZ_ORACLE=1): the game's own answer in place of the network's,
                # to tell seeing from planning and steering
                orc = getattr(self, 'hz_oracle', None)
                if orc is not None and self.hz_pred is not None:
                    self.hz_pred = (orc, self.hz_pred[1], self.hz_pred[2])
        old = self.hz_pred is None or not HZ_SKIP_OLD      # the box detector is needed this frame

        # Santa
        seen = False
        if getattr(self, 'santa_raw_x', None) is not None:
            # last frame steered from a corrected reading (SANTA_OUT/VK): track from the raw one
            self.santa.x = self.santa_raw_x
            self.santa_raw_x = None
        if self.santa.ok:
            sent = sum(dx for (tc, dx) in self.cmds if t - dt - self.lat < tc <= t - self.lat)
            pend = sum(abs(dx) for (tc, dx) in self.cmds if tc > t - self.lat - 0.05)
            x_pred = self.santa.x + self.gain * sent
            hwp = max(4.0, self.road.hw(self.santa.yfeet))
            max_dev = 0.03 * w + 0.1 * hwp + 1.5 * abs(self.gain * sent) + 0.5 * self.gain * pend
            # right after a hit he stumbles and debris in his colours flies about: trust the
            # prediction from the mouse more than what the picture seems to say
            shaken = t - self.bar.flash_t < 0.9
            if shaken:
                max_dev *= 0.5
            seen = self.santa.track(A, t, x_pred, max_dev)
            if self.seg_P is not None:
                seen = self._nn_follow(t, x_pred, max_dev, seen)
            self.santa_seen_x = self.santa.x if seen else None   # before blending (bench reports)
            self.santa_pred_x = x_pred
            if seen and self.state == PLAY:
                self.santa.x = x_pred + (0.25 if shaken else 0.6) * (self.santa.x - x_pred)
                # test bench only (XR_SANTA_ORACLE=1): where he really is, to measure what the
                # error in finding him costs
                orc = getattr(self, 'santa_oracle', None)
                if orc is not None:
                    self.santa.x = orc
            if seen:
                self.sx_hist.append((t, self.santa.x))
            if seen and SANTA_ERR and self.state == PLAY:
                # test bench only: read him as badly as in the real App (slow wander + jitter)
                z = getattr(self, 'err_z', 0.0) * math.exp(-dt / 0.4)
                self.santa_raw_x = self.santa.x
                self.err_z = z + math.sqrt(1 - math.exp(-dt / 0.2)) * float(np.random.normal())
                self.santa.x += SANTA_ERR * (0.8 * self.err_z + 0.6 * float(np.random.normal())) * max(4.0, self.road.hw(self.santa.yfeet))
            if seen and (SANTA_OUT or SANTA_VK) and getattr(self, 'santa_oracle', None) is None:
                # bench-measured reading errors (12/24): he reads a little further out from the
                # middle than he is, and a little ahead of where he is while moving sideways.
                # Steer from the corrected place; tracking goes on from the raw one (next step).
                x_raw = self.santa.x
                hwb = max(4.0, self.road.hw(self.santa.yfeet))
                ub = self.road.u_at(x_raw, self.santa.yfeet)
                xc = x_raw - SANTA_OUT * hwb * float(np.clip(ub / 0.15, -1.0, 1.0))
                old_x = [p for p in self.sx_hist if 0.06 < t - p[0] < 0.2]
                if SANTA_VK and old_x:
                    tp, xp = old_x[-1]
                    xc -= SANTA_VK * (x_raw - xp) / (t - tp)
                self.santa.x = xc
                if self.santa_raw_x is None or not SANTA_ERR:
                    self.santa_raw_x = x_raw
            self.sx_hist = [p for p in self.sx_hist if t - p[0] < 2.0]
        if not self.santa.ok and self.state != IDLE:
            self._lose(acts, t, '跟丟角色', reset_scene=False)
        if not self.santa.ok:
            # a lost colour model (learnt from the wrong thing, or while the screen flashed red)
            # can keep the real Santa from ever being accepted again: go back to the model that
            # last steered well, and after that to looking for him without one
            self.lost_since = self.lost_since or t
            lost = t - self.lost_since
            if lost > 2.5 and self.santa.ratio is not None and self.santa.ratio is not self.santa.good_ratio:
                self.santa.ratio = self.santa.good_ratio
                self.log('找不到角色太久，改用上次確定的角色顏色')
            elif lost > 6.0 and self.santa.ratio is not None:
                self.santa.ratio = self.santa.good_ratio = None
                self.lost_since = t
                self.log('還是找不到角色，重新學角色的樣子')
            if t - self.bar.flash_t > 0.4:
                if not (self.seg_P is not None and self._nn_acquire(A, Af, t)):
                    self.santa.acquire(A, Af, L, self.road, t)
        else:
            self.lost_since = None

        yc = self.santa.yfeet if self.santa.ok else 0.8 * h
        if self.road.version != self.grid_ver or abs(yc - self.grid_yc) > 1.5:
            self._build_grid(h, w, yc)
        G = 0.25 * (Af[self.gy, self.gx] + Af[self.gy, self.gx1] + Af[self.gy1, self.gx] + Af[self.gy1, self.gx1])
        Lg = G @ LUMA
        Cg = rgb_range(G)
        self.dbg_G = G
        r_head = self.row_of_y(self.santa.ytop) if self.santa.ok else 8
        self._flow(Lg, t, r_head)
        if self.prevL is not None:
            dL = np.abs(Lg - self.prevL)
            np.add(0.92 * self.dema, 0.08 * dL, out=self.dema)
            gv = self.gvalid
            self.act_hist.append((t, float(dL[gv].mean()) if gv.any() else float(dL.mean())))
        self.prevL = Lg
        # the most it changed lately (a capture can hand over the same picture twice)
        self.act_hist = [p for p in self.act_hist if t - p[0] < 0.6]
        act = max((a for _, a in self.act_hist), default=0.0)
        moving = self.rate_ok >= 3 and self.rate > 2.0
        if self.rate_ok >= 6 and self.rate > 2.0:
            # a steady reading (just after a disturbance the reading can lock onto anything)
            self.flow_t = t
            self.act_run = act if self.act_run is None else 0.95 * self.act_run + 0.05 * act
        # a big message, a banner or confetti over the road can hide its scrolling for seconds
        # while the game runs on: the reading then even locks onto the still text and says
        # "stopped". As long as the picture keeps changing about as much as while running, keep
        # driving instead of letting go (a pause or end screen stands still, and a game that no
        # longer answers the mouse is let go of anyway)
        coast = (not moving and COAST_MAX > 0 and self.state != IDLE and self.flow_t is not None
                 and t - self.flow_t < COAST_MAX and self.act_run is not None
                 and act > max(1.0, COAST_FRAC * self.act_run))
        if coast:
            moving = True
            self.coast_t0 = self.coast_t0 or t
        elif self.coast_t0 is not None:
            if t - self.coast_t0 > 2.0:
                self.log(f'路面被擋住 {t - self.coast_t0:.1f} 秒（畫面還在動），照原本的速度繼續開')
            self.coast_t0 = None
        info['act'] = (round(act, 2), None if self.act_run is None else round(self.act_run, 2))
        if moving:
            self.stopped_since = None
            self.moving_since = self.moving_since or t
        else:
            self.moving_since = None
            self.stopped_since = self.stopped_since or t
        info['rate'] = self.rate

        k_rows = self.rate * dt if moving else 0.0
        if OCC_ON:
            self._update_occ(Af, t, moving)
        if self.santa.ok:
            self.wu_hist.append(0.85 * self.santa.w / max(4.0, self.road.hw(self.santa.yfeet)))
            self.wu_hist = self.wu_hist[-90:]
            self.santa_wu = float(np.median(self.wu_hist))
        self.seg_g = None
        if self.seg_P is not None and moving:
            P, sy, sx = self.seg_P
            ph, pw = P.shape[:2]
            yy = np.clip((self.gy * sy).astype(np.intp), 0, ph - 1)
            xx = np.clip((self.gx * sx).astype(np.intp), 0, pw - 1)
            self.seg_g = P[yy, xx].astype(np.float32)
            if SHIELD > 0:
                self._shield_find(t, G)
            if CAN_V > 0:
                self._pickup_find(t, G)
        dets = self._detect(G, Lg, Cg, t, k_rows) if moving and old else []
        santa_span = None
        hwc = 3.0
        if self.santa.ok:
            cc = self.col_of_x(self.santa.x)
            hwc = 0.5 * self.santa.w / max(1.0, self.road.hw(self.santa.yfeet)) / DU * 0.85
            santa_span = (cc - hwc, cc + hwc, max(1.0, r_head))
        if old:
            self._track(dets, t, dt, k_rows, santa_span)
            if moving:
                self._note_passing(t)

        # ------------- state machine
        if self.state == IDLE:
            ready = self.santa.ok and moving and self.moving_since is not None and t - self.moving_since > 0.5
            # first find which part of the window is the game (about 2 s of it running), when the AI
            # starts the game itself. Once the person has started it the player runs on with no one
            # steering: take over at once, and cut the window the next time the AI lets go
            ready = ready and (self.view.decided or t - self.moving_since > 3.5 or self.user_t is not None)
            if ready and self.wait_user:
                if not self.wait_said:
                    self.wait_said = True
                    self.log('看到遊戲在跑：請你在遊戲裡按開始（或動一下滑鼠），然後放開滑鼠，AI 就會接手')
            elif ready and t >= self.cool_until:
                self._press(acts, t)
                if self.calibrated:
                    self._start_play(t, '重新抓到角色，繼續')
                else:
                    self.state = CALIB
                    self.calib = {'t0': t, 'phase': 0, 'log': [],
                                  'D': -np.sign(self.road.u_at(self.santa.x, self.santa.yfeet) or 1.0)
                                  * 0.4 * max(4.0, self.road.hw(self.santa.yfeet)) / min(1.6, max(0.6, self.gain))}
                    self.log('看到遊戲畫面，按住滑鼠開始校正')
        elif self.state == CALIB:
            if self.stopped_since is not None and t - self.stopped_since > 1.0:
                self._release(acts, '畫面停止了')
                self._hold('畫面停止了')
            else:
                self._calibrate(acts, t, seen)
        elif self.state == PLAY:
            if self.stopped_since is not None and t - self.stopped_since > STOP_RELEASE:
                self._release(acts, '畫面停止了')
                self._hold('畫面停止了')
            elif not self._responsive(t):
                self.santa.failed.append((self.santa.x, self.santa.yfeet, t))
                self.santa.ok = False
                self.santa.reset_search()
                if t - self.unresp_last < 8.0:
                    self.calibrated = False       # twice in a row: the calibration may be off
                self.unresp_last = t
                self._release(acts, '角色不聽滑鼠了（可能是結束畫面，或跟錯東西）')
                self._hold('角色不聽滑鼠了')
                self.cool_until = t + 0.6
            else:
                energy = self.bar.level if self.bar.found else None
                if t - self.play_t0 > 3.0 and self.santa.good_ratio is not self.santa.ratio:
                    self.santa.good_ratio = self.santa.ratio
                cc = self.col_of_x(self.santa.x)
                pend = sum(dx for (tc, dx) in self.cmds if tc > t - self.lat)
                c_pred = self.col_of_x(self.santa.x + self.gain * pend)
                if self.hz_pred is not None:
                    plan = self._plan_hz2 if PLAN_V == 2 else self._plan_hz
                    target, danger = plan(t, energy, c_pred, self.hz_pred)
                    self.hz_used += 1
                else:
                    self.hz_missed += 1
                    target, danger = self._plan(t, energy, c_pred, hwc)
                if old:
                    self._learn(t, (cc - hwc, cc + hwc))
                self._refine_gain(t)
                u_t = float(np.clip(COL_U[0] + target * DU, -self.hard[0], self.hard[1]))
                xt = self.road.x_at(u_t, self.santa.yfeet)
                src, u_plan = 'plan', u_t
                if self.imit is not None and IMIT_PREF <= 0:
                    xi = self.imit.target(t, IMIT_HOR)
                    if xi is not None:
                        src = 'imit'
                        xt = float(np.clip(xi, 0.03, 0.97)) * w
                        info['imit'] = round(xi, 3)
                        u_t = float(self.road.u_at(xt, self.santa.yfeet))
                x_pred = self.santa.x + self.gain * pend
                if self.safety is not None and getattr(self, 'hz_t', None) == t:
                    u_t = self.safety.check(src, u_t, float(self.road.u_at(x_pred, self.santa.yfeet)), self.hz_grid, self.path_st, self.hard,
                                            HZ2_VLAT, STEER_TAU, min(STEER_VMAX, max(HZ2_VLAT, 1.0)), COL_U, {'plan': u_plan} if src != 'plan' else {})
                    xt = self.road.x_at(u_t, self.santa.yfeet)
                    info['safe'] = self.safety.log
                vmax = STEER_VMAX * max(4.0, self.road.hw(self.santa.yfeet))     # px per second
                kf = 1.0 - math.exp(-dt / STEER_TAU) if STEER_TAU > 0 else 0.85
                step = (xt - x_pred) / self.gain * kf
                pv = getattr(self, 'path_prev_hz', None)
                if STEER_FF > 0 and src == 'plan' and pv is not None and pv[0] == t and (self.safety is None or u_t == u_plan):
                    pth = np.array(pv[2], np.float64)
                    c1, c2 = np.interp([getattr(self, 'dt_avg', dt), 0.1], pv[1], pth)
                    wf = STEER_FF * float(np.clip((abs(c2 - pth[0]) * DU / 0.1 / HZ2_VLAT - 0.25) / 0.35, 0.0, 1.0))
                    u1 = float(np.clip(COL_U[0] + c1 * DU, -self.hard[0], self.hard[1]))
                    step = (1.0 - wf) * step + wf * (self.road.x_at(u1, self.santa.yfeet) - x_pred) / self.gain
                dx = float(np.clip(step, -vmax * dt / self.gain, vmax * dt / self.gain))
                self._move(acts, t, dx)
                # how far out can he go: seen further out = at least that far; pushed outwards
                # near the side without moving = that is the limit
                u_now = self.road.u_at(self.santa.x, self.santa.yfeet)
                if seen:
                    k = 1 if u_now > 0 else 0
                    au_ = abs(u_now)
                    self.seen_u[k] = max(self.seen_u[k], au_)
                    if self.soft[k] < au_ < self.hard[k]:
                        self.soft[k] = au_
                    blk = self._blocked(t, u_now)
                    if blk is not None:
                        newh = max(blk + 0.01, self.seen_u[k] - 0.02, 0.4)
                        if newh < self.hard[k] - 0.01:
                            if newh < self.hard[k] - 0.04:
                                self.log(f'學到角色往{"左" if k == 0 else "右"}最遠到 u {newh:.2f}')
                            self.hard[k] = newh
                            self.soft[k] = min(self.soft[k], newh)
                # a limit that is never met again slowly fades, so one wrong reading does not
                # fence him in for the rest of the run (a real one is found again at once)
                for k_ in (0, 1):
                    self.hard[k_] = min(HARD0, self.hard[k_] + 0.003 * dt)
                info['danger'] = danger
                tl = []
                for tr in self.tracks:
                    e = tr.extents(t)
                    tl.append((tr.id, tr.ref + e[0], tr.ref + e[1], float(COL_U[0] + (e[2] - 0.5) * DU),
                               float(COL_U[0] + (e[3] + 0.5) * DU), tr.pbad, tr.conf, tr.kind))
                self.trace.append((t, float(u_now), float(u_t), self.rate, tl,
                                   [float(COL_U[0] + c * DU) for r, c in (self.path or [])[:30]],
                                   getattr(self, 'hz_grid', None) if self.hz_pred is not None else None, self.lat))
                self.trace = self.trace[-90:]
        info['state'] = self.state
        info['tracks'] = sum(1 for tr in self.tracks if tr.conf)
        return acts, info

    def _hold(self, why):
        """Real play: after letting go because the game may have ended or paused, do not press
        again on its own (see safe); the person starts the next game, then the AI takes over."""
        if self.safe and not self.wait_user:
            self.wait_user = True
            self.wait_said = True
            self.log(f'遊戲可能結束或暫停了（{why}），AI 先不碰畫面。'
                     f'遊戲還在跑的話，動一下滑鼠再放著，AI 就會接手')

    def hand_over(self, t):
        """The person has taken the mouse: drop the press and what was on the road (whoever
        moves the mouse now owns the button), keep the calibration and what was learned. Until
        resume() the AI only looks (so it can take over at once), it does not press."""
        self.wait_user = True
        self.wait_said = True
        self.user_t = t
        self.pressed = False
        self.state = IDLE
        self.calib = None
        self.cmds = []
        self.cool_until = t + 0.5
        self.scene_reset()

    def resume(self, t):
        """The person has left the mouse alone: the AI may take over (and starts as soon as it
        sees the game running)."""
        self.wait_user = False
        self.wait_said = False

    def _lose(self, acts, t, why, reset_scene=True):
        if self.state == IDLE:
            return
        if self.lost_since is None:
            self.lost_since = t
        if t - self.lost_since > 0.15 or why != '找不到道路':
            self._release(acts, why)
            # real play: the game may have ended under a screen that still moves (a result screen
            # over the running road), so the person says when to go on (see _hold)
            low = self.bar.found and self.bar.level is not None and self.bar.level < 0.12
            self._hold(why + ('，電量也快沒了' if low else ''))
            self.lost_since = None
            self.cool_until = t + 0.5
            if reset_scene:
                self.scene_reset()

    # ---------------------------------------------------------------- debug picture data
    def debug(self):
        """Geometry for an overlay, in analysis pixels times the scale (frame pixels)."""
        if not self.road.valid or self.size is None:
            return {}
        f = self.size[2]
        h = self.size[0]
        rd = self.road
        out = {'scale': f, 'state': self.state, 'rate': round(self.rate, 1),
               'energy': None if self.bar.level is None else round(self.bar.level, 3),
               'gain': round(self.gain, 2), 'lat': round(self.lat, 3), 'mem': len(self.mem.L),
               'reach': [round(v, 2) for v in self.soft + self.hard]}
        ys = [max(0.0, rd.yh), h - 1.0]
        out['edges'] = [[[rd.xl(y) * f, y * f] for y in ys], [[rd.xr(y) * f, y * f] for y in ys]]
        if self.santa.ok:
            s = self.santa
            out['santa'] = [(s.x - s.w / 2) * f, s.ytop * f, (s.x + s.w / 2) * f, s.yfeet * f]
        if self.bar.found:
            out['bar'] = [self.bar.x0 * f, self.bar.y0 * f, (self.bar.x0 + self.bar.lmax) * f, self.bar.y1 * f]
        boxes = []
        if self.santa.ok:
            for tr in self.tracks:
                if not tr.conf:
                    continue
                dmin, dmax, cmin, cmax = tr.extents(self.t_prev)
                r0, r1 = tr.ref + dmin, tr.ref + dmax
                if r1 < -self.rb or r0 > RA:
                    continue
                pts = []
                for r, c in ((r0, cmin), (r0, cmax + 1), (r1, cmax + 1), (r1, cmin)):
                    y = self.y_of_row(max(-self.rb, min(RA, r)))
                    pts.append([rd.x_at(COL_U[0] + (c - 0.5) * DU, y) * f, y * f])
                kind = 'line' if tr.kind == 'line' else ('bad' if tr.pbad >= 0.5 else ('good' if tr.pbad < 0.35 else 'maybe'))
                boxes.append({'p': pts, 'k': kind, 'pb': round(tr.pbad, 2)})
            if self.path and self.state == PLAY:
                out['path'] = [[rd.x_at(COL_U[0] + c * DU, self.y_of_row(r)) * f, self.y_of_row(r) * f]
                               for r, c in self.path if r < RA]
        out['boxes'] = boxes
        if self.mouse is not None and self.pressed:
            out['mouse'] = [self.mouse[0] * f, self.mouse[1] * f]
        ox, oy = self.view.off()
        if ox or oy:
            # everything above is in the game's part of the window: move it to whole-window pixels
            dx, dy = ox * f, oy * f
            out['edges'] = [[[x + dx, y + dy] for x, y in ln] for ln in out['edges']]
            for k in ('santa', 'bar'):
                if k in out:
                    a, b, c, d = out[k]
                    out[k] = [a + dx, b + dy, c + dx, d + dy]
            for k in ('path',):
                if k in out:
                    out[k] = [[x + dx, y + dy] for x, y in out[k]]
            if 'mouse' in out:
                out['mouse'] = [out['mouse'][0] + dx, out['mouse'][1] + dy]
            for b in boxes:
                b['p'] = [[x + dx, y + dy] for x, y in b['p']]
        if self.view.box is not None:
            y0, y1, x0, x1 = self.view.box
            out['view'] = [x0 * f, y0 * f, x1 * f, y1 * f]
        return out

    def snapshot(self, info=None):
        """What the AI made of the last picture, for a recording (bot/recorder.py): the overlay
        geometry of debug() in frame pixels, plus where it thought Santa was and wanted him to
        go, the hazard map it planned on, and the reading of the battery bar."""
        out = self.debug()
        out['state'] = self.state
        if self.size is not None:
            out['scale'] = self.size[2]
        info = info or {}
        for k in ('danger', 'act'):
            if info.get(k) is not None:
                out[k] = info[k]
        out['energy'] = None if self.bar.level is None else round(float(self.bar.level), 3)
        out['flash'] = round(float(self.bar.flash_t), 3)
        out['coast'] = self.coast_t0 is not None
        out['rate_ok'] = int(self.rate_ok)
        out['hard'] = [round(float(v), 3) for v in self.hard]
        tr = self.trace[-1] if self.trace else None
        if tr is not None and self.state == PLAY and tr[0] == self.t_prev:
            # (t, u now, target u, rate, tracks, path in u, hazard map, delay)
            out['u'] = round(tr[1], 3)
            out['tu'] = round(tr[2], 3)
            out['pu'] = [round(v, 3) for v in tr[5][:24]]
            if PLAN_V == 2 and getattr(self, 'path_st', None) is not None:
                out['pst'] = [round(float(s), 3) for s in self.path_st[:len(out['pu'])]]
            g = tr[6]
            if g is not None:
                q = np.clip(np.asarray(g, np.float32) * 255.0, 0, 255).astype(np.uint8)
                out['hz'] = [list(q.shape), base64.b64encode(q.tobytes()).decode('ascii')]
        return out
