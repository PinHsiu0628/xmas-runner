#!/bin/sh
# all recordings through the eyes again (runs/scan-*.pkl), at low priority
cd "$(dirname "$0")/.."; P=../bot/.venv/bin/python
{ echo "20261222-154509 0 95"; echo "20261222-154509 95 185"; echo "20261222-154509 185"; for n in 20261222-021237 20261222-021323 20261222-050824 20261222-224349 20261223-003605 20261223-012326; do echo $n; done; } | xargs -P 5 -L 1 nice $P tools/scan.py
