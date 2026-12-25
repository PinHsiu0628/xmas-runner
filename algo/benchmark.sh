#!/bin/bash
# The final numbers, on roads (seeds 9001, 9002) that were never used for tuning.  About 5 minutes.
cd "$(dirname "$0")"; P=.venv/bin/python
echo "== simulator, App-measured road pieces"
nice $P sweep.py 60 9001 15000 "normal:" "noise-x1.5:noise=1.5"
nice $P sweep.py 60 9001 15000 "20ms-later:late=.02" "20-pictures/s:fps=20"
echo "== simulator, invented road pieces"
ROAD=course_synth51.json nice $P sweep.py 60 9002 15000 "normal:"
echo "== real App pictures, virtual Santa: recordings used while building it"
$P tools/replay.py | grep "km "
echo "== real App pictures, virtual Santa: the 14.7 km recording, not used while building it"
$P tools/replay.py --held | grep "km "
