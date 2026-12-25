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
