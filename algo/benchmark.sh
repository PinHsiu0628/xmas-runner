#!/bin/bash
# The final numbers, on roads (seeds 9601, 9602, 9603) that were never used for tuning.  About 8 minutes.
# As in both long recordings of the App, hardly a battery stands on the road beyond 14,000 m ("dry"), so about 15,000 m is the end of what one battery allows.
# The delay is learned while playing (lag.py), here as in the real game.  "up" = the game's Initial Speed upgrade, assuming it makes him faster all game long and nothing else changes.
export ROAD=exact-course.json; cd "$(dirname "$0")"; P=.venv/bin/python; D="dry=14000"
echo "== simulator, App-measured road pieces"
nice $P sweep.py 30 9601 18000 "normal:$D" "noise-x1.5:$D,noise=1.5" "20ms-later:$D,late=.02"
nice $P sweep.py 30 9601 18000 "jumps-every-25s:$D,lags=jumps" "jitter:$D,lags=jitter"
echo "== the same with the speed upgrade"
nice $P sweep.py 30 9601 18000 "speed+5%:$D,up=1.05" "speed+10%:$D,up=1.1" "speed+20%:$D,up=1.2"
echo "== simulator, invented road pieces"
ROAD=course_synth51.json nice $P sweep.py 30 9602 18000 "normal:$D" "speed+10%:$D,up=1.1"
echo "== burners only, as close together as the App ever puts them"
nice $P stress.py 24 9603
echo "== real App pictures, virtual Santa: Mirroring recordings and our own five games"
$P tools/replay.py | grep "km "
echo "== real App pictures, virtual Santa: the 14.7 km phone recording"
$P tools/replay.py --held | grep "km "
