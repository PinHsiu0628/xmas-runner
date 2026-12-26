# Seeds for the final acceptance, fixed 2026-12-24 before any of them was played
- Mortal, whole games (battery 90, -36 a hit, no revival, CAP 10,630 units after the run-up = 9.4 km; add 890 m for the App's reading): `--seed0 41000`, 40 games, `&vary=1`
- Immortal, hits per km: `--seed0 42000`, 60 games of 0.92 km, `&vary=1`
Seeds 1-4, 500-539, 700-759 and 900-943 were used while developing and do not count.
The pieces of road are the same App pieces as in development (there are only 182); what is new is their order, mirroring, squeezing and shifting.

Frozen before the final (12/24, commit below): settings of `app_new.env`, brain.py and bench as committed then. Runs: f0_off/f1_best (immortal), fm0_off/fm1_best (mortal).
92caf9044c5611389d62f336e2aaec8f	9a1284f1be06b28a0715e2ee8980f31f	1a93e31d3b9828b0c7bc494a8f057d40	c338c7f8f40faa82aa18e96d4ed96d01	391d1ac7247cbcd88bebbb9e2ad3985b


## Second set, fixed 2026-12-25 after the first final and before any of it was played
Question: does the safety filter (or the imitation network as a mere preference) add anything to the frozen candidate?
- Immortal, hits per km: `--seed0 43000`, 60 games of 0.92 km, `&vary=1`. Runs: h0_best (candidate), h1_safe (+ `XR_SAFE=1`), h2_pref (+ `XR_IMIT_PREF=30`, imit2_full.pt).
- Rule: h1_safe is adopted only if the paired 95% interval of its hits/km ratio to h0_best lies below 1 and it is no worse on the App recordings. Otherwise it stays off.
- h2_pref is NOT adopted whatever it scores: the network learned from recording 154509, from which the bench's pieces were measured, so it has seen the answers.

## Third set, fixed 2026-12-24 15:45 (Mac time), before any of it was played: true pairs, the App's own beginning and battery
All courses are written down beforehand (`realdata/manifests/*/index.json` holds their hashes); accept.py refuses other courses and cmp.py leaves out any pair that did not meet the same road.
- **real46**: `--open`, seed0 46000, 60 games, mortal: dash, shield, the App's first pieces, battery 1.9/s. Runs: r_off (baseline-20261224), r_best (frozen candidate 1f6121c settings), r_safe (+ XR_SAFE=1), and the versions that really played (hist/): r_h0213, r_h0508, r_h2243, r_h0036, r_h0123.
- **imm47**: no opening, seed0 47000, 60 games of 0.92 km, immortal, hits per km: i_off, i_best, i_safe.
- Rule for the safety filter, unchanged: on only if the paired 95% interval of hits/km to the candidate lies below 1 (on imm47) and it is no worse on the App recordings.
- Reproducing the App: the versions that played there should end by 1,057 m about as often as they did (6 of 6; 95% interval of a true share: 54-100%). Reported as it comes out; nothing on the road is tuned to make it so.
- Development from here on uses real45 / dev44 only.

## New steering (XR_STEER_FF), 12/24 evening: development only
Same 80 courses (dev53). 33 ms a picture: 74 -> 11 hits, x0.15 (0.07-0.24). 50 ms: 25 -> 13, x0.52 (0.28-0.80). Table: ff_dev.txt.
The old candidate was three times worse at 33 ms than at 50 ms: every earlier bench number was taken at 50 ms, the App's pictures came every 36-50 ms.
More development results, 33 ms, dev53: XR_HZ2_VLAT=10 16 hits, XR_SHIELD_SURE 18 hits, against 11: neither is taken.
Whole games, real45 with the opening, 40 ms, 40 same roads: old candidate median 2,548 m, new 4,834 m; hits/km x0.26 (0.18-0.36). Both have one game dead at 1,037 m.

## Second candidate, fixed 2026-12-25 before it played any of the courses below
Candidate 2 = hist/final2 (brain 0519d154), app_new.env + `XR_STEER_FF=1`. real46, imm47, new51, newi52 have not been played by either candidate.
- At the App's picture rate: imm47 at 33 ms (i2_ff33, i2_old33) and real46 with the opening at 40 ms (r2_ff40, r2_old40). At 50 ms: imm47 (i2_ff50 against i_best).
- Rule: candidate 2 replaces candidate 1 only if on imm47 at 33 ms the paired 95% interval of hits/km lies below 1, the target of -30% is met (ratio <= 0.70), at 50 ms its ratio is not above 1, and its median distance on real46 is not shorter.
- The safety filter with it: i2_ffsafe at 33 ms; the published rule (interval below 1, no worse on App recordings) is unchanged. i_safe/i_best at 50 ms are still played as published.
- XR_SHIELD_IN (f5_in, dev53) is only a later addition: it would need its own acceptance on new seeds.
- Roads never seen in development (new51, newi52) and the stress settings are reported, not used to choose. Stress runs and the true-map runs now use candidate 2.
Results after this was written (dev53): XR_SHIELD_IN=0.06 at 33 ms 10 hits against 11, x0.91 (0.44-1.78): no evidence of gain, not taken. Candidate 2 at 25 ms a picture: 15 hits, x1.36 (0.75-2.80) of its 33 ms: no clear loss at faster pictures.
Opening only (40 courses of real45, to 1,090 m, Mac): h2243 hit by 939 m in 40% of games, with the App's road fault put in 42%; candidate 2 with that fault 0%, with XR_FLOW_FIX + XR_ROAD_FIX 0%. The road fault does not explain the App deaths.
XR_FLOW_FIX and XR_ROAD_FIX are not part of candidate 2; they need a comparison of their own (v_c3 against v_c2, then whole games).

## The opening's timing, and which App deaths the bench repeats (2026-12-25)

- **Correction.** I wrote before that the App's early deaths are "not reproduced". Judged version by version (`v_*`, real45, 40 games, old opening)
  that was too strong: dead by 1,057 m: h0036 100%, h0123 100%, h0213 52%, h0508 10%, h2243 5%. (App: 1, 1, 2, 1, 1 games, all dead.)
- **Found in the recordings:** the App's counter runs 11-13 m ahead of the road map's metres (first wall mapped at 890, touched at 902; spikes 908 -> 919;
  `realdata/hudoffset.py`; `deaths.OFF` already had 12 for the replay tools). The shield ends when the *counter* says 890-891. The bench
  ended it at 889 m of the *map*, so its shield still covered the first wall. New switch `accept.py --hudoff 12` (course.js `&hudoff`), off by
  default: everything measured before, and the running acceptance, keeps the old opening.
- **What it changes (Mac, real45, 40 games):** hits now lie at 903 and 918-921 m, as in the App. But h2243 did **not** die more:
  hit by 939 m 30%, dead by 1,057 m 0% (before 42%, 5%). So this error was real but is **not** why the App is harder. Candidate 2: 0% and 0%.
- **How the versions died at 919 m** (pictures): 3 of 5 stood right of the spikes, safe, and left for the next wall's gap before the spikes had passed. The bench shows the same clip, less often.
- On the App's own pictures the present danger map (candidate 2 + both fixes) covers an obstacle from 0.06-0.09 s before to 0.19-0.25 s after it reaches his feet
  (32 obstacles, 0-3% of pictures without it; `realdata/mapclock.py`). Open loop only: no proof of survival.
- **Counting:** `hits` counts moments, not obstacles: two obstacles in the same picture (-72) count once. Batteries, distances and deaths are right. Same for all versions.

### Results with the corrected opening (`w_*`, 3090, real45, 40 games, --hudoff 12)
Dead by 1,057 m / hit by 939 m: h0036 100/100%, h0123 100/100%, h0213 48/95%, h0508 5/22%, h2243 2/28%, candidates 1, 2 and 2+fixes 0/0%.
If the bench were right, the chance that all six App games died early would be about 0.0002: the bench is still too kind to h0508 and h2243. Picture intervals are not the reason
(App 36-50 ms, bench 40). Santa's width is not shown to be the reason either (`realdata/bodywidth.py`: passes 0.02-0.10 u from an edge without a hit in the App; error of measurement about 0.1).

### Acceptance, first part: imm47, 33 ms, 60 same roads
Candidate 1 (`i2_old33`) 51 hits, 0.92/km; candidate 2 (`i2_ff33`) 24 hits, 0.43/km: x0.47 (95% 0.25-0.76). Passes the rule written before (interval below 1, at most 0.70). 50 ms and real46 still to come.

### Stress of the opening (Mac, real45, 40 games, --hudoff 12; hit by 939 m / dead by 1,057 m)
| | h2243 | h0508 | candidate 2 | candidate 2 + both fixes |
|---|---|---|---|---|
| normal | 28 / 2% | 22 / 5% | 0 / 0% | 0 / 0% |
| Santa 50% wider (`ph_*`) | 68 / 5% | 50 / 10% | 2 / 0% | 0 / 0% |
| 90 ms answer (`lg_*`) | 65 / 8% | 70 / 10% | 0 / 0% | 0 / 0% |
| wider + 165 ms answer + 20 pictures/s + road misread (`hd_*`) | 15 / 0% | 8 / 5% | 5 / 0% | 0 / 0% |

The old versions do better with a slower answer: they leave a safe place too early, and the delay hides it.
Is the bench's answer slower than the App's, which would hide the old versions' fault? No: measured the same way on both
(`realdata/lagfit.py`), App 0.135 s (0.120-0.140), bench 0.120 s. So delay does not explain the App's early deaths either.
Ruled out so far as the single cause: picture interval, delay, road misread, the shield's timing; not shown: Santa's width. Still unexplained: h0508 and h2243 die in 2-10% of bench games and in 1 of 1 App games each.

### Why r2_* (real46) has hudoff 0, and the last acceptance (written 2026-12-25 before any of it was played)
- r2_* was fixed before the 12 m error of the opening shield was found; it keeps its settings and its rule. For the final version it does not count as the proof of the opening.
- Not hurt at all, candidate 2 still loses 24 battery a km (lasts about 4,535 m); hits take 9 a km. Both are to be improved. How empty-battery deaths split (r2_ff40): never hurt 9, hurt once 26, more 4; dead by a hit 20; cap 1.
- **Choosing** (development roads real45, 40 games, --hudoff 12, 40 ms, `x_*`, cap 2,990 m): battery value off / 140 / 300 / 600, fixed or by what is left (XR_CAN_DYN, `realdata/value.py`). Taken: the largest net battery per km,
  if its hurts per km are not above x1.25 of the version without, and P10 of the metres is not shorter. Nothing better: stay with off.
- **Final** on roads nobody has played: `real54` (seed0 54000, 60 games, mortal, --open --hudoff 12, real drain): the chosen version and candidate 2, at 40 ms with 125 ms answer and at 50 ms with 135 ms.
  The chosen one replaces candidate 2 if at 40 ms the paired 95% interval of its metres lies above x1, its P10 is not shorter, dead by 1,057 m is not more often by more than 1 game of 60, and at 50 ms its metres are not below candidate 2's.
  Pieces 921/974/997 (`q3_*`): not more hits than candidate 2 beyond 2 of 60 games in any.
- The opening stress tests (`ph_*`, `hd_*`, `lg_*`) used the same rules (battery 90, -36, 1.9 a second, hudoff 12), and change only what their name says (width, answer time, pictures a second, misread road).

## 12/25 evening: what limits him, and roads as dense as the App's
- `realdata/missed.py`: of 15.7-16.7 batteries a km he leaves about 3, nearly all at the road's sides, and only 0.6-0.8 of them could be had at ease. A higher battery worth (300) took no more. Batteries are not where most is to be won.
- `realdata/density.py`: the made roads hold 17.1-17.5 batteries a km, the App's about 19.3-20.2 (21.0 / 21.9 counted on the maps, less the 1.6-1.8 shields counted there as batteries). Half of the gap: pieces are stretched x0.92-1.2, on average 6% longer, obstacles too.
  **real55** (seed0 55000, 60 games, `--sq 0.9_1.1`: 18.6 a km, obstacles denser by as much) is reported beside real54. The written acceptance rule stays with real54.
- `realdata/doublewall.py`: about half of all hits after the opening are one place: a long wall, open at one side, and 4-5.5 units (0.2 s) later a row open in the middle. Met there he is hit 28% of the time (21 of 71 in r2_ff40), elsewhere rarely. Either he stands far out and turns back late, or he cuts the first wall's end.
- **dw56** (development roads: only the 14 pieces with such a pair, immortal, 20 games): `dw_base` = candidate 3; one change each: `XR_HZ2_ACC` 2 / 6, `XR_HZ2_VLAT=4`, `XR_HZ2_MR=3`, `XR_HZ2_DT1=0.0333`.
  Rule, written before any result: a change goes on to the ordinary roads (real45, then real54) only if the paired 95% interval of its hits lies below x1 of `dw_base`. The best one only; on real45 its hits a km must not be above candidate 3's.
- Added before any `dw_` result: `dw_geo` (`XR_GEO_FINE=1`: the near guard at the planner's own moments, and its time counts for what it sees; before, the 0.1 s map blurred the 0.13 s between the rows away), `dw_geo8` (the same, a passed row touches for 0.08 s instead of 0.12), `dw_post8` (0.08 alone). Same rule. All `dw_` runs use the same brain.py (new settings off unless named).
- **r2 finished** (real46, 60 mortal games, 40 ms, real drain, hudoff 0): candidate 2 against candidate 1: median 4,760 against 2,211 m, P10 2,663 / 1,383, P90 7,340 / 4,003, metres x2.35 (1.96-2.87), hurts a km x0.27 (0.20-0.35). Candidate 2 meets its rule "real46 median not shorter"; the 50 ms part (`i2_ff50`) is still to come.
- Small look on the Mac (6 of the 20 dw56 games, not the test): `mdw_base` 11 hits, `mdw_geo` 4.
- `dw_base` (candidate 3, 20 games): 40 hits; tight pairs met 202, hit 34 (17%): cut too early 5, turned back too late 29. Mac looks on part of the same roads: `XR_GEO_FINE` 12 games 12 hits, pairs hit 8%, all late; with POST 0.08 14 hits (4 early, 5 late): no gain. With MR 3 the same as without.
  He still stands at 0.80 of the half width where 0.56 would do: the map is about 0.1 wide of the wall's end, and nearness costs (SOFT_R 12 columns = 0.25) push further. Added: `dw_soft` = GEO_FINE + `XR_HZ_SOFT_R=5 XR_HZ2_MR=4`. Same rule.
- **`dw_geo` passes**: 20 games, 20 hits against 40, paired x0.50 (0.35-0.67); tight pairs hit 15 of 202 against 34. Standing nearer (`mdw_geo_soft`) gave the same as without, on 12 games: not taken.
- **Candidate 4** = candidate 3 + `XR_GEO_FINE=1`, frozen in hist/final3 (brain 7b300698). It is "the chosen version" of the final rule above, if on real45 (`y_c4` against `y_c3`, 40 games, hudoff 12) its hits a km are not above candidate 3's.
  Then `q3_*` c4 against c2, `f_c4_40`, `f_c2_40`, `f_c4_50`, `f_c2_50` on real54, and `f5_c4_40` on real55 (App density, beside it).
- Decided before those: the battery value stays **off**. `m_can300` took no more batteries, and what he leaves could mostly not be had. The remaining battery runs (`x_*`) moved behind the acceptance; they can only change a later version. The report-only runs too.
- **Corrected**: `dw_soft` on the full 20 games had 14 hits (x0.35, 0.16-0.56 of `dw_base`), fewer than `dw_geo`'s 20; the Mac's 12 games had not shown it. "Best one only" would be this one = **candidate 5** (candidate 4 + `XR_HZ_SOFT_R=5 XR_HZ2_MR=4`). It passes nearer to things, which costs where the map is less exact, as in the App, so:
  written before `y_c4`, `y_c5` are in: candidate 5 is taken instead of 4 only if on real45 its hits a km are not above candidate 4's **and** its metres not below. The final acceptance then runs with the one taken (`f_c4_*` jobs renamed if it is 5).
- **Doubt about candidate 4 and 5** (App pictures, `realdata/apphz.py`, `hzcurve.py`, 6 AI games near the opening): the share of real touches 0.05-0.3 s ahead that the map calls danger falls from 72-88% to 55-69%, with no fewer false alarms. The bench did not show this. Mode 2 (`XR_GEO_FINE=2`: finer moments, but the network's danger is never replaced) keeps the 72-87%.
  So `dw_geo2` and `dw_geo2s` (with SOFT_R 5, MR 4) are added. Rule: a version that finds less of the real danger on App pictures than candidate 3 (more than 3 points, mean of the 6 games, 0.05-0.3 s) is not taken, whatever the bench says.
- The human's long App game (252 s, 1,281 lone obstacles) says the same: mean danger at the touch 78 (candidate 3), 66 (mode 1), 78 (mode 2). **Candidates 4 and 5 are out** by the rule above, in spite of x0.50 and x0.35 on the bench.
- `dw_acc2`: 50 hits, x1.25: no.
- New, not leaning on the guard's timing: `XR_HZ_TRAIL=0.05`: a place stops being danger 0.05 s earlier than the map says once the obstacle is past; what comes closer is untouched. App pictures: near danger found 76.7 against 79.3% (within the 3 points), false alarms down by a quarter; 0.1 s fails there. Tests on dw56: `dw_tr`; `dw_trs` (with SOFT_R 5, MR 4); `dw_s` (SOFT_R 5, MR 4 alone). Rule as before (interval below x1, best one, then real45), and the App gate.
- Results on dw56 (20 games, `dw_base` 40 hits): **`dw_geo2` 24, x0.60 (0.37-0.84): passes, and passes the App gate** (near danger found as candidate 3). `dw_tr` 55, x1.38; `dw_trs` 45, x1.12; `dw_s` 51, x1.27: no.
- **Candidate 6** = candidate 3 + `XR_GEO_FINE=2`, frozen in hist/final4 (brain 06b7afe5). "The chosen version" of the final rule, if on real45 (`y_c6` against `y_c3`) its hits a km are not above candidate 3's. Then `q3_*_c6`, `f_c6_40`, `f_c6_50` against candidate 2, `f5_c6_40` beside.
- Candidate 6 through the real start (fakephone, Mac, 12/25 08:49): expect.json matched, 27.5 and 30.8 pictures a second while driving (candidate 2: 32.4 and 30.6), deciding 26-27 ms. Settings equal to the acceptance jobs'.
- **`y_c6` passes** (real45, 40 games, hudoff 12, same roads): 10 hits against candidate 3's 20, paired hits a km x0.48 (0.21-0.92); by `budget.py` hurts x0.43 (0.18-0.85), metres x1.05 (1.01-1.11; the roads end near 3,000 m, so metres say little here), net battery -20.1 against -25.1 a km. Candidate 6 is the chosen version of the final rule.
- **`q3_*` pass** (60 games each, hits candidate 6 / candidate 2): 921 0 / 0, 974 1 / 3, 997 0 / 0. Both are nearly perfect there, so these say "not worse", not "better", and the bench is known to be kinder than the App around the opening.
- Where `y_*` hits lie (`doublewall.py pc/y_c3:real45 pc/y_c6:real45`): at pairs of rows 7 of 125 (candidate 3) and 8 of 132 (candidate 6); elsewhere 13 and 2. So on ordinary roads the whole gain came from **elsewhere**; the double wall, for which mode 2 was made and which gave x0.60 on dw56, is **not** shown to be better here (few cases). 8 of candidate 6's 10 hits are there: it stays the main cause of hits.
- **Final, 40 ms / 125 ms (real54, 60 mortal games, same roads, hudoff 12): candidate 6 meets all three conditions.** `f_c6_40` against `f_c2_40`: metres x1.17 paired (1.03-1.35), farther on 36 roads, shorter on 18; P10 2,432 against 2,346 m; dead by 1,057 m 0 and 0.
  | | candidate 2 | candidate 6 |
  |---|---|---|
  | P10 / P50 / P90 m | 2,346 / 4,244 / 7,881 | 2,432 / 4,891 / 10,091 |
  | past 3,000 / 5,000 / 10,000 m | 73 / 42 / 2% | 83 / 48 / 12% |
  | natural drain, refill, lost when full, hit loss, net a km | 75.6, 60.7, 1.8, 8.2, -23.1 | 75.6, 61.4, 1.9, 5.0, -19.2 |
  | hurts a km | 0.26 | 0.17 (paired x0.66, 0.44-0.93) |
  | games never hurt, empty after | 14, 5,248 m | 27, 6,747 m |
  | end: hit / empty / end of road | 37 / 63 / 0% | 35 / 53 / 12% |
  The bad tenth is hardly better (P10 x1.04). 7 games reached the road's end, so candidate 6's P90 and mean are cut short.
  Pairs of rows 26 hits of 475 against 32 of 392, elsewhere 15 against 27. The core case (5 units later, 1.5 to move) is 14 of 65 against 12 of 49: 22% against 24%, **not solved**.
  Still open: 50 ms (`f_c6_50`, `f_c2_50`). The start file stays with candidate 2 until then.
- **Final, 50 ms / 135 ms: met.** `f_c6_50` against `f_c2_50` (60 roads): metres x1.38 paired (1.19-1.61), P10/50/90 2,288 / 5,877 / 9,777 against 1,589 / 3,941 / 7,894, hurts x0.53 (0.37-0.74), dead by 1,057 m 0 against 1. **Candidate 6 replaces candidate 2** in `app_final.env` (candidate 2 kept in `app_final_c2.env`). Every game: `final_c6.json`.
- real55 beside (`f5_c6_40`): 2,710 / 4,745 / 10,078 m, 0.28 hurts a km. No other version was played there.
- `i2_ff50`: 0.45 hits a km. What it was to be compared with (`i_best`) had never been played; candidate 1 at 50 ms is played now as `i2_old50`. It cannot change the choice of candidate 6.
- The start on a busy Mac (another project's programs, load 50-98): 6-21 pictures a second, candidate 2 as well. `busy.py` now stops the start when less than 50% of the processor is free; the 50% is a guess, tried only on a busy Mac.
- `i2_old50` (candidate 1, 50 ms, imm47, same 60 roads): 30 hits, 0.54 a km; candidate 2 (`i2_ff50`) 25, 0.45: x0.83 (0.27-1.76). The rule asked for "not above x1": met, so candidate 2 has now met all of its rule. The interval is wide: at 50 ms on these roads it is not shown to be better. The choice of candidate 6 is untouched.
