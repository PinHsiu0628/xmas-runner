#!/bin/bash
# The final numbers, on roads (seeds 9201, 9202, 9203) that were never used for tuning.  About 6 minutes.
# The delay is learned while playing (lag.py), here as in the real game; "fixed" switches that off for comparison.
cd "$(dirname "$0")"; P=.venv/bin/python
echo "== simulator, App-measured road pieces"
nice $P sweep.py 30 9201 15000 "normal:" "noise-x1.5:noise=1.5"
echo "== the same, delay not what the program starts with"
nice $P sweep.py 30 9201 15000 "20ms-later:late=.02" "20ms-later-fixed:late=.02,adapt=0,probe=0"
nice $P sweep.py 30 9201 15000 "50ms-later:late=.05" "jumps-every-25s:lags=jumps" "jitter:lags=jitter"
echo "== simulator, invented road pieces"
ROAD=course_synth51.json nice $P sweep.py 30 9202 15000 "normal:"
echo "== burners only, as close together as the App ever puts them"
nice $P stress.py 24 9203
echo "== real App pictures, virtual Santa: Mirroring recordings and our own first game"
$P tools/replay.py | grep "km "
echo "== real App pictures, virtual Santa: the 14.7 km phone recording"
$P tools/replay.py --held | grep "km "
