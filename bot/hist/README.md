# The versions that really played in the App
| tag | games | brain.py | seg | hazard | steering | how sure |
|---|---|---|---|---|---|---|
| h0213 | 20261222-021237, 021323 | backup of 12/22 03:42 (first change after the games) | seg_v2 | hazard-v3 | planner | brain and nets by file times |
| h0508 | 050824 | backup of 05:44 (36 min after the game) | seg_v2 | hazard-v4 | planner | brain approximate |
| h2243 | 224349 (and 223801, 223833 with an older set-up search) | backup of 22:52 = commit 353a4e5 + _find_setup | seg.pt (5762e01b) | hazard_g1f1 (5195c195) | planner | good |
| h0036 | 003605 | backup of 12/23 02:22 | seg.pt | hazard_g1f1 | imitation, imit_full.pt | good (weights by file time) |
| h0123 | 012326 | same | seg.pt | hazard_g1f1 | imitation, imit2_full.pt | good |

`baseline-20261224` (called the "official old version" in earlier reports) is from 12/23 22:08 and **never played in the App**.
Use: XR_BRAIN_DIR=hist/h2243 XR_HAZ_PT=hazard/hazard_g1f1.pt (and XR_SEG_PT, XR_IMIT, XR_IMIT_PT).

`final` = first candidate of 12/24 (brain 92caf904). `final2` = second candidate (brain 0519d154, played with `XR_STEER_FF=1`); neither has played in the App.
