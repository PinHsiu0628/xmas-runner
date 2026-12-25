#!/bin/sh
# all recordings through the eyes again (runs/scan-*.pkl), at low priority
cd "$(dirname "$0")/.."; P=.venv/bin/python
{ echo "phone 0 93"; for a in 93 186 279 372 465; do echo "phone $a $((a + 93))"; done; echo "20261222-154509 0 95"; echo "20261222-154509 95 185"; echo "20261222-154509 185"; for q in "10 105" "105 200" "200 295" "295 390" "390 485" "485 569" "575 603"; do echo "live-20261225-102820 $q"; done; for q in "9 100" "100 195" "195 290" "290 385" "385 480" "480 550"; do echo "live-20261225-112652 $q"; done; for n in 20261222-021237 20261222-021323 20261222-050824 20261222-224349 20261223-003605 20261223-012326 live-20261225-084736; do echo $n; done; } | xargs -P 3 -L 1 nice $P tools/scan.py
