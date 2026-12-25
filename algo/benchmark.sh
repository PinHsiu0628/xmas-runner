#!/bin/bash
# The final numbers, on roads (seeds 9101, 9102, 9103) that were never used for tuning.  About 5 minutes.
cd "$(dirname "$0")"; P=.venv/bin/python
echo "== simulator, App-measured road pieces"
nice $P sweep.py 40 9101 15000 "normal:"
nice $P sweep.py 40 9101 15000 "noise-x1.5:noise=1.5"
nice $P sweep.py 40 9101 15000 "20ms-later:late=.02"
nice $P sweep.py 40 9101 15000 "20-pictures/s:fps=20"
echo "== simulator, invented road pieces"
ROAD=course_synth51.json nice $P sweep.py 40 9102 15000 "normal:"
echo "== burners only, as close together as the App ever puts them"
nice $P stress.py 24 9103
echo "== real App pictures, virtual Santa: Mirroring recordings and our own first game"
$P tools/replay.py | grep "km "
echo "== real App pictures, virtual Santa: the 14.7 km phone recording"
$P tools/replay.py --held | grep "km "
